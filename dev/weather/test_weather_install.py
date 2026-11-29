"""The launcher puts the Weather add-on into Ashita but does NOT start it with the game: it is off by default, and
OPTIONS > Addons (or /addon load weather) turns it on.
    python3 dev/weather/test_weather_install.py
"""
import os
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, KIT)
import launcher_core as core  # noqa: E402
import launcher_setup as S  # noqa: E402


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Install(unittest.TestCase):
    def setUp(self):
        self.kit, self.ashita = tempfile.mkdtemp(), tempfile.mkdtemp()
        write(os.path.join(self.kit, "addons-src", "weather", "weather.lua"), "-- weather")
        write(os.path.join(self.kit, "addons-src", "weather", "tables.bin"), "tables")
        write(os.path.join(self.kit, "addons-src", "weather", "assets", "map.png"), "map")
        write(os.path.join(self.kit, "addons-src", "weather", "weather.lua.before-x"), "old")
        write(os.path.join(self.ashita, "config", "boot", "phoenixsolo.ini"), "[ashita.boot]\nscript      = default.txt\n")
        write(os.path.join(self.ashita, "scripts", "default.txt"), "/load addons\n/addon load servermenu\n")
        self.said = []

    def enabled(self):
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        return {a.lower() for a in m.enabled("addon")}

    def test_listed_where_it_should_be(self):
        self.assertIn("weather", S.OWN_ADDONS)
        self.assertIn("weather", core.OWN_ADDONS)
        with open(os.path.join(KIT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("!/addons-src/weather/", f.read().split())

    def test_off_by_default(self):
        for names in (S.START_ADDONS, S.STOCK_ADDONS, S.STOCK_PLUGINS):
            self.assertNotIn("weather", [n.lower() for n in names], "a new install does not start it")
        self.assertFalse(hasattr(S, "weather_on_once"), "nothing in the launcher switches it on")
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            self.assertNotIn("weather_on_once", f.read())

    def test_copied_not_started(self):
        S.install_own_addons(self.kit, self.ashita)
        dst = os.path.join(self.ashita, "addons", "weather")
        for name in ("weather.lua", "tables.bin", os.path.join("assets", "map.png")):
            self.assertTrue(os.path.exists(os.path.join(dst, name)), name)
        self.assertFalse(os.path.exists(os.path.join(dst, "weather.lua.before-x")))
        self.assertNotIn("weather", self.enabled())

    def test_a_players_choice_is_kept(self):
        S.install_own_addons(self.kit, self.ashita)
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        m.set("addon", "weather", True)
        S.install_own_addons(self.kit, self.ashita)          # the next PLAY copies again
        self.assertIn("weather", self.enabled())

if __name__ == "__main__":
    unittest.main(verbosity=1)
