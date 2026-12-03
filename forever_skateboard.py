"""Skateboard mount (XI: Forever Offline, 2026-12-03, the user: the ChatGPT prototype, "impliment this").

A new mount, never a replacement: the game's mount 50 (the server's mount 51), key item 3122 "Skateboard companion",
model file id 0x19163. Mounts 39-62 are free in the game and need no change to FFXiMain.dll.

The board is our own model (mesh, texture, motions, the 'olie' ollie routine). Its skeleton and rider attach points
are the Levitus's, the one retail mount whose rider stands on a deck, taken from the player's OWN Levitus file
(ROM\\360\\11.DAT) when this runs: the kit ships only our parts (mounts\\skateboard\\parts.bin) and the recipe that
joins them, and the finished file is checked against a known hash before it is written. The recipe also changes a few
bytes of the Levitus's parts: the rider pose (plain standing -> the split stance every race has, 2026-12-03 Hurami:
"the player pose seems really out of place") and two spare joints, moved onto the axles so the wheels turn.

What it changes in the FINAL FANTASY XI folder (each original kept once in backups\\forever-skateboard):
  * ROM\\508\\60.DAT                the board's model (a new file in the kit's own folder)
  * VTABLE.DAT / FTABLE.DAT         file id 0x19163 -> that file (three bytes)
  * mount names and help, EN + JP   the tables grow from 39 to 51 rows (rows 39-49 empty, never shown: the menu lists
                                    owned mounts only), row 50 = Skateboard
  * key item text, EN + JP          one row for 3122, placed inside Key Items > Mounts (before its "-Mounts" row)
'restore' takes exactly these out again and leaves anything else in those files alone.

A SURPRISE (2026-12-03, the user: "i want it to be a suprise so we wont mention it in the notes"): found on Ventures
(the server's modules/custom/lua/skateboard.lua), in no patch note. So the launcher's step says nothing when it goes
in, and what a player can be shown when it cannot (the Problem lines below) does not name it.

The launcher runs 'apply' at every PLAY (launcher_client.apply_all, step "Mount files"): the English key item file is
one of the Era-DATs, and the era check at PLAY puts the era file back when it finds it changed between two PLAYs, so
a row added by hand was gone at the next PLAY (2026-12-03). As a step it is written after that check, like the
Crystal Boy's key items, and stays.

Server side: data/enums (skateboard: 51, skateboard_companion: 3122), packets/c2s/0x01a_action.cpp and
modules/custom/lua/skateboard.lua.

    python forever_skateboard.py status | check | apply | restore [--game DIR]
"""
import argparse, hashlib, json, os, shutil, struct, sys
from pathlib import Path

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)

MOUNT_ID = 50
KEY_ITEM = 3072 + MOUNT_ID
FILE_ID = 0x19131 + MOUNT_ID
DONOR_ID = 0x19131 + 23                       # the Levitus
SLOT = 60                                     # ROM\508\60.DAT (0-41 are the kit's other models)
MODEL_REL = "ROM/508/%d.DAT" % SLOT
PHYSICAL = 508 * 128 + SLOT
PAY = os.path.join(KIT, "mounts", "skateboard")
BACKUP = os.path.join(KIT, "backups", "forever-skateboard")
STATE = os.path.join(BACKUP, "state.json")
GAME_GUESSES = [r"C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI",
                r"C:\Program Files\PlayOnline\SquareEnix\FINAL FANTASY XI",
                os.path.expanduser("~/mnt/FINAL FANTASY XI")]

# file ids of the text tables (the game finds them through its file table, so do we)
NAME_ID = {"en": 0x0D981, "jp": 0x0D909}
HELP_ID = {"en": 0x0D982, "jp": 0x0D90A}
KEYITEM_ID = {"en": 0x0D999, "jp": 0x0D921}
RETAIL_MOUNTS = 39
FIRST_COMPANION = 3072

