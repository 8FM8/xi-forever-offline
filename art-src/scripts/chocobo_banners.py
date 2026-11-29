"""The Play page's banners for the Plume de Chocobo theme. Saved as assets\\press\\plume_NN_<name>__theme-plume.jpg
(1400 x 560, 2.5 : 1), shown only while the theme is worn. Second version, 2026-11-29: the mounts are the banners.

Usage:  python chocobo_banners.py [OUTDIR] [--sheet FILE] [names]
        OUTDIR defaults to  ..\\..\\assets\\press

Pages:
  00 title     an open sky over the hills, the chocobo in a great brass window, the song's saddle tag (JØ and NOX)
  01 stables   the stable wall: the chocobo concept art and a chocobo in game, framed and named
  02 mounts    four mounts looking out of brass windows over the hills, a nameplate under each
  03 ride      a chocobo ride in game across the whole page, a line in a leather tag
  04 license   a Chocobo License as a stitched leather tag with the bearer's window

Every mount is official FINAL FANTASY XI art or an in-game picture (c) SQUARE ENIX (chocobo_lib.MOUNTS). Nothing living
is drawn here: sky, hills, wood, leather, brass and lettering are drawn in code (chocobo_lib.py). Needs Pillow + numpy."""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

import chocobo_lib as L

KIT = L.KIT
OUT_W, OUT_H = 1400, 560
S = 2
W, H = OUT_W * S, OUT_H * S


def tag(w, h, seed, colour=L.LEATHER):
    """A stitched leather panel with a rivet in each corner (for text)."""
    r = int(min(w, h) * 0.08)
    m = L.rounded((w, h), r)
    img = L.masked(L.leather(w, h, colour, seed=seed), m)
    edge = Image.new('RGBA', (w, h), (30, 14, 4, 0))
    edge.putalpha(L.ring_mask((w, h), r, 0, S * 3).point(lambda v: int(v * 0.8)))
    img.alpha_composite(edge)
    inset = S * 12
    img.alpha_composite(L.stitches((w, h), r, inset, S * 9, S * 2, L.STITCH))
    rv = L.rivet(S * 9)
    for x, y in ((inset * 0.5, inset * 0.5), (w - inset * 0.5, inset * 0.5), (inset * 0.5, h - inset * 0.5),
                 (w - inset * 0.5, h - inset * 0.5)):
        img.alpha_composite(rv, (int(x - rv.width / 2 + (r * 0.25 if x < w / 2 else -r * 0.25)), int(y - rv.height / 2)))
    out = Image.new('RGBA', (w + S * 30, h + S * 30), (0, 0, 0, 0))
    out.alpha_composite(L.shadow_of(Image.merge('RGBA', [m] * 4), S * 10, 160), (S * 18, S * 22))
    out.alpha_composite(img, (S * 10, S * 10))
    return out, S * 10


def stack(img, layers, cx, y, gap):
    for layer in layers:
        if layer is None:
            y += gap
            continue
        img.alpha_composite(layer, (int(cx - layer.width / 2), int(y)))
        y += layer.height + gap
    return y


def centred(img, layers, cx, top, bottom, gap):
    """stack(), placed so the block sits in the middle between top and bottom."""
    total = sum((gap if l is None else l.height + gap) for l in layers) - gap
    return stack(img, layers, cx, top + max(0, (bottom - top - total) / 2), gap)


def words(text, size, colour=L.STITCH):
    t = L.text_layer(text, L.font(L.F_DISPLAY, size), colour + (255,), tracking=size * 0.03)
    out = Image.new('RGBA', (t.width + S * 4, t.height + S * 4), (0, 0, 0, 0))
    out.alpha_composite(L.shadow_of(t, S * 2, 200, (20, 10, 4)), (S * 2, S * 3))
    out.alpha_composite(t, (0, 0))
    return out


def nameplate(text, w):
    """A small brass plate with the mount's name pressed in it."""
    h = int(w * 0.2)
    m = L.rounded((w, h), int(h * 0.3))
    img = L.masked(L.brass(w, h), m)
    ImageDraw.Draw(img).rounded_rectangle((S * 2, S * 2, w - S * 3, h - S * 3), radius=int(h * 0.25),
                                          outline=(120, 84, 30, 255), width=S)
    t = L.fit(lambda z: L.text_layer(text, L.font(L.F_DISPLAY, z), (70, 44, 14, 255), tracking=z * 0.04), w * 0.84, h * 0.7, h * 0.6)
    img.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    out = Image.new('RGBA', (w + S * 10, h + S * 10), (0, 0, 0, 0))
    out.alpha_composite(L.shadow_of(img, S * 3, 170), (S * 4, S * 6))
    out.alpha_composite(img, (S * 2, S * 2))
    return out


