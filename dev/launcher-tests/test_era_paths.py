"""launcher_era_paths: era files go where this game version reads them (2026-12-03, Velderen's modern names)."""
import json
import os
import struct
import sys
import tempfile
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_era_paths as EP   # noqa: E402


def table(entries, size=8000):
    """VTABLE (1 = ROM) and FTABLE bytes for {file id: (dir, file)}."""
    vt, ft = bytearray(size), bytearray(2 * size)
    for fid, (d, f) in entries.items():
        vt[fid] = 1
        struct.pack_into("<H", ft, 2 * fid, (d << 7) | f)
    return bytes(vt), bytes(ft)


class EraPaths(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.kit = os.path.join(self.root, "kit")
        self.game = os.path.join(self.root, "game")
        os.makedirs(os.path.join(self.kit, "client-patches"))
        os.makedirs(os.path.join(self.kit, "dat-backup"))
        os.makedirs(os.path.join(self.kit, "Era-DATs", "ROM", "27"))
        os.makedirs(os.path.join(self.game, "ROM", "27"))
        with open(os.path.join(self.kit, "Era-DATs", "ROM", "27", "6.DAT"), "wb") as h:
            h.write(b"ERA NAMES")
        with open(os.path.join(self.kit, "client-patches", "era_file_ids.json"), "w") as h:
            json.dump({"files": {"ROM/27/6.DAT": [6917]}}, h)
        with open(os.path.join(self.game, "ROM", "27", "6.DAT"), "wb") as h:
            h.write(b"ERA NAMES")                          # the era file in its old place

    def write_tables(self, entries):
        vt, ft = table(entries)
        with open(os.path.join(self.game, "VTABLE.DAT"), "wb") as h:
            h.write(vt)
        with open(os.path.join(self.game, "FTABLE.DAT"), "wb") as h:
            h.write(ft)

    def test_in_place_nothing_to_do(self):
        self.write_tables({6917: (27, 6)})
        self.assertIsNone(EP.apply(self.kit, self.game, log=lambda *_: None))

    def test_moved_file_gets_the_era_copy_and_original_kept(self):
        self.write_tables({6917: (311, 40)})                # the update points the number at ROM/311/40.DAT
        os.makedirs(os.path.join(self.game, "ROM", "311"))
        with open(os.path.join(self.game, "ROM", "311", "40.DAT"), "wb") as h:
            h.write(b"MODERN NAMES")
        note = EP.apply(self.kit, self.game, log=lambda *_: None)
        self.assertIn("1 era file(s)", note)
        with open(os.path.join(self.game, "ROM", "311", "40.DAT"), "rb") as h:
            self.assertEqual(h.read(), b"ERA NAMES")
        with open(os.path.join(self.kit, "dat-backup", "ROM", "311", "40.DAT"), "rb") as h:
            self.assertEqual(h.read(), b"MODERN NAMES")       # the original, for restore-original-dats
        self.assertIsNone(EP.apply(self.kit, self.game, log=lambda *_: None))   # second PLAY: nothing to do

    def test_not_without_era_install(self):
        os.rmdir(os.path.join(self.kit, "dat-backup"))
        self.write_tables({6917: (311, 40)})
        self.assertIsNone(EP.apply(self.kit, self.game, log=lambda *_: None))

    def test_real_manifest_matches_the_dev_game_when_present(self):
        game = os.path.join(os.path.expanduser("~"), "mnt", "PlayOnline", "SquareEnix", "FINAL FANTASY XI")
        if not os.path.isfile(os.path.join(game, "VTABLE.DAT")):
            self.skipTest("no dev game here")
        self.assertEqual(EP.moved(KIT, game), [])            # the pack's own game: every file in place


if __name__ == "__main__":
    unittest.main()
