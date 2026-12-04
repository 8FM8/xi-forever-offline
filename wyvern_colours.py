"""XI: Forever Offline (2026-11-30, the user; Harley's suggestion): eight wyvern colours, one per weather.

The Dragoon's wyvern is NPC model 24 (ROM/97/74.DAT: its mesh, motions and one texture, "tim minidra"). Water keeps
that blue. The seven other colours are copies of that file, each with its texture repainted
(client-patches/wyvern_colours.json, made by art-src/scripts/wyvern_colours_art.py), put into model slots of Seekers of
Adoulin monsters the era game never shows. The server picks the slot when a wyvern appears (petutils.cpp,
modules/custom/lua/wyvern_looks.lua); the slots below must match its list.

Runs at every PLAY (launcher_client.apply_all, step "Wyvern colours"). The first time, each slot's own file is kept in
backups/wyvern-colours/ ; restore() puts them back. Nothing is written when a file already holds its colour.
"""
import base64
import hashlib
import json
import os
import struct
import zlib

SOURCE = ("ROM", "97", "74.DAT")
NAME = b"tim     minidra "
# element -> NPC model slot (the server's WYVERN_COLOUR_MODELS in petutils.cpp must match)
SLOTS = {"fire": 2516, "ice": 2517, "wind": 2521, "earth": 2526, "thunder": 2546, "light": 2547, "dark": 2556}


def model_file_id(model):
    """NPC model number -> the game's file number: 1300 + n below 1500, 51795 + (n - 1500) from 1500 on."""
    return 1300 + model if model < 1500 else 51795 + (model - 1500)


def file_path(game, file_id):
    """("ROM9", "0", "44.DAT") for a file number, read from VTABLE/FTABLE (ROM, then ROM2-ROM9); None if not there."""
    tables = [(1, os.path.join(game, "VTABLE.DAT"), os.path.join(game, "FTABLE.DAT"))]
    tables += [(n, os.path.join(game, "ROM%d" % n, "VTABLE%d.DAT" % n), os.path.join(game, "ROM%d" % n, "FTABLE%d.DAT" % n))
               for n in range(2, 10)]
    for n, vt, ft in tables:
        try:
            with open(vt, "rb") as handle:
                handle.seek(file_id)
                b = handle.read(1)
            if not b or b[0] != n:
                continue
            with open(ft, "rb") as handle:
                handle.seek(2 * file_id)
                raw = handle.read(2)
            if len(raw) < 2:
                continue
            x = struct.unpack("<H", raw)[0]
            return ("ROM" if n == 1 else "ROM%d" % n, str(x >> 7), "%d.DAT" % (x & 127))
        except OSError:
            continue
    return None


def _texture(data):
    at = 0
    while at + 16 <= len(data):
        packed = int.from_bytes(data[at + 4:at + 8], "little")
        block = ((packed >> 7) & 0x7FFFF) * 16
        if block <= 0 or at + block > len(data):
            return None
        if packed & 0x7F == 0x20 and bytes(data[at + 17:at + 33]) == NAME:
            width, height = struct.unpack_from("<ii", data, at + 37)
            if data[at + 16] == 0xA1 and bytes(data[at + 73:at + 77]) == b"3TXD" and at + 85 + width * height <= at + block:
                return at + 85, width, height
            return None
        at += block
    return None


def _patch(kit):
    with open(os.path.join(kit, "client-patches", "wyvern_colours.json"), encoding="utf-8") as handle:
        return json.load(handle)


def _keep(kit, parts):
    return os.path.join(kit, "backups", "wyvern-colours", "-".join(parts) + ".original")


def model_files(kit, game):
    """The slot files as "ROM9/0/44.DAT" paths (texture packs must not carry their own copies of these)."""
    out = {}
    for element, model in SLOTS.items():
        parts = file_path(game, model_file_id(model))
        if parts:
            out[element] = "/".join(parts)
    return out


