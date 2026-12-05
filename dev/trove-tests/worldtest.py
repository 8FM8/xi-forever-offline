"""Set-up for the XITrove backup and whole-world restore tests: a launcher installation of its own for the test run -
a temporary kit folder, a temporary MariaDB folder with a data folder made the way the launcher's set-up makes one
(launcher_setup.init_mariadb), its own port and passwords in xiforever-db.json - and in it a COMPLETE game database
(every table, trigger and foreign key of the server's schema).

Nothing here uses a database server that exists already, and nothing outside the temporary folder is started,
stopped or deleted. Each test begins from a copy of the same cleanly stopped data folder (Kit.fresh), so no test
depends on what an earlier one left - also not on stray files of a killed server.

Needs, in the kit's config.json (or the file XITROVE_TEST_CONFIG names): "mariadb_dir" = a MariaDB package (its bin,
share and lib folders are linked, not copied), and the server's schema as ONE of
  "test_template_sql" (or the environment variable XITROVE_TEMPLATE_SQL) = a dump of a database holding it, or
  db_host/db_port/db_user/db_pass/db_name = a running server with such a template database (it is only read).
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trovetest as tt                     # noqa: E402
from trovetest import ct, trove            # noqa: E402
import launcher_setup                      # noqa: E402

WORLD = "m3_world"
USER, PASSWORD = "xi_m3", "m3-test-only"
ACC, CHAR, CHAR2 = 1000, 21828, 21829


def base_config():
    path = os.environ.get("XITROVE_TEST_CONFIG") or os.path.join(ct.KIT, "config.json")
    with open(path, encoding="utf-8-sig") as handle:
        return json.load(handle)


class Kit:
    """A temporary kit folder with its own MariaDB (see above)."""

    def __init__(self):
        base = base_config()
        self.base = base
        if not os.path.isdir(os.path.join(base.get("mariadb_dir") or "", "bin")):
            raise RuntimeError("config.json names no MariaDB package (mariadb_dir)")
        self.tmp = tempfile.mkdtemp(prefix="xitrove-m3-")
        self.kit = os.path.join(self.tmp, "kit")
        self.server = os.path.join(self.tmp, "server")
        self.mariadb = os.path.join(self.tmp, "mariadb")
        self.data = os.path.join(self.mariadb, "data")
        self.template_data = os.path.join(self.tmp, "template-data")
        os.makedirs(os.path.join(self.kit, "backups"))
        os.makedirs(os.path.join(self.server, "settings"))
        os.makedirs(self.mariadb)
        self.links = []
        for name in ("bin", "share", "lib"):                     # the programs: linked, never changed
            target = os.path.join(base["mariadb_dir"], name)
            if os.path.isdir(target):
                link = os.path.join(self.mariadb, name)
                subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, check=True)
                self.links.append(link)
        self.keys = {"root": launcher_setup.new_password(), "xi": PASSWORD, "port": trove._free_local_port()}      # (never 3306: the port of a real installation)
        with open(os.path.join(self.mariadb, "xiforever-db.json"), "w", encoding="utf-8") as handle:
            json.dump(self.keys, handle)
        self.cfg = {"db_host": "127.0.0.1", "db_port": int(self.keys["port"]), "db_user": USER, "db_pass": PASSWORD, "db_name": WORLD,
                    "mariadb_dir": self.mariadb, "server_dir": self.server}
        self.write_settings(True)
        tt.set_switch(self.kit, True)
        self.pristine = os.path.join(self.tmp, "pristine.sql")
        self.proc = None
        launcher_setup.init_mariadb(self.mariadb, self.keys["root"], self.keys["port"])
        self.start_server()
        self.root_sql(f"CREATE DATABASE `{WORLD}` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;\n"
                      f"CREATE USER '{USER}'@'localhost' IDENTIFIED BY '{PASSWORD}';\nCREATE USER '{USER}'@'127.0.0.1' IDENTIFIED BY '{PASSWORD}';\n"
                      f"GRANT ALL PRIVILEGES ON `{WORLD}`.* TO '{USER}'@'localhost';\nGRANT ALL PRIVILEGES ON `{WORLD}`.* TO '{USER}'@'127.0.0.1';\nFLUSH PRIVILEGES;\n")

    def write_settings(self, on):
        with open(os.path.join(self.server, "settings", "main.lua"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("xi = xi or {}\nxi.settings = xi.settings or {}\nxi.settings.main =\n{\n    SERVER_NAME = \"Test\",\n"
                         f"    XITROVE_ENABLED = {'true' if on else 'false'},\n    XITROVE_CAPACITY = 1000,\n}}\n")

    def setting_in_file(self):
        with open(os.path.join(self.server, "settings", "main.lua"), encoding="utf-8") as handle:
            return "XITROVE_ENABLED = true" in handle.read()

    def close(self):
        try:
            self.stop_everything()
        finally:
            for link in self.links:                              # junctions: remove the links, never what they point at
                if os.path.exists(link):
                    subprocess.run(["cmd", "/c", "rmdir", link], capture_output=True)
            if not any(os.path.exists(link) for link in self.links):
                shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- administrator access (the test's own, not the launcher's) -----
    def root_sql(self, text, database="information_schema", cfg=None):
        return trove.run_sql(cfg or self.cfg, text, database=database, root=True)

    def root_rows(self, sql, params=(), database="information_schema", cfg=None):
        return trove.cli_runner(cfg or self.cfg, database=database, root=True)(sql, params)

    def connect(self):
        import mariadb
        return mariadb.connect(host="127.0.0.1", port=self.cfg["db_port"], user="root", password=self.keys["root"], database=WORLD, autocommit=False)

    # ----- this run's own database server -----
    def listening(self, port=None):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", int(port or self.cfg["db_port"]))) == 0

    def start_server(self, guard=None):
        """Starts MariaDB on this kit's data folder, the way the launcher does (launcher_setup.start_mariadb)."""
        started = launcher_setup.start_mariadb(self.mariadb, self.cfg["db_port"], wait=90, guard=guard)
        if started is not None:
            self.proc = started
        for _ in range(240):
            try:
                self.root_rows("SELECT 1")
                return
            except Exception:
                time.sleep(0.25)
        raise RuntimeError("the test's database server does not answer")

    def server_pids(self):
        """Process ids of every MariaDB server running on a folder inside this run's temporary folder (their pid
        files), so that the run can end exactly its own servers and no other."""
        found = []
        for folder in [self.data] + [os.path.join(self.mariadb, n) for n in launcher_setup.restore_folders(self.mariadb)]:
            try:
                for name in os.listdir(folder):
                    if name.lower().endswith(".pid"):
                        with open(os.path.join(folder, name), encoding="ascii", errors="replace") as handle:
                            found.append(int(handle.read().strip()))
            except (OSError, ValueError):
                pass
        return found

    def stop_server(self, cfg=None):
        """A clean stop of the server on cfg's port (default: this kit's). True when one was stopped."""
        cfg = cfg or self.cfg
        if not self.listening(cfg["db_port"]):
            return False
        try:                                                     # THIS server's process (another one of the run may be running too)
            with open(self.root_rows("SELECT @@pid_file", cfg=cfg)[0][0], encoding="ascii", errors="replace") as handle:
                pids = [int(handle.read().strip())]
        except (OSError, ValueError):
            pids = []
        trove.run_sql(cfg, "SHUTDOWN;\n", database="information_schema", root=True)
        for _ in range(480):
            if not self.listening(cfg["db_port"]) and not any(trove._alive(pid) for pid in pids):
                time.sleep(0.5)
                return True
            time.sleep(0.25)
        raise RuntimeError("the test's database server did not stop")

    def kill_server(self):
        """Ends this run's MariaDB at once, as a crash would (only processes whose pid file lies in this run's folder)."""
        for pid in self.server_pids():
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        for _ in range(100):
            if not self.listening():
                time.sleep(0.5)
                return
            time.sleep(0.1)
        raise RuntimeError("the test's database server did not end")

    def stop_everything(self):
        """Every server of this run is stopped (cleanly if it answers, else ended): the usual one and a restore's second one."""
        journal = trove.restore_pending(self.kit) or {}
        for port in (self.cfg["db_port"], journal.get("port2")):
            if port:
                try:
                    self.stop_server(dict(self.cfg, db_port=int(port)))
                except Exception:
                    pass
        for pid in self.server_pids():
            if trove._alive(pid):
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        for _ in range(100):
            if not any(trove._alive(pid) for pid in self.server_pids()):
                break
            time.sleep(0.1)
        time.sleep(0.5)
        self.proc = None

    # ----- the world -----
    def template_sql(self):
        """The server's schema as a dump file (see the module text)."""
        given = os.environ.get("XITROVE_TEMPLATE_SQL") or self.base.get("test_template_sql")
        if given:
            return given
        seed = os.path.join(self.tmp, "template.sql")
        base = {k: self.base[k] for k in ("db_host", "db_port", "db_user", "db_pass", "db_name")}
        tool = [os.path.join(self.base["mariadb_dir"], "bin", "mariadb-dump.exe" if os.name == "nt" else "mariadb-dump")]
        result = subprocess.run(tool + [f"--host={base['db_host']}", f"--port={int(base['db_port'])}", f"--user={base['db_user']}", "--single-transaction",
                                        "--hex-blob", "--triggers", f"--result-file={seed}", base["db_name"]],
                                capture_output=True, env=dict(os.environ, MYSQL_PWD=str(base["db_pass"])))
        if result.returncode != 0:
            raise RuntimeError(result.stderr.decode("utf-8", "replace")[-400:])
        return seed

    def build_pristine(self):
        """A world from the template (schema, triggers, static data), one account with two characters that have used
        the trove, a cancellation, a world id and an epoch. It is dumped once (the backup the tests restore), and the
        cleanly stopped data folder holding it is kept: every test starts from a copy of that folder."""
        trove.run_sql(self.cfg, None, database=WORLD, root=True, stdin_file=self.template_sql())
        self.root_sql("SET GLOBAL lock_wait_timeout = 30;\nSET GLOBAL innodb_lock_wait_timeout = 30;\n")
        conn = self.connect()
        try:
            ct.make_account(conn, ACC, "worldplayer")
            ct.make_character(conn, ACC, CHAR, "Traveller")
            ct.make_character(conn, ACC, CHAR2, "Sibling", linkshell=False)
            ct.run(conn, "INSERT INTO server_variables (name, value) VALUES (?, 111111), (?, 222222)", trove.EPOCH_VARS)
            conn.commit()
            trove.ensure_world_id(tt.q(conn))
            conn.commit()
            tt.transfer(conn, ACC, CHAR, "put", 4112, 5)
            tt.transfer(conn, ACC, CHAR2, "put", 4112, 2)
            tt.void(conn, ACC, CHAR, "cancelled-before-backup")
        finally:
            conn.close()
        trove.dump_database(self.cfg, self.pristine, reason="pristine", kit=self.kit, running=False)
        self.stop_server()
        shutil.copytree(self.data, self.template_data)
        self.start_server()
        return self.pristine

    def fresh(self):
        """This kit as it is right after build_pristine: the world of the pristine backup in "data", nothing beside
        it, no journal, no guard, an empty backups folder, the XITrove setting on."""
        self.stop_everything()
        for name in os.listdir(self.mariadb):                    # everything but the linked programs and the passwords
            path = os.path.join(self.mariadb, name)
            if path in self.links or trove._is_link(path) or name == "xiforever-db.json":
                continue
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        shutil.copytree(self.template_data, self.data)
        for name in os.listdir(os.path.join(self.kit, "backups")):
            path = os.path.join(self.kit, "backups", name)
            if os.path.isfile(path):
                os.remove(path)
        self.write_settings(True)
        self.start_server()
        self.root_sql("SET GLOBAL lock_wait_timeout = 30;\nSET GLOBAL innodb_lock_wait_timeout = 30;\n")

    def folder_hash(self, folder=None):
        """{relative file name: (size, sha256)} of a data folder - equal dictionaries: not one byte differs."""
        import hashlib
        folder = folder or self.data
        out = {}
        for root, _dirs, files in os.walk(folder):
            for name in files:
                path = os.path.join(root, name)
                digest = hashlib.sha256()
                with open(path, "rb") as handle:
                    for block in iter(lambda: handle.read(1 << 20), b""):
                        digest.update(block)
                out[os.path.relpath(path, folder)] = (os.path.getsize(path), digest.hexdigest())
        return out

    def broken(self, schema=None):
        """Tables MariaDB lists but cannot open."""
        return trove._broken_tables(trove.cli_runner(self.cfg, database="information_schema", root=True), schema or WORLD)

    def checksums(self, schema=WORLD):
        """{table: checksum} of every table of a schema - equal dictionaries mean nothing in it changed."""
        tables = [r[0] for r in self.root_rows("SELECT table_name FROM information_schema.tables WHERE table_schema = ? AND table_type = 'BASE TABLE' ORDER BY table_name", (schema,))]
        out = {}
        for start in range(0, len(tables), 40):
            chunk = tables[start:start + 40]
            for row in self.root_rows("CHECKSUM TABLE " + ", ".join(f"`{schema}`.`{t}`" for t in chunk)):
                out[row[0].split(".", 1)[1]] = row[1]
        return out

    def triggers(self, schema=WORLD):
        return sorted(r[0] for r in self.root_rows("SELECT trigger_name FROM information_schema.triggers WHERE trigger_schema = ?", (schema,)))

    def tables(self, schema=WORLD):
        return sorted(r[0] for r in self.root_rows("SELECT table_name FROM information_schema.tables WHERE table_schema = ?", (schema,)))

    def epoch(self):
        return trove.epoch(trove.cli_runner(self.cfg, database=WORLD, root=True))

    def summary(self):
        return trove.summary(trove.cli_runner(self.cfg, database=WORLD, root=True))
