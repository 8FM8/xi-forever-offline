"""(2026-12-01, Hasuko: "after visiting the hub, my squad lost the food I unlocked") squad food unlocks and saved blue magic
builds are the character's, not a mate's: they travel unchanged, while real mate settings still follow the mate's number.
Run from the kit:  python dev/coop-tests/test_passport_food_vars.py"""
import os
import sys
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_passport as pp          # noqa: E402
import launcher_squad_backup as sb      # noqa: E402


class FoodVars(unittest.TestCase):
    MATES = {11: 501, 12: 502}

    def test_food_and_builds_kept(self):
        for name in ("SQUAD_FOODU_4381", "SQUAD_FOODX_3", "SQUAD_FOODD_5683", "SQUAD_BLUB_2_7", "SQUAD_BLUB_2_C"):
            self.assertEqual(pp._mate_var(name, self.MATES), name, name)

    def test_mate_settings_still_follow_the_mate(self):
        self.assertEqual(pp._mate_var("SQUAD_FOOD_11", self.MATES), "SQUAD_FOOD_501")
        self.assertEqual(pp._mate_var("SQUAD_WSC_12_7", self.MATES), "SQUAD_WSC_502_7")
        self.assertEqual(pp._mate_var("SQUAD_BLU_11_3", self.MATES), "SQUAD_BLU_501_3")
        self.assertIsNone(pp._mate_var("SQUAD_AI_99", self.MATES))     # a mate that did not come along

    def test_travel_rows_keep_food(self):
        block = {"cols": ["charid", "varname", "value"],
                 "rows": [[1, "SQUAD_FOODU_4381", 1], [1, "SQUAD_FOODX_1", 4381], [1, "SQUAD_FOODD_4381", 1800],
                          [1, "SQUAD_AI_11", 5], [1, "SQUAD_AI_99", 3], [1, "[Bots]LS", 1]]}
        names = {r[1]: r[2] for r in pp._travel_rows("char_vars", block, self.MATES)}
        self.assertEqual(names, {"SQUAD_FOODU_4381": 1, "SQUAD_FOODX_1": 4381, "SQUAD_FOODD_4381": 1800, "SQUAD_AI_501": 5})

    def test_squad_backup_leaves_them_alone(self):
        self.assertIsNone(sb._mate_match("SQUAD_FOODU_12"))
        self.assertIsNotNone(sb._mate_match("SQUAD_LOOK_12"))


if __name__ == "__main__":
    unittest.main()
