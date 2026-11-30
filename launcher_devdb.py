"""The database of a dev install follows its server, as a player's does after an update (2026-11-30, the user: "keep my
game up to date"). A player install's database is updated by launcher_update.update_database when the launcher installs
a server release. A dev install runs a self-built server from a git checkout and its own MariaDB service, so nothing did
that: tools/config.yaml said the database matched a commit from 2026-11-15, 407 commits back.

update() runs at PLAY (launcher_gui, after the MariaDB service is up):
  * nothing happens when tools/config.yaml's db_ver already is the checkout's HEAD (one quick git call);
  * otherwise a backup first (dbtool.py backup: sql/backups/<date>.sql), then dbtool.py update: the SQL files that changed
    since db_ver and every module's SQL (modules/init.txt), never the player tables (characters, items, squads), then
    the migrations, and db_ver becomes HEAD. Exactly what `python tools\\dbtool.py update` does by hand.
It uses the PC's own Python (the one dbtool is set up for: py -3, else python) and never asks anything (no input).

(2026-11-29) dbtool's own "update" answers "Database is up to date." when no file under sql/ or tools/migrations
changed, even when a module's SQL did (a new modules/custom/sql file, the Forever weapons gift), and then db_ver stays
old. So the update runs through DBTOOL_UPDATE: dbtool's own main() for "update", with the express update switched on
after dbtool looks at the changes, so every module's SQL is imported each time the checkout moves.
By hand: python C:\FFXISOLO\launcher_devdb.py C:\ffxi-local\server update"""
import os
import re
import shutil
import subprocess
import sys

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
TIMEOUT = 20 * 60


def python():
    if shutil.which("py"):
        return ["py", "-3"]
    for name in ("python", "python3"):
        if shutil.which(name):
            return [name]
    raise RuntimeError("no Python found for tools\\dbtool.py (py -3 or python)")


def _run(cmd, cwd, timeout=TIMEOUT):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
                          timeout=timeout, creationflags=NO_WINDOW)


DBTOOL_UPDATE = r'''
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "tools"))
sys.argv = ["dbtool.py", "update"]
import dbtool
_fetch = dbtool.fetch_versions
def fetch_versions():
    _fetch()
    if dbtool.db_ver and dbtool.release_version:
        dbtool.express_enabled = True   # module SQL too, even when sql/ did not change
dbtool.fetch_versions = fetch_versions
dbtool.main()
'''


def db_version(server):
    try:
        with open(os.path.join(server, "tools", "config.yaml"), encoding="utf-8") as handle:
            for line in handle:
                found = re.search(r"db_ver:\s*['\"]?([0-9a-f]{5,40})", line)
                if found:
                    return found.group(1)
    except OSError:
        pass
    return None


def head(server):
    result = _run(["git", "-C", server, "rev-parse", "HEAD"], server, timeout=30)
    return result.stdout.strip() if result.returncode == 0 else None


def up_to_date(server):
    have, now = db_version(server), head(server)
    return bool(have and now and now.startswith(have)), have, now


def update(server, log=print):
    """Brings the dev database up to the server checkout. Returns True when it imported something."""
    if not os.path.isfile(os.path.join(server, "tools", "dbtool.py")):
        return False
    current, have, now = up_to_date(server)
    if current:
        return False
    if not now:
        log("Database: could not read the server's git version, so it was not updated (is git installed?).")
        return False
    log(f"Database: your server is newer than your database ({(have or '?')[:7]} -> {now[:7]}). "
        "Saving a backup, then updating it (your characters are kept)...")
    py = python()
    backup = _run(py + [os.path.join("tools", "dbtool.py"), "backup"], server)
    if backup.returncode != 0:
        raise RuntimeError("the backup failed, so nothing was changed: " + (backup.stderr or backup.stdout)[-300:])
    result = _run(py + ["-c", DBTOOL_UPDATE], server)
    tail = [line.strip() for line in (result.stdout + "\n" + result.stderr).splitlines() if line.strip()][-3:]
    if result.returncode != 0 or not up_to_date(server)[0]:
        raise RuntimeError("dbtool did not finish: " + " | ".join(tail))
    log("Database updated (the backup is in the server's sql\\backups folder).")
    return True


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else r"C:\ffxi-local\server"
    if len(sys.argv) > 2 and sys.argv[2] == "update":
        print("updated" if update(folder) else "already up to date")
    else:
        print("up to date" if up_to_date(folder)[0] else "behind", up_to_date(folder)[1:])
