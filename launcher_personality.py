"""Squad mate personalities for the launcher's Squad tab > Personality page (no GUI code here, so it can be tested).

A personality is the sheet squad chat (squad-chat/squad_chat.py) uses when a mate talks: who they are, how they
sound, what they want. One file per mate: squad-chat/mates/<name>.json. The sheets are each player's own; they are
not part of the kit's repo. A sheet can be written here by hand, started from one of the examples in
squad-chat/examples/, or written by squad chat itself with the local AI (Living world + AI chat).
"""
import json
import os
import re
import shutil

RACES = {1: ("Hume", "male", "he/him"), 2: ("Hume", "female", "she/her"),
         3: ("Elvaan", "male", "he/him"), 4: ("Elvaan", "female", "she/her"),
         5: ("Tarutaru", "male", "he/him"), 6: ("Tarutaru", "female", "she/her"),
         7: ("Mithra", "female", "she/her"), 8: ("Galka", "Galka (conventionally male)", "he/him")}
NATIONS = ["San d'Oria", "Bastok", "Windurst"]
TEXT_FIELDS = ("personality", "voice", "quirk", "goal", "fear", "appearance", "origin")
LIST_FIELDS = ("hooks", "chat_examples")
# What an example gives a mate: everything about who they are, nothing about what they are (name, race, job, level).
EXAMPLE_FIELDS = TEXT_FIELDS + LIST_FIELDS + ("backstory", "talkativeness")
TALK_MIN, TALK_MAX = 0.2, 3.0


def slug(name):
    """The file name squad chat uses for a mate (same rule as squad_chat.slug)."""
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_") or "mate"


def chat_dir(kit):
    return os.path.join(kit, "squad-chat")


def sheet_path(kit, name):
    return os.path.join(chat_dir(kit), "mates", slug(name) + ".json")


# (2026-12-02, Hasuko: the AI overwrote personalities she had written; the user: "prevent the AI from overwriting it, we
# want it to be up to the player", and an option to keep what one has written) a sheet the player saves here is marked
# "written_by": "player", and a copy goes to squad-chat/mates/mine/<name>.json. Squad chat never writes that folder, so
# "Bring back my version" on the Personality page can always put the player's own writing back.
def mine_path(kit, name):
    return os.path.join(chat_dir(kit), "mates", "mine", slug(name) + ".json")


