"""(2026-12-03, Hasuko: a squad backup made before v0.4.9 has no random squad rolls, so restoring it gave every mate new
level 1 jobs and new looks) a restore finds the missing rolls on the backup's own character, or else on the mate of the
same name the character has now. Uses SQLite in memory as a stand-in for the world database.
Run from the kit:  python dev/squad-tests/test_squad_backup_fate.py"""
import os
import sqlite3
import sys
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_passport as pp          # noqa: E402
import launcher_squad_backup as sb      # noqa: E402

COLS = ["id", "charid", "slot", "name"]


def world():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE chars (charid INTEGER, charname TEXT)")
    db.execute("CREATE TABLE squad_mate (id INTEGER PRIMARY KEY, charid INTEGER, slot INTEGER, name TEXT)")
    db.execute("CREATE TABLE char_vars (charid INTEGER, varname TEXT, value INTEGER)")
    db.executemany("INSERT INTO chars VALUES (?, ?)", [(1, "Oldie"), (2, "Newbie")])
    return db


def put_squad(cur, layout, charid, squad, keep_ids=False):
    cur.execute("DELETE FROM squad_mate WHERE charid = ?", (charid,))
    mapping = {}
    for row in squad["squad_mate"]["rows"]:
        cur.execute("INSERT INTO squad_mate (charid, slot, name) VALUES (?, ?, ?)", (charid, row[2], row[3]))
        mapping[int(row[0])] = int(cur.lastrowid)
    return mapping


class RestoreFindsFate(unittest.TestCase):
    def setUp(self):
        self.saved = (pp.in_game, pp.squad_layout, pp._put_squad)
        pp.in_game = lambda cur, charid: False
        pp.squad_layout = lambda cur: {"squad_mate": COLS}
        pp._put_squad = put_squad

    def tearDown(self):
        pp.in_game, pp.squad_layout, pp._put_squad = self.saved

    def backup_of(self, rows, variables, character="Oldie"):
        return {"format": sb.FORMAT, "version": 1, "character": character, "squad": {"squad_mate": {"cols": COLS, "rows": rows}},
                "vars": variables, "summary": [{"name": r[3], "job": "WAR", "level": 1} for r in rows]}

    def fate(self, db, charid, name):
        mid = db.execute("SELECT id FROM squad_mate WHERE charid = ? AND name = ?", (charid, name)).fetchone()[0]
        return {v[len("[HC]RS"):-len(str(mid))]: val for v, val in
                db.execute("SELECT varname, value FROM char_vars WHERE charid = ? AND varname LIKE ?", (charid, "[HC]RS%" + str(mid)))}

    def test_from_the_backups_own_character(self):
        db = world()
        db.executemany("INSERT INTO squad_mate (id, charid, slot, name) VALUES (?, ?, ?, ?)", [(101, 1, 1, "Gregor")])
        db.executemany("INSERT INTO char_vars VALUES (?, ?, ?)", [(1, "[HC]RSLook101", 8053), (1, "[HC]RSJobs101", 2),
                                                                  (1, "[HC]RSFirst101", 1), (1, "SQUAD_AI_101", 5)])
        report = {}
        sb.restore(db, KIT, 2, self.backup_of([[101, 1, 1, "Gregor"]], [["SQUAD_AI_101", 5]]), report=report)
        self.assertEqual(self.fate(db, 2, "Gregor"), {"Look": 8053, "Jobs": 2, "First": 1})
        self.assertEqual(report["fate_from_character"], ["Gregor"])
        self.assertEqual(report["fate_missing"], [])

    def test_from_the_mate_of_the_same_name(self):
        db = world()
        db.executemany("INSERT INTO squad_mate (id, charid, slot, name) VALUES (?, ?, ?, ?)", [(201, 2, 1, "Lyra"), (202, 2, 2, "Other")])
        db.executemany("INSERT INTO char_vars VALUES (?, ?, ?)", [(2, "[HC]RSLook201", 4021), (2, "[HC]RSJobs201", 8)])
        report = {}
        sb.restore(db, KIT, 2, self.backup_of([[301, 9, 1, "Lyra"], [302, 9, 2, "Gone"]], [], character="Deleted"), report=report)
        self.assertEqual(self.fate(db, 2, "Lyra"), {"Look": 4021, "Jobs": 8})
        self.assertEqual(report["fate_from_same_name"], ["Lyra"])
        self.assertEqual(report["fate_missing"], ["Gone"])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM char_vars WHERE varname LIKE '[HC]RS%201'").fetchone()[0], 0,
                         "the old mate's own rolls are cleared with it")

    def test_backup_rolls_win(self):
        db = world()
        db.executemany("INSERT INTO squad_mate (id, charid, slot, name) VALUES (?, ?, ?, ?)", [(101, 1, 1, "Gregor")])
        db.execute("INSERT INTO char_vars VALUES (1, '[HC]RSLook101', 1001)")
        report = {}
        sb.restore(db, KIT, 2, self.backup_of([[101, 1, 1, "Gregor"]], [["[HC]RSLook101", 8053]]), report=report)
        self.assertEqual(self.fate(db, 2, "Gregor"), {"Look": 8053})
        self.assertEqual(report["fate_from_backup"], ["Gregor"])

    def test_same_pattern_as_the_passport(self):
        self.assertIs(sb.MATE_VAR, pp.MATE_VAR)
        self.assertIsNotNone(sb._mate_match("SQUAD_LS_HEAD_12"))


if __name__ == "__main__":
    unittest.main()
