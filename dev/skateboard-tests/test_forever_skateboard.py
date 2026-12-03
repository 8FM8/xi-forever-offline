"""forever_skateboard.py: the text-table edits on made-up tables (no game files needed).

    python dev/skateboard-tests/test_forever_skateboard.py
"""
import os, struct, sys, unittest

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import forever_skateboard as sk


def text_slot(text):
    body = text.encode("cp932") + b"\x00"
    return struct.pack("<I", 1) + b"\x00" * 24 + body + b"\x00" * (-len(body) % 4)


def row(slots, stride):
    """slots: [(flag, raw)]"""
    return sk.row_build([[flag, 0, raw] for flag, raw in slots], stride)


def table(rows, stride, flip):
    body = b"".join(rows)
    head = bytearray(0x40)
    head[:5] = b"d_msg"
    struct.pack_into("<HH", head, 8, 1, flip)
    struct.pack_into("<8I", head, 0x10, 3, 0x40 + len(body), 0x40, 0, stride, len(body), len(rows), 1)
    return bytes(head) + (body.translate(sk.INVERT) if flip else body)


def name_table(count=39):
    rows = [row([(0, text_slot("Mount %d" % i)), (1, struct.pack("<I", 86 if i == 0 else 87))], 80) for i in range(count)]
    return table(rows, 80, 0)


def keyitem_table(lang):
    def ki(marker, name):
        if lang == "en":
            return row([(1, struct.pack("<I", marker)), (1, struct.pack("<I", 2)), (0, text_slot("")), (0, text_slot("")),
                        (0, text_slot(name)), (0, text_slot(name + "s")), (0, text_slot("\nAbout " + name))], 700)
        return row([(1, struct.pack("<I", marker)), (0, text_slot(name)), (0, text_slot("\nAbout " + name))], 700)
    rows = [ki(0, "-Geas Fete"), ki(3055, "trainer's whistle")]
    rows += [ki(3072 + i, "♪companion %d" % i) for i in range(39)]
    rows += [ki(0, "-Mounts"), ki(2642, "lamb memento"), ki(3136, "sheet of tunes")]
    return table(rows, 700, 1)


class Tables(unittest.TestCase):
    def test_round_trip(self):
        for data in (name_table(), keyitem_table("en"), keyitem_table("jp")):
            self.assertEqual(sk.table_write(sk.table_read(data, "t")), data)

    def test_name_table_grows_and_shrinks_back(self):
        data = name_table()
        t = sk.table_read(data, "names")
        new = sk.list_apply(t, "Skateboard", 1)
        self.assertEqual(len(new["rows"]), 51)
        self.assertTrue(all(not r.strip(b"\x00") for r in new["rows"][39:50]))
        self.assertEqual(sk.row_text(new["rows"][50], 0), "Skateboard")
        self.assertEqual(sk.row_parts(new["rows"][50])[1][1], 87)                 # the usual mount number, not the chocobo's
        self.assertEqual(new["rows"][:39], t["rows"])
        out = sk.table_write(new)
        again = sk.table_read(out, "names")
        self.assertIsNone(sk.list_apply(again, "Skateboard", 1))                 # a second run changes nothing
        self.assertEqual(sk.table_write(sk.list_restore(again, "Skateboard", 1)), data)

    def test_name_table_keeps_someone_elses_mount(self):
        t = sk.table_read(name_table(52), "names")
        with self.assertRaises(sk.Problem):
            sk.list_apply(t, "Skateboard", 1)
        self.assertIsNone(sk.list_restore(t, "Skateboard", 1))

    def test_japanese_text(self):
        t = sk.table_read(name_table(), "names")
        new = sk.list_apply(t, sk.NAME["jp"], 1)
        self.assertEqual(sk.row_text(new["rows"][50], 0), sk.NAME["jp"])

    def test_key_item_goes_before_the_mounts_row(self):
        for lang, slot in (("en", 4), ("jp", 1)):
            data = keyitem_table(lang)
            t = sk.table_read(data, "key items")
            new = sk.keyitem_apply(t, lang)
            markers = [sk.row_marker(r) for r in new["rows"]]
            at = markers.index(sk.KEY_ITEM)
            self.assertEqual(markers[at - 1], 3110)
            self.assertEqual(markers[at + 1], 0)
            self.assertEqual(sk.row_text(new["rows"][at + 1], slot), "-Mounts")
            self.assertEqual(sk.row_text(new["rows"][at], slot), sk.KEYITEM_TEXT[lang][slot])
            self.assertEqual(len(new["rows"]), len(t["rows"]) + 1)
            out = sk.table_write(new)
            again = sk.table_read(out, "key items")
            self.assertIsNone(sk.keyitem_apply(again, lang))
            self.assertEqual(sk.table_write(sk.keyitem_restore(again, lang)), data)

    def test_key_item_in_the_wrong_place_is_moved(self):
        t = sk.table_read(keyitem_table("en"), "key items")
        ours = sk.keyitem_row(t, "en")
        t["rows"].append(ours)                                                   # at the end = the wrong category
        new = sk.keyitem_apply(t, "en")
        markers = [sk.row_marker(r) for r in new["rows"]]
        self.assertEqual(markers.count(sk.KEY_ITEM), 1)
        self.assertEqual(markers[markers.index(sk.KEY_ITEM) + 1], 0)

    def test_long_text_is_refused(self):
        t = sk.table_read(name_table(), "names")
        with self.assertRaises(sk.Problem):
            sk.list_apply(t, "x" * 200, 1)


class Model(unittest.TestCase):
    def test_parts_match_the_recipe(self):
        recipe, parts = sk.load_recipe()
        ours = [r for r in recipe["sections"] if r["from"] == "ours"]
        self.assertEqual(sum(r["size"] for r in ours), len(parts))
        for r in ours:
            self.assertEqual(sk.sha(parts[r["offset"]:r["offset"] + r["size"]]), r["sha256"])
        names = [r["name"] for r in recipe["sections"]]
        for needed in ("olie", "oll0", "chi0", "run0", "hh_b"):
            self.assertIn(needed, names)

    def test_the_rider_pose_is_the_split_stance(self):
        recipe, _ = sk.load_recipe()
        moun = [r for r in recipe["sections"] if r["name"] == "moun" and r["type"] == 0x45][0]
        self.assertEqual(moun["patch"], [[24, "07" * 8]])                         # all eight races
        self.assertNotEqual(moun["sha256"], moun["patched_sha256"])

    def test_a_different_levitus_is_refused(self):
        with self.assertRaises(sk.Problem):
            sk.build_model(b"moun" + struct.pack("<I", (2 << 7) | 1) + b"\x00" * 24)


if __name__ == "__main__":
    unittest.main()
