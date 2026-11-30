"""Forever Track Pants (item 23868, internal name forever_jeans): beta testers' legs, made from the Track Pants (27325,
sneakers built in), which stay as they were.

What it changes in the FINAL FANTASY XI folder (originals kept once in backups\\forever-jeans):
  * Look: legs model 517 (the legs of a free set; the Forever Patch uses that set's head) gets the Track Pants model
    (legs model 579) with a new texture in the Forever Beta Shirt's colours: the denim turns royal purple, the
    stitching turns gold, the waistband, cuffs and a side stripe turn black, and a small glowing crystal sits on each knee and on the back pocket. Built from the player's own game files; no Square Enix art is stored in the kit.
  * Item: the empty armor slot 23868 in ROM\\286\\73.DAT gets name, description and the Track Pants icon recoloured,
    and the Warp Ring's use (one charge that never runs out, 8 seconds after equipping, 10 minutes between uses).
The server side is modules\\custom\\lua\\forever_jeans.lua + modules\\custom\\sql\\forever_jeans.sql.
Stats: DEF:1, Fishing skill +2. Use: Warp (to your home point), like the Warp Ring.

    python forever_jeans.py status | apply | restore | preview | server   (server: the item's rows into the running database)
    preview writes logs\\forever-jeans\\<race>_before.png and <race>_after.png (changes nothing).
"""
import argparse, json, os, shutil, struct, sys

import forever_gear_records as gear

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import forever_beta_shirt as fbs                     # shared: game files, DXT3 encoder, item record helpers

VERSION = 7                       # bump when the design changes, so installs rebuild (2: black accents, 3: Track Pants,
                                  # 4: leave legs and socks alone; 5: dye the Mithra donor's opaque knit panels;
                                  # 6: purple sneakers, and feet model 517 emptied like the Track Pants' own;
                                  # 7: the dye stays on the sneaker (Galka's grey socks were dyed in patches))
ITEM_ID = 23868
TEMPLATES = [(27325, "Track Pants"), (25911, "Denim Pants")]   # the first one the item file holds (its icon, and the
                                  # client then knows the feet slot is blocked); the Denim Pants are sure to be there
SLOT = 3                          # head 0, body 1, hands 2, legs 3, feet 4
SRC_MODEL, NEW_MODEL = 579, 517   # Track Pants' legs model (sneakers built in) -> our legs model (a free one)
ITEM_FILE, ITEM_FIRST, RS = "ROM/286/73.DAT", 23040, 0x1400
RACES = fbs.RACES
BACKUP = os.path.join(KIT, "backups", "forever-jeans")
STATE = os.path.join(BACKUP, "state.json")

ITEM = {
    "name": "Forever Track Pants", "log": "pair of Forever Track Pants", "plural": "pairs of Forever Track Pants",
    "desc": "DEF:1 Fishing skill +2\nCannot equip footgear\nEnchantment: Teleport (Home Point)",
    "flags": 0xFC40,              # as the shirt: CanUse + CanEquip, NoAuction, NoSale, NoDelivery, Ex, Rare
    "targets": 1, "charges": 1, "cast": 32, "delay": 8, "recast": 600,     # the Warp Ring's
}

def file_id(r, model):
    """The game file number of a race's model (dev\\model-ids\\ft.py): armor models sit in blocks per race and slot."""
    if 256 <= model < 320:
        return 63067 + r * 448 + SLOT * 64 + model
    if 320 <= model < 576:
        return 70927 + r * 1536 + SLOT * 256 + model
    if 576 <= model < 608:
        return 98211 + r * 160 + SLOT * 32 + model
    raise ValueError("model %d is outside the known blocks" % model)


def model_files(g, model):
    t = fbs.file_table(g)
    return {race: t[file_id(r, model)] for r, race in enumerate(RACES)}


# (2026-11-29 night, the user: "the track suit pants look off", silver greaves over the sneakers) pants that block the
# feet slot are drawn with the feet look set to the pants' own model number (charutils: rslot falls back to the model).
# The Track Pants' feet model 579 is an empty placeholder, so only the sneakers built into the legs show; our feet model
# 517 held another set's greaves. It gets the Track Pants' empty placeholder too.
FEET_SLOT = 4


