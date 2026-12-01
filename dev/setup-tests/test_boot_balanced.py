"""launcher_setup.write_boot: a new install draws the 3D background at 2048 x 2048 ("Balanced"), not Ashita's 4096
(2026-11-30, Sozeman). Other values and an existing boot file are left alone.
Run from the kit:  python dev/setup-tests/test_boot_balanced.py"""
import os
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_setup as setup      # noqa: E402

EXAMPLE = """[ashita.launcher]
name        = Example
[ashita.boot]
file        = .\\\\bootloader\\\\pol.exe
command     = --server example
gamemodule  = ffximain.dll
script      = default.txt
args        =
[ffxi.registry]
0000 = 6
0001 = 1920
0002 = 1080
0003 = 4096
0004 = 4096
0037 = 1920
"""


class Balanced(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.boot = os.path.join(self.tmp.name, "config", "boot")
        os.makedirs(self.boot)
        with open(os.path.join(self.boot, "example-privateserver.ini"), "w") as f:
            f.write(EXAMPLE)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self):
        with open(os.path.join(self.boot, setup.BOOT_NAME), encoding="utf-8") as f:
            return f.read()

    def test_new_boot_file_is_balanced(self):
        setup.write_boot(self.tmp.name, "me", "pw")
        text = self.read()
        self.assertIn("0003 = 2048", text)
        self.assertIn("0004 = 2048", text)
        self.assertIn("0001 = 1920", text)
        self.assertIn("0037 = 1920", text)
        self.assertNotIn("4096", text)

    def test_existing_boot_file_untouched(self):
        with open(os.path.join(self.boot, setup.BOOT_NAME), "w") as f:
            f.write(EXAMPLE)
        setup.write_boot(self.tmp.name, "me", "pw")
        self.assertIn("0003 = 4096", self.read())


if __name__ == "__main__":
    unittest.main()
