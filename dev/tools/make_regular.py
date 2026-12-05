"""Makes a character a regular one again: clears the Hardcore / Randomized marks ([HC]... variables) a character kept
from an older one (2026-12-04, Hurami's Yurami: a new regular character took a deleted Randomized one's number, or was
renamed from one). Its levels, items, quests and squad are not touched. Log the character out first.

    python dev\\tools\\make_regular.py <name>          shows what it would clear
    python dev\\tools\\make_regular.py <name> --do     clears it
"""
import os
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_core as core      # noqa: E402
import launcher_squad as sq       # noqa: E402


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    name, do = argv[0], "--do" in argv[1:]
    conn = sq.connect(core.load_config(os.path.join(KIT, "config.json")))
    cur = conn.cursor()
    cur.execute("SELECT charid FROM chars WHERE charname = ? AND accid <> 0", (name,))
    rows = cur.fetchall()
    if len(rows) != 1:
        print(f"Found {len(rows)} characters named {name}; nothing changed.")
        return 1
    charid = int(rows[0][0])
    cur.execute("SELECT varname, value FROM char_vars WHERE charid = ? AND varname LIKE '[HC]%%' ORDER BY varname", (charid,))
    found = cur.fetchall()
    print(f"{name} (character {charid}): {len(found)} Hardcore / Randomized variable(s)")
    for varname, value in found:
        print(f"  {varname} = {value}")
    if not found:
        cur.execute("SELECT varname, value FROM char_vars WHERE charid = ? AND (varname LIKE '%%HC%%' OR varname LIKE '%%RS%%' "
                    "OR varname LIKE 'SQUAD_LOOK%%') ORDER BY varname", (charid,))
        for varname, value in cur.fetchall():
            print(f"  (other) {varname} = {value}")
        cur.execute("SELECT id, name, race, face FROM squad_mate WHERE charid = ? ORDER BY slot", (charid,))
        for mate in cur.fetchall():
            print(f"  mate {mate[0]} {mate[1]}: race {mate[2]}, face {mate[3]}")
        return 0
    if not do:
        print("Nothing changed. Add --do to clear them (log the character out first).")
        return 0
    cur.execute("DELETE FROM char_vars WHERE charid = ? AND varname LIKE '[HC]%%'", (charid,))
    conn.commit()
    print(f"Cleared. {name} is a regular character from the next log in; reopen the launcher's Squad tab.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