def feet_files(g, model):
    t = fbs.file_table(g)
    out = {}
    for r, race in enumerate(RACES):
        if 320 <= model < 576:
            out[race] = t[70927 + r * 1536 + FEET_SLOT * 256 + model]
        elif 576 <= model < 608:
            out[race] = t[98211 + r * 160 + FEET_SLOT * 32 + model]
        else:
            raise ValueError("model %d is outside the known blocks" % model)
    return out


def shared_with(g, path):
    """How many model numbers use this game file (a placeholder file is shared by many; ours must not be)."""
    return sum(1 for p in fbs.file_table(g).values() if p == path)


def keep_original(g, rel):
    bk = os.path.join(BACKUP, *rel.split("/")) + ("" if rel.endswith(".DAT") else ".DAT")
    if not os.path.exists(bk):
        os.makedirs(os.path.dirname(bk), exist_ok=True)
        shutil.copy2(fbs.gpath(g, rel), bk)
    return bk


# ------------------------------------------------------------------ texture
from PIL import Image, ImageChops, ImageFilter


def masks(img):
    H, S, V = img.convert("RGB").convert("HSV").split()
    m = lambda ch, lo, hi: ch.point(lambda v: 255 if lo <= v <= hi else 0)
    mul = lambda *ms: ms[0] if len(ms) == 1 else ImageChops.multiply(ms[0], mul(*ms[1:]))
    denim = mul(m(H, 115, 190), m(S, 30, 255))                    # the blue cloth
    # the stitching: thin lines lighter than the cloth round them (seams, the pocket's edge), inside the denim only
    local = V.filter(ImageFilter.BoxBlur(3))
    seam = mul(ImageChops.subtract(V, local).point(lambda v: 255 if v > 16 else 0), denim)
    # keep lines, drop the cloth's speckles: a stitch pixel has at least two stitch pixels next to it
    seam = mul(seam, seam.filter(ImageFilter.BoxBlur(1)).point(lambda v: 255 if v >= 255 * 3 // 9 else 0))
    return H, S, V, denim, seam


def denim_box(denim):
    """The main block of denim: the rows that are mostly denim (Galka's waist strip above it is left out)."""
    w, h = denim.size
    px = denim.load()
    rows = [y for y in range(h) if sum(1 for x in range(w) if px[x, y]) > w * 0.6]
    if not rows:
        return denim.getbbox()
    return (0, rows[0], w, rows[-1] + 1)


def recolor(img):
    """Denim -> royal purple; its stitching -> gold. Anything else (Galka's waist cloth, skin) keeps its colours."""
    a = img.getchannel("A")
    H, S, V, denim, seam = masks(img)
    c = lambda v: Image.new("L", img.size, v)
    H2 = Image.composite(c(196), H, denim)
    S2 = Image.composite(S.point(lambda v: min(255, v * 13 // 10 + 25)), S, denim)
    V2 = Image.composite(V.point(lambda v: min(255, v * 95 // 100 + 8)), V, denim)
    H2 = Image.composite(c(32), H2, seam); S2 = Image.composite(c(170), S2, seam)
    V2 = Image.composite(V.point(lambda v: min(255, int(v * 1.15 + 30))), V2, seam)
    out = Image.merge("HSV", (H2, S2, V2)).convert("RGB"); out.putalpha(a)
    return out


# Where the crystals go, as fractions of the denim's area on the texture (it is 128 x 128, Tarutaru 128 x 64, Galka's
# starts lower): the left half is the front of the leg, the right half the back with the patch pocket. Each leg shows
# the same pixels. (2026-11-25, v1: placed from the texture, not yet checked in game.) Text is left out: at this size
# letters would be 5 pixels tall, and one leg would show them backwards.
CRYSTALS = [(0.26, 0.60, 1.0),          # the knee
            (0.76, 0.13, 0.75)]         # the back pocket


# Black accents (the user, 2026-11-25: the boots will be black too), as fractions of the denim block: the waistband,
# the cuffs and a stripe down the side seam (the line between the front and back halves). The gold stitching stays on top.
BLACK = (22, 16, 30)
BANDS = {"waist": (0.0, 0.075), "cuff": (0.90, 1.0)}
STRIPE = (0.5, 0.035)             # centre and half-width of the side stripe


def blacken(out, img, denim, seam, box):
    from PIL import ImageDraw
    w, h = img.size
    x0, y0, x1, y1 = box; bw, bh = x1 - x0, y1 - y0
    area = Image.new("L", img.size, 0); d = ImageDraw.Draw(area)
    for a, b in BANDS.values():
        d.rectangle((x0, y0 + bh * a, x1, y0 + bh * b), fill=255)
    cx, half = x0 + bw * STRIPE[0], bw * STRIPE[1]
    # the stripe follows the seam itself: the column of strongest stitching near the middle
    cols = [sum(1 for y in range(y0, y1) if seam.getpixel((x, y))) for x in range(int(cx - bw * 0.08), int(cx + bw * 0.08))]
    if cols and max(cols) > bh * 0.3:
        cx = int(cx - bw * 0.08) + cols.index(max(cols)) + 0.5
    d.rectangle((cx - half, y0, cx + half, y1), fill=255)
    area = ImageChops.multiply(area, denim)
    shade = img.convert("L").point(lambda v: v)              # keep the cloth's folds in the black
    blk = Image.merge("RGB", [shade.point(lambda v, c=c: min(255, int(c + v * 0.18))) for c in BLACK])
    rgb = Image.composite(blk, out.convert("RGB"), area)
    gold = out.convert("RGB")                                 # the stitching again, on top
    rgb = Image.composite(gold, rgb, seam)
    res = rgb.convert("RGBA"); res.putalpha(img.getchannel("A"))
    return res


def design(img, race):
    out = recolor(img)
    _, _, _, denim, seam = masks(img)
    box = denim_box(denim)
    if box:
        out = blacken(out, img, denim, seam, box)
        import forever_patch as fp
        bw, bh = box[2] - box[0], box[3] - box[1]
        for fx, fy, size in CRYSTALS:
            w = max(6, int(bw * 0.075 * size)); h = max(9, int(w * 1.45 * (bh / bw if bh < bw * 0.75 else 1)))
            fp.put(out, fp.glow(fp.crystal_sprite(w, h), 2, 0.8), box[0] + bw * fx, box[1] + bh * fy)
    a = img.getchannel("A"); out = out.convert("RGB"); out.putalpha(a)
    return out


def textures(d):
    """Every DXT3 texture in a model file: [(offset of the pixels, width, height)]."""
    out, o = [], 0
    while o + 16 <= len(d):
        v = struct.unpack_from("<I", d, o + 4)[0]; kind = v & 0x7F; size = ((v >> 7) & 0x7FFFF) * 16
        if kind == 0x20 and d[o + 73:o + 77][::-1] == b"DXT3":
            w, h = struct.unpack_from("<ii", d, o + 37)
            out.append((o + 85, w, abs(h)))
        if size <= 0:
            break
        o += size
    if not out:
        raise RuntimeError("no DXT3 texture in the Denim Pants model")
    return out


def ours(name):
    return name.endswith("_l") and name != "mt_l"


def shoes(name):
    return name.endswith("_f")


# (2026-11-29 night, the user: "make the shoes purple") the sneakers' white and grey -> the shirt's royal purple; the
# brightest parts (laces, the sole's edge) a pale lilac so the shoe keeps its shape; skin and the rest stay as they are
SHOE_PURPLE = 196


def shoe_columns(grey, w, h):
    """(2026-11-30, Ricc: \"Galka forever shoes have holes in their socks\") how far the sneaker reaches across the
    texture. It sits at the left: the first block of grey columns (76 of 256 for most races, 72 of 128 for Tarutaru).
    Galka's socks are grey too, so its grey runs across the whole texture; then the usual 30% is the sneaker."""
    px = grey.load()
    end = 0
    for x in range(w):
        if sum(1 for y in range(h) if px[x, y]) <= h * 0.05:
            break
        end = x + 1
    return end if 0 < end < w * 0.6 else int(w * 0.31)


def purple_shoes(img):
    a = img.getchannel("A")
    H, S, V = img.convert("RGB").convert("HSV").split()
    grey = ImageChops.multiply(S.point(lambda v: 255 if v < 48 else 0), V.point(lambda v: 255 if v > 40 else 0))
    w, h = img.size
    cols = shoe_columns(grey, w, h)
    from PIL import ImageDraw
    shoe = Image.new("L", img.size, 0)
    ImageDraw.Draw(shoe).rectangle((0, 0, cols - 1, h - 1), fill=255)
    grey = ImageChops.multiply(grey, shoe)
    light = ImageChops.multiply(grey, V.point(lambda v: 255 if v > 225 else 0))
    c = lambda v: Image.new("L", img.size, v)
    H2 = Image.composite(c(SHOE_PURPLE), H, grey)
    S2 = Image.composite(c(170), S, grey); S2 = Image.composite(c(70), S2, light)
    V2 = Image.composite(V.point(lambda v: min(255, int(v * 0.72 + 10))), V, grey)
    V2 = Image.composite(V.point(lambda v: min(255, int(v * 0.95))), V2, light)
    out = Image.merge("HSV", (H2, S2, V2)).convert("RGB"); out.putalpha(a)
    return out


def mithra_fabric(raw, w, h):
    """Dye only the opaque dark knit on the mt_l415b atlas; preserve all other DXT3 blocks."""
    if (w, h) != (256, 512):
        raise ValueError("Unrecognized mt_l415b atlas dimensions")
    source = Image.frombytes("RGBA", (w, h), raw, "bcn", (2,))
    encoded = bytearray(raw)
    # UV windows wholly within the two upper knit panels and the lower knit panel.
    # The central tan texture, metallic edges and transparent texels sit outside these stitches.
    for left, top, right, bottom in ((0, 0, 48, 28), (208, 0, 256, 24), (192, 428, 256, 500)):
        for y in range(top, bottom, 4):
            for x in range(left, right, 4):
                tile = source.crop((x, y, x+4, y+4))
                if any(a != 255 or max(r, g, b) > 90 or max(r, g, b)-min(r, g, b) > 35
                       for r, g, b, a in tile.getdata()):
                    continue
                colors = []
                for i, (r, g, b, a) in enumerate(tile.getdata()):
                    shade = (r + 2*g + b) // 4
                    u, v = x + i % 4, y + i // 4
                    # A double row of narrow gold stitches in the lower fabric panel.
                    diamond = abs(u-224) + abs(v-464)
                    if diamond in (11, 12, 16, 17):
                        dye = (150+shade, 109+shade, 52+shade//2)
                    elif abs(u-224)*2 + abs(v-464) <= 5:
                        dye = (100+shade, 159+shade, 188+shade//2)
                    else:
                        dye = (26+shade, 12+shade//2, 44+shade)
                    # Fade the dye into the knit before its seam meets the adjacent leather.
                    edge = min(u-left, right-1-u, v-top, bottom-1-v)
                    mix = min(1.0, max(0.0, (edge-3)/9))
                    original = (r, g, b)
                    colors.append(tuple(round(c+(t-c)*mix) for c, t in zip(original, dye)) + (a,))
                tile.putdata(colors)
                pos = ((y//4)*(w//4) + x//4) * 16
                encoded[pos+8:pos+16] = fbs.dxt3_encode(tile)[8:16]
    result = bytes(encoded)
    if result == raw:
        raise ValueError("Mithra garment panels did not match the source texture")
    return result


def build_model(src, race):
    d = bytearray(src)
    before, after = [], []
    for off, w, h in textures(src):
        name = bytes(src[off - 85:off - 81]).decode("latin-1")
        material = src[off-68:off-52]
        fabric_atlas = race == "Mithra" and material == b"tim     mt_l415b"
        mithra_shorts = race == "Mithra" and material == b"tim     mt_l515 "
        sneakers = shoes(name) and race != "Mithra"
        if not (ours(name) or fabric_atlas or mithra_shorts or sneakers):
            continue
        n = w * h
        raw = bytes(src[off:off+n])
        img = Image.frombytes("RGBA", (w, h), raw, "bcn", (2,))
        if fabric_atlas:
            enc = mithra_fabric(raw, w, h)
            new = Image.frombytes("RGBA", (w, h), enc, "bcn", (2,))
        elif sneakers:
            new = purple_shoes(img)
            enc = fbs.dxt3_encode(new)
        else:
            new = design(img, race)
            enc = fbs.dxt3_encode(new)
        if len(enc) != n:
            raise RuntimeError("texture encoder size mismatch (%d of %d bytes)" % (len(enc), n))
        fbs.check_encoding(enc, new)
        d[off:off + n] = enc
        before.append(img); after.append(new)
    if not after:
        raise ValueError(f"No supported garment texture for {race}")
    return bytes(d), before, after


# ------------------------------------------------------------------ item record
def icon_recolor(block):
    block = bytearray(block)
    pal_at = 4 + 1 + 16 + 40
    pal = block[pal_at:pal_at + 1024]
    px = Image.new("RGBA", (256, 1))
    px.putdata([(pal[i * 4 + 2], pal[i * 4 + 1], pal[i * 4], 255) for i in range(256)])
    raw = recolor(px).convert("RGB").tobytes()
    for i, (r, g, b) in enumerate(zip(raw[0::3], raw[1::3], raw[2::3])):
        if i == 0:
            continue
        block[pal_at + i * 4:pal_at + i * 4 + 3] = bytes((b, g, r))
    return bytes(block)


def build_record(template):
    rec = bytearray(template)
    struct.pack_into("<I", rec, 0x00, ITEM_ID)
    struct.pack_into("<I", rec, 0x04, ITEM["flags"])
    struct.pack_into("<H", rec, 0x0E, ITEM["targets"])
    rec[0x20] = ITEM["charges"]; rec[0x21] = ITEM["cast"]
    struct.pack_into("<H", rec, 0x22, ITEM["delay"]); struct.pack_into("<I", rec, 0x24, ITEM["recast"])
    entries = [(0, ITEM["name"]), (1, 0), (0, ITEM["log"]), (0, ITEM["plural"]), (0, ITEM["desc"])]
    table = bytearray(); heads = []; base = 4 + 8 * len(entries)
    for kind, value in entries:
        heads.append((base + len(table), kind))
        if kind == 1:
            table += struct.pack("<I", value)
        else:
            text = value.encode("latin-1") + b"\0"; text += b"\0" * (-len(text) % 4)
            table += struct.pack("<I", 1) + b"\0" * 24 + text
    blob = struct.pack("<I", len(entries)) + b"".join(struct.pack("<II", o, k) for o, k in heads) + table
    if 0x30 + len(blob) > 0x280:
        raise ValueError("texts too long")
    rec[0x30:0x280] = b"\0" * (0x280 - 0x30)
    rec[0x30:0x30 + len(blob)] = blob
    size = struct.unpack_from("<I", rec, 0x280)[0]
    if size != 0x839 or rec[0x284:0x28D] != b"\x91armor   ":
        raise RuntimeError("the icon is not where expected")
    icon = bytearray(icon_recolor(rec[0x280:0x280 + 4 + size])); icon[13:21] = ("%05d   " % ITEM_ID).encode("ascii")
    rec[0x280:0x280 + len(icon)] = icon
    return bytes(rec)


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(st):
    os.makedirs(BACKUP, exist_ok=True)
    with open(STATE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def expected_record(g):
    for tid, donor in TEMPLATES:
        try:
            raw = gear.read_slot(fbs.gpath(g, ITEM_FILE), tid, ITEM_FIRST)
            if gear.item_name(raw, "EN") == donor:
                return build_record(raw.translate(gear.DEC))
        except ValueError:
            continue
    raise ValueError("Track Pants and Denim Pants donor records are unavailable")


def _apply_look(g, st, rebuild, log):
    done = []
    src_files, new_files = model_files(g, SRC_MODEL), model_files(g, NEW_MODEL)
    fbs.check_model_paths(g, new_files)
    for race in RACES:
        sp, np_ = fbs.gpath(g, src_files[race]), fbs.gpath(g, new_files[race])
        src = fbs.read(sp)
        if (rebuild or fbs.sha(src) != st.get("denim", {}).get(race)
                or fbs.sha(fbs.read(np_)) != st.get("models", {}).get(race)):
            keep_original(g, new_files[race])
            data, _, _ = build_model(src, race)
            fbs.write(np_, data)
            st.setdefault("models", {})[race] = fbs.sha(data); st.setdefault("denim", {})[race] = fbs.sha(src)
            done.append(race)
    # the feet: the Track Pants' empty feet placeholder in place of feet model 517 (see feet_files)
    empty, ours_feet = feet_files(g, SRC_MODEL), feet_files(g, NEW_MODEL)
    for race in RACES:
        if shared_with(g, ours_feet[race]) != 1:
            raise ValueError(f"feet model file {ours_feet[race]} is shared, left alone")
        blank = fbs.read(fbs.gpath(g, empty[race]))
        fp = fbs.gpath(g, ours_feet[race])
        if fbs.read(fp) != blank:
            keep_original(g, ours_feet[race])
            fbs.write(fp, blank)
            if race not in done:
                done.append(race)
    return done


def apply(g, log=print, force=False):
    changed = gear.ensure_records(g, ITEM_ID, ITEM["name"], BACKUP, expected_record(g))
    st = load_state()
    rebuild = force or st.get("version") != VERSION
    try:
        models = _apply_look(g, st, rebuild, log)
    except Exception as exc:
        st["version"] = None
        save_state(st)
        return f"{ITEM['name']}: item records ready; model update incomplete ({exc})."
    if models or rebuild:
        st["version"] = VERSION
        save_state(st)
    changed.extend(models)
    if changed:
        return f"{ITEM['name']}: updated {', '.join(changed)}."


def status(g):
    st = load_state()
    out = gear.status(g, ITEM_ID, expected_record(g))
    src = model_files(g, SRC_MODEL)
    for race, p in model_files(g, NEW_MODEL).items():
        cur = fbs.sha(fbs.read(fbs.gpath(g, p)))
        n = shared_with(g, p)
        out.append("%-9s track %-14s -> ours %-14s %s%s" % (race, src[race], p,
                   "ours" if cur == st.get("models", {}).get(race) else "not written yet",
                   "" if n == 1 else "  (SHARED by %d models!)" % n))
    return out


def restore(g):
    """Puts back the model files. The item file is shared with the shirt and the patch, so only our record is blanked."""
    out = gear.ensure_records(g, ITEM_ID, ITEM["name"], BACKUP, restore=True)
    for rel in list(model_files(g, NEW_MODEL).values()) + list(feet_files(g, NEW_MODEL).values()):
        bk = os.path.join(BACKUP, *rel.split("/")) + ("" if rel.endswith(".DAT") else ".DAT")
        if os.path.exists(bk):
            shutil.copy2(bk, fbs.gpath(g, rel)); out.append("restored " + rel)
    if os.path.exists(STATE):
        os.replace(STATE, STATE + ".restored")
    return out


def server_db(log=print):
    """Puts the item's rows (modules/custom/sql/forever_jeans.sql) into the running database now, like dbtool would."""
    with open(os.path.join(KIT, "config.json"), encoding="utf-8-sig") as f:
        cfg = json.load(f)
    sql_path = os.path.join(cfg["server_dir"], "modules", "custom", "sql", "forever_jeans.sql")
    with open(sql_path, encoding="utf-8") as f:
        body = "\n".join(l for l in f.read().splitlines() if not l.strip().startswith("--"))
    import mariadb
    conn = mariadb.connect(host=cfg.get("db_host", "127.0.0.1"), port=int(cfg.get("db_port", 3306)),
                           user=cfg["db_user"], password=cfg["db_pass"], database=cfg["db_name"])
    cur = conn.cursor()
    for stmt in [x.strip() for x in body.split(";") if x.strip()]:
        cur.execute(stmt)
    conn.commit()
    cur.execute("SELECT b.name, e.MId, u.reuseDelay FROM item_basic b JOIN item_equipment e ON e.itemId = b.itemid "
                "JOIN item_usable u ON u.itemid = b.itemid WHERE b.itemid = ?", (ITEM_ID,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise RuntimeError("the rows are not in the database after writing")
    return "Database: %s, model %d, %d s between warps." % row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply", "restore", "preview", "server"])
    ap.add_argument("--game"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.cmd == "server":
        print(server_db()); return
    g = fbs.game_dir(a.game)
    if a.cmd == "status":
        print("\n".join(status(g)))
    elif a.cmd in ("apply", "restore"):
        print((apply(g, force=a.force) or "Forever Track Pants: already in place.") if a.cmd == "apply" else ("\n".join(restore(g)) or "nothing to restore"))
        try:
            import launcher_setup
            launcher_setup.record_era_state(KIT, g)
        except Exception as problem:
            print("(could not record the era files' state: %s)" % problem)
    else:
        out = os.path.join(KIT, "logs", "forever-jeans"); os.makedirs(out, exist_ok=True)
        for race, p in model_files(g, SRC_MODEL).items():
            _, before, after = build_model(fbs.read(fbs.gpath(g, p)), race)
            for k, (b, a_) in enumerate(zip(before, after)):
                tag = "" if k == 0 else "_%d" % k
                b.save(os.path.join(out, "%s%s_before.png" % (race, tag))); a_.save(os.path.join(out, "%s%s_after.png" % (race, tag)))
            print("preview", race, [im.size for im in before])


if __name__ == "__main__":
    main()
