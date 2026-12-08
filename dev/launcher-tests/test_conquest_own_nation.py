"""(2026-12-06) The conquest simulator's "own nation" follows the world's own characters (it was Windurst for every world:
Mechachu's friend could not win regions back, Hasuko's Bastok stayed first)."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import conquest_sim as cs  # noqa: E402


def world(*chars):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE chars (charid INTEGER, accid INTEGER, nation INTEGER)")
    conn.executemany("INSERT INTO chars VALUES (?, ?, ?)", chars)
    return conn


class OwnNation(unittest.TestCase):
    def test_most_of_your_characters(self):
        self.assertEqual(cs.player_nation(world((1, 1, 1), (2, 1, 1), (3, 2, 0))), 1)

    def test_bots_do_not_count(self):
        conn = world((1, 1, 0), *[(100 + i, cs.BOT_ACCOUNT_BASE + i, 2) for i in range(50)])
        self.assertEqual(cs.player_nation(conn), 0)

    def test_even_split_or_nobody_is_none(self):
        self.assertIsNone(cs.player_nation(world((1, 1, 0), (2, 1, 2))))
        self.assertIsNone(cs.player_nation(world()))
        self.assertIsNone(cs.player_nation(sqlite3.connect(":memory:")))      # no chars table: never stops the tick

    def test_auto_and_hand_set(self):
        conn = world((1, 1, 1))
        self.assertEqual(cs.resolve_settings(conn, {"own_nation": "auto"})["own_nation"], 1)
        self.assertEqual(cs.resolve_settings(conn, {"own_nation": 0})["own_nation"], 0)      # set by hand: kept
        self.assertEqual(cs.resolve_settings(world(), {"own_nation": "auto"})["own_nation"], -1)

    def test_no_own_nation_thins_nobody(self):
        settings = {"own_nation": -1, "own_nation_share": 0.5, "speed": 1.0, "randomness": 0.0}
        rows = cs.blank_rows()
        cs.simulate_step(rows, 1, settings, 7)
        windurst = dict(settings, own_nation=2)
        thinned = cs.blank_rows()
        cs.simulate_step(thinned, 1, windurst, 7)
        self.assertGreater(sum(r["inf"][2] for r in rows), sum(r["inf"][2] for r in thinned))
        self.assertEqual([r["inf"][1] for r in rows], [r["inf"][1] for r in thinned])

    def test_old_default_becomes_auto_once(self):
        folder = tempfile.mkdtemp()
        old = cs.STATE_PATH
        cs.STATE_PATH = os.path.join(folder, "conquest_sim.json")
        self.addCleanup(setattr, cs, "STATE_PATH", old)
        json.dump({"own_nation": 2, "seed": 5, "anchor_monday": True}, open(cs.STATE_PATH, "w"))
        self.assertEqual(cs.load_state()["own_nation"], "auto")
        json.dump({"own_nation": 2, "seed": 5, "anchor_monday": True, "own_nation_auto": True}, open(cs.STATE_PATH, "w"))
        self.assertEqual(cs.load_state()["own_nation"], 2)                     # chosen after the change: kept


if __name__ == "__main__":
    unittest.main()
