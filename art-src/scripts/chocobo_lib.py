"""Shared drawing for the Plume de Chocobo theme (chocobo_buttons.py, chocobo_banners.py): the launcher as a chocobo
stable's tack room under an open sky. Saddle leather with cream saddle-stitching and brass rivets, round brass "stall
windows" that show the official mount pictures (a chocobo, the Red Raptor, the Wivre, the Golden Bomb...), lettering
stamped in chocobo yellow, sky and rolling hills behind, and yellow feathers that drift down when a button is lit.

Second version (2026-11-29, the user: "a little too close to the wedding theme ... incorporate mounts"): nothing is
shared with the Vows drawing any more. No chocobo is drawn: every mount in a window is official FINAL FANTASY XI art or an
in-game picture (c) SQUARE ENIX, from art-src. Lettering: Righteous (SIL OFL, art-src\\fonts). Needs Pillow + numpy."""
import math
import os
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

import chron_lib as C

SRC, KIT, FONTS = C.SRC, C.KIT, C.FONTS
F_DISPLAY = os.path.join(FONTS, 'Righteous-Regular.ttf')
font, fit_h, fit_w, cover, masked, shadow_of, text_layer, fit = (
    C.font, C.fit_h, C.fit_w, C.cover, C.masked, C.shadow_of, C.text_layer, C.fit)

# palette
LEATHER = (156, 96, 50)
LEATHER_LIT = (190, 124, 66)
LEATHER_DARK = (78, 48, 30)            # buttons that stop or leave something
STITCH = (250, 232, 186)
STITCH_LIT = (255, 216, 80)
YELLOW = (255, 204, 60)
YELLOW_LIT = (255, 234, 140)
YELLOW_DEEP = (176, 118, 14)
INK = (52, 30, 14)
SKY_TOP = (58, 132, 204)
SKY_LOW = (168, 216, 240)
SKY_NIGHT = (14, 34, 54)
GRASS = (92, 150, 70)
GRASS_DEEP = (50, 98, 48)
BRASS = (206, 164, 82)

# the mounts: file stem (art-src or art-src\newart), centre x, centre y, square side as a part of the height
MOUNTS = {
    'chocobo_art': ('ff11-chocobo', 0.64, 0.47, 0.92),
    'chocobo': ('Chocobo_mount', 0.55, 0.5, 0.85),
    'raptor': ('Login_Campain_Reward_-_Red_Raptor_Mount', 0.5, 0.52, 0.6),
    'wivre': ('Wivre_Mount', 0.5, 0.45, 0.8),
    'bomb': ('Golden_Bomb_Mount', 0.5, 0.58, 0.72),
    'crawler': ('November_Login_Campaign_Mount', 0.52, 0.55, 0.85),
}
MOUNT_NAMES = {'chocobo_art': 'Chocobo', 'chocobo': 'Chocobo', 'raptor': 'Red Raptor', 'wivre': 'Wivre',
               'bomb': 'Golden Bomb', 'crawler': 'Into the hills'}
_PHOTOS = {}


def photo_path(stem):
    for folder in (os.path.join(SRC, 'newart'), SRC):
        for ext in ('.png', '.jpg', '.jpeg'):
            p = os.path.join(folder, stem + ext)
            if os.path.isfile(p):
                return p
    return None


def mount_photo(key):
    """The mount's picture, whole (for the banners)."""
    if key not in _PHOTOS:
        p = photo_path(MOUNTS[key][0])
        _PHOTOS[key] = Image.open(p).convert('RGB') if p else None
    return _PHOTOS[key]


def mount_square(key, side, zoom=1.0):
    """A square cut of the mount, centred on it (for the windows)."""
    im = mount_photo(key)
    if im is None:
        return Image.new('RGB', (side, side), SKY_LOW)
    _stem, cx, cy, s = MOUNTS[key]
    w, h = im.size
    a = s * h / zoom
    box = (int(cx * w - a / 2), int(cy * h - a / 2), int(cx * w + a / 2), int(cy * h + a / 2))
    return im.crop(box).resize((side, side), Image.LANCZOS)


# ------------------------------------------------------------------ shapes
def rounded(size, r, inset=0):
    w, h = size
    m = Image.new('L', size, 0)
    ImageDraw.Draw(m).rounded_rectangle((inset, inset, w - 1 - inset, h - 1 - inset), radius=max(0, r - inset * 0.5), fill=255)
    return m


def ring_mask(size, r, inset, width):
    return ImageChops.subtract(rounded(size, r, inset), rounded(size, r, inset + max(1, int(width))))


