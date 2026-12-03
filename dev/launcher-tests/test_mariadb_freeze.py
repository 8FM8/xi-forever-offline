"""launcher_mariadb_fallback: a brand-new MariaDB 11.4 that freezes switches to 10.11 (Dawn Charis, 2026-12-02)."""
import os
import subprocess
import sys
import tempfile
import types
import unittest

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, KIT)
import launcher_mariadb_fallback as fb   # noqa: E402


class FakeSetup:
    def __init__(self, windows=True, init_error=None, start_fails=0):
        self.IS_WINDOWS = windows
        self.init_error = init_error
        self.start_fails = start_fails
        self.calls = []

    def init_mariadb(self, mdb, root, port, run=subprocess.run):
        self.calls.append(("init", run))
        if self.init_error:
            raise self.init_error
        run(["mariadb-install-db"])
        os.makedirs(os.path.join(mdb, "data", "mysql"), exist_ok=True)
        return "Database folder created."

    def start_mariadb(self, mdb, port, popen=subprocess.Popen):
        self.calls.append(("start",))
        proc = popen(["mariadbd"])
        if self.start_fails:
            self.start_fails -= 1
            raise RuntimeError("The database did not start (see mariadb/data/*.err).")
        return proc


class Proc:
    pid = 4321
    returncode = 0

    def __init__(self, hang=False):
        self.hang = hang

    def communicate(self, timeout=None):
        if self.hang:
            raise subprocess.TimeoutExpired("x", timeout)
        return "", ""


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.kit = self.tmp
        self.mdb = os.path.join(self.tmp, "mariadb")
        os.makedirs(os.path.join(self.mdb, "bin"))
        with open(os.path.join(self.mdb, "xiforever-db.json"), "w") as handle:
            handle.write('{"root": "r", "xi": "x", "port": 3306}')
        self.keys = {"root": "r", "xi": "x", "port": 3306}
        self.killed, self.fallbacks, self.lines = [], [], []

    def kill(self, pid):
        self.killed.append(pid)

    def fallback(self, setup, mdb, kit, fetch, log=print):
        self.fallbacks.append(mdb)
        os.makedirs(os.path.join(mdb, "bin"), exist_ok=True)
        setup.init_error = None
        return "10.11.11"

    def go(self, setup, hang=False, plain_run=None):
        return fb.init_and_start(setup, self.mdb, self.keys, self.kit, fetch=None, log=self.lines.append,
                                 run=plain_run or (lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", "")),
                                 popen=lambda *a, **k: Proc(hang), timeout=1, kill=self.kill, fallback=self.fallback)

    def moved(self):
        return [n for n in os.listdir(os.path.join(self.kit, "backups")) if n.startswith("mariadb-11.4-froze-")] \
            if os.path.isdir(os.path.join(self.kit, "backups")) else []

    def test_normal_pc_no_switch(self):
        setup = FakeSetup()
        self.assertIsInstance(self.go(setup), Proc)
        self.assertEqual(self.fallbacks, [])
        self.assertEqual(self.moved(), [])

    def test_init_freezes_switches(self):
        setup = FakeSetup()
        calls = {"n": 0}

        def popen(*a, **k):
            calls["n"] += 1
            return Proc(hang=calls["n"] == 1)          # only mariadb-install-db (the first program) hangs
        proc = fb.init_and_start(setup, self.mdb, self.keys, self.kit, fetch=None, log=self.lines.append,
                                 run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""),
                                 popen=popen, timeout=1, kill=self.kill, fallback=self.fallback)
        self.assertIsInstance(proc, Proc)
        self.assertEqual(self.killed, [4321])
        self.assertEqual(len(self.fallbacks), 1)
        self.assertEqual(len(self.moved()), 1)
        with open(os.path.join(self.mdb, "xiforever-db.json")) as handle:
            self.assertIn('"root": "r"', handle.read())          # the passwords came along
        self.assertTrue(any("switching to MariaDB 10.11" in line for line in self.lines))

    def test_start_freezes_switches(self):
        setup = FakeSetup(start_fails=1)
        self.assertIsInstance(self.go(setup), Proc)
        self.assertEqual(self.killed, [4321])                   # the spinning server is stopped
        self.assertEqual(len(self.fallbacks), 1)

    def test_install_db_error_is_not_a_freeze(self):
        setup = FakeSetup(init_error=RuntimeError("mariadb-install-db failed: Access denied"))
        with self.assertRaises(RuntimeError):
            self.go(setup)
        self.assertEqual(self.fallbacks, [])
        self.assertEqual(self.moved(), [])

    def test_existing_data_never_moved(self):
        os.makedirs(os.path.join(self.mdb, "data", "mysql"))
        setup = FakeSetup(start_fails=1)
        with self.assertRaises(RuntimeError):
            self.go(setup)
        self.assertEqual(self.fallbacks, [])
        self.assertEqual(self.moved(), [])

    def test_linux_unchanged(self):
        setup = FakeSetup(windows=False, start_fails=1)
        with self.assertRaises(RuntimeError):
            self.go(setup)
        self.assertEqual(self.fallbacks, [])

    def test_resolve_takes_a_series(self):
        import launcher_setup
        seen = []

        def fetch(url, **kw):
            seen.append(url)
            return b'{"releases": {"10.11.11": {"files": [{"file_name": "mariadb-10.11.11-winx64.zip", ' \
                   b'"file_download_url": "https://x/mariadb-10.11.11-winx64.zip", "checksum": {"sha256sum": "ab"}}]}}}'
        found = launcher_setup.resolve_mariadb(fetch, linux=False, series="10.11")
        self.assertIn("/10.11/", seen[0])
        self.assertEqual(found["version"], "10.11.11")


if __name__ == "__main__":
    unittest.main()
