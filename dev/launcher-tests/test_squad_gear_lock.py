"""(2026-12-01, Hasuko) gear chosen in the launcher with Auto-equip on locks that slot, as the game does, so the mate's
next call (after a venture, say) keeps it."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import launcher_squad as sq  # noqa: E402


def db(auto):
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE squad_mate (id INTEGER PRIMARY KEY, charid INTEGER);
        CREATE TABLE squad_equip (squad_id INTEGER, job INTEGER, slot INTEGER, itemid INTEGER,
                                  PRIMARY KEY (squad_id, job, slot));
        CREATE TABLE char_vars (charid INTEGER, varname TEXT, value INTEGER, PRIMARY KEY (charid, varname));
        INSERT INTO squad_mate VALUES (7, 1001);
    """)
    if auto is not None:
        c.execute("INSERT INTO char_vars VALUES (1001, 'SQUAD_AUTOEQUIP', ?)", (auto,))
    return c


def lock(c):
    r = c.execute("SELECT value FROM char_vars WHERE charid = 1001 AND varname = 'SQUAD_GLOCK_7_3'").fetchall()
    return r[0][0] if r else None


class GearLock(unittest.TestCase):
    def test_auto_on_locks_the_slot(self):
        c = db(1)
        sq.set_equip(c, 7, 3, 4, 12345)
        self.assertEqual(lock(c), 1 << 4)
        self.assertEqual(c.execute("SELECT itemid FROM squad_equip").fetchall(), [(12345,)])

    def test_more_slots_add_bits(self):
        c = db(1)
        sq.set_equip(c, 7, 3, 4, 12345)
        sq.set_equip(c, 7, 3, 0, 16535)
        self.assertEqual(lock(c), (1 << 4) | 1)

    def test_taking_off_locks_it_empty(self):
        c = db(1)
        sq.set_equip(c, 7, 3, 9, 0)
        self.assertEqual(lock(c), 1 << 9)

    def test_auto_off_no_lock(self):
        for auto in (None, 0):
            c = db(auto)
            sq.set_equip(c, 7, 3, 4, 12345)
            self.assertIsNone(lock(c))

    def test_unknown_mate_still_saves(self):
        c = db(1)
        sq.set_equip(c, 99, 3, 4, 12345)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM squad_equip").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