NAME = {"en": "Skateboard", "jp": "スケートボード"}
HELP = {"en": "Calls forth a skateboard.", "jp": "スケートボードを呼び出す。"}
# key item rows: English has name, plural, description in slots 4, 5, 6; Japanese has name, description in 1, 2
KEYITEM_TEXT = {
    "en": {4: "♪Skateboard companion", 5: "♪Skateboard companions",
           6: "\nA register permitting the bearer to ride a skateboard."},
    "jp": {1: "♪スケートボード", 2: "\nスケートボードを呼び出すことができる\nアストラルノート。"},
}
INVERT = bytes(b ^ 0xFF for b in range(256))


class Problem(Exception):
    pass


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    with open(p, "rb") as f:
        return f.read()


def game_dir(arg=None):
    for g in ([arg] if arg else []) + GAME_GUESSES:
        if g and os.path.exists(os.path.join(g, "FTABLE.DAT")):
            return g
    raise Problem("FINAL FANTASY XI folder not found")


def gpath(g, rel):
    return os.path.join(g, *rel.split("/"))


# ----------------------------------------------------------------------------- the game's file table
def volumes(g):
    """{volume number: (VTABLE bytes, FTABLE bytes)}; volume 1 is the game folder itself."""
    out = {1: (read(os.path.join(g, "VTABLE.DAT")), read(os.path.join(g, "FTABLE.DAT")))}
    for n in range(2, 10):
        vt = os.path.join(g, "ROM%d" % n, "VTABLE%d.DAT" % n)
        if os.path.exists(vt):
            out[n] = (read(vt), read(os.path.join(g, "ROM%d" % n, "FTABLE%d.DAT" % n)))
    for n, (v, f) in out.items():
        if len(f) != 2 * len(v):
            raise Problem("the file tables of volume %d do not match each other" % n)
    return out


def resolve(vols, fid):
    """The files a file id points to (one for a healthy id), as 'ROM/351/84.DAT'."""
    found = []
    for n, (v, f) in vols.items():
        if fid < len(v) and v[fid] == n:
            x = struct.unpack_from("<H", f, 2 * fid)[0]
            found.append(("ROM" if n == 1 else "ROM%d" % n) + "/%d/%d.DAT" % (x >> 7, x & 127))
    return found


def one(vols, fid, what):
    found = resolve(vols, fid)
    if len(found) != 1:
        raise Problem("%s: file id %#x points to %s" % (what, fid, found or "nothing"))
    return found[0]


# ----------------------------------------------------------------------------- the model
def sections(data):
    """[(name, type, start, size)] of a model file: 16-byte headers, the size in 16-byte units."""
    out, pos = [], 0
    while pos + 16 <= len(data):
        meta = struct.unpack_from("<I", data, pos + 4)[0]
        size = ((meta >> 7) & 0x7FFFF) * 16
        if size < 16 or pos + size > len(data):
            raise Problem("the Levitus file does not read as a model (at %d)" % pos)
        out.append((data[pos:pos + 4].rstrip(b"\x00 ").decode("ascii", "replace"), meta & 0x7F, pos, size))
        pos += size
    if pos != len(data):
        raise Problem("the Levitus file has loose bytes at its end")
    return out


def load_recipe():
    with open(os.path.join(PAY, "recipe.json"), encoding="utf-8") as f:
        recipe = json.load(f)
    parts = read(os.path.join(PAY, "parts.bin"))
    if sha(parts) != recipe["parts"]["sha256"]:
        raise Problem("the kit's mount parts are damaged (parts.bin)")
    return recipe, parts


