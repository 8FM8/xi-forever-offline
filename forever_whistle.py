"""Forever Whistle (item 23875): the beta testers' mount whistle (2026-11-29, the user: "for beta players can we send a
beta whistle so they get it right away", "15 charges", "everyone gets it like the other beta stuff", "make the colour of
the whistle match"). Its own item, made from the Chocobo Whistle (15533), which stays exactly as it was.

It only calls mounts (the server's mount check takes it like a Chocobo Whistle, and uses it first); it never calls a
chocobo, so Chocobo Raising and the real whistle are untouched. 15 charges, recharged at a chocobo stable for 500 gil a
charge (modules/custom/lua/forever_whistle.lua).

What it changes in the FINAL FANTASY XI folder (the original file kept once in backups\\forever-whistle):
  * Item: the empty armor slot 23875 in ROM\\286\\73.DAT gets the Chocobo Whistle's record with its own name,
    description, 15 charges and the whistle's icon recoloured in the Forever colours (purple, gold, a pale crystal blue).
The server side is modules\\custom\\lua\\forever_whistle.lua + modules\\custom\\sql\\forever_whistle.sql.

    python forever_whistle.py status | apply | restore | preview | server   (server: the item's rows into the running database)
"""
import argparse, colorsys, json, os, shutil, struct, sys

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import forever_beta_shirt as fbs                     # shared: game files, item record helpers

VERSION = 1
ITEM_ID, TEMPLATE_ID, TEMPLATE_NAMES = 23875, 15533, ("Chocobo Whistle",)
TEMPLATE_FILE, TEMPLATE_FIRST = "ROM/118/109.DAT", 10240   # the English armor file (holds 15533)
ITEM_FILE, ITEM_FIRST, RS = "ROM/286/73.DAT", 23040, 0x1400
BACKUP = os.path.join(KIT, "backups", "forever-whistle")
STATE = os.path.join(BACKUP, "state.json")

ITEM = {
    "name": "Forever Whistle", "log": "Forever Whistle", "plural": "Forever Whistles",
    "desc": "Enchantment: Call mount\nA gift for the XI: Forever Offline beta.\nRecharge at a chocobo stable.",
    "charges": 15,
}


def keep_original(g, rel):
    bk = os.path.join(BACKUP, *rel.split("/"))
    if not os.path.exists(bk):
        os.makedirs(os.path.dirname(bk), exist_ok=True)
        shutil.copy2(fbs.gpath(g, rel), bk)
    return bk


def forever_colour(r, g, b):
    """The whistle's bone-white body -> gold; its brown cord and the dark parts -> royal purple (the Forever colours)."""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if v > 0.38 and (s < 0.35 or 0.03 <= h <= 0.18):
        h2, s2, v2 = 0.12, min(1, max(s, 0.5) * 1.1), min(1, v * 1.05)
    else:
        h2, s2, v2 = 0.77, min(1, max(s, 0.45) * 1.25), min(1, v * 1.1)
    r2, g2, b2 = colorsys.hsv_to_rgb(h2, s2, v2)
    return int(r2 * 255), int(g2 * 255), int(b2 * 255)


def icon_recolor(block):
    block = bytearray(block)
    pal_at = 4 + 1 + 16 + 40
    for i in range(1, 256):
        b, g, r = block[pal_at + i * 4:pal_at + i * 4 + 3]
        r2, g2, b2 = forever_colour(r, g, b)
        block[pal_at + i * 4:pal_at + i * 4 + 3] = bytes((b2, g2, r2))
    return bytes(block)


def icon_image(block):
    """The 32x32 icon as a picture (for the preview)."""
    from PIL import Image
    pal_at = 4 + 1 + 16 + 40
    pal = block[pal_at:pal_at + 1024]
    px = block[pal_at + 1024:pal_at + 1024 + 32 * 32]
    img = Image.new("RGBA", (32, 32))
    img.putdata([(pal[c * 4 + 2], pal[c * 4 + 1], pal[c * 4], 255 if c else 0) for c in px])
    return img.transpose(Image.FLIP_TOP_BOTTOM)


def build_record(template):
    rec = bytearray(template)
    if struct.unpack_from("<I", rec, 0)[0] != TEMPLATE_ID or fbs.strings(rec)[0] not in TEMPLATE_NAMES:
        raise RuntimeError("the Chocobo Whistle record is not where expected")
    struct.pack_into("<I", rec, 0x00, ITEM_ID)
    rec[0x20] = ITEM["charges"]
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


def record(data, item_id, first):
    i = item_id - first
    if i < 0 or (i + 1) * RS > len(data):
        raise RuntimeError("item %d is not in that file" % item_id)
    return bytearray(fbs.rot_dec(data[i * RS:(i + 1) * RS]))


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


def item_ok(g):
    try:
        rec = record(fbs.read(fbs.gpath(g, ITEM_FILE)), ITEM_ID, ITEM_FIRST)
        return fbs.strings(rec)[0] == ITEM["name"] and rec[0x20] == ITEM["charges"]
    except (ValueError, struct.error, RuntimeError, OSError):
        return False


