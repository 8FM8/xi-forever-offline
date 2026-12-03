"""The launcher puts the squadpass add-on into Ashita and switches it on ONCE: at the first PLAY after the update
that brings it, or the first PLAY of a new install. A player who switches it off afterwards (OPTIONS > Addons) keeps
it off. Tetra Master's once-only switch still works beside it.
    python3 dev/squad-tests/test_squadpass_install.py
"""
import os
import shutil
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
        write(os.path.join(self.kit, "addons-src", "squadpass", "squadpass.lua"), "-- squadpass")
        write(os.path.join(self.kit, "addons-src", "squadpass", "squadpass.lua.before-x"), "old")
        write(os.path.join(self.ashita, "config", "boot", "phoenixsolo.ini"), "[ashita.boot]\nscript      = default.txt\n")
        write(os.path.join(self.ashita, "scripts", "default.txt"), "/load addons\n/addon load servermenu\n")
        self.said = []

    def manager(self):
        m = core.ScriptManager(self.ashita, "phoenixsolo.ini")
        m.prepare()
        return m

    def enabled(self):
        return {a.lower() for a in self.manager().enabled("addon")}

    def marker(self, name="squadpass"):
        return os.path.join(self.ashita, "config", "addons", name, "enabled-once.txt")

    def play(self):
        """What PLAY does with the kit's own add-ons."""
        S.install_own_addons(self.kit, self.ashita)
        return S.enable_new_addons(self.kit, self.ashita, "phoenixsolo.ini", log=self.said.append)

    def test_listed_where_it_should_be(self):
        self.assertIn("squadpass", S.OWN_ADDONS)
        self.assertIn("squadpass", core.OWN_ADDONS)
        self.assertIn("squadpass", [name for name, _, _ in S.ONCE_ADDONS])
        with open(os.path.join(KIT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("!/addons-src/squadpass/", f.read().split())
        self.assertIsNone(core.addon_warning("addon", "squadpass"))

    def test_the_kit_has_it_and_the_addons_page_can_describe_it(self):
        source = os.path.join(KIT, "addons-src", "squadpass", "squadpass.lua")
        self.assertTrue(os.path.isfile(source))
        ashita = tempfile.mkdtemp()
        shutil.copytree(os.path.dirname(source), os.path.join(ashita, "addons", "squadpass"))
        info = core.addon_info(ashita, "squadpass")
        self.assertEqual(info["version"], "1.0")
        self.assertEqual(info["author"], "XI: Forever Offline")
        self.assertIn("hold you up", info["desc"])
        self.assertEqual(core.item_origin("addon", "squadpass"), "XI: Forever Offline")
        self.assertFalse(core.can_remove("addon", "squadpass", "XI: Forever Offline"), "one of ours: not removable")

    def test_copied_without_the_backups(self):
        S.install_own_addons(self.kit, self.ashita)
        dst = os.path.join(self.ashita, "addons", "squadpass")
        self.assertTrue(os.path.exists(os.path.join(dst, "squadpass.lua")))
        self.assertFalse(os.path.exists(os.path.join(dst, "squadpass.lua.before-x")))

    def test_switched_on_once_with_one_line(self):
        self.assertNotIn("squadpass", self.enabled())
        self.assertTrue(self.play())
        self.assertIn("squadpass", self.enabled())
        self.assertIn("servermenu", self.enabled(), "what else was on stays on")
        self.assertEqual(len(self.said), 1)
        self.assertIn("/squadpass", self.said[0])
        self.assertIn("OPTIONS > Addons", self.said[0])
        self.assertTrue(os.path.exists(self.marker()))
        self.assertFalse(self.play(), "the next PLAY does nothing more")
        self.assertEqual(len(self.said), 1)

    def test_a_player_who_switches_it_off_keeps_it_off(self):
        self.play()
        self.manager().set("addon", "squadpass", False)
        self.assertNotIn("squadpass", self.enabled())
        self.assertFalse(self.play())
        self.assertNotIn("squadpass", self.enabled())
        self.assertEqual(len(self.said), 1)

    def test_already_loaded_by_hand_says_nothing(self):
        S.install_own_addons(self.kit, self.ashita)
        self.manager().set("addon", "squadpass", True)
        self.assertTrue(self.play())
        self.assertEqual(self.said, [])
        self.assertTrue(os.path.exists(self.marker()))

    def test_not_before_the_addon_is_in_ashita(self):
        self.assertFalse(S.enable_new_addons(self.kit, self.ashita, "phoenixsolo.ini", log=self.said.append))
        self.assertFalse(os.path.exists(self.marker()), "no marker: it is switched on at the PLAY that copies it")
        self.assertEqual(self.said, [])

    def test_a_kit_without_it_changes_nothing(self):
        os.remove(os.path.join(self.kit, "addons-src", "squadpass", "squadpass.lua"))
        write(os.path.join(self.ashita, "addons", "squadpass", "squadpass.lua"), "-- an old copy")
        self.assertFalse(S.enable_new_addons(self.kit, self.ashita, "phoenixsolo.ini", log=self.said.append))
        self.assertNotIn("squadpass", self.enabled())

    def test_tetra_master_is_still_switched_on_once_beside_it(self):
        write(os.path.join(self.kit, "tetramaster", "tetramaster.lua"), "-- tm")
        self.assertTrue(self.play())
        self.assertEqual({"tetramaster", "squadpass", "servermenu"}, self.enabled())
        self.assertEqual(len(self.said), 2)
        self.assertIn("Tetra Master is now on", self.said[0])
        self.assertTrue(os.path.exists(self.marker("tetramaster")))
        self.manager().set("addon", "tetramaster", False)
        self.assertFalse(self.play())
        self.assertNotIn("tetramaster", self.enabled())

    def test_one_that_fails_does_not_stop_the_other_or_play(self):
        write(os.path.join(self.kit, "tetramaster", "tetramaster.lua"), "-- tm")
        S.install_own_addons(self.kit, self.ashita)
        os.remove(os.path.join(self.ashita, "config", "boot", "phoenixsolo.ini"))       # (no boot file: nothing can be switched)
        self.assertFalse(S.enable_new_addons(self.kit, self.ashita, "phoenixsolo.ini", log=self.said.append))
        self.assertEqual(len(self.said), 2)
        self.assertTrue(all(line.startswith("Could not switch the ") for line in self.said), self.said)
        self.assertFalse(os.path.exists(self.marker()), "no marker, so the next PLAY tries again")

    def test_play_calls_it_once(self):
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            gui = f.read()
        self.assertEqual(gui.count("launcher_setup.enable_new_addons("), 1)
        self.assertLess(gui.index("launcher_setup.install_own_addons("), gui.index("launcher_setup.enable_new_addons("),
                        "the add-ons are copied before they are switched on")


if __name__ == "__main__":
    unittest.main(verbosity=1)
