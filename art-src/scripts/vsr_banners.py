"""Banners for the three VSR launcher themes (2026-11-30, J's VSR launcher release).

J-NULL's own VSR artwork, framed for the launcher (1400 x 560, the launcher's 2.5 : 1 banner frame, so nothing is trimmed) and
graded for each theme; nothing else is painted over his pictures and nothing is taken from anywhere else:
    vsr_original      as he drew it (lime, cyan, orange)
    vsr_after_dark    a night grade: his picture's light and dark mapped onto deep purple, violet and neon pink
    vsr_underground   a worn grade: most of the colour taken out, harder contrast, a halftone screen and film grain
Out: assets\\press\\vsr_<nn>_<name>__theme-<theme>.jpg (shown only while that theme is worn; see launcher_gui.press_theme).

    python art-src\\scripts\\vsr_banners.py <out folder> <picture>[@<focus 0..1>|@fit] ...
@fit: the whole picture, nothing cut (the sides filled with a blurred copy); the way J's key art is shown.
focus: where the cut sits from top (0) to bottom (1) when a picture is taller than 2.5 : 1 (default 0.6, which keeps the VSR
logo and the faces of J's key art). A picture wider than 2.5 : 1 is cut around its middle."""
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

W, H = 1400, 560
THEMES = ("vsr_original", "vsr_after_dark", "vsr_underground")


def fit(img):
    """The whole picture, nothing cut: scaled to the banner's height and centred; the sides are the same picture, enlarged,
    blurred and darkened (so a 16 : 9 picture keeps every character and the whole logo)."""
    img = img.convert("RGB")
    scale = min(W / img.width, H / img.height)          # the whole picture inside the frame (a wide one: bands above and below)
    inner = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    cover = max(W / img.width, H / img.height)
    back = img.resize((round(img.width * cover), round(img.height * cover)), Image.LANCZOS)
    bx, by = (back.width - W) // 2, (back.height - H) // 2
    back = back.crop((bx, by, bx + W, by + H)).filter(ImageFilter.GaussianBlur(22))
    back = ImageEnhance.Brightness(back).enhance(0.45)
    x, y = (W - inner.width) // 2, (H - inner.height) // 2
    back.paste(inner, (x, y))
    edge = Image.new("L", (W, H), 0)
    ImageDraw.Draw(edge).rectangle([x, y, x + inner.width, y + inner.height], fill=255)
    shade = ImageEnhance.Brightness(back).enhance(0.7)
    return Image.composite(back, shade, edge.filter(ImageFilter.GaussianBlur(6)))


def frame(img, focus):
    if focus == "fit":
        return fit(img)
    focus = float(focus)
    img = img.convert("RGB")
    ratio = W / H
    if img.width / img.height > ratio:                  # wider: cut the sides
        w = round(img.height * ratio)
        x = (img.width - w) // 2
        img = img.crop((x, 0, x + w, img.height))
    else:                                               # taller: cut top and bottom around the focus
        h = round(img.width / ratio)
        y = round((img.height - h) * max(0.0, min(1.0, focus)))
        img = img.crop((0, y, img.width, y + h))
    return img.resize((W, H), Image.LANCZOS)


def ramp(img, stops):
    grey = ImageOps.grayscale(img)
    lut = [[], [], []]
    for level in range(256):
        t = level / 255
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if a <= t <= b:
                k = (t - a) / (b - a) if b > a else 0
                for i in range(3):
                    lut[i].append(round(ca[i] + (cb[i] - ca[i]) * k))
                break
    return Image.merge("RGB", [grey.point(lut[i]) for i in range(3)])


def after_dark(img):
    night = ramp(img, [(0, (13, 7, 22)), (0.45, (98, 30, 170)), (0.75, (255, 63, 180)), (1, (255, 214, 242))])
    out = Image.blend(ImageEnhance.Brightness(img).enhance(0.55), night, 0.62)
    glow = out.filter(ImageFilter.GaussianBlur(18))
    return ImageChops.screen(out, ImageEnhance.Brightness(glow).enhance(0.35))


def underground(img, seed=5):
    rng = random.Random(seed)
    worn = ImageEnhance.Color(img).enhance(0.28)
    worn = ImageEnhance.Contrast(worn).enhance(1.25)
    worn = ImageChops.multiply(worn, Image.new("RGB", worn.size, (236, 226, 208)))
    dots = Image.new("L", worn.size, 255)
    d = ImageDraw.Draw(dots)
    grey = ImageOps.grayscale(worn).resize((W // 8, H // 8))
    for y in range(grey.height):
        for x in range(grey.width):
            r = (1 - grey.getpixel((x, y)) / 255) * 3.6
            if r > 0.6:
                cx, cy = x * 8 + 4 + (4 if y % 2 else 0), y * 8 + 4
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=150)
    worn = ImageChops.multiply(worn, Image.merge("RGB", [dots] * 3))
    grain = Image.effect_noise(worn.size, 38).convert("RGB")
    worn = Image.blend(worn, ImageChops.overlay(worn, grain), 0.35)
    scratches = Image.new("L", worn.size, 0)
    sd = ImageDraw.Draw(scratches)
    for _ in range(70):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        sd.line([(x, y), (x + rng.uniform(-30, 30), y + rng.uniform(40, 160))], fill=rng.randint(40, 110), width=1)
    return Image.composite(Image.new("RGB", worn.size, (230, 225, 214)), worn, scratches)


GRADE = {"vsr_original": lambda img: img, "vsr_after_dark": after_dark, "vsr_underground": underground}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    out = Path(argv[0])
    names = []
    if argv[1].startswith("--names="):                   # short names for the files, in order: --names=key_art,crowd
        names = argv[1][8:].split(",")
        argv = [argv[0]] + argv[2:]
    made = []
    for n, spec in enumerate(argv[1:], 1):
        path, _, focus = spec.partition("@")
        base = frame(Image.open(path), focus or "0.6")
        stem = (names[n - 1] if n <= len(names) else Path(path).stem.lower().replace(" ", "_"))[:24]
        for theme in THEMES:
            name = out / f"vsr_{n:02d}_{stem}__theme-{theme}.jpg"
            GRADE[theme](base).save(name, quality=90, optimize=True)
            made.append(name.name)
    print("\n".join(made))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
