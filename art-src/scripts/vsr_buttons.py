"""The launcher's buttons in graffiti style, after J-NULL's VSR artwork, for the VSR Remix theme
(assets\\press\\vsr_remix.json, the user, 2026-11-30: "make the launcher buttons in the vsr theme more graffiti style
like jnull's pictures").

Usage:  python vsr_buttons.py [OUTDIR] [--sheet FILE] [--only name,name]
        OUTDIR defaults to  ..\\..\\assets\\press\\vsr_remix-ui  (the folder vsr_remix.json names as its "art").

One picture for every button in assets\\ui, under the same name and at exactly the same size (sizes are read from
assets\\ui; XIFO_UI overrides the folder), each also as _hover and _off, like vows_buttons.py. Pictures the folder does
not have (the HARDCORE icons) keep the theme's tint.

All drawn in code, nothing copied from anywhere: every button is a slab of night-time asphalt with spray-paint streaks
in cyan and violet, halftone dots, paint splatter and an edge of lime tape. The label is a throw-up in Kanit Black
Italic (art-src\\fonts, OFL): lime-to-yellow paint, a heavy ink outline, a cyan 3D extrude and paint drips, tilted a
little. The big buttons carry a crown and a checkered patch like J's covers. Buttons that stop or leave something are
sprayed orange with a violet extrude. Hover: the paint brightens, the extrude turns orange, it glows and more paint
flies. Off: grey, like the other themes.

The labels and the list of buttons come from chron_buttons (BUTTONS, HEADERS, BADGES, CARDS), so a new launcher button
only needs its line there."""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import chron_buttons as CB

KIT = CB.KIT
S = 4
size_of = CB.size_of
seed_of = CB.seed_of
off_of = CB.off_of
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'fonts', 'Kanit-BlackItalic.ttf')

INK = (25, 25, 25)
WHITE = (238, 234, 224)
LIME = (199, 248, 62)
LIME_LIT = (228, 255, 138)
YELLOW = (255, 226, 58)
ORANGE = (255, 103, 43)
RED = (255, 59, 82)
CYAN = (35, 213, 237)
VIOLET = (177, 76, 255)
MAGENTA = (255, 62, 170)

CROWNED = {'play', 'dualbox', 'dualbox_small', 'coop_play', 'hardcore'}
BADGES = {   # name: paint of the sticker (labels from chron_buttons.BADGES)
    'home': (52, 150, 44), 'visiting': (0, 130, 168), 'packed': (226, 96, 26), 'unreachable': (200, 36, 60),
    'playing': (52, 150, 44), 'resting': (120, 56, 200), 'leaving': (226, 96, 26), 'open': (52, 150, 44),
    'closed': (88, 88, 88), 'experimental': (200, 36, 140),
}
CARD_ICONS = {'iron': 'crown', 'steel': 'bolt', 'silver': 'cross', 'random': 'die'}


# ------------------------------------------------------------------ small tools
def font(px):
    return ImageFont.truetype(FONT, max(4, int(px)))


def rounded(size, r, inset=0):
    W, H = size
    m = Image.new('L', (W, H), 0)
    ImageDraw.Draw(m).rounded_rectangle([inset, inset, W - 1 - inset, H - 1 - inset], radius=max(1, int(r - inset)), fill=255)
    return m


def ring(size, r, inset, width):
    return ImageChops.subtract(rounded(size, r, inset), rounded(size, r, inset + width))


def shift(mask, dx, dy):
    out = Image.new('L', mask.size, 0)
    out.paste(mask, (int(dx), int(dy)))
    return out


def dilate(mask, rad):
    out = mask
    for _ in range(max(1, int(math.ceil(rad / 2)))):
        out = out.filter(ImageFilter.MaxFilter(5))
    return out


def solid(size, colour, mask):
    lay = Image.new('RGBA', size, colour + (0,))
    lay.putalpha(mask)
    return lay


