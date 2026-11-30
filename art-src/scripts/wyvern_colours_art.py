"""XI: Forever Offline (2026-11-30, the user: "name your wyvern and have 8 different colors ... with each weather a
different color"). Makes the seven new wyvern colours from the game's own Dragoon wyvern.

The wyvern is NPC model 24 = ROM/97/74.DAT: one file with its mesh, motions and one texture ("tim minidra", 256x512
DXT3). The blue scales (and, for some colours, the tan wing membranes) are repainted with their light and shade kept;
the cream belly, teeth and claws stay as they are. Water keeps the game's own blue.

    python art-src\\scripts\\wyvern_colours_art.py [path to ROM\\97\\74.DAT]

Writes client-patches\\wyvern_colours.json (only the seven repainted textures, zlib + base64: no game file goes into
git) and private previews in art-src\\wyvern-colours\\ (Square Enix art: keep them on your PC). wyvern_colours.py in
the kit puts each colour into its own model slot at PLAY.
"""
import base64, colorsys, hashlib, io, json, os, struct, sys, zlib
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from mode_marks_art import dxt3_encode  # noqa: E402

NAME = b"tim     minidra "

# element: (model slot, (body hue, saturation, light gain, light lift), (membrane ...) or None to keep the tan)
# The slots are Seekers of Adoulin monster models the era game never shows (ROM9), each in a file of its own and used
# by no monster, NPC or pet of the server (checked 2026-11-30 against sql/, data/ and the modules).
COLOURS = {
    "fire":    (2516, (0.000, 0.80, 1.25, 0.03), (0.090, 0.85, 1.20, 0.04)),
    "ice":     (2517, (0.555, 0.30, 0.90, 0.38), (0.540, 0.45, 1.00, 0.25)),
    "wind":    (2521, (0.360, 0.70, 1.20, 0.02), (0.170, 0.60, 1.15, 0.03)),
    "earth":   (2526, (0.115, 0.85, 1.45, 0.07), (0.070, 0.70, 0.95, 0.02)),
    "thunder": (2546, (0.770, 0.62, 1.30, 0.03), (0.150, 0.85, 1.25, 0.05)),
    "light":   (2547, (0.120, 0.20, 0.95, 0.44), (0.125, 0.50, 1.10, 0.22)),
    "dark":    (2556, (0.720, 0.30, 0.45, 0.00), (0.980, 0.75, 0.80, 0.00)),
}


def model_file_id(model):
    """NPC model number -> the game's file number (VTABLE/FTABLE index): 1300 + n below 1500, 51795 + (n - 1500) above."""
    return 1300 + model if model < 1500 else 51795 + (model - 1500)


def find(data):
    at = 0
    while at + 16 <= len(data):
        packed = int.from_bytes(data[at + 4:at + 8], "little")
        block = ((packed >> 7) & 0x7FFFF) * 16
        if block <= 0:
            break
        if packed & 0x7F == 0x20 and data[at + 17:at + 33] == NAME:
            w, h = struct.unpack_from("<ii", data, at + 37)
            assert data[at + 16] == 0xA1 and bytes(data[at + 73:at + 77]) == b"3TXD", "not a DXT3 texture"
            return at, w, h
        at += block
    raise SystemExit("no 'tim minidra' texture in that file")


def decode(raw, w, h):
    hdr = struct.pack("<4sIIIIIII44sII4sIIIIIIIIII", b"DDS ", 124, 0x1007 | 0x80000, h, w, len(raw), 0, 1, b"\0" * 44,
                      32, 4, b"DXT3", 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    return Image.open(io.BytesIO(hdr + bytes(raw))).convert("RGBA")


def _smooth(x, lo, hi):
    t = max(0.0, min(1.0, (x - lo) / (hi - lo)))
    return t * t * (3 - 2 * t)


def _paint(lum, spec):
    h, s, gain, lift = spec
    return colorsys.hsv_to_rgb(h, s, max(0.0, min(1.0, lift + lum * gain)))


def recolour(img, body, membrane):
    out = img.copy()
    px = out.load()
    w, hgt = img.size
    for y in range(hgt):
        for x in range(w):
            r, g, b, a = px[x, y]
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            lum = (0.3 * r + 0.59 * g + 0.11 * b) / 255
            colour = _smooth(s, 0.08, 0.22)
            # blue scales: hue 0.45-0.72 (soft edges)
            wb = colour * min(_smooth(h, 0.42, 0.48), 1 - _smooth(h, 0.70, 0.76))
            # tan wing membranes: hue 0.0-0.16 (and the reds just under 1.0)
            wm = colour * max(1 - _smooth(h, 0.15, 0.20), _smooth(h, 0.94, 0.97)) if membrane else 0.0
            nr, ng, nb = r / 255, g / 255, b / 255
            if wb > 0:
                pr, pg, pb = _paint(lum, body)
                nr, ng, nb = nr + (pr - nr) * wb, ng + (pg - ng) * wb, nb + (pb - nb) * wb
            if wm > 0:
                pr, pg, pb = _paint(lum, membrane)
                nr, ng, nb = nr + (pr - nr) * wm, ng + (pg - ng) * wm, nb + (pb - nb) * wm
            px[x, y] = (int(nr * 255 + 0.5), int(ng * 255 + 0.5), int(nb * 255 + 0.5), a)
    return out


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(KIT, "art-src", "wyvern-colours", "ROM-97-74.DAT.original")
    data = open(src, "rb").read()
    at, w, h = find(data)
    n = w * h
    raw = data[at + 85:at + 85 + n]
    img = decode(raw, w, h)
    out_dir = os.path.join(KIT, "art-src", "wyvern-colours")
    os.makedirs(out_dir, exist_ok=True)
    patch = {"about": "XI: Forever Offline wyvern colours (wyvern_colours.py). Made by art-src/scripts/wyvern_colours_art.py.",
             "source": "ROM/97/74.DAT", "source_model": 24, "texture": "tim minidra", "size": [w, h],
             "source_md5": hashlib.md5(raw).hexdigest(), "colours": {}}
    sheet = Image.new("RGBA", (w * 8, h), (0, 0, 0, 255))
    sheet.paste(img, (0, 0))
    for i, (element, (model, body, membrane)) in enumerate(COLOURS.items(), start=1):
        painted = recolour(img, body, membrane)
        blocks = dxt3_encode(painted)
        assert len(blocks) == n, (len(blocks), n)
        sheet.paste(decode(blocks, w, h), (w * i, 0))
        patch["colours"][element] = {"model": model, "file_id": model_file_id(model),
                                     "md5": hashlib.md5(blocks).hexdigest(),
                                     "dxt3": base64.b64encode(zlib.compress(bytes(blocks), 9)).decode("ascii")}
        print(element, model, "ok")
    sheet.convert("RGB").save(os.path.join(out_dir, "preview.png"))
    os.makedirs(os.path.join(KIT, "client-patches"), exist_ok=True)
    with open(os.path.join(KIT, "client-patches", "wyvern_colours.json"), "w", encoding="utf-8") as f:
        json.dump(patch, f, indent=1)
    print("texture at", at, "size", w, h, "->", os.path.join(out_dir, "preview.png"))


if __name__ == "__main__":
    main()
