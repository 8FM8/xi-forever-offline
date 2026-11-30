"""Maintain the two client item records used by each Forever beta gift."""
import hashlib
import os
from pathlib import Path
import struct

from weapons.client_items import atomic, writer_lock

FIRST = 23040
SIZE = 0x1400
TEXT = 0x30
ICON = 0x280
TABLES = {"EN": "ROM/286/73.DAT", "JP": "ROM/286/72.DAT"}
JP_TEXT = {
    25725: ("フォーエバーベータシャツ", "防1 釣りスキル+1\n取得経験値ボーナス:+75%\n最大効果時間:720分 最大ボーナス:4000"),
    23867: ("フォーエバーパッチ", "防1 釣りスキル+1\n取得経験値ボーナス:+75%\n最大効果時間:720分 最大ボーナス:4000"),
    23868: ("フォーエバートラックパンツ", "防1 釣りスキル+2 両足装備不可\nエンチャント:デジョン"),
    23869: ("フォーエバーグローブ", "防1 釣りスキル+1\nエンチャント:テレポ（ウィンダス港・漁師ギルド）"),
    23875: ("フォーエバーホイッスル", "エンチャント:マウント呼び出し\nベータ参加記念品。チョコボ厩舎で再充填可能。"),
}
DEC = bytes(((x >> 5) | (x << 3)) & 255 for x in range(256))
ENC = bytes(((x << 5) | (x >> 3)) & 255 for x in range(256))


def read_slot(path, item_id, first=FIRST):
    if item_id < first:
        raise ValueError(f"Item {item_id} falls before the first entry in {path}")
    with Path(path).open("rb") as stream:
        stream.seek((item_id - first) * SIZE)
        raw = stream.read(SIZE)
    if len(raw) != SIZE or int.from_bytes(raw[:4].translate(DEC), "little") != item_id:
        raise ValueError(f"Unexpected item table or truncated record for {item_id} in {path}")
    return raw


def item_name(raw, language):
    rec = raw.translate(DEC)
    count, offset, kind = struct.unpack_from("<III", rec, TEXT)
    start = TEXT + offset
    if count != (5 if language == "EN" else 2) or kind or start < TEXT+4+8*count or start+28 >= ICON:
        raise ValueError(f"Invalid {language} item string table")
    end = rec.index(b"\0", start+28, ICON)
    return rec[start+28:end].decode("cp932" if language == "JP" else "latin1")


def japanese(eng, item_id):
    # Both armor tables have the same header and icon fields. JP uses two CP932 strings.
    fields = []
    for value in JP_TEXT[item_id]:
        raw = value.encode("cp932") + b"\0"
        fields.append(struct.pack("<I", 1) + bytes(24) + raw + bytes(-len(raw) % 4))
    start = 20
    table = struct.pack("<IIIII", 2, start, 0, start+len(fields[0]), 0) + b"".join(fields)
    if TEXT + len(table) > ICON:
        raise ValueError("Japanese text would overlap the item icon")
    result = bytearray(eng)
    result[TEXT:ICON] = table.ljust(ICON - TEXT, b"\0")
    return bytes(result)


def expected(eng, item_id):
    if len(eng) != SIZE or struct.unpack_from("<I", eng)[0] != item_id:
        raise ValueError(f"Invalid generated entry for {item_id}")
    return {"EN": eng.translate(ENC), "JP": japanese(eng, item_id).translate(ENC)}


def allowed_names(language, item_id, en_name):
    names = {".", en_name if language == "EN" else JP_TEXT[item_id][0]}
    if language == "EN" and item_id == 23868:
        names.add("Forever Jeans")
    return names


def checked_slot(path, language, item_id, en_name):
    # Check a known donor to catch swapped language tables, even on a blank target.
    anchor = item_name(read_slot(path, 25738), language)
    if anchor != {"EN": "Maat Unity Shirt", "JP": "マートシャツ"}[language]:
        raise ValueError(f"Unexpected {language} armor table in {path}")
    raw = read_slot(path, item_id)
    name = item_name(raw, language)
    if name not in allowed_names(language, item_id, en_name):
        raise ValueError(f"{language} item slot {item_id} belongs to {name!r}")
    return raw


def record_backup(game, backup, language, item_id):
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(game.resolve())))).hexdigest()[:20]
    return Path(backup) / "records" / key / f"{language}-{item_id}.bin"


def ensure_records(game, item_id, en_name, backup, eng=None, restore=False):
    game = Path(game)
    targets = {} if restore else expected(eng, item_id)

    def changes():
        result = []
        for lang, rel in TABLES.items():
            saved = record_backup(game, backup, lang, item_id)
            legacy = Path(backup) / rel
            if restore and not saved.exists() and not legacy.exists():
                continue
            path = game / rel
            old = checked_slot(path, lang, item_id, en_name)
            if restore:
                new = saved.read_bytes() if saved.exists() else read_slot(legacy, item_id)
                if len(new) != SIZE or int.from_bytes(new[:4].translate(DEC), "little") != item_id:
                    raise ValueError(f"Damaged backup at {saved}")
                if item_name(new, lang) not in allowed_names(lang, item_id, en_name):
                    raise ValueError(f"Unrecognized backup for item {item_id}")
            else:
                new = targets[lang]
            if old != new:
                result.append((lang, path, old, new, saved, legacy))
        return result

    if not changes():
        return []
    changed = []
    with writer_lock(game):
        for lang, path, old, new, saved, legacy in changes():
            if not restore and not saved.exists():
                original = old
                if item_name(old, lang) != "." and legacy.is_file():
                    earlier = read_slot(legacy, item_id)
                    if item_name(earlier, lang) == ".":
                        original = earlier
                atomic(saved, original, None)
            data = path.read_bytes()
            pos = (item_id - FIRST) * SIZE
            if data[pos:pos+SIZE] != old:
                raise ValueError(f"Item {item_id} changed during setup")
            atomic(path, data[:pos]+new+data[pos+SIZE:], hashlib.sha256(data).hexdigest())
            if read_slot(path, item_id) != new:
                raise OSError(f"{lang} item {item_id} failed read-back")
            changed.append(lang)
    return changed


def status(game, item_id, eng):
    lines = []
    for lang, wanted in expected(eng, item_id).items():
        path = Path(game) / TABLES[lang]
        try:
            actual = read_slot(path, item_id)
            detail = "current" if actual == wanted else f"{item_name(actual, lang)!r}, needs update"
        except (OSError, ValueError, struct.error) as exc:
            detail = str(exc)
        lines.append(f"{lang} item {item_id}: {detail}")
    return lines