def build_model(donor):
    """Our parts and the player's own Levitus parts joined by the recipe; the result must be the known file."""
    recipe, parts = load_recipe()
    have = {}
    for name, kind, start, size in sections(donor):
        have.setdefault((name, kind), donor[start:start + size])
    out = bytearray()
    for row in recipe["sections"]:
        if row["from"] == "donor":
            blob = have.get((row["name"], row["type"]))
            if blob is None or sha(blob) != row["sha256"]:
                raise Problem("your Levitus mount file is not the expected one (part '%s'); nothing was written"
                              % row["name"])
            if row.get("patch"):                         # a few bytes of the player's own part change (see the top)
                blob = bytearray(blob)
                for offset, new in row["patch"]:
                    new = bytes.fromhex(new)
                    blob[offset:offset + len(new)] = new
                blob = bytes(blob)
                if sha(blob) != row["patched_sha256"]:
                    raise Problem("the kit's mount recipe is damaged (part '%s')" % row["name"])
        else:
            blob = parts[row["offset"]:row["offset"] + row["size"]]
            if sha(blob) != row["sha256"]:
                raise Problem("the kit's mount parts are damaged (part '%s')" % row["name"])
        out += blob
    if sha(out) != recipe["result"]["sha256"]:
        raise Problem("the finished mount model is not the expected file; nothing was written")
    return bytes(out)


# ----------------------------------------------------------------------------- the game's text tables (d_msg, rows of one size)
def table_read(data, what):
    if data[:5] != b"d_msg":
        raise Problem("%s is not a text table" % what)
    flip = struct.unpack_from("<H", data, 0x0A)[0]
    _, size, head, meta, stride, body_size, rows, _ = struct.unpack_from("<8I", data, 0x10)
    if flip not in (0, 1) or head != 0x40 or meta != 0 or stride == 0 or size != len(data) or \
            body_size != rows * stride or size != head + body_size:
        raise Problem("%s has a layout this installer does not know" % what)
    body = data[head:]
    if flip:
        body = body.translate(INVERT)
    return {"head": data[:head], "flip": flip, "stride": stride,
            "rows": [body[i * stride:(i + 1) * stride] for i in range(rows)]}


def table_write(t):
    body = b"".join(t["rows"])
    if any(len(r) != t["stride"] for r in t["rows"]):
        raise Problem("a table row has the wrong size")
    head = bytearray(t["head"])
    struct.pack_into("<I", head, 0x14, len(head) + len(body))
    struct.pack_into("<I", head, 0x24, len(body))
    struct.pack_into("<I", head, 0x28, len(t["rows"]))
    return bytes(head) + (body.translate(INVERT) if t["flip"] else body)


def row_parts(row):
    """A row's slots: [flag, marker, raw bytes]. A text slot is marker 1, 24 bytes, then the text; others are 4 bytes."""
    count = struct.unpack_from("<I", row, 0)[0]
    if 4 + 8 * count > len(row):
        raise Problem("a table row does not read")
    out = []
    for i in range(count):
        off, flag = struct.unpack_from("<II", row, 4 + 8 * i)
        marker = struct.unpack_from("<I", row, off)[0]
        if marker == 1:
            text_at = off + 28
            end = row.index(b"\x00", text_at)
            length = (28 + end - text_at + 1 + 3) & ~3
        else:
            length = 4
        out.append([flag, marker, bytes(row[off:off + length])])
    return out


def row_build(parts, stride):
    out = bytearray(struct.pack("<I", len(parts)))
    at = 4 + 8 * len(parts)
    for flag, _, raw in parts:
        out += struct.pack("<II", at, flag)
        at += len(raw)
    for _, _, raw in parts:
        out += raw
    if len(out) > stride:
        raise Problem("the text is too long for its table row")
    return bytes(out) + b"\x00" * (stride - len(out))


def row_marker(row):
    count = struct.unpack_from("<I", row, 0)[0]
    if count == 0:
        return None
    return struct.unpack_from("<I", row, struct.unpack_from("<I", row, 4)[0])[0]


def row_text(row, slot):
    parts = row_parts(row)
    if slot >= len(parts) or parts[slot][1] != 1:
        return ""
    raw = parts[slot][2][28:]
    return raw[:raw.index(b"\x00")].decode("cp932", "replace")


def with_text(row, texts, marker=None):
    """The row with these slots' text replaced (and slot 0's number, for a key item row); the rest as it was."""
    parts = row_parts(row)
    if marker is not None:
        parts[0][1], parts[0][2] = marker, struct.pack("<I", marker) + parts[0][2][4:]
    for slot, text in texts.items():
        if slot >= len(parts) or parts[slot][1] != 1:
            raise Problem("a table row is not laid out as expected")
        body = text.encode("cp932") + b"\x00"
        parts[slot][2] = parts[slot][2][:28] + body + b"\x00" * (-len(body) % 4)
    return row_build(parts, len(row))


