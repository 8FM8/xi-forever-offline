#!/usr/bin/env python3
"""Writes client-patches/exp_bands.json: the three experience bands' descriptions, charges and recasts in the game's
armor file (ROM/118/109.DAT), as on HorizonXI (2026-11-29). launcher_client.py exp_bands() applies it at every PLAY.

  python dev/client/make_exp_bands_patch.py [<era 109.DAT>]    (default: backups/chariot-band-dat/109.DAT.original)

Records are 0x1400 bytes, every byte rotated right 5 bits. In a record: 0x20 max charges (u8), 0x22 use delay (u16),
0x24 reuse delay (u32, seconds); the description text at 0x100, null-ended, room up to 0x280 (the icon after it).
The old Chariot-only patch (client-patches/chariot_band.json) is listed as "was", so a game file that has it is
moved on to this one.
"""
import json
import os
import struct
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REC = 0x1400
TEXT_AT, TEXT_END = 0x100, 0x280
BANDS = [
    # item id, file offset of its record, max charges, reuse delay (s), description
    (15761, 28267520, 3, 16 * 3600, "Experience point bonus: +100%\nMaximum duration: 240 min.\nMaximum bonus: 4000"),
    (15762, 28272640, 10, 15 * 60, "Experience point bonus: +50%\nMaximum duration: 180 min.\nMaximum bonus: 1000"),
    (15763, 28277760, 5, 3600, "Experience point bonus: +75%\nMaximum duration: 150 min.\nMaximum bonus: 2250"),
]


def dec(b):
    return ((b >> 5) | (b << 3)) & 0xFF


def enc(b):
    return ((b << 5) | (b >> 3)) & 0xFF


def build(data):
    out = []
    for item, at, charges, reuse, text in BANDS:
        rec = bytearray(dec(b) for b in data[at:at + REC])
        if struct.unpack_from("<I", rec, 0)[0] != item:
            raise SystemExit("item %d is not at %d: not the era armor file" % (item, at))
        new = bytearray(rec)
        new[0x20] = charges
        struct.pack_into("<I", new, 0x24, reuse)
        raw = text.encode("ascii") + b"\0"
        if TEXT_AT + len(raw) > TEXT_END:
            raise SystemExit("description too long for item %d" % item)
        new[TEXT_AT:TEXT_END] = raw + bytes(TEXT_END - TEXT_AT - len(raw))
        for i in range(REC):
            if new[i] != rec[i]:
                out.append([at + i, data[at + i], enc(new[i])])
    return out


def main(argv):
    src = argv[1] if len(argv) > 1 else os.path.join(KIT, "backups", "chariot-band-dat", "109.DAT.original")
    with open(src, "rb") as handle:
        data = handle.read()
    rows = build(data)
    with open(os.path.join(KIT, "client-patches", "chariot_band.json"), encoding="utf-8") as handle:
        was = {at: new for at, _old, new in json.load(handle)["bytes"]}
    # a byte the old patch changed that this one leaves as the era had it (the Chariot's 15 h recast): put it back
    have = {at for at, _old, _new in rows}
    rows += [[at, data[at], data[at]] for at in sorted(was) if at not in have]
    rows.sort()
    patch = {
        "about": "Experience bands as on HorizonXI (2026-11-29): Empress +50% 180 min 1000, 10 charges, 15 min; "
                 "Emperor +75% 150 min 2250, 5 charges, 1 h; Chariot +100% 240 min 4000, 3 charges, 16 h. Bytes as "
                 "stored in ROM\\118\\109.DAT [offset, era value, new value]; 'was' = the old Chariot-only patch's bytes. "
                 "Made by dev/client/make_exp_bands_patch.py from the era 109.DAT.",
        "file": "ROM/118/109.DAT",
        "size": len(data),
        "bytes": rows,
        "was": {str(at): v for at, v in sorted(was.items())},
    }
    with open(os.path.join(KIT, "client-patches", "exp_bands.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(patch, handle, indent=0)
        handle.write("\n")
    print("%d bytes for %d bands -> client-patches/exp_bands.json" % (len(rows), len(BANDS)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