def apply(kit, game, log=print):
    patch = _patch(kit)
    # (2026-12-03: every player on the November 2026 game got "not laid out as expected", the dev PC's October game
    # did not) the wyvern is model 24 wherever the game's file tables put it now; ROM/97/74.DAT is only the fallback
    parts = file_path(game, model_file_id(24)) or SOURCE
    src = os.path.join(game, *parts)
    if not os.path.exists(src):
        return "Wyvern colours: the game's wyvern file is missing; wyverns keep their blue."
    with open(src, "rb") as handle:
        source = handle.read()
    found = _texture(source)
    if found is None or [found[1], found[2]] != list(patch["size"]):
        why = ("no wyvern texture in %s" % "/".join(parts)) if found is None else \
            ("its texture is %dx%d, not %dx%d" % (found[1], found[2], patch["size"][0], patch["size"][1]))
        return "Wyvern colours: the game's wyvern file is not laid out as expected (%s); wyverns keep their blue." % why
    start, n = found[0], found[1] * found[2]
    written, problems = [], []
    for element, model in SLOTS.items():
        entry = patch["colours"].get(element)
        if not entry or int(entry["model"]) != model:
            problems.append("%s: not in the patch" % element)
            continue
        blocks = zlib.decompress(base64.b64decode(entry["dxt3"]))
        if len(blocks) != n or hashlib.md5(blocks).hexdigest() != entry["md5"]:
            problems.append("%s: damaged patch" % element)
            continue
        parts = file_path(game, model_file_id(model))
        if parts is None:
            problems.append("%s: model slot %d not in this game" % (element, model))
            continue
        target = os.path.join(game, *parts)
        want = source[:start] + blocks + source[start + n:]
        try:
            with open(target, "rb") as handle:
                have = handle.read()
        except OSError:
            have = None
        if have == want:
            continue
        keep = _keep(kit, parts)
        if have is not None and not os.path.exists(keep) and _texture(have) is None:
            os.makedirs(os.path.dirname(keep), exist_ok=True)       # the slot's own file, once (not an older colour)
            with open(keep, "wb") as handle:
                handle.write(have)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + ".wc-tmp"
        with open(tmp, "wb") as handle:
            handle.write(want)
        os.replace(tmp, target)
        with open(target, "rb") as handle:
            if handle.read() != want:
                problems.append("%s: did not read back as written" % element)
                continue
        written.append(element)
    if problems:
        return "Wyvern colours: " + "; ".join(problems) + (" (put in: %s)" % ", ".join(written) if written else "")
    if written:
        return "Wyvern colours: %s are in the game (%d of 7)." % (", ".join(written), len(written))
    return None


ORDER = ("fire", "ice", "wind", "earth", "thunder", "light", "dark")   # the server's colour numbers 1-7


def ready(game):
    """The colours whose model slot holds the wyvern in this game now (the server uses only these: 2026-12-04, Birkin07's
    gold wyvern showed the slot's own monster when the colour was not in his game)."""
    out = set()
    for element, model in SLOTS.items():
        try:
            parts = file_path(game, model_file_id(model))
            if parts:
                with open(os.path.join(game, *parts), "rb") as handle:
                    if _texture(handle.read()) is not None:
                        out.add(element)
        except OSError:
            pass
    return out


def ready_lua(game):
    have = ready(game) if game else set()
    marks = ", ".join("[%d] = %s" % (i + 1, "true" if e in have else "false") for i, e in enumerate(ORDER))
    return ("-- Written by the XI: Forever Offline launcher at every PLAY (wyvern_colours.py). Do not edit.\n"
            "-- The wyvern colours that are in this PC's game; the others show as the game's own blue.\n"
            "return { ready = { %s } }\n" % marks)


def restore(kit, game):
    import shutil
    done = False
    for model in SLOTS.values():
        parts = file_path(game, model_file_id(model))
        if parts and os.path.exists(_keep(kit, parts)):
            shutil.copy2(_keep(kit, parts), os.path.join(game, *parts))
            done = True
    return done


if __name__ == "__main__":
    import sys
    kit = os.path.dirname(os.path.abspath(__file__))
    game = sys.argv[2] if len(sys.argv) > 2 else None
    if len(sys.argv) > 1 and sys.argv[1] == "restore" and game:
        print("restored" if restore(kit, game) else "nothing to restore")
    elif len(sys.argv) > 1 and sys.argv[1] == "apply" and game:
        print(apply(kit, game) or "nothing to do")
    else:
        print("python wyvern_colours.py apply|restore <FINAL FANTASY XI folder>")