def gradient(size, top, bottom, y0, y1):
    W, H = size
    t = np.clip((np.arange(H, dtype=np.float32) - y0) / max(1.0, y1 - y0), 0, 1)[:, None, None]
    rgb = np.array(top, np.float32) * (1 - t) + np.array(bottom, np.float32) * t
    rgb = np.broadcast_to(rgb, (H, W, 3))
    return Image.fromarray(np.dstack([rgb, np.full((H, W), 255, np.float32)]).astype(np.uint8), 'RGBA')


def fit_z(make, maxw, maxh, cap):
    """The size (and picture) at which make(size) fits in maxw x maxh."""
    z = cap
    im = make(z)
    for _ in range(6):
        k = min(maxw / max(1, im.width), maxh / max(1, im.height))
        if k >= 1:
            return z, im
        z *= k * 0.98
        im = make(z)
    return z, im


def fit(make, maxw, maxh, cap):
    return fit_z(make, maxw, maxh, cap)[1]


def label(text, maxw, maxh, cap, colours, extrude, seed, drips, hover, glow, angle=3.0):
    """A throw-up sized as the plain one would be, so the hover's glow never makes its letters smaller (no jump)."""
    plain = paints(False, False)
    z, _ = fit_z(lambda z: throwup(text, z, plain[0], plain[1], seed, drips, False, None, angle), maxw, maxh, cap)
    return throwup(text, z, colours, extrude, seed, drips, hover, glow, angle)


