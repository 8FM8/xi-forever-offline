#!/usr/bin/env python3
"""Writes client-patches/forever_ring.json: Kupofried's Ring (item 15840) becomes the Forever Ring in the game's armor
file (ROM/118/109.DAT): its names, description and charges, and its icon recoloured (a purple band, a blue crystal
for the gem). launcher_client.py forever_ring() applies it at every PLAY. (2026-11-29, the user)

  python dev/client/make_forever_ring_patch.py [<era 109.DAT>]    (default: backups/chariot-band-dat/109.DAT.original)

Record layout (0x1400 bytes, every byte rotated right 5 bits): 0x20 max charges; strings at 0x30 (count, then offset /
kind pairs; each text 0x1C bytes after its offset from 0x30); the icon at 0x280: a 40-byte bitmap header at 0x295,
then a 256-colour BGRA palette (0x2BD) and 32x32 pixels, rows bottom-up.
"""
import colorsys
import json
import os
import struct
import sys
from collections import Counter

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ITEM, AT, REC = 15840, 28672000, 0x1400
CHARGES = 3
TEXTS = ["Forever Ring", None, "Forever ring", "Forever rings",
         "Experience point bonus: +67%\nMaximum duration: 24 hrs.\nMaximum bonus: 8000"]
PAL, PIX = 0x2BD, 0x2BD + 1024


def dec(b):
    return ((b >> 5) | (b << 3)) & 0xFF


def enc(b):
    return ((b << 5) | (b >> 3)) & 0xFF


def hsv(p):
    b, g, r, _a = p
    return colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)


def reddish(p):
    h, s, v = hsv(p)
    return s > 0.35 and (h < 0.13 or h > 0.93) and v > 0.25


def palette(rec):
    pal = [bytes(rec[PAL + i * 4:PAL + i * 4 + 4]) for i in range(256)]
    pix = rec[PIX:PIX + 1024]
    inside, total = Counter(), Counter()
    for i in range(1024):
        x, y = i % 32, 31 - i // 32
        total[pix[i]] += 1
        if 6 <= x <= 25 and 0 <= y <= 13:
            inside[pix[i]] += 1
    gem = {k for k in total if reddish(pal[k]) and inside[k] / total[k] > 0.6}
    out = []
    for k, p in enumerate(pal):
        _b, _g, _r, a = p
        h, s, v = hsv(p)
        if s < 0.08 and v > 0.85:                     # the white shine stays
            out.append(p)
            continue
        if k in gem:                                  # the gem: a light, clear blue crystal
            R, G, B = colorsys.hsv_to_rgb(0.56, min(1, s * 0.85), min(1, v * 1.15 + 0.08))
        else:                                         # the band: purple
            R, G, B = colorsys.hsv_to_rgb(0.78, min(1, max(s, 0.35) * 1.15), v)
        out.append(bytes([int(B * 255), int(G * 255), int(R * 255), a]))
    return b"".join(out)


def build(data):
    rec = bytearray(dec(b) for b in data[AT:AT + REC])
    if struct.unpack_from("<I", rec, 0)[0] != ITEM:
        raise SystemExit("item %d is not at %d: not the era armor file" % (ITEM, AT))
    new = bytearray(rec)
    new[0x20] = CHARGES
    count = struct.unpack_from("<I", rec, 0x30)[0]
    offs = [0x30 + struct.unpack_from("<I", rec, 0x34 + i * 8)[0] for i in range(count)] + [0x280]
    for i, text in enumerate(TEXTS):
        if text is None:
            continue
        start, end = offs[i] + 0x1C, offs[i + 1]
        raw = text.encode("ascii") + b"\0"
        if len(raw) > end - start:
            raise SystemExit("text %d too long" % i)
        new[start:end] = raw + bytes(end - start - len(raw))
    new[PAL:PAL + 1024] = palette(rec)
    return [[AT + i, data[AT + i], enc(new[i])] for i in range(REC) if new[i] != rec[i]]


def main(argv):
    src = argv[1] if len(argv) > 1 else os.path.join(KIT, "backups", "chariot-band-dat", "109.DAT.original")
    with open(src, "rb") as handle:
        data = handle.read()
    rows = build(data)
    patch = {
        "about": "Forever Ring (item 15840, was Kupofried's Ring): names, description (+67%, 24 hrs, 8000), 3 charges, and "
                 "its icon (purple band, blue crystal). Bytes as stored in ROM\\118\\109.DAT [offset, era value, new value]. "
                 "Made by dev/client/make_forever_ring_patch.py from the era 109.DAT.",
        "file": "ROM/118/109.DAT",
        "size": len(data),
        "bytes": rows,
    }
    with open(os.path.join(KIT, "client-patches", "forever_ring.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(patch, handle, indent=0)
        handle.write("\n")
    print("%d bytes -> client-patches/forever_ring.json" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