def list_row(t, text, template):
    """Our row for a mount name / help table: a retail row's layout with our text."""
    return with_text(t["rows"][template], {0: text})


def list_apply(t, text, template):
    row = list_row(t, text, template)
    rows = list(t["rows"])
    if len(rows) < RETAIL_MOUNTS:
        raise Problem("a mount table is shorter than the game's own 39 mounts")
    while len(rows) < MOUNT_ID:
        rows.append(b"\x00" * t["stride"])           # an empty row: no slots
    if len(rows) == MOUNT_ID:
        rows.append(row)
    elif rows[MOUNT_ID] == row:
        return None
    elif rows[MOUNT_ID].strip(b"\x00") and row_text(rows[MOUNT_ID], 0) not in ("", text):
        raise Problem("mount 50 already has another name in the game files: %r" % row_text(rows[MOUNT_ID], 0))
    else:
        rows[MOUNT_ID] = row
    return dict(t, rows=rows)


def list_restore(t, text, template):
    rows = list(t["rows"])
    if len(rows) <= MOUNT_ID or rows[MOUNT_ID] != list_row(t, text, template):
        return None
    rows[MOUNT_ID] = b"\x00" * t["stride"]
    while len(rows) > RETAIL_MOUNTS and not rows[-1].strip(b"\x00"):
        rows.pop()
    return dict(t, rows=rows)


def keyitem_row(t, lang):
    for row in t["rows"]:
        if row_marker(row) == FIRST_COMPANION:
            return with_text(row, KEYITEM_TEXT[lang], marker=KEY_ITEM)
    raise Problem("the key item table has no Chocobo companion row")


def keyitem_apply(t, lang):
    ours = keyitem_row(t, lang)
    rows = list(t["rows"])
    markers = [row_marker(r) for r in rows]
    start = markers.index(FIRST_COMPANION)
    try:
        end = markers.index(0, start + 1)             # the "-Mounts" row closes the category
    except ValueError:
        raise Problem("the key item table has no Mounts category row")
    where = next((i for i in range(start, end) if markers[i] is not None and markers[i] > KEY_ITEM), end)
    if KEY_ITEM in markers:
        at = markers.index(KEY_ITEM)
        if rows[at] == ours and start <= at < end and markers.count(KEY_ITEM) == 1:
            return None
        rows = [r for r, mk in zip(rows, markers) if mk != KEY_ITEM]
        where -= sum(1 for i, mk in enumerate(markers) if mk == KEY_ITEM and i < where)
    rows.insert(where, ours)
    return dict(t, rows=rows)


def keyitem_restore(t, lang):
    ours = keyitem_row(t, lang)
    rows = [r for r in t["rows"] if not (row_marker(r) == KEY_ITEM and r == ours)]
    return dict(t, rows=rows) if len(rows) != len(t["rows"]) else None


# ----------------------------------------------------------------------------- plan, apply, restore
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


def keep_original(g, rel):
    """Copies the game file to the backup once (the file as it was before the skateboard first touched it)."""
    bk = os.path.join(BACKUP, *rel.split("/"))
    if not os.path.exists(bk):
        os.makedirs(os.path.dirname(bk), exist_ok=True)
        shutil.copy2(gpath(g, rel), bk)


def text_tables(vols):
    """[(what, file, table kind, language)] for the six text tables."""
    out = []
    for lang in ("en", "jp"):
        out.append(("mount names (%s)" % lang, one(vols, NAME_ID[lang], "mount names"), "name", lang))
        out.append(("mount help (%s)" % lang, one(vols, HELP_ID[lang], "mount help"), "help", lang))
        out.append(("key item text (%s)" % lang, one(vols, KEYITEM_ID[lang], "key item text"), "keyitem", lang))
    return out


