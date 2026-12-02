"""Launcher status bar: the game version (VERSION.txt) next to the launcher version, on every page.
Before, the game version was only in the patch notes (sometimes behind) or on the SYSTEM page.
Run from the kit:  python dev/launcher-tests/test_game_version.py"""
import os
import re
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_update as update      # noqa: E402


def version_in(text):
    with tempfile.TemporaryDirectory() as folder:
        if text is not None:
            with open(os.path.join(folder, "VERSION.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        return update.installed_version(folder)


class InstalledVersion(unittest.TestCase):
    def test_release_line(self):
        self.assertEqual(version_in("XI: Forever Offline v0.4.5\n"), "v0.4.5")

    def test_test_build(self):
        self.assertEqual(version_in("XI: Forever Offline v0.4.6-test2\n"), "v0.4.6-test2")

    def test_no_file_is_a_dev_build(self):
        self.assertIsNone(version_in(None))

    def test_no_version_in_file(self):
        self.assertIsNone(version_in("XI: Forever Offline\n"))
        self.assertIsNone(version_in(""))

    def test_only_first_line_counts(self):
        self.assertIsNone(version_in("XI: Forever Offline\nv9.9.9\n"))

    def test_this_kit(self):
        if not os.path.isfile(os.path.join(KIT, "VERSION.txt")):
            self.skipTest("no VERSION.txt in this copy (self-built)")
        self.assertRegex(update.installed_version(KIT), r"^v\d")


class StatusBar(unittest.TestCase):
    """The status bar code in launcher_gui.pyw (no window is opened)."""
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(KIT, "launcher_gui.pyw"), encoding="utf-8") as f:
            source = f.read()
        start = source.index('self.summary = tk.StringVar(value="World asleep")')
        cls.bar = source[start:source.index("self.navbar = tk.Frame", start)]

    def test_reads_version_txt(self):
        self.assertIn("launcher_update.installed_version(HERE)", self.bar)

    def test_falls_back_to_dev_build(self):
        self.assertIn("game_version or 'dev build'", self.bar)
        self.assertRegex(self.bar, r"except Exception:\s+game_version = None")      # a bad file never stops the launcher

    def test_both_versions_shown(self):
        self.assertIn('f"Game {game_version', self.bar)
        self.assertIn("Launcher v{VERSION}", self.bar)
        self.assertEqual(len(re.findall(r"Launcher v\{VERSION\}", self.bar)), 1)    # once, not twice

    def test_keeps_its_room_when_narrow(self):
        self.assertIn('pack(side="right", before=self.summary_dot)', self.bar)


if __name__ == "__main__":
    unittest.main(verbosity=2)
