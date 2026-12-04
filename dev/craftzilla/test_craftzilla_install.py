"""The launcher puts the Craftzilla add-on into Ashita but does NOT start it with the game: it is off by default, and
OPTIONS > Addons (or /addon load craftzilla) turns it on.
    python dev/craftzilla/test_craftzilla_install.py
"""
import os
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core  # noqa: E402
import launcher_setup as S  # noqa: E402

ADDON = os.path.join(KIT, "addons-src", "craftzilla")
FILES = ("craftzilla.lua", "gfx.lua", "rules.lua", "data.lua", os.path.join("assets", "biscuit.png"), os.path.join("assets", "crystal.png"),
         os.path.join("assets", "workshop.png"))


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Install(unittest.TestCase):
    def setUp(self):
        self.kit, self.ashita = tempfile.mkdtemp(), tempfile.mkdtemp()
        for name in FILES:
            write(os.path.join(self.kit, "addons-src", "craftzilla", name), "-- " + name)
        write(os.path.join(self.kit, "addons-src", "craftzilla", "craftzilla.lua.before-x"), "old")
        write(os.path.join(self.ashita, "config", "boot", "phoenixsolo.ini"), "[ashita.boot]\nscript      = default.txt\n")
        write(os.path.join(self.ashita, "scripts", "default.txt"), "/load addons\n/addon load servermenu\n")

    def enabled(self):
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        return {a.lower() for a in m.enabled("addon")}

    def test_the_kit_has_every_file(self):
        for name in FILES:
            self.assertTrue(os.path.isfile(os.path.join(ADDON, name)), name)

    def test_listed_where_it_should_be(self):
        self.assertIn("craftzilla", S.OWN_ADDONS)
        self.assertIn("craftzilla", core.OWN_ADDONS)
        with open(os.path.join(KIT, ".gitignore"), encoding="utf-8") as f:
            lines = f.read().split()
        self.assertIn("!/addons-src/craftzilla/", lines)
        self.assertIn("!/craftzilla_items.json", lines)

    def test_off_by_default(self):
        for names in (S.START_ADDONS, S.STOCK_ADDONS, S.STOCK_PLUGINS, getattr(S, "ONCE_ADDONS", ())):
            self.assertNotIn("craftzilla", [str(n).lower() for n in names], "a new install does not start it")

    def test_copied_not_started(self):
        S.install_own_addons(self.kit, self.ashita)
        dst = os.path.join(self.ashita, "addons", "craftzilla")
        for name in FILES:
            self.assertTrue(os.path.exists(os.path.join(dst, name)), name)
        self.assertFalse(os.path.exists(os.path.join(dst, "craftzilla.lua.before-x")))
        self.assertNotIn("craftzilla", self.enabled())

    def test_a_players_choice_is_kept(self):
        S.install_own_addons(self.kit, self.ashita)
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        m.set("addon", "craftzilla", True)
        S.install_own_addons(self.kit, self.ashita)          # the next PLAY copies again
        self.assertIn("craftzilla", self.enabled())


if __name__ == "__main__":
    unittest.main(verbosity=1)