def table_change(kind, lang, t, undo=False):
    if kind == "name":
        return (list_restore if undo else list_apply)(t, NAME[lang], 1)      # row 1 (Raptor): the usual mount icon
    if kind == "help":
        return (list_restore if undo else list_apply)(t, HELP[lang], 0)
    return (keyitem_restore if undo else keyitem_apply)(t, lang)


def plan(g, undo=False):
    """Every write as (kind, rel, new bytes or None, sha of the file now or None); nothing is written here."""
    vols = volumes(g)
    vt, ft = vols[1]
    if FILE_ID >= len(vt):
        raise Problem("this game version has no room for mount %d in its file table" % MOUNT_ID)
    for n, (v, _) in vols.items():
        if n != 1 and FILE_ID < len(v) and v[FILE_ID] != 0:
            raise Problem("another add-on's volume (ROM%d) already owns mount %d's model" % (n, MOUNT_ID))
    mapped = struct.unpack_from("<H", ft, 2 * FILE_ID)[0]
    ours_mapped = vt[FILE_ID] == 1 and mapped == PHYSICAL
    if vt[FILE_ID] != 0 and not ours_mapped:
        raise Problem("mount %d already has a model in the game files (%s); nothing was installed"
                      % (MOUNT_ID, resolve(vols, FILE_ID)))
    for fid, layer in enumerate(vt):
        if layer == 1 and fid != FILE_ID and struct.unpack_from("<H", ft, 2 * fid)[0] == PHYSICAL:
            raise Problem("file id %#x already uses %s" % (fid, MODEL_REL))

    ops = []
    model_path = gpath(g, MODEL_REL)
    st = load_state()
    if undo:
        if os.path.exists(model_path):
            cur = read(model_path)
            if sha(cur) in (st.get("model"), load_recipe()[0]["result"]["sha256"]):
                ops.append(("remove", MODEL_REL, None, sha(cur)))
    else:
        model = build_model(read(gpath(g, one(vols, DONOR_ID, "the Levitus mount"))))
        if os.path.exists(model_path):
            cur = read(model_path)
            if sha(cur) != sha(model):
                if sha(cur) != st.get("model"):
                    raise Problem("another file is already at %s" % MODEL_REL)
                ops.append(("replace", MODEL_REL, model, sha(cur)))
        else:
            ops.append(("create", MODEL_REL, model, None))

    for what, rel, kind, lang in text_tables(vols):
        data = read(gpath(g, rel))
        t = table_read(data, what)
        if table_write(t) != data:
            raise Problem("%s does not read back the same; nothing was written" % what)
        new = table_change(kind, lang, t, undo)
        if new is not None:
            out = table_write(new)
            back = table_read(out, what)                 # what we are about to write must read back as intended
            if back["rows"] != new["rows"]:
                raise Problem("%s would not be written correctly; nothing was written" % what)
            ops.append(("replace", rel, out, sha(data)))

    before = st.get("file_id_before") or [0, 0]          # what the id held before us (nothing, in the game's own files)
    want_v, want_f = (before[0], before[1]) if undo else (1, PHYSICAL)
    if undo and not ours_mapped:
        want_v, want_f = vt[FILE_ID], mapped
    if mapped != want_f:
        new_ft = bytearray(ft)
        struct.pack_into("<H", new_ft, 2 * FILE_ID, want_f)
        ops.append(("replace", "FTABLE.DAT", bytes(new_ft), sha(ft)))
    if vt[FILE_ID] != want_v:
        new_vt = bytearray(vt)
        new_vt[FILE_ID] = want_v
        ops.append(("replace", "VTABLE.DAT", bytes(new_vt), sha(vt)))
    if undo:                                             # the mount stops pointing at the file before the file goes
        ops.sort(key=lambda op: 0 if op[1] in ("VTABLE.DAT", "FTABLE.DAT") else 1 if op[0] != "remove" else 2)
    return ops


