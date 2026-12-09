"""dyna_ah.py: the NoAuction mark on the nine Dynamis currencies in the game's item file (2026-12-08, Torvo)."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import dyna_ah as d   # noqa: E402


def make_game(root, size=0x1400, fmt="<I", flags=0x3044, bad=()):
    os.makedirs(os.path.join(root, "ROM", "118"))
    data = bytearray(size * 4096)   # a real file: 4096 records (1500 of 0xC00 would also divide by 0x1400)
    for item in range(4096):
        head = bytearray(16)
        struct.pack_into("<I", head, 0, 9999 if item in bad else item)
        struct.pack_into(fmt, head, 4, flags if item in d.ITEMS else 0x4)
        data[item * size:item * size + 16] = d._rot_enc(head)
    with open(os.path.join(root, d.DAT), "wb") as handle:
        handle.write(data)
    return bytes(data)


def flags_of(root, item, size=0x1400, fmt="<I"):
    with open(os.path.join(root, d.DAT), "rb") as handle:
        data = handle.read()
    return struct.unpack_from(fmt, d._rot_dec(data[item * size:item * size + 16]), 4)[0]


class DynaAh(unittest.TestCase):
    def test_on_off_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            original = make_game(root)
            self.assertEqual(d.apply_dat(root, True, os.path.join(root, "bk")), (9, 0, 0))
            self.assertTrue(all(not flags_of(root, i) & 0x40 for i in d.ITEMS))
            self.assertEqual(flags_of(root, 1449), 0x3004)
            self.assertEqual(flags_of(root, 1448), 0x4)
            self.assertEqual(d.apply_dat(root, True), (0, 9, 0))
            self.assertEqual(d.apply_dat(root, False), (9, 0, 0))
            with open(os.path.join(root, d.DAT), "rb") as handle:
                self.assertEqual(handle.read(), original)
            self.assertTrue(os.path.exists(os.path.join(root, "bk", "ROM_118_106.DAT.original")))

    def test_old_layout(self):
        with tempfile.TemporaryDirectory() as root:
            make_game(root, 0xC00, "<H")
            self.assertEqual(d.apply_dat(root, True), (9, 0, 0))
            self.assertEqual(flags_of(root, 1457, 0xC00, "<H"), 0x3004)

    def test_unexpected_records_left_alone(self):
        with tempfile.TemporaryDirectory() as root:
            make_game(root, bad=(1450,))
            self.assertEqual(d.apply_dat(root, True), (8, 0, 1))
        with tempfile.TemporaryDirectory() as root:
            make_game(root, flags=0x0044)       # no NoSale: not the currency we know
            self.assertEqual(d.apply_dat(root, True), (0, 0, 9))

    def test_server_table(self):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE item_basic (itemid INTEGER, flags INTEGER)")
        conn.executemany("INSERT INTO item_basic VALUES (?, ?)", [(i, 0x5000 | 0x40 | 0x1000) for i in d.ITEMS] + [(1458, 0x40)])
        self.assertEqual(d.apply_db(conn, True), 9)
        self.assertEqual(d.apply_db(conn, True), 0)
        rows = dict(conn.execute("SELECT itemid, flags FROM item_basic"))
        self.assertTrue(all(rows[i] == 0x5000 | 0x1000 for i in d.ITEMS))
        self.assertEqual(rows[1458], 0x40)
        self.assertEqual(d.apply_db(conn, False), 9)
        self.assertTrue(all(v & 0x40 for v in dict(conn.execute("SELECT itemid, flags FROM item_basic")).values()))

    def test_no_game(self):
        self.assertEqual(d.apply_dat("", True), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
