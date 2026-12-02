"""The Randomized permadeath shield (2026-12-01, the user: "it needs to look way cooler, maybe redo the shield a bit,
just for randomized perma"): the Randomized shield (assets/ui/hc_icon_random.png) cursed: its four colours sunk into
blood and shadow, a crimson and gold rim, cracks, and a skull with glowing red eyes where the "?" was.
Writes assets/ui/hc_icon_random_perma.png (128x128).  Run:  python art-src\\scripts\\perma_shield_art.py
"""
import math
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

KIT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SRC = os.path.join(KIT, "assets", "ui", "hc_icon_random.png")
DST = os.path.join(KIT, "assets", "ui", "hc_icon_random_perma.png")
S = 4                                    # drawn at 4x, scaled down at the end


def make():
    base = Image.open(SRC).convert("RGBA")
    big = base.resize((base.width * S, base.height * S), Image.LANCZOS)
    W, H = big.size
    mask = big.split()[3].point(lambda v: 255 if v > 128 else 0)

    # the four colours sunk into blood and shadow
    dark = ImageEnhance.Color(big).enhance(1.15)
    dark = ImageEnhance.Brightness(dark).enhance(0.8)
    blood = Image.new("RGBA", big.size, (255, 165, 165, 255))
    dark = ImageChops.multiply(dark, blood)
    shade = Image.radial_gradient("L").resize(big.size).point(lambda v: int(v * 0.42))   # darker towards the rim
    dark = Image.composite(Image.new("RGBA", big.size, (8, 2, 4, 255)), dark, shade)
    card = Image.new("RGBA", big.size, (0, 0, 0, 0))
    card.paste(dark, (0, 0), mask)

    # cracks from the centre, kept inside the shield
    rng = random.Random(1311)
    cracks = Image.new("L", big.size, 0)
    cd = ImageDraw.Draw(cracks)
    cx, cy = W // 2, int(H * 0.49)
    for angle in (200, 245, 320, 30, 110):
        x, y = cx, cy
        a = math.radians(angle)
        for step in range(9):
            a += math.radians(rng.uniform(-28, 28))
            nx, ny = x + math.cos(a) * 26, y + math.sin(a) * 26
            cd.line([(x, y), (nx, ny)], fill=255, width=max(2, 6 - step // 2))
            x, y = nx, ny
    cracks = ImageChops.multiply(cracks, mask)
    glow = cracks.filter(ImageFilter.GaussianBlur(5))
    card.paste((200, 20, 24, 255), (0, 0), glow.point(lambda v: int(v * 0.8)))
    card.paste((20, 4, 6, 255), (0, 0), cracks)

    # the rim: crimson outside, a thin gold line inside
    outer = mask.filter(ImageFilter.MinFilter(13))
    rim = ImageChops.subtract(mask, outer)
    inner = outer.filter(ImageFilter.MinFilter(11))
    gold = ImageChops.subtract(outer, inner)
    card.paste((150, 14, 22, 255), (0, 0), rim)
    card.paste((236, 190, 96, 255), (0, 0), gold)

    # the centre: a black disc, a red ring, a bone-white skull with glowing eyes
    d = ImageDraw.Draw(card)
    r = int(W * 0.185)
    glow_ring = Image.new("L", big.size, 0)
    ImageDraw.Draw(glow_ring).ellipse([cx - r - 18, cy - r - 18, cx + r + 18, cy + r + 18], fill=255)
    card.paste((220, 30, 30, 255), (0, 0), glow_ring.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.55)))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(10, 4, 8, 255), outline=(196, 26, 30, 255), width=10)
    d.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], outline=(236, 190, 96, 255), width=3)
    bone, hole = (244, 236, 222, 255), (10, 4, 8, 255)
    sr = r * 0.62
    sy = cy - r * 0.08
    d.ellipse([cx - sr, sy - sr, cx + sr, sy + sr * 0.92], fill=bone)                        # the skull
    d.rounded_rectangle([cx - sr * 0.6, sy + sr * 0.48, cx + sr * 0.6, sy + sr * 1.3], radius=10, fill=bone)  # the jaw
    eyes = Image.new("L", big.size, 0)
    ed = ImageDraw.Draw(eyes)
    for ex in (cx - sr * 0.4, cx + sr * 0.4):
        d.ellipse([ex - sr * 0.27, sy - sr * 0.16, ex + sr * 0.27, sy + sr * 0.36], fill=hole)
        ed.ellipse([ex - sr * 0.13, sy - sr * 0.0, ex + sr * 0.13, sy + sr * 0.24], fill=255)
    card.paste((255, 40, 30, 255), (0, 0), eyes.filter(ImageFilter.GaussianBlur(6)))        # the glow
    card.paste((255, 150, 110, 255), (0, 0), eyes.filter(ImageFilter.MinFilter(5)))          # the hot centre
    d.polygon([(cx, sy + sr * 0.42), (cx - sr * 0.12, sy + sr * 0.66), (cx + sr * 0.12, sy + sr * 0.66)], fill=hole)  # the nose
    for tx in (-0.3, -0.1, 0.1, 0.3):
        x = cx + sr * tx
        d.line([(x, sy + sr * 0.9), (x, sy + sr * 1.28)], fill=hole, width=5)

    out = card.resize((base.width, base.height), Image.LANCZOS)
    out.save(DST)
    return DST


if __name__ == "__main__":
    print("written", make())
