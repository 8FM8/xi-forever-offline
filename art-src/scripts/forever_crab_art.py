"""The Forever crab (2026-11-29, the user: Bubble Crab becomes XI: Forever Offline's beta crab: "purple", "a crystal on his
claw", "some kind of design on the back"). Repaints the Bubble Crab mount's body texture ("tim kani", 128x256 DXT3 in
ROM\\384\\109.DAT, found by scanning the game's textures) and writes:
  art-src\\forever-crab\\preview.png         original | new, 3x, for a look before anything is patched
  client-patches\\forever_crab.json          the new texture in the game's own format, for launcher_client.py
Run: python forever_crab_art.py [path to an unpatched ROM\\384\\109.DAT]  (default: art-src\\forever-crab\\ROM-384-109.DAT.original)
"""
import colorsys, io, json, math, os, struct, sys
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from mode_marks_art import dxt3_encode  # noqa: E402

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(KIT, "art-src", "forever-crab", "ROM-384-109.DAT.original")
NAME = b"tim     kani    "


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
    raise SystemExit("no 'tim kani' texture in " + SRC)


def decode(raw, w, h):
    hdr = struct.pack("<4sIIIIIII44sII4sIIIIIIIIII", b"DDS ", 124, 0x1007 | 0x80000, h, w, len(raw), 0, 1, b"\0" * 44,
                      32, 4, b"DXT3", 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    return Image.open(io.BytesIO(hdr + bytes(raw))).convert("RGBA")


def purple(img):
    """Blue-grey and tan shell -> royal purple, keeping the shading; only the brightest tan highlights turn gold."""
    out = img.copy()
    px = out.load()
    for y in range(img.size[1]):
        for x in range(img.size[0]):
            r, g, b, a = px[x, y]
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            lum = (0.3 * r + 0.59 * g + 0.11 * b) / 255
            # purple with the original light and dark
            pr, pg, pb = colorsys.hsv_to_rgb(0.77, 0.72, min(1, 0.04 + (lum ** 1.15) * 1.15))
            # gold for bright, warm highlights only, blended in smoothly
            warm = 1 - min(1, abs(h - 0.11) / 0.07)
            wgt = max(0.0, min(1.0, (lum - 0.42) / 0.18)) * max(0.0, warm) * min(1, s / 0.3)
            gr, gg, gb = colorsys.hsv_to_rgb(0.12, 0.55, min(1, lum * 1.2))
            r2 = pr * (1 - wgt) + gr * wgt
            g2 = pg * (1 - wgt) + gg * wgt
            b2 = pb * (1 - wgt) + gb * wgt
            px[x, y] = (int(r2 * 255), int(g2 * 255), int(b2 * 255), a)
    return out


def crystal(size, glow=True):
    """A small Vana'diel crystal: a long octahedron, pale cyan with a white edge."""
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    top, bot, l, r, mid = (w // 2, 0), (w // 2, h - 1), (0, int(h * 0.42)), (w - 1, int(h * 0.42)), (w // 2, int(h * 0.42))
    d.polygon([top, r, bot, l], fill=(120, 225, 255, 255))
    d.polygon([top, mid, l], fill=(205, 250, 255, 255))         # lit face
    d.polygon([mid, r, bot], fill=(60, 150, 230, 255))          # shaded face
    d.line([top, r, bot, l, top], fill=(255, 255, 255, 255), width=1)
    if glow:
        g = im.filter(ImageFilter.GaussianBlur(2))
        base = Image.new("RGBA", (w + 6, h + 6), (0, 0, 0, 0))
        base.alpha_composite(g, (3, 3))
        base.alpha_composite(im, (3, 3))
        return base
    return im


def emblem(size):
    """The design on the back: a crystal star in gold and lavender (a nod to the FOXI crystals on the beta gear)."""
    n = size
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = n / 2
    for k in range(8):                                    # eight rays, long and short
        ang = k * math.pi / 4
        ln = c * (0.95 if k % 2 == 0 else 0.6)
        tip = (c + math.cos(ang) * ln, c + math.sin(ang) * ln)
        side = 0.16 if k % 2 == 0 else 0.2
        a1 = (c + math.cos(ang + math.pi / 2) * c * side, c + math.sin(ang + math.pi / 2) * c * side)
        a2 = (c + math.cos(ang - math.pi / 2) * c * side, c + math.sin(ang - math.pi / 2) * c * side)
        d.polygon([a1, tip, a2], fill=(255, 214, 110, 235) if k % 2 == 0 else (225, 190, 255, 225))
    d.ellipse([c - c * 0.42, c - c * 0.42, c + c * 0.42, c + c * 0.42], outline=(255, 226, 140, 255), width=2)
    gem = crystal((int(n * 0.26), int(n * 0.42)), glow=False)
    im.alpha_composite(gem, (int(c - gem.size[0] / 2), int(c - gem.size[1] / 2)))
    return im


def main():
    data = open(SRC, "rb").read()
    at, w, h = find(data)
    n = w * h                                   # DXT3: 1 byte a pixel
    orig = decode(data[at + 85:at + 85 + n], w, h)
    new = purple(orig)
    sx, sy = w / 128, h / 256                   # positions measured on the 128x256 sheet
    # the design: centred on the big back plate (lower left of the sheet), kept a little see-through so the shell shows
    em = emblem(int(64 * sx))
    em.putalpha(em.getchannel("A").point(lambda a: int(a * 0.85)))
    new.alpha_composite(em, (int(26 * sx), int(140 * sy)))
    # the crystal: on the claw (upper left of the sheet)
    cr = crystal((int(16 * sx), int(28 * sy)))
    new.alpha_composite(cr, (int(18 * sx), int(52 * sy)))
    new.putalpha(orig.getchannel("A"))          # never change where the model is see-through
    out_dir = os.path.join(KIT, "art-src", "forever-crab")
    os.makedirs(out_dir, exist_ok=True)
    new.save(os.path.join(out_dir, "forever_crab_texture.png"))
    prev = Image.new("RGBA", (w * 3 * 2 + 20, h * 3), (30, 30, 36, 255))
    prev.paste(orig.resize((w * 3, h * 3), Image.NEAREST), (0, 0))
    prev.paste(new.resize((w * 3, h * 3), Image.NEAREST), (w * 3 + 20, 0))
    prev.save(os.path.join(out_dir, "preview.png"))
    blocks = dxt3_encode(new)
    assert len(blocks) == n
    patch = {"texture": "tim kani", "file": ["ROM", "384", "109.DAT"], "offset": at, "size": [w, h],
             "original_md5": __import__("hashlib").md5(data[at + 85:at + 85 + n]).hexdigest(), "dxt3": blocks.hex()}
    with open(os.path.join(KIT, "client-patches", "forever_crab.json"), "w") as f:
        json.dump(patch, f)
    print("texture at", at, "size", w, h, "->", os.path.join(out_dir, "preview.png"))


if __name__ == "__main__":
    main()
