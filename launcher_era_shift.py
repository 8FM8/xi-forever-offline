"""Era event files and the November 2026 NPC renumbering (XI: Forever Offline, 2026-11-28).

The November 2026 game update moved the NPC numbers of five areas down by one (Lower Jeuno, Northern San d'Oria, Qufim
Island, West Ronfaure, Windurst Walls), and Phoenix moved the server's numbers with it (server commit 9cbad2c446c). The
era DAT pack (Phoenix's Era-DATs, last changed 2026-11-02) replaces those areas' event files and still has the old
numbers. The game finds an NPC's window by its number, so from the shift point on, an NPC opened the window of its
neighbour, or none: the Survival Guide in Northern San d'Oria could not open, the Ancestry Moogle in Windurst Walls
locked the game.

This renumbers the era event files the same way the server was renumbered (era_npc_shift.json: old -> new number per
area). Each entry starts with its NPC number; only those 4 bytes change, so nothing in the file moves and the size
stays the same. A file is changed only when its list of NPC numbers is exactly the era pack's (the shift is then
known to be missing); one already shifted, or from another version, is left alone. Run on the game folder and on the
kit's own Era-DATs copy (so the PLAY check that puts era files back finds them equal).

No GUI code. python launcher_era_shift.py <game folder> [<another folder> ...]   (prints what it did)
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# (2026-11-29, Decimation's launcher log: "No such file or directory: ...\_MEI...\era_npc_shift.json") in the packaged
# launcher this module runs from the exe's temporary folder; the table sits in the kit, next to the exe
if getattr(sys, "frozen", False):
    HERE = os.path.dirname(sys.executable)
DATA = os.path.join(HERE, "era_npc_shift.json")


def _entries(data):
    """[(start, size)] of an event file's entries, or None when it is not one."""
    if len(data) < 8:
        return None
    count = struct.unpack_from("<I", data, 0)[0]
    if count == 0 or count > 5000 or 4 + 4 * count > len(data):
        return None
    sizes = struct.unpack_from("<%dI" % count, data, 4)
    if 4 + 4 * count + sum(sizes) != len(data):
        return None
    out, off = [], 4 + 4 * count
    for size in sizes:
        out.append((off, size))
        off += size
    return out


def _ids_hash(ids):
    return hashlib.sha256(",".join(str(i) for i in ids).encode()).hexdigest()


def load(path=DATA):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def fix_folder(folder, data=None, log=print):
    """Shifts the era event files under `folder` (a game folder or an Era-DATs copy). Returns how many it changed."""
    data = data or load()
    changed = 0
    for rel, info in data.get("files", {}).items():
        path = os.path.join(folder, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as handle:
            raw = handle.read()
        entries = _entries(raw)
        if entries is None:
            continue
        ids = [struct.unpack_from("<I", raw, start)[0] if size >= 4 else None for start, size in entries]
        state = _ids_hash(ids)
        if state == info.get("fixed_ids"):
            continue                                   # already renumbered
        if state != info.get("era_ids"):
            log(f"Era NPC numbers: {rel} is not the era pack's version this fix knows; left as it is.")
            continue
        mapping = {int(old): int(new) for old, new in info["ids"]}
        out = bytearray(raw)
        for (start, size), npc in zip(entries, ids):
            if npc in mapping:
                struct.pack_into("<I", out, start, mapping[npc])
        check = [struct.unpack_from("<I", out, start)[0] if size >= 4 else None for start, size in entries]
        if _ids_hash(check) != info.get("fixed_ids") or len(set(check)) != len(check):
            log(f"Era NPC numbers: {rel} did not come out as expected; left as it is.")
            continue
        tmp = path + ".shift-tmp"
        with open(tmp, "wb") as handle:
            handle.write(out)
        os.replace(tmp, path)
        changed += 1
        log(f"Era NPC numbers: {info.get('zone', rel)} matched to the November game update ({rel}).")
    return changed


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    total = 0
    for folder in argv[1:]:
        total += fix_folder(folder)
    print(f"{total} file(s) changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