# ------------------------------------------------------------------ paint
def paint(fillm, outm, colours, extrude, depth, sw, lit=False, glow=None, angle=0.0):
    """Lettering or a stencil shape as a throw-up: extrude (outlined in ink), ink outline, fill, rim light."""
    size = fillm.size
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    if glow:
        out.alpha_composite(solid(size, glow, outm.filter(ImageFilter.GaussianBlur(sw * 1.6)).point(lambda v: int(v * 0.8))))
    if depth > 0:
        back = Image.new('L', size, 0)
        block = Image.new('L', size, 0)
        for k in range(0, depth + 1):
            back = ImageChops.lighter(back, shift(outm, k, k))
        for k in range(max(1, int(sw * 0.6)), depth + 1):
            block = ImageChops.lighter(block, shift(fillm, k, k))
        back = ImageChops.lighter(back, shift(outm, depth + max(1, sw // 3), depth + max(1, sw // 3)))
        out.alpha_composite(solid(size, INK, back))
        out.alpha_composite(solid(size, extrude, block))
    out.alpha_composite(solid(size, INK, outm))
    box = fillm.getbbox() or (0, 0, size[0], size[1])
    fill = gradient(size, colours[0], colours[1], box[1], box[3])
    fill.putalpha(fillm)
    out.alpha_composite(fill)
    d = max(1, int(sw * 0.35))
    rim = ImageChops.subtract(fillm, shift(fillm, d, d)).point(lambda v: int(v * (0.85 if lit else 0.6)))
    out.alpha_composite(solid(size, (255, 255, 240), rim))
    if angle:
        out = out.rotate(angle, resample=Image.BICUBIC, expand=True)
    return out.crop(out.getbbox()) if out.getbbox() else out


def throwup(text, px, colours=(LIME, YELLOW), extrude=CYAN, seed=0, drips=2, lit=False, glow=None, angle=3.0,
            stroke=0.11, depth=0.09):
    f = font(px)
    sw = max(2, int(px * stroke))
    dp = max(0, int(px * depth))
    l, t, r, b = f.getbbox(text, stroke_width=sw)
    pad = sw * 2 + dp + 4
    W, H = r - l + pad * 2, b - t + pad * 2 + int(px * 0.42)
    ox, oy = pad - l, pad - t
    fillm = Image.new('L', (W, H), 0)
    ImageDraw.Draw(fillm).text((ox, oy), text, font=f, fill=255)
    outm = Image.new('L', (W, H), 0)
    ImageDraw.Draw(outm).text((ox, oy), text, font=f, fill=255, stroke_width=sw, stroke_fill=255)
    if drips:
        arr = np.asarray(fillm) > 128
        cols = np.where(arr.any(axis=0))[0]
        rnd = random.Random(seed)
        if len(cols) > 8:
            dm = Image.new('L', (W, H), 0)
            dd = ImageDraw.Draw(dm)
            lo, hi = cols[0], cols[-1]
            for i in range(drips):
                x = int(lo + (hi - lo) * (i + rnd.uniform(0.25, 0.75)) / drips)
                rows = np.where(arr[:, x])[0]
                if not len(rows):
                    continue
                y = rows[-1]
                dw = px * rnd.uniform(0.05, 0.075)
                ln = px * rnd.uniform(0.16, 0.36)
                dd.rounded_rectangle([x - dw / 2, y - dw * 2, x + dw / 2, y + ln], radius=dw / 2, fill=255)
                dd.ellipse([x - dw * 0.8, y + ln - dw * 0.8, x + dw * 0.8, y + ln + dw * 0.8], fill=255)
            fillm = ImageChops.lighter(fillm, dm)
            outm = ImageChops.lighter(outm, dilate(dm, sw))
    return paint(fillm, outm, colours, extrude, dp, sw, lit, glow, angle)


def tag(text, px, colour=WHITE, angle=3.0):
    """Small lettering: plain paint with an ink outline, no extrude (for badges and taglines)."""
    return throwup(text, px, (colour, colour), INK, drips=0, angle=angle, stroke=0.13, depth=0.0)


# ------------------------------------------------------------------ stencil shapes
def shape(kind, d, sw):
    """(fill mask, outline mask) of a stencil shape d pixels across."""
    pad = sw * 2 + 4
    W = d + pad * 2
    fillm = Image.new('L', (W, W), 0)
    g = ImageDraw.Draw(fillm)

    def P(x, y):
        return (pad + x * d, pad + y * d)

    if kind == 'crown':
        g.polygon([P(0.08, 0.78), P(0.04, 0.28), P(0.3, 0.5), P(0.5, 0.14), P(0.7, 0.5), P(0.96, 0.28), P(0.92, 0.78)], fill=255)
        g.rectangle([P(0.08, 0.72), P(0.92, 0.9)], fill=255)
        for x, y in ((0.04, 0.24), (0.5, 0.1), (0.96, 0.24)):
            cx, cy = P(x, y)
            g.ellipse([cx - d * 0.08, cy - d * 0.08, cx + d * 0.08, cy + d * 0.08], fill=255)
    elif kind == 'bolt':
        g.polygon([P(0.58, 0.0), P(0.16, 0.56), P(0.46, 0.56), P(0.34, 1.0), P(0.86, 0.38), P(0.54, 0.38), P(0.72, 0.0)], fill=255)
    elif kind == 'cross':
        w = d * 0.2
        g.line([P(0.12, 0.12), P(0.88, 0.88)], fill=255, width=int(w))
        g.line([P(0.88, 0.12), P(0.12, 0.88)], fill=255, width=int(w))
    elif kind == 'die':
        g.rounded_rectangle([P(0.08, 0.08), P(0.92, 0.92)], radius=d * 0.16, fill=255)
        for x, y in ((0.3, 0.3), (0.7, 0.3), (0.5, 0.5), (0.3, 0.7), (0.7, 0.7)):
            cx, cy = P(x, y)
            g.ellipse([cx - d * 0.075, cy - d * 0.075, cx + d * 0.075, cy + d * 0.075], fill=0)
    # the outline of the solid shape: a die's pips are holes in its paint, so they show the ink beneath
    outm = dilate(_solid_die(W, d, pad) if kind == 'die' else fillm, sw)
    return fillm, outm


def _solid_die(W, d, pad):
    m = Image.new('L', (W, W), 0)
    ImageDraw.Draw(m).rounded_rectangle([pad + 0.08 * d, pad + 0.08 * d, pad + 0.92 * d, pad + 0.92 * d], radius=d * 0.16, fill=255)
    return m


def stencil(kind, d, colours=(LIME, YELLOW), extrude=CYAN, lit=False, angle=-6.0):
    sw = max(2, int(d * 0.07))
    fillm, outm = shape(kind, d, sw)
    return paint(fillm, outm, colours, extrude, max(1, int(d * 0.06)), sw, lit, None, angle)


def checker(w, h, cells=4):
    """A small checkered patch, sheared like a flag in the wind."""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    cw = w / cells
    rows = max(2, int(round(h / cw)))
    ch = h / rows
    for j in range(rows):
        for i in range(cells):
            col = INK if (i + j) % 2 else WHITE
            g.rectangle([i * cw, j * ch, (i + 1) * cw, (j + 1) * ch], fill=col + (235,))
    im = im.transform((w + int(h * 0.35), h), Image.AFFINE, (1, 0.35, -h * 0.35, 0, 1, 0), resample=Image.BICUBIC)
    return im


# ------------------------------------------------------------------ the wall
def grain(W, H, seed, base=INK, amp=9.0):
    rng = np.random.default_rng(seed)
    fine = rng.normal(0, amp, (max(2, H // 2), max(2, W // 2))).astype(np.float32)
    fine = np.asarray(Image.fromarray(fine, 'F').resize((W, H), Image.BILINEAR))
    blot = rng.normal(0, amp * 1.4, (max(2, H // (S * 12)), max(2, W // (S * 12)))).astype(np.float32)
    blot = np.asarray(Image.fromarray(blot, 'F').resize((W, H), Image.BICUBIC))
    rgb = np.clip(np.array(base, np.float32)[None, None, :] + (fine + blot)[..., None], 0, 255)
    return Image.fromarray(np.dstack([rgb, np.full((H, W), 255, np.float32)]).astype(np.uint8), 'RGBA')


def streaks(W, H, seed, cols, alpha, count):
    rnd = random.Random(seed)
    rng = np.random.default_rng(seed)
    lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    k = H * 0.9
    for i in range(count):
        bw = min(W * 0.32, H * rnd.uniform(0.35, 0.8))
        x = rnd.uniform(-0.05, 1.05) * W
        band = Image.new('L', (W, H), 0)
        ImageDraw.Draw(band).polygon([(x, 0), (x + bw, 0), (x + bw - k, H), (x - k, H)], fill=int(alpha))
        band = band.filter(ImageFilter.GaussianBlur(S * 1.8))
        mist = np.clip(rng.uniform(0.55, 1.0, (H, W)), 0, 1)
        band = Image.fromarray((np.asarray(band, np.float32) * mist).astype(np.uint8), 'L')
        lay.alpha_composite(solid((W, H), cols[i % len(cols)], band))
    lines = Image.new('L', (W, H), 0)
    g = ImageDraw.Draw(lines)
    for i in range(rnd.randint(3, 5)):
        x = rnd.uniform(0, 1.2) * W
        g.line([(x, 0), (x - k, H)], fill=int(alpha * 0.5), width=max(1, S // 2))
    lay.alpha_composite(solid((W, H), WHITE, lines))
    return lay


def halftone(W, H, seed, colour, alpha):
    rnd = random.Random(seed)
    lay = Image.new('L', (W, H), 0)
    g = ImageDraw.Draw(lay)
    step = max(S * 3, int(min(W, H) * (0.075 if min(W, H) < 400 else 0.045)))
    cx, cy = (W, H) if rnd.random() < 0.6 else (0, 0)
    reach = math.hypot(W, H) * 0.42
    for j, y in enumerate(range(0, H + step, step)):
        for x in range(-step, W + step, step):
            xx = x + (step / 2 if j % 2 else 0)
            t = 1 - math.hypot(xx - cx, y - cy) / reach
            if t <= 0:
                continue
            rr = step * 0.46 * t ** 1.1
            g.ellipse([xx - rr, y - rr, xx + rr, y + rr], fill=int(alpha))
    return solid((W, H), colour, lay)


def splatter(W, H, seed, cols, n, scale, edges=True):
    rnd = random.Random(seed * 7 + 3)
    lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(lay)
    for i in range(n):
        if edges:
            x = rnd.choice((rnd.uniform(0, 0.16), rnd.uniform(0.84, 1.0))) * W
            y = rnd.uniform(0.1, 0.9) * H
        else:
            x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        R = scale * rnd.uniform(0.6, 1.3)
        col = rnd.choice(cols) + (235,)
        g.ellipse([x - R, y - R, x + R, y + R], fill=col)
        for _ in range(rnd.randint(5, 10)):
            a = rnd.uniform(0, math.tau)
            dist = R * rnd.uniform(1.3, 3.2)
            rr = R * rnd.uniform(0.08, 0.32)
            px, py = x + math.cos(a) * dist, y + math.sin(a) * dist
            g.ellipse([px - rr, py - rr, px + rr, py + rr], fill=col)
            if rnd.random() < 0.35:
                g.line([(x, y), (px, py)], fill=col, width=max(1, int(rr)))
    return lay


def plate(W, H, name, hover=False, stopping=False, r=None, spray=1.0):
    """Asphalt, spray streaks, halftone, splatter, lime (or orange) tape at the edge. Returns (img, border, radius, mask)."""
    r = r if r is not None else int(min(W, H) * 0.2)
    seed = seed_of(name)
    m = rounded((W, H), r)
    img = grain(W, H, seed)
    cols = (VIOLET, MAGENTA) if stopping else (CYAN, VIOLET)
    img.alpha_composite(streaks(W, H, seed, cols, (150 if hover else 105) * spray, 3 if W > H * 2 else 4))
    img.alpha_composite(halftone(W, H, seed, ORANGE if stopping else LIME, 120 if hover else 80))
    img.alpha_composite(splatter(W, H, seed, [LIME, ORANGE, CYAN, MAGENTA], 4 if hover else 2, min(W, H) * 0.05))
    tape = (255, 150, 90) if (stopping and hover) else ORANGE if stopping else LIME_LIT if hover else LIME
    border = max(S * 3, int(min(W, H) * 0.07))
    img.alpha_composite(solid((W, H), tape, ring((W, H), r, max(S, int(border * 0.4)), max(S, int(border * 0.36)))))
    img.alpha_composite(solid((W, H), INK, ring((W, H), r, 0, max(S, int(border * 0.4)))))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img, border, r, m


def paints(stopping, hover):
    if stopping:
        return ((255, 150, 90), (255, 90, 120)) if hover else (ORANGE, RED), MAGENTA if hover else VIOLET, ORANGE if hover else None
    return (LIME_LIT, (255, 240, 120)) if hover else (LIME, YELLOW), ORANGE if hover else CYAN, LIME if hover else None


# ------------------------------------------------------------------ buttons
def make_button(name, size=None, hover=False):
    text = CB.BUTTONS[name][0]
    w, h = size or size_of(name)
    W, H = w * S, h * S
    big = h >= 72
    stopping = name in CB.STOPPING
    img, border, r, m = plate(W, H, name, hover, stopping)
    colours, extrude, glow = paints(stopping, hover)
    x0, x1 = border + H * 0.1, W - border - H * 0.1
    if big:
        ck = checker(int(H * 0.36), int(H * 0.3))
        img.alpha_composite(ck, (int(W - border - ck.width - H * 0.04), int(H - border - ck.height - H * 0.04)))
        x1 -= ck.width * 0.55
    lab = label(text, int(x1 - x0), int((H - border * 2) * 1.02), H * (0.52 if big else 0.6), colours, extrude,
                seed_of(name), 2 if w >= 150 else 1, hover, glow)
    lx = int(x0 + (x1 - x0 - lab.width) / 2)
    ly = int((H - lab.height) / 2 + H * 0.02)
    if big and name in CROWNED:
        cr = stencil('crown', int(H * 0.3), (LIME_LIT, YELLOW) if hover else (LIME, YELLOW), extrude, hover)
        img.alpha_composite(cr, (max(border, lx - int(cr.width * 0.35)), max(border // 2, ly - int(cr.height * 0.55))))
    img.alpha_composite(lab, (lx, ly))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img.resize((w, h), Image.LANCZOS)


def make_home(size=None, hover=False, tile=False):
    w, h = size or size_of('logo_tile' if tile else 'home')
    W, H = w * S, h * S
    img, border, r, m = plate(W, H, 'logo_tile' if tile else 'home', hover, r=int(min(W, H) * (0.1 if tile else 0.2)))
    colours, extrude, glow = paints(False, hover or tile)
    if tile:
        img.alpha_composite(splatter(W, H, 41, [LIME, ORANGE, CYAN, MAGENTA], 7, H * 0.05))
        xi = fit(lambda z: throwup('XI', z, colours, extrude, 5, 2, True, glow, angle=4), int(W * 0.5), int(H * 0.56), H * 0.62)
        sub = fit(lambda z: throwup('FOREVER OFFLINE', z, (WHITE, (210, 206, 196)), VIOLET, 9, 3, False, None, angle=3),
                  int(W * 0.84), int(H * 0.3), H * 0.24)
        top = int(H * 0.08)
        cr = stencil('crown', int(H * 0.24), colours, extrude, True)
        xx = (W - xi.width) // 2
        img.alpha_composite(cr, (xx - int(cr.width * 0.4), top))
        img.alpha_composite(xi, (xx, top + int(cr.height * 0.45)))
        img.alpha_composite(sub, ((W - sub.width) // 2, H - border - sub.height - int(H * 0.04)))
    else:
        xi = label('XI', int(W - border * 2 - H * 0.5), int((H - border * 2) * 1.0), H * 0.7, colours, extrude, 5, 1,
                   hover, glow)
        lx, ly = (W - xi.width) // 2 + int(H * 0.08), (H - xi.height) // 2
        cr = stencil('crown', int(H * 0.36), colours, extrude, hover)
        img.alpha_composite(cr, (max(border, lx - int(cr.width * 0.75)), max(border // 2, ly - int(cr.height * 0.3))))
        img.alpha_composite(xi, (lx, ly))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img.resize((w, h), Image.LANCZOS)


def make_header(name):
    w, h = size_of(name, (452, 44))
    W, H = w * S, h * S
    img, border, r, m = plate(W, H, name, r=int(H * 0.18))
    t = fit(lambda z: throwup(CB.HEADERS[name], z, (LIME, YELLOW), CYAN, seed_of(name), 3), int(W * 0.7),
            int((H - border * 2) * 1.02), H * 0.62)
    tx, ty = (W - t.width) // 2, (H - t.height) // 2
    cs = int(H * 0.46)
    for cx in (tx - cs * 1.5, tx + t.width + cs * 0.5):
        cr = stencil('crown', cs, (LIME, YELLOW), CYAN)
        img.alpha_composite(cr, (int(cx), int((H - cr.height) / 2)))
    img.alpha_composite(t, (tx, ty))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img.resize((w, h), Image.LANCZOS)


def make_badge(name):
    text = CB.BADGES[name][0]
    w, h = size_of('coop_badge_' + name, (96, 22))
    W, H = w * S, h * S
    m = rounded((W, H), H // 2)
    img = grain(W, H, seed_of(name), BADGES[name], 7)
    img.alpha_composite(halftone(W, H, seed_of(name), (255, 255, 255), 40))
    img.alpha_composite(solid((W, H), INK, ring((W, H), H // 2, 0, S * 1.2)))
    t = fit(lambda z: tag(text, z, WHITE, angle=0), W - S * 8, H - S * 3, H * 0.74)
    img.alpha_composite(t, ((W - t.width) // 2, (H - t.height) // 2))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img.resize((w, h), Image.LANCZOS)


def make_card(key, hover=False):
    title, line = CB.CARDS[key][0], CB.CARDS[key][1]
    w, h = CB.CARD
    W, H = w * S, h * S
    stopping = key == 'silver'
    img, border, r, m = plate(W, H, 'card' + key, hover, stopping, r=int(W * 0.08))
    colours, extrude, glow = paints(stopping, hover)
    # a sprayed disc behind the stencil
    disc = Image.new('L', (W, H), 0)
    d = int(W * 0.66)
    cx, cy = W // 2, int(H * 0.33)
    ImageDraw.Draw(disc).ellipse([cx - d / 2, cy - d / 2, cx + d / 2, cy + d / 2], fill=150 if hover else 110)
    img.alpha_composite(solid((W, H), MAGENTA if stopping else VIOLET, disc.filter(ImageFilter.GaussianBlur(S * 5))))
    img.alpha_composite(splatter(W, H, seed_of(key) + 5, [LIME, ORANGE, CYAN, MAGENTA], 3 if hover else 2, W * 0.04, False))
    ic = stencil(CARD_ICONS[key], int(W * 0.46), colours, extrude, hover)
    img.alpha_composite(ic, (cx - ic.width // 2, cy - ic.height // 2))
    t = label(title, int(W - border * 2 - S * 10), int(H * 0.17), H * 0.15, colours, extrude, seed_of(key), 3, hover,
              glow, angle=4)
    img.alpha_composite(t, ((W - t.width) // 2, int(H * 0.6)))
    longest = max((v[1] for v in CB.CARDS.values()), key=len)
    probe = tag(longest.upper(), H * 0.05)
    z = H * 0.05 * min(1.0, (W - border * 2 - S * 12) / max(1, probe.width))
    s = tag(line.upper(), z, WHITE)
    img.alpha_composite(s, ((W - s.width) // 2, int(H * 0.83)))
    img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img.resize((w, h), Image.LANCZOS)


def build_all(out, only=None):
    os.makedirs(out, exist_ok=True)
    for name in CB.BUTTONS:
        if only and name not in only:
            continue
        if size_of(name) is None:
            continue
        normal = make_button(name)
        normal.save(os.path.join(out, name + '.png'))
        make_button(name, hover=True).save(os.path.join(out, name + '_hover.png'))
        off_of(normal).save(os.path.join(out, name + '_off.png'))
    if only:
        return
    home = make_home()
    home.save(os.path.join(out, 'home.png'))
    make_home(hover=True).save(os.path.join(out, 'home_hover.png'))
    off_of(home).save(os.path.join(out, 'home_off.png'))
    make_home(tile=True).save(os.path.join(out, 'logo_tile.png'))
    for name in CB.HEADERS:
        make_header(name).save(os.path.join(out, name + '.png'))
    for name in CB.BADGES:
        make_badge(name).save(os.path.join(out, 'coop_badge_' + name + '.png'))
    for key in CB.CARDS:
        card = make_card(key)
        card.save(os.path.join(out, 'hc_card_' + key + '.png'))
        make_card(key, hover=True).save(os.path.join(out, 'hc_card_' + key + '_hover.png'))
        off_of(card).save(os.path.join(out, 'hc_card_' + key + '_off.png'))


if __name__ == '__main__':
    args = list(sys.argv[1:])
    sheet_path = None
    if '--sheet' in args:
        i = args.index('--sheet')
        sheet_path = args[i + 1]
        del args[i:i + 2]
    only = None
    if '--only' in args:
        i = args.index('--only')
        only = args[i + 1].split(',')
        del args[i:i + 2]
    out_dir = args[0] if args else os.path.join(KIT, 'assets', 'press', 'vsr_remix-ui')
    build_all(out_dir, only)
    if sheet_path:
        CB.contact_sheet(out_dir, sheet_path, bg=(18, 18, 18))
    print('ok:', len([n for n in os.listdir(out_dir) if n.endswith('.png')]), 'pictures in', out_dir)