def run(g, undo=False, log=print):
    from weapons.client_items import atomic, writer_lock
    if not plan(g, undo):                                # nothing to do (every PLAY but the first): no lock, no write
        return []
    try:
        with writer_lock(Path(g)):
            ops = plan(g, undo)
            st = load_state()
            if not undo and "file_id_before" not in st:
                vt, ft = volumes(g)[1]
                if not (vt[FILE_ID] == 1 and struct.unpack_from("<H", ft, 2 * FILE_ID)[0] == PHYSICAL):
                    st["file_id_before"] = [vt[FILE_ID], struct.unpack_from("<H", ft, 2 * FILE_ID)[0]]
            for kind, rel, data, before in ops:
                path = Path(gpath(g, rel))
                if kind == "remove":
                    if sha(read(path)) != before:
                        raise Problem("%s changed while working; stopped" % rel)
                    os.remove(path)
                    st.pop("model", None)
                    continue
                if kind == "replace":
                    if not undo and rel != MODEL_REL:
                        keep_original(g, rel)
                    atomic(path, data, before)
                else:
                    atomic(path, data, None)
                if rel == MODEL_REL:
                    st["model"] = sha(data)
                log(("restored " if undo else "updated ") + rel)
            st["installed"] = not undo
            if ops:
                save_state(st)
            return [op[1] for op in ops]
    except PermissionError as exc:
        raise Problem("Windows did not allow writing to the game folder (%s). Run this from an administrator "
                      "PowerShell, with the game closed." % exc)
    except ValueError as exc:                            # weapons.client_items: a file changed or appeared meanwhile
        raise Problem(str(exc))


def apply(g, log=print, force=False):
    changed = run(g, False, log)
    if changed:
        return "Skateboard: updated %s." % ", ".join(changed)


def restore(g):
    return ["restored " + rel for rel in run(g, True, lambda *_: None)]


def status(g):
    out = []
    vols = volumes(g)
    vt, ft = vols[1]
    mapped = struct.unpack_from("<H", ft, 2 * FILE_ID)[0] if FILE_ID < len(vt) else None
    path = gpath(g, MODEL_REL)
    try:
        want = load_recipe()[0]["result"]["sha256"]
    except (OSError, Problem) as exc:
        want = None
        out.append("kit parts          %s" % exc)
    if os.path.exists(path):
        cur = sha(read(path))
        out.append("model   %-12s %s" % (MODEL_REL, "ours" if cur == want else
                                         "ours, an older build (run apply)" if cur == load_state().get("model") else "NOT ours"))
    else:
        out.append("model   %-12s not installed" % MODEL_REL)
    out.append("file id %#x     %s" % (FILE_ID, "ours" if FILE_ID < len(vt) and vt[FILE_ID] == 1 and mapped == PHYSICAL
                                        else "free" if FILE_ID < len(vt) and vt[FILE_ID] == 0 else "used by something else"))
    for what, rel, kind, lang in text_tables(vols):
        t = table_read(read(gpath(g, rel)), what)
        if kind == "keyitem":
            rows = [r for r in t["rows"] if row_marker(r) == KEY_ITEM]
            text = row_text(rows[0], 4 if lang == "en" else 1) if rows else None
        else:
            text = row_text(t["rows"][MOUNT_ID], 0) if len(t["rows"]) > MOUNT_ID and t["rows"][MOUNT_ID].strip(b"\x00") else None
        out.append("%-22s %-16s %s" % (what, rel, text if text else "not installed"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "check", "apply", "restore"])
    ap.add_argument("--game")
    a = ap.parse_args()
    try:
        g = game_dir(a.game)
        if a.cmd == "status":
            print("\n".join(status(g)))
        elif a.cmd == "check":
            ops = plan(g)
            print("\n".join("would %s %s" % (kind, rel) for kind, rel, _, _ in ops) or "Skateboard: already in place.")
        elif a.cmd == "apply":
            print(apply(g) or "Skateboard: already in place.")
        else:
            print("\n".join(restore(g)) or "nothing to restore")
    except Problem as exc:
        print("Skateboard: %s" % exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
