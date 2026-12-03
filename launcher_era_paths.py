"""Era game files where the game actually reads them (XI: Forever Offline, 2026-12-03).

The Era-DATs pack names its files by place (ROM/27/6.DAT). The game finds a file by its number through its file tables
(VTABLE/FTABLE), and a game update can give a number a new place: the update writes the new file there and points the
table at it, leaving the old place alone. Then the era file still sits at the old place, nothing reads it, and the
game shows the newer file: modern monster names (Velderen, Crawlers' Nest), menus and lines that don't match the
server. Every launcher check said "nothing to do", because the old place still held the era file.

client-patches/era_file_ids.json lists each pack file's number(s), taken from the October 2026 game the pack matches.
At every PLAY (launcher_client.apply_all, first step) each number is looked up in this game's own tables; where the
game now reads it from somewhere else, the era file is put there too. The file it replaces is kept once in
<kit>/dat-backup (the same place the setup keeps every original), so restore-original-dats.ps1 still works. Nothing
happens when the era files were never installed (no dat-backup), and a file that already matches is left alone.
"""
import json
import os
import shutil
import struct


def _tables(game):
    """[(rom number, VTABLE bytes, FTABLE bytes)] of this game: ROM, then ROM2-ROM9."""
    out = []
    for n in range(1, 10):
        if n == 1:
            vt, ft = os.path.join(game, "VTABLE.DAT"), os.path.join(game, "FTABLE.DAT")
        else:
            vt = os.path.join(game, "ROM%d" % n, "VTABLE%d.DAT" % n)
            ft = os.path.join(game, "ROM%d" % n, "FTABLE%d.DAT" % n)
        try:
            with open(vt, "rb") as a, open(ft, "rb") as b:
                out.append((n, a.read(), b.read()))
        except OSError:
            continue
    return out


def place(tables, file_id):
    """"ROM27/6/12.DAT"-style place of a file number in these tables, or None."""
    for n, vt, ft in tables:
        if file_id < len(vt) and vt[file_id] == n and 2 * file_id + 2 <= len(ft):
            x = struct.unpack_from("<H", ft, 2 * file_id)[0]
            return "%s/%d/%d.DAT" % ("ROM" if n == 1 else "ROM%d" % n, x >> 7, x & 127)
    return None


def _on_disk(game, rel):
    try:
        import launcher_setup
        return launcher_setup.existing_case(game, rel)
    except Exception:
        return os.path.join(game, *rel.split("/"))


def moved(kit, game):
    """[(pack file, where this game reads that number now)] for the pack files the game no longer reads in place."""
    try:
        with open(os.path.join(kit, "client-patches", "era_file_ids.json"), encoding="utf-8") as handle:
            ids = json.load(handle).get("files", {})
    except (OSError, ValueError):
        return []
    tables = _tables(game)
    if not tables:
        return []
    out = []
    for rel, numbers in sorted(ids.items()):
        if len(numbers) != 1:            # (a shared file, like the key item text: left where it is)
            continue
        now = place(tables, int(numbers[0]))
        if now and now.lower() != rel.lower():
            out.append((rel, now))
    return out


def apply(kit, game, log=print):
    """Puts each moved era file where the game reads it now. Returns a message, or None when there was nothing to do."""
    era_dir, backup = os.path.join(kit, "Era-DATs"), os.path.join(kit, "dat-backup")
    if not game or not os.path.isdir(backup) or not os.path.isdir(era_dir):
        return None
    pairs = moved(kit, game)
    if not pairs:
        return None
    written, problems = [], []
    for rel, now in pairs:
        src = os.path.join(era_dir, *rel.split("/"))
        dest = _on_disk(game, now)
        if not os.path.isfile(src):
            continue
        try:
            with open(src, "rb") as handle:
                want = handle.read()
            have = None
            if os.path.isfile(dest):
                with open(dest, "rb") as handle:
                    have = handle.read()
            if have == want:
                continue
            keep = os.path.join(backup, *now.split("/"))
            if have is not None and not os.path.exists(keep):
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                with open(keep, "wb") as handle:
                    handle.write(have)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".era-tmp"
            with open(tmp, "wb") as handle:
                handle.write(want)
            os.replace(tmp, dest)
            written.append("%s -> %s" % (rel, now))
        except OSError as problem:
            problems.append("%s (%s)" % (now, problem))
    notes = []
    if written:
        notes.append("Era-DATs: %d era file(s) put where this game version reads them now (%s%s)." % (
            len(written), ", ".join(written[:4]), ", ..." if len(written) > 4 else ""))
    if problems:
        notes.append("Era-DATs: %d moved file(s) could not be written: %s." % (len(problems), "; ".join(problems[:3])))
    return " ".join(notes) or None