def _rr_path(w, h, r, inset, steps=10):
    """Points round a rounded rectangle, clockwise from the top-left straight."""
    x0, y0, x1, y1 = inset, inset, w - 1 - inset, h - 1 - inset
    r = max(1.0, min(r - inset * 0.5, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(a0 + 90 * i / steps)
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    pts.append(pts[0])
    return pts


def stitches(size, r, inset, dash, width, colour):
    """Saddle-stitching: short dashes round the edge, each with a tiny shadow so it sits in the leather."""
    w, h = size
    lay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    pts = _rr_path(w, h, r, inset)
    seg, on = 0.0, True
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        L_ = math.hypot(bx - ax, by - ay)
        t = 0.0
        while t < L_:
            step = min(dash - seg, L_ - t)
            if on:
                p0 = (ax + (bx - ax) * t / L_, ay + (by - ay) * t / L_)
                p1 = (ax + (bx - ax) * (t + step) / L_, ay + (by - ay) * (t + step) / L_)
                d.line([p0[0] + width * 0.4, p0[1] + width * 0.5, p1[0] + width * 0.4, p1[1] + width * 0.5],
                       fill=(30, 14, 4, 150), width=max(1, int(width)))
                d.line([p0, p1], fill=colour + (255,), width=max(1, int(width)))
            t += step
            seg += step
            if seg >= dash - 1e-6:
                seg, on = 0.0, not on
    return lay


# ------------------------------------------------------------------ materials
def _noise(w, h, scale, seed):
    rng = np.random.default_rng(seed)
    small = rng.random((max(2, int(h / scale)) + 1, max(2, int(w / scale)) + 1)).astype(np.float32)
    img = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(img, dtype=np.float32) / 255.0


def leather(w, h, colour=LEATHER, lit=0.0, seed=4):
    """Saddle leather: mottled, with a fine pebbled grain, darker toward the edges, a soft sheen across the top."""
    base = np.array(colour, dtype=np.float32)
    mott = _noise(w, h, max(8, min(w, h) / 3), seed) - 0.5
    grain = _noise(w, h, max(1.5, min(w, h) / 90), seed + 1) - 0.5
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ex = np.minimum(xx, w - 1 - xx) / max(1, min(w, h) * 0.5)
    ey = np.minimum(yy, h - 1 - yy) / max(1, min(w, h) * 0.5)
    edge = np.clip(np.minimum(ex, ey), 0, 1)
    sheen = np.exp(-((yy / h - 0.28) ** 2) / 0.02) * (0.10 + lit * 0.10)
    k = 1.0 + mott * 0.16 + grain * 0.10 - (1 - edge) ** 2 * 0.35 + sheen + lit * 0.10
    arr = np.clip(base[None, None, :] * k[..., None], 0, 255).astype(np.uint8)
    out = Image.fromarray(arr, 'RGB').convert('RGBA')
    return out


def brass(w, h, lit=False):
    """Polished brass: bands of light and shade down its height."""
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    band = 0.78 + 0.32 * np.cos((yy - 0.3) * math.pi * 2.2) + (0.12 if lit else 0)
    base = np.array(BRASS, dtype=np.float32)
    arr = np.clip(base[None, None, :] * band[..., None] * np.ones((1, w, 1), np.float32), 0, 255).astype(np.uint8)
    return Image.fromarray(arr, 'RGB').convert('RGBA')


def rivet(d, lit=False):
    """A round brass rivet head, d pixels across."""
    W = max(4, int(d * 1.6))
    out = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    c = W / 2
    sh = Image.new('L', (W, W), 0)
    ImageDraw.Draw(sh).ellipse((c - d / 2 + d * 0.1, c - d / 2 + d * 0.16, c + d / 2 + d * 0.1, c + d / 2 + d * 0.16), fill=150)
    out.putalpha(sh.filter(ImageFilter.GaussianBlur(d * 0.12)))
    m = Image.new('L', (W, W), 0)
    ImageDraw.Draw(m).ellipse((c - d / 2, c - d / 2, c + d / 2, c + d / 2), fill=255)
    out.alpha_composite(masked(brass(W, W, lit), m))
    hl = Image.new('L', (W, W), 0)
    ImageDraw.Draw(hl).ellipse((c - d * 0.28, c - d * 0.32, c, c - d * 0.04), fill=200)
    lay = Image.new('RGBA', (W, W), (255, 250, 220, 0))
    lay.putalpha(hl.filter(ImageFilter.GaussianBlur(d * 0.08)))
    out.alpha_composite(lay)
    return out


def window(d, key, lit=False, dull=False, zoom=1.0):
    """A round brass stall window, d pixels across, with the mount looking out of it: a thick polished rim, four rivets,
    a soft shadow on the glass at the top."""
    W = int(d * 1.12)
    out = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    c = W / 2
    full = Image.new('L', (W, W), 0)
    ImageDraw.Draw(full).ellipse((c - d / 2, c - d / 2, c + d / 2, c + d / 2), fill=255)
    out.alpha_composite(shadow_of(Image.merge('RGBA', [full] * 4), d * 0.04, 170, (20, 10, 4)), (int(d * 0.02), int(d * 0.04)))
    rim = d * 0.11
    inner_d = int(d - rim * 2)
    pic = mount_square(key, inner_d, zoom)
    if dull:
        pic = ImageEnhance.Color(pic).enhance(0.25)
        pic = ImageEnhance.Brightness(pic).enhance(0.8)
    elif lit:
        pic = ImageEnhance.Brightness(pic).enhance(1.1)
    pm = Image.new('L', (inner_d, inner_d), 0)
    ImageDraw.Draw(pm).ellipse((0, 0, inner_d - 1, inner_d - 1), fill=255)
    glass = pic.convert('RGBA')
    glass.putalpha(pm)
    # the rim's shadow inside the glass
    ish = Image.new('L', (inner_d, inner_d), 0)
    ImageDraw.Draw(ish).ellipse((-inner_d * 0.1, -inner_d * 0.16, inner_d * 1.1, inner_d * 0.98), fill=255)
    ish = ImageChops.subtract(pm, ish.filter(ImageFilter.GaussianBlur(inner_d * 0.06)))
    dark = Image.new('RGBA', (inner_d, inner_d), (20, 10, 4, 0))
    dark.putalpha(ish.point(lambda v: int(v * 0.7)))
    glass.alpha_composite(dark)
    out.alpha_composite(glass, (int(c - inner_d / 2), int(c - inner_d / 2)))
    ring = ImageChops.subtract(full, Image.new('L', (W, W), 0))
    hole = Image.new('L', (W, W), 0)
    ImageDraw.Draw(hole).ellipse((c - inner_d / 2, c - inner_d / 2, c + inner_d / 2, c + inner_d / 2), fill=255)
    ring = ImageChops.subtract(ring, hole)
    out.alpha_composite(masked(brass(W, W, lit), ring))
    edge = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.ellipse((c - d / 2, c - d / 2, c + d / 2, c + d / 2), outline=(90, 60, 20, 255), width=max(1, int(d * 0.012)))
    ed.ellipse((c - inner_d / 2, c - inner_d / 2, c + inner_d / 2, c + inner_d / 2), outline=(60, 36, 10, 255),
               width=max(1, int(d * 0.015)))
    out.alpha_composite(edge)
    rv = rivet(rim * 0.42, lit)
    for a in (45, 135, 225, 315):
        x = c + math.cos(math.radians(a)) * (d / 2 - rim / 2)
        y = c + math.sin(math.radians(a)) * (d / 2 - rim / 2)
        out.alpha_composite(rv, (int(x - rv.width / 2), int(y - rv.height / 2)))
    if lit:
        out.alpha_composite(glow_ring(W, d, (255, 220, 110)))
    return out


def glow_ring(W, d, colour):
    m = Image.new('L', (W, W), 0)
    c = W / 2
    ImageDraw.Draw(m).ellipse((c - d / 2, c - d / 2, c + d / 2, c + d / 2), outline=200, width=max(1, int(d * 0.05)))
    lay = Image.new('RGBA', (W, W), colour + (0,))
    lay.putalpha(m.filter(ImageFilter.GaussianBlur(d * 0.04)))
    return lay


def stamped(text, size, colour=YELLOW, lit=False, tracking=None):
    """Lettering stamped into leather and filled with colour: a dark pressed edge below, a light lip above."""
    f = font(F_DISPLAY, size)
    tr = size * 0.06 if tracking is None else tracking
    col = YELLOW_LIT if (lit and colour == YELLOW) else colour
    t = text_layer(text, f, col + (255,), tracking=tr)
    pad = int(size * 0.12) + 2
    out = Image.new('RGBA', (t.width + pad * 2, t.height + pad * 2), (0, 0, 0, 0))
    a = t.getchannel('A')
    dark = Image.new('RGBA', t.size, (24, 10, 2, 0))
    dark.putalpha(a.point(lambda v: int(v * 0.85)))
    light = Image.new('RGBA', t.size, (255, 240, 200, 0))
    light.putalpha(a.point(lambda v: int(v * 0.35)))
    off = max(1, int(size * 0.045))
    out.alpha_composite(light, (pad - off, pad - off))
    out.alpha_composite(dark, (pad + off, pad + off))
    out.alpha_composite(t, (pad, pad))
    if lit:
        g = Image.new('RGBA', out.size, (255, 210, 80, 0))
        ga = Image.new('L', out.size, 0)
        ga.paste(a, (pad, pad))
        g.putalpha(ga.filter(ImageFilter.GaussianBlur(size * 0.12)).point(lambda v: int(v * 0.6)))
        g.alpha_composite(out)
        out = g
    bb = out.getchannel('A').getbbox()
    return out.crop(bb) if bb else out


def feathers(size, count, seed, mask=None, rmin=3, rmax=8, alpha=220):
    """Drifting yellow feathers (hover): a vane with a darker quill line, tilted at random."""
    w, h = size
    rng = random.Random(seed)
    lay = Image.new('RGBA', size, (0, 0, 0, 0))
    for _ in range(count):
        r = rng.uniform(rmin, rmax) * 1.3
        p = Image.new('RGBA', (int(r * 4), int(r * 4)), (0, 0, 0, 0))
        d = ImageDraw.Draw(p)
        cx = cy = r * 2
        col = rng.choice([(255, 214, 92), (250, 190, 60), (255, 232, 150), (236, 176, 52)])
        d.ellipse((cx - r * 0.42, cy - r * 1.2, cx + r * 0.42, cy + r * 1.2), fill=col + (alpha,))
        d.polygon([(cx - r * 0.42, cy - r * 0.2), (cx - r * 0.6, cy + r * 0.5), (cx - r * 0.2, cy + r * 0.3)], fill=col + (alpha,))
        d.line([cx, cy - r * 1.1, cx, cy + r * 1.5], fill=(150, 104, 30, alpha), width=max(1, int(r * 0.14)))
        p = p.rotate(rng.uniform(0, 360), Image.BICUBIC)
        lay.alpha_composite(p, (int(rng.uniform(0, w) - r * 2), int(rng.uniform(0, h) - r * 2)))
    if mask is not None:
        lay.putalpha(ImageChops.multiply(lay.getchannel('A'), mask))
    return lay


# ------------------------------------------------------------------ the open sky (banners, home tile)
def sky(w, h, seed=1, hills=True):
    """A summer sky over rolling hills: a blue gradient, soft clouds, two rows of hills."""
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top, low = np.array(SKY_TOP, np.float32), np.array(SKY_LOW, np.float32)
    arr = (top * (1 - yy) + low * yy) * np.ones((1, w, 1), np.float32)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')
    rng = random.Random(seed)
    clouds = Image.new('L', (w, h), 0)
    cd = ImageDraw.Draw(clouds)
    for _ in range(9):
        cx, cy = rng.uniform(0, w), rng.uniform(h * 0.05, h * 0.5)
        cw = rng.uniform(w * 0.08, w * 0.2)
        for _k in range(6):
            ox, oy = rng.uniform(-cw * 0.5, cw * 0.5), rng.uniform(-cw * 0.12, cw * 0.08)
            rr = rng.uniform(cw * 0.18, cw * 0.32)
            cd.ellipse((cx + ox - rr, cy + oy - rr * 0.7, cx + ox + rr, cy + oy + rr * 0.7), fill=255)
    clouds = clouds.filter(ImageFilter.GaussianBlur(min(w, h) * 0.012))
    white = Image.new('RGBA', (w, h), (255, 255, 255, 0))
    white.putalpha(clouds.point(lambda v: int(v * 0.85)))
    img.alpha_composite(white)
    if hills:
        for row, (col, base, amp) in enumerate(((GRASS, 0.74, 0.06), (GRASS_DEEP, 0.86, 0.05))):
            m = Image.new('L', (w, h), 0)
            pts = [(0, h)]
            ph = rng.uniform(0, 6.28)
            for x in range(0, w + 8, 8):
                y = h * (base + amp * math.sin(x / w * math.pi * (2.2 + row) + ph) + amp * 0.4 * math.sin(x / w * 9 + ph * 2))
                pts.append((x, y))
            pts.append((w, h))
            ImageDraw.Draw(m).polygon(pts, fill=255)
            img.alpha_composite(masked(leather(w, h, col, seed=seed + row + 7), m))
    return img


def planks(w, h, seed=3, colour=(120, 78, 44)):
    """A stable wall: upright boards with grain and dark seams."""
    img = leather(w, h, colour, seed=seed)
    rng = random.Random(seed)
    d = ImageDraw.Draw(img)
    x = 0
    while x < w:
        bw = rng.uniform(w * 0.06, w * 0.1)
        d.line([x, 0, x, h], fill=(40, 22, 10, 255), width=max(2, int(w * 0.003)))
        d.line([x + 3, 0, x + 3, h], fill=(170, 120, 74, 120), width=1)
        for _ in range(6):
            gx = x + rng.uniform(bw * 0.1, bw * 0.9)
            d.line([gx, 0, gx + rng.uniform(-6, 6), h], fill=(90, 56, 28, 70), width=1)
        x += bw
    return img
