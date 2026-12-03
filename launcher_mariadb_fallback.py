"""MariaDB that freezes on a new install: switch to the 10.11 series (XI: Forever Offline, 2026-12-02).

Dawn Charis (bug-reports 1577719787918725202, with a detailed report): on her PC (Windows 11 24H2, Ryzen 9 3900X,
Defender only, every VC++ runtime) the MariaDB 11.4 series never gets going. 11.4.14's mariadb-install-db spins one
core at 100% after "Plugin 'FEEDBACK' is disabled" and never creates the system tables, so step 4 of the setup waited
forever. 11.4.8 creates them, then the server spins the same way and never opens its port. MariaDB 10.11 (the other
long-term support series) works on that PC in seconds, and LandSandBoat runs on it.

Most PCs are fine with 11.4, so the setup keeps it and only switches when it freezes, and only on a brand-new database
(never with a player's existing data):
  * creating the database folder gets INIT_TIMEOUT seconds (it takes 4-10 s normally);
  * the first start gets start_mariadb's usual 30 s to open its port;
then the stuck programs are stopped, the 11.4 folder is moved to backups\\mariadb-<version>-froze-<time> (the
install's database passwords come along to the new one), MariaDB 10.11 is downloaded and the two steps run again.
Windows only: the reports are all from Windows, and the Linux packages have their own library checks.
"""
import os
import shutil
import subprocess
import time

FALLBACK_SERIES = "10.11"
INIT_TIMEOUT = 240


class Froze(RuntimeError):
    pass


def _kill_tree(pid, run=subprocess.run):
    try:
        run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=0x08000000)
    except Exception:
        pass


def timed_run(timeout=INIT_TIMEOUT, popen=subprocess.Popen, kill=_kill_tree, log=print):
    """A stand-in for subprocess.run (as init_mariadb calls it) that gives up after `timeout` seconds and stops the
    program and everything it started (mariadb-install-db starts the server in bootstrap mode)."""
    def run(cmd, capture_output=True, text=True, errors="replace", creationflags=0, **kw):
        proc = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text, errors=errors,
                     creationflags=creationflags, **kw)
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill(proc.pid)
            try:
                proc.communicate(timeout=10)
            except Exception:
                pass
            raise Froze(f"creating the database folder did not finish in {timeout} s")
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    return run


def _set_aside(mdb, kit, label, tries=20):
    """Moves the frozen MariaDB folder to backups\\mariadb-<label>-froze-<time>; the passwords file is copied back into a
    new, empty mariadb folder. A program that was just stopped can hold its files for a moment: tries again."""
    dest = os.path.join(kit, "backups", f"mariadb-{label}-froze-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    secrets = os.path.join(mdb, "xiforever-db.json")
    keep = None
    if os.path.isfile(secrets):
        with open(secrets, "rb") as handle:
            keep = handle.read()
    for attempt in range(tries):
        try:
            shutil.move(mdb, dest)
            break
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(1)
    os.makedirs(mdb, exist_ok=True)
    if keep is not None:
        with open(secrets, "wb") as handle:
            handle.write(keep)
    return dest


def get_fallback(setup, mdb, kit, fetch, log=print):
    """Downloads MariaDB 10.11 (mirror, then MariaDB's archive) and unpacks it into the empty mdb folder."""
    import launcher_thirdparty as tp
    found = setup.resolve_mariadb(fetch, series=FALLBACK_SERIES)
    folder = os.path.join(kit, "downloads", "mariadb")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, found["name"])
    log(f"Downloading MariaDB {found['version']} (about 80 MB)...")
    try:
        tp.download_file(found["url"], path, log=log, sha256=found.get("sha256"), fetch=fetch)
    except OSError as problem:
        log(f"   The download stopped ({problem}); trying MariaDB's archive server instead...")
        tp.download_file(setup.mariadb_archive_url(found), path, log=log, sha256=found.get("sha256"), fetch=fetch)
    setup.unpack_package(path, mdb)
    return found["version"]


def init_and_start(setup, mdb, keys, kit, fetch, log=print, run=subprocess.run, popen=subprocess.Popen,
                   timeout=INIT_TIMEOUT, kill=_kill_tree, fallback=None):
    """init_mariadb + start_mariadb, with the switch to 10.11 when a brand-new database freezes (Windows). Returns the
    server process (or None when one already answered on the port), as start_mariadb does."""
    fresh = not os.path.isdir(os.path.join(mdb, "data", "mysql"))
    if not setup.IS_WINDOWS or not fresh:
        log(setup.init_mariadb(mdb, keys["root"], keys["port"], run=run))
        return setup.start_mariadb(mdb, keys["port"], popen=popen)
    started = []

    def keep_popen(*args, **kw):
        proc = popen(*args, **kw)
        started.append(proc)
        return proc

    # (2026-12-03) a caller's own stand-in for subprocess.run with the real Popen (the setup tests) is used as it is: the
    # timed run would start real programs, and on the Linux test machine (Windows paths) Popen refuses creationflags.
    # That failed the v0.4.9 Linux release build, so v0.4.9 has no Linux download.
    standin = run is not subprocess.run and popen is subprocess.Popen
    init_run = run if standin else timed_run(timeout, popen=popen, kill=kill, log=log)
    try:
        log(setup.init_mariadb(mdb, keys["root"], keys["port"], run=init_run))
        return setup.start_mariadb(mdb, keys["port"], popen=keep_popen)
    except (Froze, RuntimeError) as problem:
        if isinstance(problem, RuntimeError) and not isinstance(problem, Froze) and "did not start" not in str(problem):
            raise                                    # mariadb-install-db said why it failed: that is not a freeze
        for proc in started:
            kill(proc.pid)
        log(f"MariaDB froze on this PC ({problem}). Some PCs can't run the 11.4 series; switching to MariaDB "
            f"{FALLBACK_SERIES}, which works there.")
    moved = _set_aside(mdb, kit, "11.4")
    log(f"   The frozen copy is kept in {os.path.relpath(moved, kit)}.")
    (fallback or get_fallback)(setup, mdb, kit, fetch, log=log)
    log(setup.init_mariadb(mdb, keys["root"], keys["port"], run=run))
    return setup.start_mariadb(mdb, keys["port"], popen=popen)
