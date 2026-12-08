"""(2026-12-01, Velderen) PLAY puts the Era-DATs into a game that never got them, but not into one whose era files
were taken out on purpose (restore-original-dats.ps1 leaves dat-backup-restored-<time>)."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import launcher_setup as setup  # noqa: E402


class EraNeverApplied(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.kit, self.game = os.path.join(self.root, "kit"), os.path.join(self.root, "game")
        os.makedirs(os.path.join(self.kit, "Era-DATs", "ROM", "1"))
        os.makedirs(os.path.join(self.game, "ROM", "1"))
        self.write(os.path.join(self.kit, "Era-DATs", "ROM", "1", "1.DAT"), b"era")
        self.write(self.dat(), b"retail")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    @staticmethod
    def write(path, data):
        with open(path, "wb") as handle:
            handle.write(data)

    def dat(self):
        return os.path.join(self.game, "ROM", "1", "1.DAT")

    def read(self):
        with open(self.dat(), "rb") as handle:
            return handle.read()

    def test_never_applied_goes_in_once(self):
        lines = setup.check_era_dats(self.kit, self.game, log=lambda *_: None)
        self.assertTrue(any("Era-DATs installed" in line for line in lines))
        self.assertEqual(self.read(), b"era")
        with open(os.path.join(self.kit, "dat-backup", "ROM", "1", "1.DAT"), "rb") as handle:
            self.assertEqual(handle.read(), b"retail")
        self.assertEqual(setup.check_era_dats(self.kit, self.game, log=lambda *_: None), [])

    def test_taken_out_on_purpose_stays_out(self):
        os.makedirs(os.path.join(self.kit, "dat-backup-restored-20261201-120000"))
        said = []
        self.assertEqual(setup.check_era_dats(self.kit, self.game, log=said.append), [])
        self.assertEqual(self.read(), b"retail")
        self.assertTrue(any("taken out on purpose" in line for line in said), said)   # (2026-12-06) says why

    def test_not_downloaded_does_nothing(self):
        shutil.rmtree(os.path.join(self.kit, "Era-DATs"))
        said = []
        self.assertEqual(setup.check_era_dats(self.kit, self.game, log=said.append), [])
        self.assertEqual(self.read(), b"retail")
        self.assertTrue(any("has none to put in" in line for line in said), said)   # (2026-12-06) says why


if __name__ == "__main__":
    unittest.main()
