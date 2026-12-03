"""Stand-in tests for launcher_personality.py (Squad tab > Personality). Run: python test_personality.py"""
import json, os, shutil, sys, tempfile, unittest
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_personality as lp


class PersonalityTests(unittest.TestCase):
    def setUp(self):
        self.kit = tempfile.mkdtemp()
        shutil.copytree(os.path.join(KIT, "squad-chat", "examples"), os.path.join(self.kit, "squad-chat", "examples"))

    def tearDown(self):
        shutil.rmtree(self.kit, ignore_errors=True)

    def test_new_sheet_takes_the_game_facts(self):
        s = lp.new_sheet("Aria", 7, "thf", 12)
        self.assertEqual((s["race"], s["sex"], s["pronouns"], s["job"], s["level"]), ("Mithra", "female", "she/her", "THF", 12))
        self.assertEqual(lp.problems(s)[0][:13], "Write at leas")

    def test_save_and_load_keep_a_backup(self):
        s = lp.new_sheet("Aria", 7, "THF", 12)
        s["personality"] = "  Sly   and kind. "
        s["chat_examples"] = ["one", "", "two"]
        s["talkativeness"] = 9
        lp.save_sheet(self.kit, s)
        got = lp.load_sheet(self.kit, "Aria")
        self.assertEqual(got["personality"], "Sly and kind.")
        self.assertEqual(got["chat_examples"], ["one", "two"])
        self.assertEqual(got["talkativeness"], 3.0)
        lp.save_sheet(self.kit, dict(got, personality="Changed."))
        self.assertTrue(os.path.exists(os.path.join(self.kit, "squad-chat", "mates", "aria.json.bak")))

    def test_examples_fill_the_name_and_keep_the_facts(self):
        found = lp.examples(self.kit)
        self.assertGreaterEqual(len(found), 5)
        title, example = found[0]
        s = lp.apply_example(lp.new_sheet("Bram", 8, "WAR", 30), example)
        self.assertEqual((s["name"], s["race"], s["job"]), ("Bram", "Galka", "WAR"))
        self.assertIn("Bram", s["backstory"])
        self.assertNotIn("{name}", json.dumps(s))
        self.assertEqual(lp.problems(s), [])

    def test_ai_request_new_then_rewrite(self):
        self.assertEqual(lp.request_ai_sheet(self.kit, "Cid", 1, "pld", 5, "Bastok"), "NEWMATE\tCid\t1\tPLD\t5\tBastok")
        lp.save_sheet(self.kit, dict(lp.new_sheet("Cid", 1, "PLD", 5), personality="x"))
        # (2026-12-02, Hasuko) an existing sheet is only rewritten when the player asks for it
        self.assertEqual(lp.request_ai_sheet(self.kit, "Cid", 1, "PLD", 5), "NEWMATE\tCid\t1\tPLD\t5\tSan d'Oria")
        # (2026-12-03) the race, job and level go with a rewrite (the old sheet's may be wrong: a Randomized mate's)
        self.assertEqual(lp.request_ai_sheet(self.kit, "Cid", 7, "pld", 5, rewrite=True), "LORE\tCid\t7\tPLD\t5")
        with open(os.path.join(self.kit, "squad-chat", "in.txt"), encoding="utf-8") as f:
            self.assertEqual(len(f.read().splitlines()), 3)

    def test_the_players_own_writing_is_marked_and_kept(self):
        s = dict(lp.new_sheet("Dana", 2, "WHM", 9), personality="Mine, all mine.")
        lp.save_sheet(self.kit, s)                       # not by the player (a script, an import): no mark, no copy
        self.assertFalse(lp.written_by_player(lp.load_sheet(self.kit, "Dana")))
        self.assertIsNone(lp.load_mine(self.kit, "Dana"))
        lp.save_sheet(self.kit, s, by_player=True)
        self.assertTrue(lp.written_by_player(lp.load_sheet(self.kit, "Dana")))
        self.assertEqual(lp.load_mine(self.kit, "Dana")["personality"], "Mine, all mine.")
        # the AI writes over the sheet itself (as squad chat does): the player's copy is untouched
        with open(lp.sheet_path(self.kit, "Dana"), "w", encoding="utf-8") as f:
            json.dump(dict(s, personality="Written by the AI.", written_by="ai"), f)
        self.assertEqual(lp.load_mine(self.kit, "Dana")["personality"], "Mine, all mine.")
        # a squad backup restoring a sheet the player wrote keeps it marked as theirs, and copies it
        lp.save_sheet(self.kit, dict(s, name="Eli", personality="Restored.", written_by="player"))
        self.assertEqual(lp.load_mine(self.kit, "Eli")["personality"], "Restored.")


if __name__ == "__main__":
    unittest.main(verbosity=1)
