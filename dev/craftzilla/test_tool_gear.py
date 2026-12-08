"""(2026-12-06) tool_gear.json: the launcher's list of fishing and crafting gear matches a fresh build, and XI: Forever
Offline's own fishing gear is in it (the Pole, Patch, Track Pants and Gloves were missing: their mods use DELETE +
INSERT INTO, which the builder skipped)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
SERVER = os.environ.get("XIFO_SERVER", r"C:\ffxi-local\server")
sys.path.insert(0, HERE)
import build_tool_gear  # noqa: E402

FOREVER = {23033: "Forever Pole", 23867: "Forever Patch", 23868: "Forever Track Pants", 23869: "Forever Gloves",
           25725: "Forever Beta Shirt"}


class ToolGearTest(unittest.TestCase):
    def test_kit_list_has_forever_gear(self):
        with open(os.path.join(KIT, "tool_gear.json"), encoding="utf-8") as f:
            ids = set(json.load(f))
        self.assertTrue(set(FOREVER) <= ids, sorted(set(FOREVER) - ids))

    @unittest.skipUnless(os.path.isdir(os.path.join(SERVER, "sql")), "needs the server folder (XIFO_SERVER)")
    def test_fresh_build_matches_kit_list(self):
        gear = build_tool_gear.build(SERVER)
        with open(os.path.join(KIT, "tool_gear.json"), encoding="utf-8") as f:
            self.assertEqual(sorted(int(i) for i in gear), json.load(f))
        for item, name in FOREVER.items():
            self.assertEqual(gear[str(item)]["name"], name)
            self.assertGreater(gear[str(item)]["fish"], 0)


if __name__ == "__main__":
    unittest.main()
