#!/usr/bin/env python3
"""Dynamis currency on the auction house (the launcher's RULES > Comforts switch "Dynamis currency on the auction house").

(2026-12-08, Torvo) Two things refuse the nine ancient currencies on the auction house, and both carry the same mark,
"no auction" (flag 0x40): the game's own item file, and the server's item table, where Phoenix adds it
(modules/phoenix/sql/pxi_item_basic.sql, with NoDelivery). Their category is Others > Misc. 3, where the auction house
simulator already stocks them at HorizonXI's prices (ah_famous_prices.json). With the switch on this tool clears the
mark on both sides; off puts it back. NoDelivery (no delivery box) stays, as in the era.

  python dyna_ah.py on|off      the game's item file (the launcher does this with its other game-file changes)
  python dyna_ah.py db on|off   the server's item table (house_rules.apply does this before the servers start)
  python dyna_ah.py status      what the game file says now

Only bit 0x40 of these nine items is touched. The game file is changed in the player's own game folder; the original is
kept once in <kit>\\backups\\dyna-ah-dat. An item whose record is not the expected one is left alone.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DAT = os.path.join("ROM", "118", "106.DAT")    # the English item file for ids 0-4095
ITEMS = (1449, 1450, 1451, 1452, 1453, 1454, 1455, 1456, 1457)   # T. Whiteshell ... 10,000 Byne Bill
NO_AUCTION, NO_SALE = 0x40, 0x1000


def _rot_dec(data):
    return bytes(((x >> 5) | (x << 3)) & 0xFF for x in data)


def _rot_enc(data):
    return bytes(((x << 5) | (x >> 3)) & 0xFF for x in data)


def _layout(size):
    """(record size, flags format) of the item file, or None when it is not one."""
    if size and size % 0x1400 == 0:
        return 0x1400, "<I"
    if size and size % 0xC00 == 0:
        return 0xC00, "<H"
    return None


def apply_dat(game, on, backup_dir=None, write=True):
    """Clears (on) or sets (off) NoAuction on the nine currencies. Returns (changed, already right, left alone)."""
    path = os.path.join(game or "", DAT)
    if not os.path.isfile(path):
        return 0, 0, 0
    layout = _layout(os.path.getsize(path))
    if layout is None:
        return 0, 0, len(ITEMS)
    size, fmt = layout
    with open(path, "rb") as handle:
        data = bytearray(handle.read())
    changed = right = skipped = 0
    for item in ITEMS:
        start = item * size
        if start + size > len(data):
            skipped += 1
            continue
        head = bytearray(_rot_dec(data[start:start + 16]))
        flags = struct.unpack_from(fmt, head, 4)[0]
        if struct.unpack_from("<I", head, 0)[0] != item or not flags & NO_SALE:
            skipped += 1      # another item, or not the currency we know (it always carries NoSale)
            continue
        want = flags & ~NO_AUCTION if on else flags | NO_AUCTION
        if want == flags:
            right += 1
            continue
        struct.pack_into(fmt, head, 4, want)
        data[start:start + 16] = _rot_enc(head)
        changed += 1
    if changed and write:
        if backup_dir:
            keep = os.path.join(backup_dir, DAT.replace(os.sep, "_") + ".original")
            if not os.path.exists(keep):
                os.makedirs(backup_dir, exist_ok=True)
                with open(path, "rb") as source, open(keep, "wb") as target:
                    target.write(source.read())
        tmp = path + ".dyna-tmp"
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    return changed, right, skipped


def apply_db(conn, on):
    """Clears (on) or sets (off) NoAuction on the nine currencies in item_basic. Returns how many rows changed."""
    cur = conn.cursor()
    marks = ",".join("?" * len(ITEMS))
    if on:
        cur.execute(f"UPDATE item_basic SET flags = flags & ~{NO_AUCTION} WHERE itemid IN ({marks}) AND flags & {NO_AUCTION}", ITEMS)
    else:
        cur.execute(f"UPDATE item_basic SET flags = flags | {NO_AUCTION} WHERE itemid IN ({marks}) AND NOT flags & {NO_AUCTION}", ITEMS)
    changed = cur.rowcount
    conn.commit()
    cur.close()
    return changed


def main(argv):
    mode = argv[1] if len(argv) > 1 else "status"
    with open(os.path.join(HERE, "config.json"), encoding="utf-8-sig") as handle:
        game = json.load(handle).get("ffxi_client_dir", "")
    if mode == "db" and len(argv) > 2 and argv[2] in ("on", "off"):
        import house_rules
        cfg = house_rules.load_config(HERE)
        conn = house_rules.connect(cfg)
        try:
            changed = apply_db(conn, argv[2] == "on")
        finally:
            conn.close()
        print(f"dynamis currency: {changed} item(s) changed in the server's item table")
        return 0
    if mode in ("on", "off"):
        changed, right, skipped = apply_dat(game, mode == "on", os.path.join(HERE, "backups", "dyna-ah-dat"))
        state = "can go on the auction house" if mode == "on" else "stay off the auction house (the era)"
        print(f"dynamis currency: {changed} changed, {right} already right, {skipped} left alone in the game file (they {state})")
    elif mode == "status":
        on = apply_dat(game, True, write=False)
        print(f"Game file: {on[1]} of {len(ITEMS)} currencies can go on the auction house, {on[0]} cannot, {on[2]} unexpected.")
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
