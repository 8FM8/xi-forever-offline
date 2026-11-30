"""Runs one module SQL file against this PC's game database now (the launcher only imports module SQL on players'
installs at a server update). For simple files of plain statements (REPLACE / DELETE / INSERT).
  python dev/client/apply_module_sql.py C:\\ffxi-local\\server\\modules\\custom\\sql\\foreverpole.sql
"""
import os
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import house_rules  # noqa: E402  (its config and connection)


def statements(text):
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def main(path):
    with open(path, encoding="utf-8") as handle:
        todo = statements(handle.read())
    conn = house_rules.connect(house_rules.load_config())
    try:
        cur = conn.cursor()
        for statement in todo:
            cur.execute(statement)
        conn.commit()
    finally:
        conn.close()
    print("%d statements from %s applied." % (len(todo), os.path.basename(path)))


if __name__ == "__main__":
    main(sys.argv[1])