def load_mine(kit, name):
    """The player's own last saved version of the mate's sheet, or None."""
    try:
        with open(mine_path(kit, name), encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def written_by_player(sheet):
    return isinstance(sheet, dict) and sheet.get("written_by") == "player"


def load_sheet(kit, name):
    """The mate's sheet, or None if squad chat has none for them yet."""
    try:
        with open(sheet_path(kit, name), encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def new_sheet(name, race_id, job, level, nation="San d'Oria"):
    """An empty sheet with the facts the game already knows about the mate."""
    sheet = {"name": name, "slug": slug(name), "backstory": "", "hooks": [], "relationships": {}, "chat_examples": [],
             "talkativeness": 1.0}
    for field in TEXT_FIELDS:
        sheet[field] = ""
    return update_facts(sheet, name, race_id, job, level, nation)


def update_facts(sheet, name, race_id, job, level, nation=None):
    """Name, race, job and level always come from the game (the Look & jobs page), not from the sheet."""
    race_id = int(race_id or 1)
    base, sex, pronouns = RACES.get(race_id, RACES[1])
    sheet.update({"name": name, "slug": slug(name), "race": base, "race_id": race_id, "sex": sex, "pronouns": pronouns,
                  "job": str(job).upper(), "level": int(level or 1)})
    if nation:
        sheet["nation"] = nation
    sheet.setdefault("nation", "San d'Oria")
    return sheet


def kind_words(base, sex):
    """What a mate is, in words: "Hume (male)", "Elvaan (female)"; a Mithra or a Galka needs no more than the name."""
    base, sex = str(base or "").strip(), str(sex or "").strip()
    return f"{base} ({sex})" if sex in ("male", "female") and base not in ("Mithra", "Galka") else base


def a_or_an(words):
    return ("an " if words[:1].upper() in ("A", "E", "I", "O", "U") else "a ") + words


def written_for_note(sheet, race_id):
    """(2026-12-03, Hasuko: "the game still thinks they're base Hume Ms") until today the game told squad chat that
    every mate of a Randomized character was a Hume male, so the AI wrote their sheets for one. Returns a line for the
    Personality page when the writing on this sheet was made by the AI for another race or sex than the mate has in the
    game (the sheet's own facts say so, or the mark squad chat leaves when it corrects them), else None. A sheet the
    player wrote is never questioned: its facts were as wrong, but the player knew who they were writing."""
    if not isinstance(sheet, dict) or written_by_player(sheet):
        return None
    base, sex, _pronouns = RACES.get(int(race_id or 1), RACES[1])
    now = kind_words(base, sex)
    was = str(sheet.get("written_for", "") or "").strip() or kind_words(sheet.get("race"), sheet.get("sex"))
    if not was or was == now:
        return None
    name = sheet.get("name") or "This mate"
    return (f"The AI wrote this for {a_or_an(was)}; {name} is {a_or_an(now)}. The writing may not fit: change it and "
            "press Save personality, or press \"Let the AI write it\" for a new one.")


def clean_text(value, limit=600):
    return " ".join(str(value or "").split())[:limit]


def clean_lines(lines, limit=6, width=200):
    out = []
    for line in lines or []:
        text = clean_text(line, width)
        if text:
            out.append(text)
    return out[:limit]


def clamp_talk(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 1.0
    return round(max(TALK_MIN, min(TALK_MAX, value)), 2)


def problems(sheet):
    """What stops a sheet from being useful; an empty list means it is fine to save."""
    found = []
    if not clean_text(sheet.get("personality")):
        found.append("Write at least a line of personality: squad chat leans on it the most.")
    if len(str(sheet.get("backstory", "")).strip()) > 4000:
        found.append("The backstory is very long (over 4000 characters); squad chat reads all of it every line.")
    return found


def save_sheet(kit, sheet, by_player=False):
    """Writes the sheet for squad chat, keeping the previous one as <name>.json.bak (as squad chat does). by_player:
    saved by the player on the Personality page: marked as theirs (squad chat then never replaces it unless they ask)
    and copied to mates/mine/. A sheet already marked as the player's (a squad backup restoring one) is copied too."""
    sheet = dict(sheet)
    if by_player:
        sheet["written_by"] = "player"
        sheet.pop("written_for", None)      # (2026-12-03) the player has seen the writing and saved it as theirs
    for field in TEXT_FIELDS:
        sheet[field] = clean_text(sheet.get(field))
    for field in LIST_FIELDS:
        sheet[field] = clean_lines(sheet.get(field))
    sheet["backstory"] = str(sheet.get("backstory", "")).strip()
    sheet["talkativeness"] = clamp_talk(sheet.get("talkativeness", 1.0))
    sheet.pop("_mtime", None)
    path = sheet_path(kit, sheet["name"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path[:-5] + ".json.bak")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(sheet, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    if written_by_player(sheet):
        mine = mine_path(kit, sheet["name"])
        os.makedirs(os.path.dirname(mine), exist_ok=True)
        tmp = mine + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(sheet, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, mine)
    return sheet


def examples(kit):
    """The example personalities shipped in squad-chat/examples/, as (title, sheet) sorted by title."""
    folder = os.path.join(chat_dir(kit), "examples")
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for file_name in names:
        if not file_name.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, file_name), encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("title"):
            found.append((str(data["title"]), data))
    return sorted(found, key=lambda item: item[0].lower())


def apply_example(sheet, example):
    """Gives the mate the example's personality; {name} in its text becomes the mate's name."""
    sheet = dict(sheet)
    name = sheet.get("name", "")

    def fill(value):
        return str(value).replace("{name}", name)
    for field in EXAMPLE_FIELDS:
        if field not in example:
            continue
        value = example[field]
        if isinstance(value, list):
            sheet[field] = [fill(item) for item in value]
        elif isinstance(value, str):
            sheet[field] = fill(value)
        else:
            sheet[field] = value
    sheet["relationships"] = {}      # an example knows nobody in this squad
    return sheet


def request_ai_sheet(kit, name, race_id, job, level, nation="San d'Oria", rewrite=False):
    """Asks squad chat to write the mate's sheet with the local AI. The request waits in squad-chat/in.txt until
    squad chat runs (it starts with the servers when AI chat is on). A sheet that already exists is only rewritten
    when the player asked for it (rewrite=True: "Let the AI write it"); the old one is kept as <name>.json.bak.
    (2026-12-02, Hasuko: making a mate whose name already had a sheet made the AI rewrite the sheet she had written.)"""
    folder = chat_dir(kit)
    os.makedirs(folder, exist_ok=True)

    def field(value):
        return str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
    if rewrite and load_sheet(kit, name) is not None:
        # (2026-12-03) the race, job and level go with the request: squad chat used the ones on the old sheet, so a
        # sheet written for the wrong race (a Randomized mate: a Hume male) was rewritten for the wrong race again
        line = "\t".join(["LORE", field(name), str(int(race_id or 1)), field(job).upper(), str(int(level or 1))])
    else:
        line = "\t".join(["NEWMATE", field(name), str(int(race_id or 1)), field(job).upper(), str(int(level or 1)), field(nation)])
    with open(os.path.join(folder, "in.txt"), "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
    return line


def request_rename(kit, old, new):
    """After the launcher renames a mate: squad chat moves their sheet and memory to the new name (the next time it
    runs, or right away if it is running). Nothing happens if the mate has no sheet."""
    if old == new or load_sheet(kit, old) is None:
        return None
    folder = chat_dir(kit)
    line = "RENAME\t" + str(old).strip() + "\t" + str(new).strip()
    with open(os.path.join(folder, "in.txt"), "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
    return line
