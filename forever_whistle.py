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
import argparse, colorsys, json, os, struct, sys

import forever_gear_records as gear

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import forever_beta_shirt as fbs                     # shared: game files, item record helpers

ITEM_ID, TEMPLATE_ID, TEMPLATE_NAMES = 23875, 15533, ("Chocobo Whistle",)
TEMPLATE_FILE, TEMPLATE_FIRST = "ROM/118/109.DAT", 10240   # the English armor file (holds 15533)
ITEM_FILE, ITEM_FIRST, RS = "ROM/286/73.DAT", 23040, 0x1400
BACKUP = os.path.join(KIT, "backups", "forever-whistle")

ITEM = {
    "name": "Forever Whistle", "log": "Forever Whistle", "plural": "Forever Whistles",
    "desc": "Enchantment: Call mount\nA gift for the XI: Forever Offline beta.\nRecharge at a chocobo stable.",
    "charges": 15,
}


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
    struct.pack_into("<H", rec, 0x10, 1)   # beta whistle is available at level 1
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


def expected_record(g):
    raw = gear.read_slot(fbs.gpath(g, TEMPLATE_FILE), TEMPLATE_ID, TEMPLATE_FIRST)
    return build_record(raw.translate(gear.DEC))


def apply(g, log=print, force=False):
    changed = gear.ensure_records(g, ITEM_ID, ITEM["name"], BACKUP, expected_record(g))
    if changed:
        return f"Forever Whistle: updated {', '.join(changed)}."


def status(g):
    return gear.status(g, ITEM_ID, expected_record(g))


def restore(g):
    return gear.ensure_records(g, ITEM_ID, ITEM["name"], BACKUP, restore=True)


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