def frame_photo(pic, fw, fh):
    """A picture in a deep wooden frame with a brass inner lip, hung on the wall."""
    b = int(min(fw, fh) * 0.07)
    out = Image.new('RGBA', (fw + S * 24, fh + S * 24), (0, 0, 0, 0))
    m = Image.new('L', (fw, fh), 255)
    out.alpha_composite(L.shadow_of(Image.merge('RGBA', [m] * 4), S * 10, 190), (S * 16, S * 20))
    fr = L.leather(fw, fh, (96, 60, 32), seed=fw)
    ImageDraw.Draw(fr).rectangle((0, 0, fw - 1, fh - 1), outline=(40, 22, 8, 255), width=S * 2)
    inner = L.cover(pic.convert('RGB'), fw - b * 2, fh - b * 2).convert('RGBA')
    fr.alpha_composite(inner, (b, b))
    lip = Image.new('L', (fw, fh), 0)
    ImageDraw.Draw(lip).rectangle((b - S * 3, b - S * 3, fw - b + S * 2, fh - b + S * 2), outline=255, width=S * 3)
    fr.alpha_composite(L.masked(L.brass(fw, fh), lip))
    out.alpha_composite(fr, (S * 6, S * 6))
    return out


# ------------------------------------------------------------------ the pages
def page_title():
    img = L.sky(W, H, seed=11)
    img.alpha_composite(L.feathers((W, H), 34, 3, None, S * 5, S * 11, alpha=210))
    d = int(H * 0.78)
    win = L.window(d, 'chocobo_art')
    img.alpha_composite(win, (int(W * 0.05), (H - win.height) // 2))
    t, pad = tag(int(W * 0.5), int(H * 0.72), 12)
    tx, ty = int(W * 0.46), int((H - t.height) / 2)
    img.alpha_composite(t, (tx, ty))
    cx = tx + t.width / 2
    big = L.fit(lambda z: L.stamped('PLUME DE CHOCOBO', z, L.YELLOW, tracking=z * 0.05), W * 0.44, H * 0.2, H * 0.13)
    centred(img, [words('Les Ailes de l’Envol', H * 0.06), big, None,
                  words('a mount theme for the roads of Vana’diel', H * 0.042),
                  words('music by JØ and NOX', H * 0.042), None,
                  L.stamped('XI: Forever Offline', H * 0.06, L.YELLOW)], cx, ty + pad, ty + t.height - pad, H * 0.022)
    return img


def page_stables():
    img = L.planks(W, H, seed=21)
    shade = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((0, 0, W, H * 0.06), fill=(20, 10, 2, 120))
    img.alpha_composite(shade)
    fh = int(H * 0.58)
    art = L.mount_photo('chocobo_art')
    art = art.crop((int(art.width * 0.3), 0, art.width, art.height))
    x = int(W * 0.04)
    for pic, name, fwid in ((art, 'Chocobo', int(fh * 0.95)), (L.mount_photo('chocobo'), 'On the road', int(fh * 1.3))):
        fr = frame_photo(pic, fwid, fh)
        img.alpha_composite(fr, (x, int(H * 0.1)))
        np_ = nameplate(name, int(W * 0.13))
        img.alpha_composite(np_, (int(x + (fr.width - np_.width) / 2), int(H * 0.1 + fr.height + H * 0.01)))
        x += fr.width + int(W * 0.02)
    t, pad = tag(int(W * 0.27), int(H * 0.62), 23)
    tx = int(W * 0.965 - t.width)
    ty = int((H - t.height) / 2)
    img.alpha_composite(t, (tx, ty))
    centred(img, [L.fit(lambda z: L.stamped('THE STABLES', z, L.YELLOW, tracking=z * 0.06), W * 0.23, H * 0.14, H * 0.11), None,
                  words('Every chocobo in Vana’diel', H * 0.04), words('starts at a stable door.', H * 0.04), None,
                  words('Saddle up:', H * 0.04), words('the road is waiting.', H * 0.04)],
            tx + t.width / 2, ty + pad, ty + t.height - pad, H * 0.018)
    return img


def page_mounts():
    img = L.sky(W, H, seed=31)
    head = L.fit(lambda z: L.stamped("MOUNTS OF VANA'DIEL", z, L.YELLOW, tracking=z * 0.06), W * 0.6, H * 0.14, H * 0.11)
    img.alpha_composite(L.shadow_of(head, S * 6, 200, (10, 20, 40)), ((W - head.width) // 2 + S * 3, int(H * 0.05) + S * 4))
    img.alpha_composite(head, ((W - head.width) // 2, int(H * 0.05)))
    keys = ['raptor', 'wivre', 'bomb', 'crawler']
    d = int(W * 0.2)
    gap = (W - d * 4) / 5
    for i, k in enumerate(keys):
        win = L.window(d, k, zoom=1.0)
        x = int(gap + i * (d + gap) - (win.width - d) / 2)
        y = int(H * 0.25 + (i % 2) * H * 0.04)
        img.alpha_composite(win, (x, y))
        np_ = nameplate(L.MOUNT_NAMES[k], int(d * 0.8))
        img.alpha_composite(np_, (int(x + (win.width - np_.width) / 2), y + win.height - S * 6))
    return img


def page_ride():
    pic = L.mount_photo('chocobo')
    img = L.cover(pic, W, H, 0.6, 0.5).convert('RGBA')
    fade = Image.new('L', (W, H), 0)
    fd = ImageDraw.Draw(fade)
    for x in range(int(W * 0.55)):
        fd.line([x, 0, x, H], fill=int(200 * (1 - x / (W * 0.55)) ** 1.4))
    dark = Image.new('RGBA', (W, H), (14, 34, 54, 0))
    dark.putalpha(fade)
    img.alpha_composite(dark)
    img.alpha_composite(L.feathers((W, H), 18, 41, None, S * 5, S * 10, alpha=200))
    t, pad = tag(int(W * 0.38), int(H * 0.5), 42)
    tx, ty = int(W * 0.04), int((H - t.height) / 2)
    img.alpha_composite(t, (tx, ty))
    centred(img, [L.fit(lambda z: L.stamped('RIDE ON', z, L.YELLOW, tracking=z * 0.08), W * 0.3, H * 0.14, H * 0.12), None,
                  words('Every road is shorter', H * 0.046), words('with a friend beneath you.', H * 0.046)],
            tx + t.width / 2, ty + pad, ty + t.height - pad, H * 0.02)
    return img


def page_license():
    img = L.planks(W, H, seed=51, colour=(104, 68, 40))
    t, pad = tag(int(W * 0.72), int(H * 0.78), 52, colour=(176, 116, 62))
    tx, ty = int((W - t.width) / 2), int((H - t.height) / 2)
    img.alpha_composite(t, (tx, ty))
    d = int(H * 0.46)
    win = L.window(d, 'chocobo')
    img.alpha_composite(win, (tx + pad + int(W * 0.04), int(ty + (t.height - win.height) / 2)))
    cx = tx + pad + W * 0.04 + win.width + (t.width - pad * 2 - W * 0.04 - win.width) / 2
    y = stack(img, [L.fit(lambda z: L.stamped('CHOCOBO LICENSE', z, L.YELLOW, tracking=z * 0.06), W * 0.4, H * 0.13, H * 0.11),
                    None, words('The bearer may ride the chocobos of Vana’diel', H * 0.036)],
              cx, ty + pad + H * 0.1, H * 0.03)
    dd = ImageDraw.Draw(img)
    for k in range(2):
        yy = y + H * 0.06 + k * H * 0.1
        dd.line([cx - W * 0.17, yy, cx + W * 0.17, yy], fill=L.STITCH + (220,), width=S * 2)
    stack(img, [words('Chocobo Stables of San d’Oria · Bastok · Windurst', H * 0.03)], cx, y + H * 0.26, 0)
    return img


PAGES = {'00_title': page_title, '01_stables': page_stables, '02_mounts': page_mounts, '03_ride': page_ride,
         '04_license': page_license}


def build(out, names=None):
    made = []
    for name, fn in PAGES.items():
        if names and name not in names and name.split('_', 1)[1] not in names:
            continue
        path = os.path.join(out, 'plume_%s__theme-plume.jpg' % name)
        fn().convert('RGB').resize((OUT_W, OUT_H), Image.LANCZOS).save(path, quality=90)
        made.append(path)
        print(os.path.basename(path))
    return made


def sheet_of(paths, path):
    th = [Image.open(p).resize((700, 280), Image.LANCZOS) for p in paths]
    cols = 2
    rows = (len(th) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * 710 + 10, rows * 290 + 10), (18, 42, 66))
    for i, t in enumerate(th):
        sheet.paste(t, (10 + (i % cols) * 710, 10 + (i // cols) * 290))
    sheet.save(path, quality=88)


if __name__ == '__main__':
    args = list(sys.argv[1:])
    sheet_path = None
    if '--sheet' in args:
        i = args.index('--sheet')
        sheet_path = args[i + 1]
        del args[i:i + 2]
    out_dir = args[0] if args and os.path.isdir(args[0]) else os.path.join(KIT, 'assets', 'press')
    names = [a for a in args if a != out_dir] or None
    paths = build(out_dir, names)
    if sheet_path and paths:
        sheet_of(paths, sheet_path)
    print('ok:', len(paths), 'banners in', out_dir)
