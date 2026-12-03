"""launcher_ventures.build_roster: a fallen permadeath character's squad is not offered to the app (Hasuko, 2026-12-03)."""
import os
import sqlite3
import sys
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_ventures as LV   # noqa: E402

A = LV.A


class Roster(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        c = self.conn.cursor()
        c.execute("CREATE TABLE char_vars (charid INT, varname TEXT, value INT)")
        c.execute("CREATE TABLE squad_mate (id INT, charid INT, slot INT, name TEXT, race INT, face INT, mjob INT, sjob INT)")
        c.execute("CREATE TABLE squad_job (squad_id INT, job INT, level INT, exp INT)")
        c.execute("CREATE TABLE chars (charid INT, charname TEXT, accid INT)")
        c.execute("CREATE TABLE char_look (charid INT, race INT)")
        for charid, name in ((1, "Alive"), (2, "Fallen"), (3, "FallenSteel"), (4, "FallenRandom"), (5, "RandomNotPerma")):
            c.execute("INSERT INTO squad_mate VALUES (?, ?, 1, ?, 1, 0, 1, 0)", (charid * 10, charid, name + "Mate"))
        rows = [(2, "[HC]Mode", 3), (2, "[HC]Dead", 1),               # Silver, fallen
                (3, "[HC]Mode", 2), (3, "[HC]Dead", 1),               # Steel: not permadeath, still listed
                (4, "[HC]Mode", 4), (4, "[HC]Perma", 1), (4, "[HC]Dead", 1),
                (5, "[HC]Mode", 4), (5, "[HC]Dead", 1)]               # Randomized without permadeath
        c.executemany("INSERT INTO char_vars VALUES (?, ?, ?)", rows)
        self.conn.commit()
        self.old = (A.home_characters, A._has)
        A.home_characters = lambda conn: [(1, "Alive"), (2, "Fallen"), (3, "FallenSteel"), (4, "FallenRandom"), (5, "RandomNotPerma")]
        A._has = lambda cur, table: table in ("squad_mate",)

    def tearDown(self):
        A.home_characters, A._has = self.old

    def test_fallen_permadeath_left_out(self):
        names = [c["name"] for c in LV.build_roster(self.conn)["chars"]]
        self.assertEqual(names, ["Alive", "FallenSteel", "RandomNotPerma"])


if __name__ == "__main__":
    unittest.main()