def apply(g, log=print, force=False):
    """Writes the item entry when it is missing or older. Returns a message, or None when already in place."""
    st = load_state()
    if not force and st.get("version") == VERSION and item_ok(g):
        return None
    path = fbs.gpath(g, ITEM_FILE)
    keep_original(g, ITEM_FILE)
    data = bytearray(fbs.read(path))
    cur = record(data, ITEM_ID, ITEM_FIRST)
    if fbs.strings(cur)[0] not in (".", ITEM["name"]):
        raise RuntimeError("item slot %d is used by '%s'" % (ITEM_ID, fbs.strings(cur)[0]))
    rec = build_record(record(fbs.read(fbs.gpath(g, TEMPLATE_FILE)), TEMPLATE_ID, TEMPLATE_FIRST))
    i = ITEM_ID - ITEM_FIRST
    data[i * RS:(i + 1) * RS] = fbs.rot_enc(rec)
    try:
        fbs.write(path, bytes(data))
    except PermissionError:
        raise RuntimeError("the item file is in use: close FINAL FANTASY XI and run this again")
    if not item_ok(g):
        raise RuntimeError("read-back check of the item failed")
    st["version"] = VERSION
    save_state(st)
    return "Forever Whistle: game files updated (item)."


def status(g):
    out = []
    try:
        rec = record(fbs.read(fbs.gpath(g, TEMPLATE_FILE)), TEMPLATE_ID, TEMPLATE_FIRST)
        out.append("template %d: %s" % (TEMPLATE_ID, fbs.strings(rec)[0]))
    except Exception as e:
        out.append("template %d: NOT FOUND (%s)" % (TEMPLATE_ID, e))
    try:
        name = fbs.strings(record(fbs.read(fbs.gpath(g, ITEM_FILE)), ITEM_ID, ITEM_FIRST))[0]
        out.append("item slot %d: '%s' (%s)" % (ITEM_ID, name, "ours" if item_ok(g) else "free" if name == "." else "USED BY ANOTHER ITEM"))
    except Exception as e:
        out.append("item slot %d: unreadable (%s)" % (ITEM_ID, e))
    return out


def restore(g):
    """The item file is shared with the other Forever gifts, so only our record is put back."""
    out = []
    bk = os.path.join(BACKUP, *ITEM_FILE.split("/"))
    if os.path.exists(bk):
        orig = fbs.read(bk); path = fbs.gpath(g, ITEM_FILE); data = bytearray(fbs.read(path))
        i = ITEM_ID - ITEM_FIRST
        data[i * RS:(i + 1) * RS] = orig[i * RS:(i + 1) * RS]
        fbs.write(path, bytes(data)); out.append("item %d blanked" % ITEM_ID)
    if os.path.exists(STATE):
        os.replace(STATE, STATE + ".restored")
    return out


def server_db(log=print):
    """Puts the item's rows (modules/custom/sql/forever_whistle.sql) into the running database now, like dbtool would."""
    with open(os.path.join(KIT, "config.json"), encoding="utf-8-sig") as f:
        cfg = json.load(f)
    sql_path = os.path.join(cfg["server_dir"], "modules", "custom", "sql", "forever_whistle.sql")
    with open(sql_path, encoding="utf-8") as f:
        body = "\n".join(l for l in f.read().splitlines() if not l.strip().startswith("--"))
    import mariadb
    conn = mariadb.connect(host=cfg.get("db_host", "127.0.0.1"), port=int(cfg.get("db_port", 3306)),
                           user=cfg["db_user"], password=cfg["db_pass"], database=cfg["db_name"])
    cur = conn.cursor()
    for stmt in [x.strip() for x in body.split(";") if x.strip()]:
        cur.execute(stmt)
    conn.commit()
    cur.execute("SELECT b.name, u.maxCharges FROM item_basic b JOIN item_usable u ON u.itemid = b.itemid WHERE b.itemid = ?", (ITEM_ID,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise RuntimeError("the rows are not in the database after writing")
    return "Database: %s, %d charges." % row


def preview(g, out_dir):
    from PIL import Image
    os.makedirs(out_dir, exist_ok=True)
    tpl = record(fbs.read(fbs.gpath(g, TEMPLATE_FILE)), TEMPLATE_ID, TEMPLATE_FIRST)
    new = build_record(tpl)
    before, after = icon_image(bytes(tpl[0x280:0x280 + 4 + 0x839])), icon_image(new[0x280:0x280 + 4 + 0x839])
    sheet = Image.new("RGBA", (32 * 8 * 2 + 16, 32 * 8), (40, 40, 46, 255))
    sheet.alpha_composite(before.resize((256, 256), Image.NEAREST), (0, 0))
    sheet.alpha_composite(after.resize((256, 256), Image.NEAREST), (256 + 16, 0))
    sheet.save(os.path.join(out_dir, "icon_preview.png"))
    return os.path.join(out_dir, "icon_preview.png")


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
    elif a.cmd == "apply":
        print(apply(g, force=a.force) or "Forever Whistle: already in place.")
    elif a.cmd == "restore":
        print("\n".join(restore(g)) or "nothing to restore")
    else:
        print(preview(g, os.path.join(KIT, "logs", "forever-whistle")))


if __name__ == "__main__":
    main()
