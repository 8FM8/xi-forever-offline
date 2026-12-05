"""XITrove M3: the whole-world restore by a separate MariaDB data folder (launcher_trove.restore_world and what
continues it), on a launcher installation of the test run's own (worldtest.py).

What is REAL here: MariaDB data folders made by the launcher's own set-up function, two servers, folder renames, a
second launcher process that is killed between the two renames, a second server that is killed during its import, a
database that does not start (its system file is damaged on purpose). What is simulated: "the launcher died at step
X" is, except in that one test, an exception raised at a named step, after which nothing is cleaned up; a rename
that the system refuses is, except in one test that really holds a file, a function that raises the same error.
NOT tested: a power loss, the launcher's windows, a game client, Linux. Run: python test_trove_dirrestore.py"""
import contextlib, io, json, os, re, shutil, socket, subprocess, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worldtest as wt
from worldtest import tt, ct, trove, WORLD, ACC, CHAR, CHAR2
import launcher_setup

KIT = None
# every step of a restore at which a test can stop it, in order (launcher_trove._checkpoint)
STEPS = ("guard-written", "journal-written", "folder-created", "second-started", "imported", "validated", "confirmed", "finalized",
         "marker-written", "ready", "old-stopped", "swap-1-intent", "renamed-1", "swap-2-intent", "renamed-2", "started", "verified",
         "logged", "journal-removed")
BUILDING = STEPS[1:9]                                            # the journal says 'building': never continued
READY = STEPS[9:12]                                              # the new folder is verified; the world in use is not set aside yet
BETWEEN = STEPS[12:14]                                           # between the two renames: no folder named "data"
SWAPPED = STEPS[14:16]                                           # both renames done, not verified in place yet
DONE = STEPS[16:18]                                              # verified; only the journal and the guard are left


def setUpModule():
    global KIT
    try:
        KIT = wt.Kit()
    except Exception as e:
        raise unittest.SkipTest(f"no MariaDB package to test with ({e})")
    KIT.build_pristine()


def tearDownModule():
    # (did a connection attempt time out and have to be made again during this run? when, and how often)
    sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] connection attempts that timed out and were made again in this run: "
                     f"{len(trove.connect_retried)} {trove.connect_retried[:20]}\n")
    if KIT is not None:
        KIT.close()


class World(unittest.TestCase):
    def run(self, result=None):
        sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] ")
        sys.stderr.flush()
        return super().run(result)

    def setUp(self):
        KIT.fresh()
        self.kit, self.cfg, self.mdb = KIT.kit, KIT.cfg, KIT.mariadb
        self.was = trove.KIT_DIR
        trove.KIT_DIR = self.kit
        self.lines = []
        self.hashes = {}

    def tearDown(self):
        trove.KIT_DIR = self.was

    def log(self, line):
        self.lines.append(str(line))

    def play_on(self):
        """After the backup: two more transfers, a withdrawal and a cancellation, and a level."""
        conn = KIT.connect()
        try:
            tt.transfer(conn, ACC, CHAR, "put", 4112, 3)
            tt.transfer(conn, ACC, CHAR2, "put", 4112, 4)
            tt.transfer(conn, ACC, CHAR, "take", 4112, 1)
            tt.void(conn, ACC, CHAR, "cancelled-after-backup")
            ct.run(conn, "UPDATE char_stats SET mlvl = 45 WHERE charid = ?", (CHAR,))
            conn.commit()
        finally:
            conn.close()

    def remember(self, step):
        """(hook) At 'old-stopped' the folder in use has just been stopped cleanly: its every byte is noted."""
        if step == "old-stopped":
            self.hashes["stopped"] = KIT.folder_hash()

    def restore(self, dump=None, **kw):
        kw.setdefault("confirm", lambda info: True)
        kw.setdefault("running", False)
        return trove.restore_world(self.cfg, dump or KIT.pristine, kit=self.kit, log=self.log, **kw)

    def recover(self, **kw):
        kw.setdefault("running", False)
        return trove.recover(self.cfg, kit=self.kit, log=self.log, **kw)

    def rollback(self, **kw):
        kw.setdefault("running", False)
        return trove.rollback_world(self.cfg, kit=self.kit, log=self.log, **kw)

    def interrupted(self, step, **kw):
        hooks = dict(kw.pop("hooks", {}), stop_after=step, on=self.remember)
        with self.assertRaises(trove.Interrupted):
            self.restore(hooks=hooks, **kw)

    def refused(self, code, fn, *args, **kw):
        with self.assertRaises(trove.TroveRefusal) as caught:
            fn(*args, **kw)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return str(caught.exception)

    def journal(self):
        return trove.restore_pending(self.kit)

    def folders(self):
        return sorted(n for n in os.listdir(self.mdb) if n.startswith("data"))

    def guard(self):
        return trove.guard_state(self.mdb, self.kit)

    def level(self):
        return int(KIT.root_rows("SELECT mlvl FROM char_stats WHERE charid = ?", (CHAR,), database=WORLD)[0][0])

    def admin_rows(self):
        return KIT.root_rows("SELECT action, operator FROM warehouse_admin ORDER BY id", database=WORLD)

    def is_the_backup(self, old_epoch=(111111, 222222)):
        """The world in use is the pristine backup in everything but the epoch and the audit record."""
        s = KIT.summary()
        self.assertEqual((s["max_log_id"], s["items"]), (3, 2))
        self.assertEqual([(a["puts"], a["takes"], a["voids"], a["rev"]) for a in s["accounts"]], [(2, 0, 1, 2)])
        self.assertEqual(self.level(), 30)
        self.assertEqual(trove.fence_issues(trove.cli_runner(self.cfg, database=WORLD, root=True)), [])
        self.assertEqual((len(KIT.triggers()), KIT.broken()), (9, []))
        self.assertNotEqual(tuple(KIT.epoch()), tuple(old_epoch))
        in_bags = int(KIT.root_rows("SELECT COALESCE(SUM(quantity), 0) FROM char_inventory WHERE itemId = 4112", database=WORLD)[0][0])
        in_trove = int(KIT.root_rows("SELECT COALESCE(SUM(quantity), 0) FROM warehouse_item WHERE itemid = 4112", database=WORLD)[0][0])
        self.assertEqual((in_bags, in_trove), (17, 7))

    def is_the_world_of_before(self, played, started=False):
        """The played world, exactly: started if need be, then its XITrove state, level and epoch."""
        if not KIT.listening():
            KIT.start_server()
        self.assertEqual((KIT.summary(), self.level(), KIT.epoch()), (played, 45, [111111, 222222]))
        self.assertEqual((len(KIT.triggers()), KIT.broken()), (9, []))
        self.assertEqual(self.folders(), ["data"])

    def closed(self):
        """While a restore is unfinished: nothing starts, nothing is created, nothing loads."""
        self.assertFalse(trove.gate_before_database(self.cfg, self.kit)["start"])
        self.assertFalse(trove.start_gate(self.cfg, self.kit, {"xitrove": True}, log=lambda line: None)["start"])
        for call in (lambda: launcher_setup.start_mariadb(self.mdb, self.cfg["db_port"]),
                     lambda: launcher_setup.init_mariadb(self.mdb, "x", self.cfg["db_port"])):
            with self.assertRaises(RuntimeError):
                call()
        self.refused("restore", trove.restore_world, self.cfg, KIT.pristine, kit=self.kit, running=False)
        self.refused("restore", trove.restore_dump, self.cfg, KIT.pristine, kit=self.kit, running=False)
        self.refused("restore", trove.verified_unlock, self.cfg, ACC, "tester", kit=self.kit, running=False)
        self.refused("restore", trove.guard_replace, lambda *a: [], CHAR, None, None, kit=self.kit)
        with self.assertRaises(RuntimeError):
            trove.dump_database(self.cfg, os.path.join(self.kit, "backups", "db-during.sql"), kit=self.kit, running=False)
        self.refused("running", self.recover, running=True)
        self.refused("running", self.rollback, running=True)

    def open_again(self):
        self.assertIsNone(self.journal())
        self.assertEqual(self.guard(), "free")
        self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])
        if not KIT.listening():
            KIT.start_server()
        self.assertTrue(trove.preflight(trove.cli_runner(self.cfg), self.kit)["start"])

    def previous(self):
        return [n for n in self.folders() if n.startswith(trove.OLD_PREFIX)]


# ---------------------------------------------------------------------------------------------------------------------
class Restore(World):
    def test_a_full_restore(self):
        self.play_on()
        played = KIT.summary()
        before = trove._instance_facts(self.cfg, subprocess.run)
        ini = open(os.path.join(KIT.data, "my.ini"), "rb").read()
        seen = []
        out = self.restore(operator="tester", hooks={"on": self.remember}, confirm=lambda info: seen.append(info) or True)
        self.assertEqual((out["outcome"], out["lost"]), ("restored", {"put": 2, "take": 1, "void": 1}))
        self.assertIn("3 XITrove transfer(s) and 1 cancellation(s)", seen[0]["text"])
        self.is_the_backup()
        self.assertEqual(KIT.epoch(), out["epoch"])
        self.assertEqual(self.admin_rows(), [("restore", "tester")])
        self.assertIsNone(self.journal())
        self.assertEqual(self.guard(), "free")
        # exactly two folders: the new world, and the folder of before - which is, byte for byte, what was stopped
        self.assertEqual(self.folders(), ["data", out["previous"]])
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, out["previous"])), self.hashes["stopped"])
        self.assertNotEqual(played, KIT.summary())
        # the new database is the kit's: same version, settings, default character set, game user and rights, option file
        self.assertEqual(trove._instance_facts(self.cfg, subprocess.run), before)
        self.assertEqual(open(os.path.join(KIT.data, "my.ini"), "rb").read(), ini)
        self.assertEqual(trove.cli_runner(self.cfg)("SELECT COUNT(*) FROM chars")[0][0], "2")          # the game's own user
        self.assertEqual(KIT.root_rows("SELECT COUNT(*) FROM mysql.user WHERE user = 'root' AND authentication_string = ''")[0][0], "0")
        self.assertEqual(trove._read_marker(KIT.data)["id"], out["previous"][len(trove.OLD_PREFIX):])
        self.assertFalse(KIT.setting_in_file())                      # XITrove off until the next start has checked it
        log = [json.loads(line) for line in open(os.path.join(self.kit, "backups", trove.RESTORE_LOG), encoding="utf-8")]
        self.assertEqual([(e["previous"], e["new_epoch"], e["operator"], e["unstartable"]) for e in log], [(out["previous"], out["epoch"], "tester", False)])
        self.assertIn(f"{out['epoch'][0]}/{out['epoch'][1]}", open(os.path.join(self.kit, "backups", trove.EPOCH_LOG), encoding="utf-8").read())
        self.open_again()

    def test_nothing_that_changes_anything_is_sent_to_the_database_in_use(self):
        self.play_on()
        port, sent = f"--port={self.cfg['db_port']}", []

        def run(cmd, **kw):
            if port in cmd:
                text = kw.get("input")
                if text is None and kw.get("stdin") is not None:
                    text = b"(a file)"
                sent.append(text.decode("utf-8", "replace").strip())
            return subprocess.run(cmd, **kw)
        swapped = []
        self.restore(run=run, hooks={"on": lambda step: swapped.append(len(sent)) if step == "renamed-2" else None})
        before, after = sent[:swapped[0]], sent[swapped[0]:]
        self.assertGreater(len(before), 10)
        self.assertEqual([s for s in before if s == "SHUTDOWN;"], ["SHUTDOWN;"])          # stopped once, cleanly
        for statement in before + after:                             # (after the exchange the same port is the new world: only read too)
            self.assertTrue(statement.upper().startswith(("SELECT ", "SHOW ", "CHECKSUM TABLE ")) or statement == "SHUTDOWN;", statement[:200])
        self.is_the_backup()

    def test_a_preview_and_a_cancelled_restore_leave_nothing(self):
        self.play_on()
        live, pid = KIT.checksums(), KIT.server_pids()
        info = trove.restore_consequences(self.cfg, KIT.pristine, kit=self.kit, running=False)
        self.assertEqual((info["preview"], info["lost"]), (True, {"put": 2, "take": 1, "void": 1}))
        self.assertIn("Nothing was changed", self.refused("cancelled", self.restore, confirm=lambda info: False))
        self.assertEqual((self.folders(), self.journal(), self.guard()), (["data"], None, "free"))
        self.assertEqual((KIT.checksums(), KIT.server_pids(), self.level()), (live, pid, 45))          # the same server, never stopped
        self.assertTrue(KIT.setting_in_file())

    def test_refused_before_anything_is_made(self):
        self.play_on()
        live = KIT.checksums()
        self.assertIn("Stop them", self.refused("running", self.restore, running=True))
        manifest = trove.manifest_path(KIT.pristine)
        good = open(manifest, encoding="utf-8").read()
        try:
            for change, word in ((lambda m: m.update(world_id="another-world"), "not a backup of this world"),
                                 (lambda m: m.update(servers_running=True), "while the game servers were running")):
                m = json.loads(good)
                change(m)
                json.dump(m, open(manifest, "w", encoding="utf-8"))
                self.assertIn(word, self.refused("backup", self.restore))
        finally:
            open(manifest, "w", encoding="utf-8").write(good)
        self.refused("check", self.restore, hooks={"disk_usage": lambda folder: shutil._ntuple_diskusage(10 ** 12, 10 ** 12, 1 << 20)})
        self.refused("check", self.restore, hooks={"disk_usage": lambda folder: (_ for _ in ()).throw(PermissionError(13, "denied"))})
        was = trove._tested_system
        trove._tested_system = lambda: False                         # (only the refusal: nothing of this was run on another system)
        try:
            self.assertIn("only done on Windows", self.refused("unsupported", self.restore))
        finally:
            trove._tested_system = was
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.checksums()), (["data"], None, "free", live))

    def test_the_folder_of_before_is_kept_until_the_operator_removes_it(self):
        self.play_on()
        out = self.restore()
        name = out["previous"]
        kept = KIT.folder_hash(os.path.join(self.mdb, name))
        self.assertEqual([p["name"] for p in trove.previous_folders(self.cfg)], [name])
        self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])             # it does not stand in the way of playing
        text = self.refused("previous", self.restore)                # ...but of the next restore
        self.assertIn(name, text)
        self.assertIn("discard-previous", text)
        self.refused("previous", trove.restore_dump, self.cfg, KIT.pristine, kit=self.kit, running=False, legacy=lambda c, p: self.fail("the old import"))
        # only that folder, only by its exact name
        for wrong in ("data", "", name[:-1], name + "x", "data-new-" + name[len(trove.OLD_PREFIX):], "..\\" + name, name.upper().replace("DATA", "data") + "/..",
                      trove.OLD_PREFIX + "20200101-000000-00000000"):
            self.assertIn("Nothing was removed", self.refused("check", trove.discard_previous, self.cfg, wrong, kit=self.kit, log=self.log))
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, name)), kept)
        self.assertEqual(self.folders(), ["data", name])
        # not while a program has a file of it open
        with open(os.path.join(self.mdb, name, "ibdata1"), "rb"):
            self.assertIn("in use", self.refused("check", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log))
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, name)), kept)
        # not while a restore is unfinished or running
        open(trove.journal_path(self.kit), "w").write("{}")
        self.refused("restore", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log)
        os.remove(trove.journal_path(self.kit))
        with trove._Busy(self.kit, "restore"):
            pass
        self.assertTrue(trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log))
        self.assertEqual(self.folders(), ["data"])
        self.is_the_backup()                                         # the world in use was not touched by the removal
        self.assertIn(name, open(os.path.join(self.kit, "backups", trove.RESTORE_LOG), encoding="utf-8").read().splitlines()[-1])
        self.play_on()
        self.assertEqual(self.restore()["outcome"], "restored")      # and now the next restore begins

    def test_a_removal_that_was_interrupted_is_finished_under_the_same_rules(self):
        out = self.restore()
        name = out["previous"]
        os.rename(os.path.join(self.mdb, name), os.path.join(self.mdb, name + ".discard"))
        os.remove(os.path.join(self.mdb, name + ".discard", "ibdata1"))                      # as if it had stopped part-way
        self.refused("previous", self.restore)
        self.assertTrue(trove.discard_previous(self.cfg, name + ".discard", kit=self.kit, log=self.log))
        self.assertEqual(self.folders(), ["data"])


# ---------------------------------------------------------------------------------------------------------------------
class Interruptions(World):
    """The launcher stops at a step (an exception there; nothing is cleaned up). Then: finish, or go back."""

    def stop_at(self, step):
        self.hashes.clear()
        self.play_on()
        played = KIT.summary()
        self.interrupted(step)
        return played

    def test_before_the_journal_only_a_guard_is_left_and_the_next_start_removes_it(self):
        played = self.stop_at("guard-written")
        self.assertEqual((self.journal(), self.guard(), self.folders()), (None, "leftover", ["data"]))
        self.assertEqual(self.recover()["outcome"], "nothing")
        self.refused("check", self.rollback)
        self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])             # PLAY: the guard goes
        self.assertEqual(self.guard(), "free")
        self.is_the_world_of_before(played)
        self.assertEqual(self.restore()["outcome"], "restored")

    def test_finish_from_every_step(self):
        for step in STEPS[1:]:
            with self.subTest(step=step):
                KIT.fresh()
                played = self.stop_at(step)
                if step == "journal-removed":                        # the journal is gone; the guard is what is left
                    self.assertEqual((self.journal(), self.guard()), (None, "leftover"))
                    self.assertEqual(self.recover()["outcome"], "nothing")
                    self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])
                    self.is_the_backup()
                    self.open_again()
                    continue
                self.closed()
                folders = self.folders()
                out = self.recover()
                if step in BUILDING:                                 # a folder that was being built is never continued
                    self.assertEqual(out["outcome"], "not-restored", step)
                    self.is_the_world_of_before(played)
                    self.assertTrue(KIT.setting_in_file())
                else:
                    self.assertEqual(out["outcome"], "restored", step)
                    self.is_the_backup()
                    self.assertEqual(self.folders(), ["data"] + self.previous())
                    self.assertEqual(len(self.previous()), 1)
                    if "stopped" in self.hashes:
                        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, self.previous()[0])), self.hashes["stopped"], step)
                    self.assertEqual(self.admin_rows(), [("restore", "")])
                    self.assertEqual(len(open(os.path.join(self.kit, "backups", trove.RESTORE_LOG), encoding="utf-8").readlines()), 1, step)
                self.open_again()
                self.assertEqual(self.recover()["outcome"], "nothing")
                del folders

    def test_go_back_from_every_step(self):
        for step in STEPS[1:]:
            with self.subTest(step=step):
                KIT.fresh()
                played = self.stop_at(step)
                if step == "journal-removed":                        # the restore is complete: there is no way back any more
                    self.refused("check", self.rollback)
                    self.is_the_backup()
                    continue
                self.closed()
                out = self.rollback()
                moved = step in BETWEEN + SWAPPED + DONE             # the folder in use had been set aside
                self.assertEqual(out["outcome"], "rolled-back" if moved else "not-restored", step)
                self.assertEqual((self.journal(), self.guard(), self.folders()), (None, "free", ["data"]), step)
                if "stopped" in self.hashes:                         # ...and is back, byte for byte as it was stopped
                    self.assertEqual(KIT.folder_hash(), self.hashes["stopped"], step)
                self.assertEqual(trove._read_marker(KIT.data), {}, step)
                self.is_the_world_of_before(played)
                self.assertTrue(KIT.setting_in_file(), step)
                log = os.path.join(self.kit, "backups", trove.RESTORE_LOG)
                if step == "logged":                                 # its line was written already: the log also says it was taken back
                    lines = [json.loads(line) for line in open(log, encoding="utf-8")]
                    self.assertEqual([bool(entry.get("rolled_back")) for entry in lines], [False, True])
                    self.assertEqual(lines[0]["id"], lines[1]["id"])
                else:
                    self.assertFalse(os.path.exists(log), step)
                self.open_again()

    def test_the_way_back_interrupted_at_each_of_its_steps(self):
        for first, step in (("started", "back-intent"), ("started", "back-renamed-1"), ("started", "back-renamed"), ("renamed-1", "back-intent"),
                            ("renamed-1", "back-renamed")):
            for then in ("recover", "rollback"):                     # a direction taken backwards is kept, whoever continues
                with self.subTest(first=first, step=step, then=then):
                    KIT.fresh()
                    played = self.stop_at(first)
                    with self.assertRaises(trove.Interrupted):
                        self.rollback(hooks={"stop_after": step})
                    self.assertTrue(self.journal()["back"])
                    self.closed()
                    self.assertEqual(getattr(self, then)()["outcome"], "rolled-back")
                    self.assertEqual((self.journal(), self.guard(), self.folders()), (None, "free", ["data"]))
                    self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
                    self.is_the_world_of_before(played)

    def test_finishing_interrupted_again_and_again(self):
        played = self.stop_at("ready")
        del played
        for step in ("old-stopped", "renamed-1", "renamed-2", "started", "verified", "logged"):
            with self.assertRaises(trove.Interrupted):
                self.recover(hooks={"stop_after": step, "on": self.remember})
            self.closed()
        self.assertEqual(self.recover()["outcome"], "restored")
        self.is_the_backup()
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, self.previous()[0])), self.hashes["stopped"])
        self.open_again()


# ---------------------------------------------------------------------------------------------------------------------
class Layouts(World):
    """What is on disk decides. A layout that this restore cannot have left is refused, and nothing in it is touched."""

    def state(self):
        return {name: sorted(os.listdir(os.path.join(self.mdb, name)))[:400] for name in self.folders()}, json.dumps(self.journal(), sort_keys=True)

    def refused_untouched(self, code):
        before = self.state()
        for action in (self.recover, self.rollback):
            text = self.refused(code, action)
            self.assertEqual(self.state(), before)
        self.closed()
        return text

    def test_layouts_that_are_not_of_this_restore(self):
        cases = {
            "the folder in use is gone although nothing was renamed": ("ready", lambda j: (KIT.stop_everything(), os.rename(KIT.data, os.path.join(self.mdb, "elsewhere")))),
            "the new folder is gone between the renames": ("renamed-1", lambda j: os.rename(os.path.join(self.mdb, j["names"]["new"]), os.path.join(self.mdb, "elsewhere"))),
            "the folder of before is gone between the renames": ("renamed-1", lambda j: os.rename(os.path.join(self.mdb, j["names"]["before"]), os.path.join(self.mdb, "elsewhere"))),
            "another restore's folder lies beside it": ("ready", lambda j: os.mkdir(os.path.join(self.mdb, "data-new-20200101-000000-00000000"))),
            "the folder named data is not the one the restore built": ("renamed-2", lambda j: os.remove(os.path.join(KIT.data, trove.MARKER))),
            "the folder of before is gone after the exchange": ("started", lambda j: (KIT.stop_everything(), os.rename(
                os.path.join(self.mdb, j["names"]["before"]), os.path.join(self.mdb, "elsewhere")))),
        }
        for name, (step, damage) in cases.items():
            with self.subTest(case=name):
                KIT.fresh()
                self.play_on()
                self.interrupted(step)
                damage(self.journal())
                self.assertIn("Nothing was touched", self.refused_untouched("mixed"))

    def test_a_journal_that_cannot_be_used_and_a_folder_that_is_not_the_journals(self):
        self.play_on()
        self.interrupted("ready")
        good = open(trove.journal_path(self.kit), encoding="utf-8").read()
        journal = json.loads(good)

        def with_journal(change):
            j = json.loads(good)
            change(j)
            open(trove.journal_path(self.kit), "w", encoding="utf-8").write(json.dumps(j))

        try:
            # names that are not exactly the ones its id gives: a journal can never point a rename or a deletion elsewhere
            for change in (lambda j: j["names"].update(new="data"), lambda j: j["names"].update(before="..\\..\\kit"),
                           lambda j: j["names"].update(failed="data-before-restore-" + j["id"]), lambda j: j.update(id="../x"),
                           lambda j: j.update(format=3), lambda j: j.update(phase="importing"), lambda j: j.pop("target"),
                           lambda j: j.pop("mariadb_dir")):
                with_journal(change)
                self.refused_untouched("mixed")
            open(trove.journal_path(self.kit), "w").write("{ not json")
            self.refused_untouched("mixed")
        finally:
            open(trove.journal_path(self.kit), "w", encoding="utf-8").write(good)
        # the launcher is set up for another MariaDB folder or database than the journal's
        other = os.path.join(KIT.tmp, "other-mariadb")
        os.makedirs(os.path.join(other, "data"), exist_ok=True)
        for cfg in (dict(self.cfg, mariadb_dir=other), dict(self.cfg, db_name="another"), {k: v for k, v in self.cfg.items() if k != "mariadb_dir"}):
            for action in (trove.recover, trove.rollback_world):
                with self.assertRaises(trove.TroveRefusal) as caught:
                    action(cfg, kit=self.kit, running=False, log=self.log)
                self.assertEqual(caught.exception.code, "identity")
        self.assertEqual(os.listdir(os.path.join(other, "data")), [])
        # the folder does not carry this restore's guard
        guard = os.path.join(self.mdb, trove.GUARD)
        kept = open(guard, encoding="utf-8").read()
        for text in (None, json.dumps({"id": "20200101-000000-00000000", "kit": self.kit}), "{ not json"):
            os.remove(guard)
            if text is not None:
                open(guard, "w", encoding="utf-8").write(text)
            self.assertIn("guard", self.refused("identity", self.recover))
            self.refused("identity", self.rollback)
            if text is None:
                open(guard, "w").write("x")
        open(guard, "w", encoding="utf-8").write(kept)
        self.assertEqual(self.recover()["outcome"], "restored")
        self.is_the_backup()
        self.assertEqual(journal["phase"], "ready")


# ---------------------------------------------------------------------------------------------------------------------
class Renames(World):
    def failing(self, which, times=10 ** 6):
        """A rename function that refuses the `which`-th rename of the restore (1 or 2) `times` times, as Windows does
        while a program holds a file in the folder (error 32, nothing moved)."""
        calls = {"n": 0, "refused": 0}

        def rename(source, target):
            if os.path.basename(target).startswith(trove.OLD_PREFIX if which == 1 else "data") and (which == 1 or os.path.basename(target) == "data"):
                if calls["refused"] < times:
                    calls["refused"] += 1
                    raise PermissionError(13, "The process cannot access the file because it is being used by another process")
            calls["n"] += 1
            os.rename(source, target)
        return rename, calls

    def test_a_rename_that_is_refused_moves_nothing_and_is_never_replaced_by_copying(self):
        for which, phase, folders_then in ((1, "swap-1", 2), (2, "swap-2", 2)):
            for then in ("recover", "rollback"):
                with self.subTest(which=which, then=then):
                    KIT.fresh()
                    self.play_on()
                    played = KIT.summary()
                    rename, calls = self.failing(which)
                    text = self.refused("interrupted", self.restore, hooks={"rename": rename, "rename_wait": 1.2, "on": self.remember})
                    self.assertIn("could not be renamed", text)
                    self.assertIn("journal is kept", text)
                    self.assertGreaterEqual(calls["refused"], 2)     # it was tried again, then given up
                    journal = self.journal()
                    self.assertEqual(journal["phase"], phase)
                    names = journal["names"]
                    self.assertEqual(self.folders(), sorted(["data", names["new"]] if which == 1 else [names["before"], names["new"]]))
                    self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, "data" if which == 1 else names["before"])), self.hashes["stopped"])
                    self.closed()
                    if then == "recover":
                        self.assertEqual(self.recover()["outcome"], "restored")
                        self.is_the_backup()
                        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, names["before"])), self.hashes["stopped"])
                    else:
                        self.assertEqual(self.rollback()["outcome"], "not-restored" if which == 1 else "rolled-back")
                        self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
                        self.is_the_world_of_before(played)
                    self.open_again()

    def test_a_rename_refused_for_a_moment_is_tried_again(self):
        self.play_on()
        rename, calls = self.failing(1, times=2)
        self.assertEqual(self.restore(hooks={"rename": rename})["outcome"], "restored")
        self.assertEqual(calls["refused"], 2)
        self.is_the_backup()

    def test_a_file_that_is_really_held_open_stops_the_exchange(self):
        self.play_on()
        held = []

        def hold(step):
            self.remember(step)
            if step == "swap-2-intent":                              # a program has a file of the new folder open
                held.append(open(os.path.join(self.mdb, self.journal()["names"]["new"], "ibdata1"), "rb"))
        try:
            text = self.refused("interrupted", self.restore, hooks={"on": hold, "rename_wait": 1.5})
            self.assertIn("could not be renamed", text)
            journal = self.journal()
            self.assertEqual(self.folders(), sorted([journal["names"]["before"], journal["names"]["new"]]))      # nothing moved
            self.closed()
            self.refused("interrupted", self.recover, hooks={"rename_wait": 1.0})                                # still held: still refused
        finally:
            for handle in held:
                handle.close()
        self.assertEqual(self.recover()["outcome"], "restored")
        self.is_the_backup()
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, self.previous()[0])), self.hashes["stopped"])

    def test_the_launchers_process_is_killed_between_the_two_renames(self):
        """REAL: a second process runs the restore and is ended by the system between the renames."""
        self.play_on()
        played = KIT.summary()
        for then in ("recover", "rollback"):
            with self.subTest(then=then):
                if then == "rollback":
                    KIT.fresh()
                    self.play_on()
                    played = KIT.summary()
                child = subprocess.Popen([sys.executable, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "trove_child.py")],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    child.stdin.write(json.dumps({"do": "restore", "kit": self.kit, "cfg": self.cfg, "dump": KIT.pristine, "hold_at": "renamed-1"}) + "\n")
                    child.stdin.flush()
                    self.assertEqual(child.stdout.readline().strip(), "at", child.stderr.read() if child.poll() is not None else "")
                    self.assertIsNotNone(trove.busy(self.kit))       # it holds the lock while it works
                finally:
                    child.kill()
                    child.wait()
                    for stream in (child.stdin, child.stdout, child.stderr):
                        stream.close()
                for _ in range(100):                                 # (the Python that held the lock is a child of the killed one)
                    if trove.busy(self.kit) is None:
                        break
                    time.sleep(0.1)
                journal = self.journal()
                self.assertEqual(journal["phase"], "swap-1")
                self.assertEqual(self.folders(), sorted([journal["names"]["before"], journal["names"]["new"]]))  # no folder named "data"
                stopped = KIT.folder_hash(os.path.join(self.mdb, journal["names"]["before"]))
                self.closed()
                self.assertFalse(os.path.exists(KIT.data))           # ...and nothing made one
                if then == "recover":
                    self.assertEqual(self.recover()["outcome"], "restored")
                    self.is_the_backup()
                    self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, journal["names"]["before"])), stopped)
                else:
                    self.assertEqual(self.rollback()["outcome"], "rolled-back")
                    self.assertEqual(KIT.folder_hash(), stopped)
                    self.is_the_world_of_before(played)
                self.open_again()


# ---------------------------------------------------------------------------------------------------------------------
class NewFolderFails(World):
    """Whatever goes wrong while the new folder is built or checked: it is deleted, and the world in use was never touched."""

    def nothing_changed(self, live, pids, code="failed", **kw):
        text = self.refused(code, self.restore, **kw)
        self.assertIn("Nothing was changed", text)
        self.assertEqual((self.folders(), self.journal(), self.guard()), (["data"], None, "free"))
        self.assertEqual((KIT.checksums(), KIT.server_pids(), self.level()), (live, pids, 45))
        self.assertTrue(KIT.setting_in_file())
        return text

    def test_failures_while_building_and_checking(self):
        self.play_on()
        live, pids = KIT.checksums(), KIT.server_pids()

        def broken_import(cfg2, path):
            raise RuntimeError("ERROR 1005 (HY000) at line 40: Can't create table")

        def killed_import(cfg2, path):                               # REAL: the second server is ended while the backup is read in
            tool, _env = trove._client(cfg2, "mariadb")
            with open(path, "rb") as handle:
                process = subprocess.Popen(tool + trove._client_args(cfg2, root=True) + ["--skip-reconnect", WORLD], stdin=handle,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=trove._client_env(cfg2, root=True))
                time.sleep(0.5)
                new = os.path.join(self.mdb, self.journal()["names"]["new"])
                for name in os.listdir(new):
                    if name.lower().endswith(".pid"):
                        subprocess.run(["taskkill", "/F", "/PID", open(os.path.join(new, name)).read().strip()], capture_output=True)
                process.wait(timeout=60)
            time.sleep(1.5)                                          # (the ended server's files are free a moment later)
            raise RuntimeError("the second database server died during the import")

        def tamper(step):
            if step == "finalized":                                  # the copy changes after it was described
                cfg2 = trove._second_cfg(self.cfg, self.journal()["port2"])
                trove.run_sql(cfg2, "UPDATE char_stats SET mlvl = 99;\n", database=WORLD, root=True)

        def other_charset(step):
            if step == "marker-written":                             # the stopped copy's database settings are not the kit's
                with open(os.path.join(self.mdb, self.journal()["names"]["new"], WORLD, "db.opt"), "w") as handle:
                    handle.write("default-character-set=latin1\ndefault-collation=latin1_swedish_ci\n")

        taken = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        taken.bind(("127.0.0.1", 0))
        taken.listen(1)
        try:
            self.assertIn("Can't create table", self.nothing_changed(live, pids, hooks={"import": broken_import}))
            self.nothing_changed(live, pids, hooks={"import": killed_import})
            self.assertIn("already answering", self.nothing_changed(live, pids, hooks={"port2": lambda: taken.getsockname()[1]}))
            self.assertIn("did not pass its checks", self.nothing_changed(live, pids, hooks={"on": tamper}))
            self.assertIn("after a restart", self.nothing_changed(live, pids, hooks={"on": other_charset}))
        finally:
            taken.close()
        self.assertEqual(self.restore()["outcome"], "restored")      # and after all that a restore simply works
        self.is_the_backup()

    def test_a_backup_that_does_not_hold_what_its_manifest_says(self):
        self.play_on()
        live, pids = KIT.checksums(), KIT.server_pids()
        path = os.path.join(self.kit, "backups", "db-m.sql")
        shutil.copyfile(KIT.pristine, path)
        manifest = json.load(open(trove.manifest_path(KIT.pristine), encoding="utf-8"))
        manifest["file"] = "db-m.sql"
        manifest["summary"]["accounts"][0]["rev"] = 99
        json.dump(manifest, open(trove.manifest_path(path), "w", encoding="utf-8"))
        self.assertIn("does not match its manifest", self.nothing_changed(live, pids, code="backup", dump=path))


# ---------------------------------------------------------------------------------------------------------------------
class Gate(World):
    """Nothing starts MariaDB or creates a data folder while a restore is unfinished - whoever asks."""

    def not_started(self):
        for call in (lambda: launcher_setup.start_mariadb(self.mdb, self.cfg["db_port"]), lambda: launcher_setup.start_portable(self.cfg),
                     lambda: launcher_setup.init_mariadb(self.mdb, "x", self.cfg["db_port"])):
            with self.assertRaises(RuntimeError):
                call()

    def test_the_folder_is_missing_and_restore_folders_lie_beside_it(self):
        KIT.stop_everything()
        aside = os.path.join(self.mdb, "data-before-restore-20261201-120000-0a0b0c0d")
        os.rename(KIT.data, aside)
        self.assertEqual(launcher_setup.restore_guard(self.mdb), None)                       # no guard file, no journal: the layout alone
        self.not_started()
        self.assertFalse(os.path.exists(KIT.data))                   # no new, empty database was made
        gate = trove.gate_before_database(self.cfg, self.kit)
        self.assertEqual(gate["start"], False)
        self.assertIn("missing", gate["message"])
        os.rename(aside, KIT.data)
        KIT.start_server()
        self.assertEqual(self.level(), 30)
        # a kit that never had a database (no restore folders): set-up may still create one
        empty = os.path.join(KIT.tmp, "empty-mariadb")
        os.makedirs(empty, exist_ok=True)
        launcher_setup.require_no_restore_guard(empty, creating=True)

    def test_a_guard_of_another_launcher_folder(self):
        self.play_on()
        live = KIT.checksums()
        guard = os.path.join(self.mdb, trove.GUARD)
        for text in (json.dumps({"id": "20261201-120000-0a0b0c0d", "kit": os.path.join(KIT.tmp, "another-kit")}), "{ not json", json.dumps([1])):
            open(guard, "w", encoding="utf-8").write(text)
            self.assertEqual(self.guard(), "foreign")
            self.not_started()
            self.assertFalse(trove.gate_before_database(self.cfg, self.kit)["start"])
            self.assertFalse(trove.start_gate(self.cfg, self.kit, {"xitrove": False}, log=self.log)["start"])
            self.assertIn("no record of it", self.refused("marked", self.restore))
            self.refused("marked", trove.guard_replace, trove.cli_runner(self.cfg), CHAR, None, None, kit=self.kit)
            self.refused("marked", trove.guard_new, trove.cli_runner(self.cfg), CHAR, ACC, None, None, kit=self.kit)
            self.refused("marked", trove.verified_unlock, self.cfg, ACC, "tester", kit=self.kit, running=False)
            with self.assertRaises(RuntimeError) as caught:
                trove.dump_database(self.cfg, os.path.join(self.kit, "backups", "db-x.sql"), kit=self.kit, running=False)
            self.assertIn("No backup was made", str(caught.exception))
            self.assertEqual(self.recover()["outcome"], "nothing")   # this folder has nothing to finish
            self.assertTrue(os.path.exists(guard))                   # ...and does not remove what is not its own
        os.remove(guard)
        self.assertEqual((KIT.checksums(), self.folders()), (live, ["data"]))
        self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])

    def test_this_folders_own_leftover_guard(self):
        guard = os.path.join(self.mdb, trove.GUARD)
        mine = json.dumps({"id": "20261201-120000-0a0b0c0d", "kit": self.kit})
        open(guard, "w", encoding="utf-8").write(mine)
        self.assertEqual(self.guard(), "leftover")
        self.not_started()                                           # the low-level check does not judge whose it is
        self.assertTrue(trove.gate_before_database(self.cfg, self.kit)["start"])             # PLAY's first question removes it
        self.assertFalse(os.path.exists(guard))
        # ...but not when a folder lies there that a finished restore cannot have left
        open(guard, "w", encoding="utf-8").write(mine)
        os.mkdir(os.path.join(self.mdb, "data-new-20261201-120000-0a0b0c0d"))
        self.assertFalse(trove.gate_before_database(self.cfg, self.kit)["start"])
        self.assertTrue(os.path.exists(guard))
        self.refused("previous", self.restore)                       # (the folder that lies there is named first)

    def test_the_set_up_and_the_play_path_go_through_the_checked_functions(self):
        kit = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        setup = open(os.path.join(kit, "launcher_setup.py"), encoding="utf-8").read()
        body = lambda name: setup[setup.index(f"def {name}("):setup.index("\ndef ", setup.index(f"def {name}(") + 10)]
        for name in ("init_mariadb", "start_mariadb"):
            fn = body(name)
            self.assertLess(fn.index("require_no_restore_guard(mariadb_dir, guard"), fn.index("data = data or os.path.join(mariadb_dir, \"data\")"), name)
        self.assertIn("return start_mariadb(cfg[\"mariadb_dir\"]", body("start_portable"))
        run_setup = body("run_setup")
        self.assertIn("init_mariadb(mdb, keys[\"root\"], keys[\"port\"], run=run)", run_setup)
        self.assertIn("start_mariadb(mdb, keys[\"port\"], popen=popen)", run_setup)
        # nothing else in the kit starts the server program or makes a data folder
        for name in os.listdir(kit):
            if name.endswith((".py", ".pyw")) and name != "launcher_setup.py":
                text = open(os.path.join(kit, name), encoding="utf-8", errors="replace").read()
                if name == "launcher_world_setup.py":           # (upstream's open-world set-up, integration 2026-12-02)
                    # it asks whether the server program is there (which starts nothing) and makes and starts the
                    # database with the two checked functions, as the player's set-up does
                    asks = 'os.path.isfile(setup.mariadb_exe(mdb, "mariadbd"))'
                    self.assertEqual(text.count(asks), 1, name)
                    text = text.replace(asks, "")
                    self.assertIn('setup.init_mariadb(mdb, keys["root"], keys["port"], run=run)', text, name)
                    self.assertIn('setup.start_mariadb(mdb, keys["port"], popen=popen)', text, name)
                self.assertNotIn('"mariadbd"', text, name)
                self.assertNotIn('"mariadb-install-db"', text, name)
        restore = open(os.path.join(kit, "launcher_trove.py"), encoding="utf-8").read()
        self.assertIn("launcher_setup.init_mariadb(mariadb_dir, None, port2, data=new, guard=restore_id)", restore)
        self.assertEqual(restore.count("launcher_setup.start_mariadb("), 1)
        # the recovery path for a database that does not start is reachable from the command line only
        for name in ("launcher_gui.pyw", "launcher_pages.py", "server_update.py", "launcher_coop.py", "launcher_update.py", "setup_gm.py"):
            self.assertNotIn("unstartable", open(os.path.join(kit, name), encoding="utf-8", errors="replace").read(), name)


# ---------------------------------------------------------------------------------------------------------------------
class Unsupported(World):
    """What a restore could not carry into the new folder is a reason to refuse - never something to drop."""

    def test_things_the_restore_would_leave_behind(self):
        self.play_on()
        live = KIT.checksums()
        user = wt.USER
        cases = (
            ("another database", "CREATE DATABASE my_notes;", "DROP DATABASE my_notes;", "other databases"),
            ("a table in 'test'", "CREATE TABLE test.keep (id INT);", "DROP TABLE test.keep;", "'test'"),
            ("another account", "CREATE USER 'backup_tool'@'localhost' IDENTIFIED BY 'x';", "DROP USER 'backup_tool'@'localhost';", "accounts"),
            ("the game user at another host", f"CREATE USER '{user}'@'192.168.1.%' IDENTIFIED BY 'x';", f"DROP USER '{user}'@'192.168.1.%';", "accounts"),
            ("a right on another database", f"GRANT SELECT ON mysql.* TO '{user}'@'localhost';", f"REVOKE SELECT ON mysql.* FROM '{user}'@'localhost';", "rights"),
            ("a right on everything", f"GRANT RELOAD ON *.* TO '{user}'@'localhost';", f"REVOKE RELOAD ON *.* FROM '{user}'@'localhost';", "whole MariaDB"),
            ("a right on one table", f"GRANT SELECT ON mysql.db TO '{user}'@'localhost';", f"REVOKE SELECT ON mysql.db FROM '{user}'@'localhost';", "rights"),
            ("a view in the world", f"CREATE VIEW `{WORLD}`.v AS SELECT 1 AS one;", f"DROP VIEW `{WORLD}`.v;", "cannot carry"),
            # (review, finding 2) administrator accounts: only the ones MariaDB's installer makes, set up the way it sets them up
            ("an administrator account for another host", "CREATE USER 'root'@'10.0.0.5' IDENTIFIED BY 'x';\nGRANT ALL PRIVILEGES ON *.* TO 'root'@'10.0.0.5' WITH GRANT OPTION;",
             "DROP USER 'root'@'10.0.0.5';", "root@10.0.0.5"),
            ("an administrator account for every host", "CREATE USER 'root'@'%' IDENTIFIED BY 'x';", "DROP USER 'root'@'%';", "root@%"),
            ("an administrator account with fewer rights", "REVOKE SHUTDOWN ON *.* FROM 'root'@'::1';", "GRANT ALL PRIVILEGES ON *.* TO 'root'@'::1' WITH GRANT OPTION;",
             "not set up the way"),
            ("a role", "CREATE ROLE helpers;", "DROP ROLE helpers;", ""),
            # (review, finding 4) a comment on the game database is refused, not silently left behind
            ("a comment on the game database", f"ALTER DATABASE `{WORLD}` COMMENT 'my world, keep';", f"ALTER DATABASE `{WORLD}` COMMENT '';", "comment of its own"),
            ("a scheduled event", f"CREATE EVENT `{WORLD}`.e ON SCHEDULE EVERY 1 DAY DO SELECT 1;", f"DROP EVENT `{WORLD}`.e;", ""),
        )
        for name, make, undo, word in cases:
            with self.subTest(case=name):
                KIT.root_sql(make + "\nFLUSH PRIVILEGES;\n")
                try:
                    text = self.refused("unsupported", self.restore)
                    self.assertIn(word, text)
                    self.assertIn("Nothing was changed", text)
                    called = []
                    self.refused("unsupported", trove.restore_dump, self.cfg, KIT.pristine, kit=self.kit, running=False,
                                 legacy=lambda c, p: called.append(p) or True)
                    self.assertEqual(called, [])                     # a world with XITrove history: never the old import instead
                    self.assertEqual((self.folders(), self.journal(), self.guard()), (["data"], None, "free"))
                finally:
                    KIT.root_sql(undo + "\nFLUSH PRIVILEGES;\n")
        self.assertEqual(KIT.checksums(), live)
        self.assertEqual(self.restore()["outcome"], "restored")      # the plain installation is restored

    def test_configurations_that_are_not_the_kits_own_local_database(self):
        self.play_on()
        live = KIT.checksums()
        no_call = lambda *a, **k: self.fail("the database was asked")
        ini = os.path.join(self.mdb, "my.ini")
        cases = (
            ("on another computer", dict(self.cfg, db_host="192.0.2.10"), {}, "another computer"),
            ("a Windows service", dict(self.cfg, mariadb_service="MariaDB"), {}, "Windows service"),
            ("no MariaDB folder", dict(self.cfg, mariadb_dir=os.path.join(KIT.tmp, "nowhere")), {}, ""),
            ("not a fixed local disk", self.cfg, {"local_fixed": lambda folder: False}, "fixed disk"),
            ("settings from elsewhere", self.cfg, {"option_files": lambda folder: ["C:\\my.ini"]}, "C:\\my.ini"),
        )
        for name, cfg, hooks, word in cases:
            with self.subTest(case=name):
                with self.assertRaises(trove.TroveRefusal) as caught:
                    trove.restore_world(cfg, KIT.pristine, kit=self.kit, confirm=lambda info: True, running=False, log=self.log, run=no_call, hooks=hooks)
                self.assertIn(caught.exception.code, ("unsupported", "no-root"), str(caught.exception))
                self.assertIn(word, str(caught.exception))
        # a real option file beside the data folder
        open(ini, "w").write("[mysqld]\n")
        try:
            self.assertIn("my.ini", self.refused("unsupported", self.restore, run=no_call))
        finally:
            os.remove(ini)
        # the data folder is a link to another place
        link = os.path.join(KIT.tmp, "linked-mariadb")
        os.makedirs(link, exist_ok=True)
        shutil.copyfile(os.path.join(self.mdb, "xiforever-db.json"), os.path.join(link, "xiforever-db.json"))
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(link, "data"), KIT.data], capture_output=True, check=True)
        try:
            self.assertTrue(trove._is_link(os.path.join(link, "data")))
            self.assertFalse(trove._is_link(KIT.data))
            with self.assertRaises(trove.TroveRefusal) as caught:
                trove.restore_world(dict(self.cfg, mariadb_dir=link), KIT.pristine, kit=self.kit, confirm=lambda info: True, running=False, run=no_call)
            self.assertEqual(caught.exception.code, "unsupported")
            self.assertIn("link", str(caught.exception))
        finally:
            subprocess.run(["cmd", "/c", "rmdir", os.path.join(link, "data")], capture_output=True)
        # the option file in the data folder names another data folder
        own = os.path.join(KIT.data, "my.ini")
        kept = open(own, "rb").read()
        open(own, "wb").write(kept.replace(b"datadir=", b"datadir=C:/somewhere/else/"))
        try:
            self.assertIn("names another data folder", self.refused("unsupported", self.restore, run=no_call))
        finally:
            open(own, "wb").write(kept)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.checksums()), (["data"], None, "free", live))


# ---------------------------------------------------------------------------------------------------------------------
class Unstartable(World):
    """The recovery path for a database that does not start. REAL: the system file of the data folder is damaged."""

    def break_database(self):
        """A backup in the kit's backups folder, some play after it, and then a database that no longer starts."""
        path = os.path.join(self.kit, "backups", "db-manual-test.sql")
        trove.dump_database(self.cfg, path, kit=self.kit, running=False)
        self.play_on()
        KIT.stop_server()
        with open(os.path.join(KIT.data, "ibdata1"), "r+b") as handle:
            handle.write(os.urandom(1 << 16))
        with self.assertRaises(RuntimeError):
            launcher_setup.start_mariadb(self.mdb, self.cfg["db_port"], wait=40, _retry=False)
        self.assertFalse(KIT.listening())
        return path

    def test_a_database_that_does_not_start_is_replaced_only_on_explicit_confirmation(self):
        path = self.break_database()
        broken = KIT.folder_hash()
        # the usual restore cannot read it and says so; nothing is changed
        text = self.refused("check", self.restore, path)
        self.assertIn("could not be read", text)
        self.assertIn("does not start", text)
        # the recovery path: not without a confirmation, not as a preview, and a 'no' leaves nothing
        self.refused("check", trove.restore_world, self.cfg, path, kit=self.kit, running=False, unstartable=True)
        self.refused("check", trove.restore_world, self.cfg, path, kit=self.kit, running=False, unstartable=True, preview=True, confirm=lambda i: True)
        asked = []
        self.refused("cancelled", self.restore, path, unstartable=True, confirm=lambda info: asked.append(info) and False)
        info = asked[0]
        self.assertTrue(info["unstartable"])
        self.assertIsNone(info["lost"])                              # it cannot be counted, and is not made to look like zero
        self.assertGreaterEqual(len(info["unverified"]), 4)
        for word in ("nothing in it could be read", "accounts and rights", "could not be counted", "never deleted automatically"):
            self.assertIn(word, " ".join(info["unverified"]))
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", broken))
        # confirmed
        out = self.restore(path, unstartable=True, operator="tester", confirm=lambda info: True)
        self.assertEqual(out["outcome"], "restored")
        self.assertEqual(self.folders(), ["data", out["previous"]])
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, out["previous"])), broken)     # the folder of before: not one byte changed
        self.is_the_backup()
        self.assertEqual(KIT.epoch(), out["epoch"])
        detail = KIT.root_rows("SELECT detail, operator FROM warehouse_admin ORDER BY id DESC LIMIT 1", database=WORLD)[0]
        self.assertIn("did not start", detail[0])
        self.assertEqual(detail[1], "tester")
        self.assertTrue(json.loads(open(os.path.join(self.kit, "backups", trove.RESTORE_LOG), encoding="utf-8").readlines()[-1])["unstartable"])
        self.assertEqual(trove.cli_runner(self.cfg)("SELECT COUNT(*) FROM chars")[0][0], "2")
        self.open_again()

    def test_interrupted_and_taken_back_the_broken_folder_is_in_place_again_unchanged(self):
        path = self.break_database()
        broken = KIT.folder_hash()
        for step, outcome in (("validated", "not-restored"), ("ready", "not-restored"), ("renamed-1", "rolled-back"), ("started", "rolled-back")):
            with self.subTest(step=step):
                with self.assertRaises(trove.Interrupted):
                    self.restore(path, unstartable=True, hooks={"stop_after": step})
                self.closed()
                self.assertEqual(self.rollback()["outcome"], outcome)
                self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", broken))
        with self.assertRaises(trove.Interrupted):
            self.restore(path, unstartable=True, hooks={"stop_after": "renamed-1"})
        self.assertEqual(self.recover()["outcome"], "restored")      # ...and forward from between the renames
        self.is_the_backup()

    def test_what_cannot_be_established_is_refused(self):
        path = os.path.join(self.kit, "backups", "db-manual-test.sql")
        trove.dump_database(self.cfg, path, kit=self.kit, running=False)
        go = lambda p=path, **kw: self.restore(p, unstartable=True, **kw)
        # the database answers: this path is not for it
        self.assertIn("answers", self.refused("check", go))
        # it is stopped, and its own log says its last start went well
        KIT.stop_server()
        healthy = KIT.folder_hash()
        self.assertIn("does not show a start that failed", self.refused("check", go))
        # from here on its log shows a failed start (the last lines are made to say so; the folder is otherwise healthy)
        log = [os.path.join(KIT.data, n) for n in os.listdir(KIT.data) if n.lower().endswith(".err")][0]
        with open(log, "a", encoding="utf-8") as handle:
            handle.write("2026-12-01 12:00:00 0 [Note] Starting MariaDB 11.4.14-MariaDB as process 1\n2026-12-01 12:00:00 0 [ERROR] Aborting\n")
        base = KIT.folder_hash()
        # a backup of another database name, of another world than this kit's newest backup, or with nothing to compare it with
        manifest = trove.manifest_path(path)
        good = open(manifest, encoding="utf-8").read()
        for change, word in ((lambda m: m.update(database="another"), "another database"), (lambda m: m.update(world_id=None), "cannot be established")):
            m = json.loads(good)
            change(m)
            json.dump(m, open(manifest, "w", encoding="utf-8"))
            self.assertIn(word, self.refused("backup", go))
        open(manifest, "w", encoding="utf-8").write(good)
        newer = os.path.join(self.kit, "backups", "db-newer.sql")
        m = json.loads(good)
        m.update(world_id="another-world", made="2099-01-01T00:00:00", file="db-newer.sql")
        json.dump(m, open(trove.manifest_path(newer), "w", encoding="utf-8"))
        self.assertIn("cannot be established", self.refused("backup", go))
        os.remove(trove.manifest_path(newer))
        outside = os.path.join(KIT.tmp, "elsewhere.sql")             # a backup from outside this kit, of a world this kit has no backup of
        shutil.copyfile(path, outside)
        m = json.loads(good)
        m.update(world_id="another-world", file="elsewhere.sql")
        json.dump(m, open(trove.manifest_path(outside), "w", encoding="utf-8"))
        self.assertIn("cannot be established", self.refused("backup", go, outside))
        # the folder holds another database, or 'test' is not empty, or the game database's folder is not there
        os.mkdir(os.path.join(KIT.data, "my_notes"))
        self.assertIn("other databases", self.refused("unsupported", go))
        os.rmdir(os.path.join(KIT.data, "my_notes"))
        open(os.path.join(KIT.data, "test", "keep.frm"), "w").close()
        self.assertIn("'test'", self.refused("unsupported", go))
        os.remove(os.path.join(KIT.data, "test", "keep.frm"))
        self.assertIn("was not found", self.refused("check", lambda: trove.restore_world(dict(self.cfg, db_name="another"), path, kit=self.kit,
                                                                                              confirm=lambda i: True, running=False, unstartable=True)))
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", base))
        del healthy



# ---------------------------------------------------------------------------------------------------------------------
class ReviewCorrections(World):
    """The corrections of the independent review of the directory restore, and the coverage it asked to have back."""

    def stop_at(self, step, **kw):
        self.hashes.clear()
        self.play_on()
        played = KIT.summary()
        self.interrupted(step, **kw)
        return played

    def still_closed(self, phase):
        journal = self.journal()
        self.assertEqual((journal["phase"], self.guard()), (phase, "journal"))               # neither safety file was removed
        self.closed()

    # ----- finding 1: recovery from a journal that says 'verified' checks the world again -----
    def test_1_a_verified_journal_is_not_believed_without_a_new_check(self):
        port = f"--port={self.cfg['db_port']}"
        for step in ("verified", "logged"):
            with self.subTest(step=step, case="the restored world was changed"):
                KIT.fresh()
                played = self.stop_at(step)
                KIT.root_sql("UPDATE char_stats SET mlvl = 99;\n", database=WORLD)
                text = self.refused("interrupted", self.recover)
                self.assertIn("did not pass its checks", text)
                self.still_closed("verified")
                self.refused("interrupted", self.recover)            # ...as often as it is asked
                self.still_closed("verified")
                self.assertEqual(self.rollback()["outcome"], "rolled-back")                  # and it is not a dead end
                self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
                self.is_the_world_of_before(played)
                self.open_again()
        with self.subTest(case="the restored database does not answer"):
            KIT.fresh()
            self.stop_at("verified")
            KIT.stop_server()
            taken = socket.socket(socket.AF_INET, socket.SOCK_STREAM)                         # something else sits on the port: no database
            taken.bind(("127.0.0.1", self.cfg["db_port"]))
            taken.listen(1)
            try:
                self.refused("interrupted", self.recover)
                self.assertEqual((self.journal()["phase"], self.guard()), ("verified", "journal"))
            finally:
                taken.close()
            sent = []

            def run(cmd, **kw):
                if port in cmd:
                    sent.append((kw.get("input") or b"").decode("utf-8", "replace").strip())
                return subprocess.run(cmd, **kw)
            self.assertEqual(self.recover(run=run)["outcome"], "restored")   # the unchanged world: started, CHECKED, then released
            self.assertTrue(any(s.startswith("CHECKSUM TABLE") for s in sent), sent[:5])
            self.assertTrue(any("warehouse_log" in s for s in sent))
            self.assertGreater(len(sent), 15)
            self.is_the_backup()
            self.open_again()

    # ----- finding 3: immediately before the database in use is stopped -----
    def test_3_game_servers_started_by_hand_while_the_new_folder_was_built(self):
        for then in ("recover", "rollback"):
            with self.subTest(then=then):
                KIT.fresh()
                self.play_on()
                played, pids = KIT.summary(), KIT.server_pids()
                state = {"running": False}
                text = self.refused("running", self.restore, running=lambda: state["running"],
                                    hooks={"on": lambda step: state.update(running=True) if step == "ready" else None})
                self.assertIn("nothing was exchanged", text)
                journal = self.journal()
                self.assertEqual((journal["phase"], self.folders()), ("ready", sorted(["data", journal["names"]["new"]])))
                self.assertEqual((KIT.server_pids(), self.level(), KIT.summary()), (pids, 45, played))    # the database in use was not stopped
                self.assertTrue(KIT.setting_in_file())               # ...and XITrove was not switched off under the running server
                self.refused("running", self.recover, running=True)
                self.refused("running", self.recover, running=lambda: True)
                self.assertEqual(KIT.server_pids(), pids)
                if then == "recover":
                    self.assertEqual(self.recover()["outcome"], "restored")
                    self.is_the_backup()
                else:
                    self.assertEqual(self.rollback()["outcome"], "not-restored")
                    self.assertEqual(KIT.server_pids(), pids)
                    self.is_the_world_of_before(played)
                self.open_again()

    def test_3_the_guard_is_no_longer_this_restores_when_the_exchange_is_due(self):
        self.play_on()
        pids = KIT.server_pids()
        guard = os.path.join(self.mdb, trove.GUARD)
        kept = []

        def replace(step):
            if step == "ready":
                kept.append(open(guard, encoding="utf-8").read())
                open(guard, "w", encoding="utf-8").write(json.dumps({"id": "20200101-000000-00000000", "kit": self.kit}))
        text = self.refused("identity", self.restore, hooks={"on": replace})
        self.assertIn("nothing was exchanged", text)
        self.assertEqual((self.journal()["phase"], KIT.server_pids(), self.level()), ("ready", pids, 45))
        os.remove(guard)                                             # ...or it is gone altogether
        self.refused("identity", self.recover)
        self.assertEqual((KIT.server_pids(), self.level()), (pids, 45))
        open(guard, "w", encoding="utf-8").write(kept[0])
        self.assertEqual(self.recover()["outcome"], "restored")
        self.is_the_backup()

    # ----- finding 5: a guard check that cannot be made is a refusal -----
    def test_5_the_shared_guard_check_fails_closed(self):
        def broken(sql, params=()):
            raise RuntimeError("ERROR 2013 (HY000): Lost connection to server during query")
        silent = lambda sql, params=(): []
        empty = lambda sql, params=(): [(None,)] if "@@datadir" in sql else []
        for q in (broken, silent, empty):
            for call in (lambda: trove.guard_replace(q, CHAR, None, None, kit=self.kit), lambda: trove.guard_new(q, CHAR, ACC, None, None, kit=self.kit),
                         lambda: trove.require_not_restoring_elsewhere(q, self.kit)):
                with self.assertRaises(trove.TroveRefusal) as caught:
                    call()
                self.assertEqual(caught.exception.code, "check")
                self.assertIn("Nothing was changed", str(caught.exception))
        # the limited game user of a real database can be asked, and with no guard there nothing is refused
        trove.require_not_restoring_elsewhere(trove.cli_runner(self.cfg), self.kit)
        # a guard file that cannot be read counts as somebody's guard
        open(os.path.join(self.mdb, trove.GUARD), "w").write("{ not json")
        self.refused("marked", trove.require_not_restoring_elsewhere, trove.cli_runner(self.cfg), self.kit)
        os.remove(os.path.join(self.mdb, trove.GUARD))
        # A database whose folder this computer cannot see (owner's decision, 2026-12-01):
        #   without any XITrove table - an installation that does not use XITrove - the kit's functions go on as before;
        #   with XITrove's tables the guard cannot be looked for, and the operation is refused
        elsewhere = lambda sql, params=(): [("/var/lib/mysql/",)] if "@@datadir" in sql else []
        trove.require_not_restoring_elsewhere(elsewhere, self.kit)
        self.assertEqual(trove.guard_replace(elsewhere, CHAR, None, None, kit=self.kit), "no-xitrove")

        def with_xitrove(tables):
            return lambda sql, params=(): ([("/var/lib/mysql/",)] if "@@datadir" in sql else
                                           [(t,) for t in tables] if "information_schema.tables" in sql else [])
        for tables in (trove.TABLES, trove.TABLES[:1]):               # complete, or only some of them
            q = with_xitrove(tables)
            for call in (lambda: trove.require_not_restoring_elsewhere(q, self.kit), lambda: trove.guard_replace(q, CHAR, None, None, kit=self.kit),
                         lambda: trove.guard_new(q, CHAR, ACC, None, None, kit=self.kit)):
                with self.assertRaises(trove.TroveRefusal) as caught:
                    call()
                self.assertEqual(caught.exception.code, "check")
                self.assertIn("cannot look at", str(caught.exception))

        def cannot_say(sql, params=()):
            if "@@datadir" in sql:
                return [("/var/lib/mysql/",)]
            raise RuntimeError("lost connection")
        self.refused("check", trove.require_not_restoring_elsewhere, cannot_say, self.kit)    # ...and "has it XITrove?" unanswered: refused
        # a backup and the verified unlock ask the same question of the real database
        down = dict(self.cfg, db_port=1)
        self.refused("check", trove.verified_unlock, down, ACC, "tester", kit=self.kit, running=False)
        with self.assertRaises(RuntimeError):
            trove.dump_database(down, os.path.join(self.kit, "backups", "db-x.sql"), kit=self.kit, running=False)

    # ----- coverage: a backup from before XITrove, and a world without XITrove -----
    def test_a_backup_from_before_xitrove_and_a_world_without_xitrove(self):
        before = os.path.join(KIT.tmp, "db-before-xitrove.sql")
        # (integration 2026-12-02: the server's module SQL ships warehouse_admin too, so a world from before XITrove has none of the five)
        KIT.root_sql("SET foreign_key_checks = 0;\n" + "".join(f"DROP TABLE IF EXISTS {t};\n" for t in trove.TABLES + (trove.ADMIN_TABLE,)), database=WORLD)
        q = trove.cli_runner(self.cfg, database=WORLD, root=True)
        self.assertEqual((trove.schema_state(q), trove.has_activity(q)), ("none", False))
        trove.dump_database(self.cfg, before, kit=self.kit, running=False)
        KIT.root_sql("UPDATE char_stats SET mlvl = 45;\n", database=WORLD)
        tables = KIT.tables()
        # a world without XITrove is restored: no audit table appears, the epoch is new
        out = self.restore(before)
        self.assertEqual(out["outcome"], "restored")
        self.assertEqual((KIT.tables(), self.level(), trove.schema_state(q), trove.has_table(q, trove.ADMIN_TABLE)), (tables, 30, "none", False))
        self.assertEqual(KIT.epoch(), out["epoch"])
        self.assertEqual(KIT.broken(), [])
        # such a world, and a file without a manifest: the old import is still what restore_dump calls
        loose = os.path.join(KIT.tmp, "db-no-manifest.sql")
        shutil.copyfile(before, loose)
        called = []
        self.assertTrue(trove.restore_dump(self.cfg, loose, kit=self.kit, running=False, legacy=lambda c, p: called.append(p) or True))
        self.assertEqual(called, [loose])
        # a world that HAS XITrove history is not put back to a backup from before XITrove
        KIT.fresh()
        self.play_on()
        live, pids = KIT.checksums(), KIT.server_pids()
        text = self.refused("backup", self.restore, before)
        self.assertIn("from before XITrove", text)
        self.assertIn("Nothing was changed", text)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.checksums(), KIT.server_pids()), (["data"], None, "free", live, pids))
        called.clear()
        self.refused("backup", trove.restore_dump, self.cfg, loose, kit=self.kit, running=False, legacy=lambda c, p: called.append(p) or True)
        self.assertEqual(called, [])                                 # ...and never by the old import either

    # ----- coverage: audit history a backup already holds; rows of the two finalized tables -----
    def test_audit_history_and_unrelated_rows_of_the_finalized_tables(self):
        self.play_on()
        self.restore(operator="first")
        for item in trove.previous_folders(self.cfg):
            trove.discard_previous(self.cfg, item["name"], kit=self.kit, log=self.log)
        KIT.root_sql("INSERT INTO server_variables (name, value) VALUES ('[Test]keep', 7);\n", database=WORLD)
        second = os.path.join(self.kit, "backups", "db-second.sql")
        trove.dump_database(self.cfg, second, kit=self.kit, running=False)
        self.play_on_again()
        live, pids = KIT.checksums(), KIT.server_pids()

        def tamper(statement):
            def at(step):
                if step == "finalized":
                    trove.run_sql(trove._second_cfg(self.cfg, self.journal()["port2"]), statement + "\n", database=WORLD, root=True)
            return {"on": at}
        for statement, word in (
                ("UPDATE server_variables SET value = 8 WHERE name = '[Test]keep';", "server_variables holds values"),
                ("UPDATE warehouse_admin SET operator = 'somebody' WHERE id = 1;", "audit records of the verified world were changed"),
                ("INSERT INTO warehouse_admin (accid, action, detail, state_before, state_after, operator) VALUES (0, 'restore', 'x', '{}', '{}', 'y');",
                 "exactly the one record")):
            with self.subTest(statement=statement[:40]):
                text = self.refused("failed", self.restore, second, hooks=tamper(statement))
                self.assertIn(word, text)
                self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.checksums(), KIT.server_pids()), (["data"], None, "free", live, pids))
        # untampered: the record the backup held is kept, exactly one is added, the unrelated row is what the backup held
        self.assertEqual(self.restore(second, operator="second")["outcome"], "restored")
        self.assertEqual(self.admin_rows(), [("restore", "first"), ("restore", "second")])
        self.assertEqual(KIT.root_rows("SELECT value FROM server_variables WHERE name = '[Test]keep'", database=WORLD), [("7",)])

    def play_on_again(self):
        conn = KIT.connect()
        try:
            tt.transfer(conn, ACC, CHAR, "put", 4112, 1)
            ct.run(conn, "UPDATE char_stats SET mlvl = 46 WHERE charid = ?", (CHAR,))
            conn.commit()
        finally:
            conn.close()

    # ----- coverage: a table that cannot be opened; a restored world that changed before it was activated -----
    def test_a_table_that_cannot_be_opened_is_seen_in_the_new_folder_and_in_place(self):
        self.play_on()
        live, pids = KIT.checksums(), KIT.server_pids()

        def lose_a_file(step):
            if step == "marker-written":                             # the new folder is stopped: one of a table's files goes
                os.remove(os.path.join(self.mdb, self.journal()["names"]["new"], WORLD, "fishing_area.MAI"))
        text = self.refused("failed", self.restore, hooks={"on": lose_a_file})
        self.assertIn("fishing_area", text)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.checksums(), KIT.server_pids()), (["data"], None, "free", live, pids))
        # the same after the exchange, before the world was checked in place
        played = KIT.summary()
        self.hashes.clear()
        self.interrupted("renamed-2")
        os.remove(os.path.join(KIT.data, WORLD, "fishing_area.MAI"))
        text = self.refused("interrupted", self.recover)
        self.assertIn("fishing_area", text)
        self.still_closed("swap-2")
        self.assertEqual(self.rollback()["outcome"], "rolled-back")
        self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
        self.is_the_world_of_before(played)

    def test_a_new_world_that_changed_between_ready_and_its_activation(self):
        played = self.stop_at("ready")
        journal = self.journal()
        new = os.path.join(self.mdb, journal["names"]["new"])
        cfg2 = trove._second_cfg(self.cfg, journal["port2"])
        launcher_setup.start_mariadb(self.mdb, journal["port2"], wait=90, data=new, guard=journal["id"])   # (as only the restore itself can)
        trove.run_sql(cfg2, "UPDATE char_stats SET mlvl = 99;\n", database=WORLD, root=True)
        KIT.stop_server(cfg2)
        text = self.refused("interrupted", self.recover, hooks={"on": self.remember})
        self.assertIn("did not pass its checks", text)
        self.still_closed("swap-2")
        self.assertEqual(self.rollback()["outcome"], "rolled-back")
        self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
        self.is_the_world_of_before(played)
        self.open_again()

    # ----- coverage: the command line itself -----
    def command(self, *args):
        """python launcher_trove.py <args>, in this process: (exit code, what it printed)."""
        with open(os.path.join(self.kit, "config.json"), "w", encoding="utf-8") as handle:
            json.dump(self.cfg, handle)
        said = io.StringIO()
        real = trove.servers_running
        trove.servers_running = lambda: False                        # (this PC's own game servers are not this test's business)
        try:
            with contextlib.redirect_stdout(said):
                code = trove.main(["launcher_trove.py"] + list(args))
        finally:
            trove.servers_running = real
        return code, said.getvalue()

    def test_the_command_line_discard_previous_and_status(self):
        code, text = self.command("discard-previous")
        self.assertEqual((code, "There is no folder of before a restore." in text), (0, True))
        self.play_on()
        name = self.restore()["previous"]
        code, text = self.command("status")
        self.assertEqual(code, 0)
        for word in ("restore journal: none", "restore guard in the database folder: none", "database folder: present", name, "discard-previous " + name,
                     "backup / restore lock: free", "XITrove tables: complete"):
            self.assertIn(word, text)
        code, text = self.command("discard-previous")                # asking shows it and removes nothing
        self.assertEqual(code, 0)
        self.assertIn(name, text)
        self.assertIn("cannot be undone", text)
        self.assertEqual(self.folders(), ["data", name])
        for wrong in ("data", name + "x", "..\\" + name):
            code, text = self.command("discard-previous", wrong)
            self.assertEqual(code, 2)
            self.assertIn("Nothing was removed", text)
        self.assertEqual(self.folders(), ["data", name])
        code, text = self.command("discard-previous", name)
        self.assertEqual((code, self.folders()), (0, ["data"]))
        self.assertIn("was removed", "".join(self.lines) + text)
        self.is_the_backup()

    def test_the_command_line_restore_unstartable(self):
        path = os.path.join(self.kit, "backups", "db-manual-test.sql")
        trove.dump_database(self.cfg, path, kit=self.kit, running=False)
        self.play_on()
        code, text = self.command("restore-unstartable", path)       # a database that answers: refused, whatever is typed
        self.assertEqual(code, 2)
        self.assertIn("answers", text)
        code, text = self.command("restore-unstartable", path, "--confirm", "REPLACE-00000000")
        self.assertEqual(code, 2)
        KIT.stop_server()
        with open(os.path.join(KIT.data, "ibdata1"), "r+b") as handle:   # REAL: this database does not start any more
            handle.write(os.urandom(1 << 16))
        with self.assertRaises(RuntimeError):
            launcher_setup.start_mariadb(self.mdb, self.cfg["db_port"], wait=40, _retry=False)
        broken = KIT.folder_hash()
        code, text = self.command("status")
        self.assertEqual(code, 0)
        self.assertIn("database: does not answer", text)
        # without the code: everything that could not be checked is said, the code is named, nothing is changed
        code, text = self.command("restore-unstartable", path)
        self.assertEqual(code, 3)
        for word in ("The database does not start", "accounts and rights", "could not be counted", "never deleted automatically", "--confirm REPLACE-"):
            self.assertIn(word, text)
        wanted = re.search(r"--confirm (REPLACE-[0-9A-F]{8})", text).group(1)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", broken))
        # a wrong code, a code for another file
        for wrong in ("REPLACE-00000000", "yes", wanted.lower()):
            code, text = self.command("restore-unstartable", path, "--confirm", wrong)
            self.assertEqual(code, 3)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", broken))
        code, text = self.command("restore-unstartable", os.path.join(self.kit, "backups", "no-such-file.sql"), "--confirm", wanted)
        self.assertEqual(code, 2)
        # with the code
        code, text = self.command("restore-unstartable", path, "--confirm", wanted, "--operator", "tester")
        self.assertEqual(code, 0, text)
        self.assertIn("replaced by the backup", text)
        previous = self.previous()
        self.assertEqual(len(previous), 1)
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, previous[0])), broken)
        self.is_the_backup()
        self.assertEqual(KIT.root_rows("SELECT operator FROM warehouse_admin ORDER BY id DESC LIMIT 1", database=WORLD), [("tester",)])

    # ----- finding 4, for a database that does not start: its comment is read from its own settings file -----
    def test_4_a_comment_on_a_database_that_does_not_start(self):
        path = os.path.join(self.kit, "backups", "db-manual-test.sql")
        trove.dump_database(self.cfg, path, kit=self.kit, running=False)
        KIT.root_sql(f"ALTER DATABASE `{WORLD}` COMMENT 'my world, keep';\n")
        self.assertIn("my world, keep", open(os.path.join(KIT.data, WORLD, "db.opt"), encoding="utf-8", errors="replace").read())
        KIT.stop_server()
        log = [os.path.join(KIT.data, n) for n in os.listdir(KIT.data) if n.lower().endswith(".err")][0]
        with open(log, "a", encoding="utf-8") as handle:             # (its log is made to show a failed start; the folder is healthy)
            handle.write("2026-12-01 12:00:00 0 [Note] Starting MariaDB 11.4.14-MariaDB as process 1\n2026-12-01 12:00:00 0 [ERROR] Aborting\n")
        base = KIT.folder_hash()
        text = self.refused("unsupported", self.restore, path, unstartable=True)
        self.assertIn("comment of its own", text)
        self.assertEqual((self.folders(), self.journal(), self.guard(), KIT.folder_hash()), (["data"], None, "free", base))


    # ----- owner's decision 1: the way back from 'verified', and what it asks of the folder of before -----
    def test_1_the_way_back_needs_the_folder_of_before_exactly_as_it_was_stopped(self):
        for step in ("verified", "renamed-1"):
            with self.subTest(step=step):
                KIT.fresh()
                played = self.stop_at(step)
                journal = self.journal()
                before = os.path.join(self.mdb, journal["names"]["before"])
                self.assertTrue(journal["before_print"])
                folders = self.folders()

                def refused_untouched(word):
                    text = self.refused("mixed", self.rollback)
                    self.assertIn(word, text)
                    self.assertIn("Nothing was renamed", text)
                    self.assertEqual((self.folders(), self.journal()["phase"], bool(self.journal().get("back"))), (folders, journal["phase"], False))
                # a file added to it
                stray = os.path.join(before, "stray.txt")
                open(stray, "w").write("x")
                refused_untouched("not as it was")
                os.remove(stray)
                # a file of it changed (here: only its time of last change)
                target = os.path.join(before, "ibdata1")
                info = os.stat(target)
                os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns + 2_000_000_000))
                refused_untouched("not as it was")
                os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns))
                # a file of it removed
                moved = os.path.join(KIT.tmp, "ib_buffer_pool.aside")
                os.replace(os.path.join(before, "ib_buffer_pool"), moved)
                refused_untouched("not as it was")
                os.replace(moved, os.path.join(before, "ib_buffer_pool"))
                # it is in truth the folder this restore built (its marker)
                shutil.copyfile(os.path.join(self.mdb, journal["names"]["new"] if step == "renamed-1" else "data", trove.MARKER), os.path.join(before, trove.MARKER))
                refused_untouched("marker")
                os.remove(os.path.join(before, trove.MARKER))
                # game servers running: no way back either
                self.refused("running", self.rollback, running=True)
                self.assertEqual(self.folders(), folders)
                # as it was stopped: the way back is taken
                self.assertEqual(self.rollback()["outcome"], "rolled-back")
                self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
                self.is_the_world_of_before(played)
                self.open_again()
        # once the restore is complete there is none
        KIT.fresh()
        self.play_on()
        self.restore()
        self.refused("check", self.rollback)
        self.is_the_backup()

    def test_1_a_folder_of_before_that_an_earlier_restore_built_can_be_gone_back_to(self):
        first = self.restore()                                       # the world in use is now itself a folder a restore built
        trove.discard_previous(self.cfg, first["previous"], kit=self.kit, log=self.log)
        self.assertTrue(trove._read_marker(KIT.data)["id"])
        played = self.stop_at("verified")
        self.assertEqual(self.rollback()["outcome"], "rolled-back")
        self.assertEqual(KIT.folder_hash(), self.hashes["stopped"])
        if not KIT.listening():
            KIT.start_server()
        self.assertEqual((KIT.summary(), self.level(), KIT.epoch()), (played, 45, first["epoch"]))

    # ----- owner's decision 3: the diagnostic for an administrator account the installer did not make -----
    def test_3_an_administrator_account_under_another_computer_name_is_explained(self):
        KIT.root_sql("CREATE USER 'root'@'old-pc-name' IDENTIFIED BY 'x';\nGRANT ALL PRIVILEGES ON *.* TO 'root'@'old-pc-name' WITH GRANT OPTION;\nFLUSH PRIVILEGES;\n")
        accounts = KIT.root_rows("SELECT user, host FROM mysql.user ORDER BY user, host")
        text = self.refused("unsupported", self.restore)
        for word in ("root@old-pc-name", "given another name", "does not remove or change it", "SELECT user, host FROM mysql.user",
                     "SHOW GRANTS FOR 'root'@'old-pc-name'", "DROP USER", "Nothing was changed"):
            self.assertIn(word, text)
        import socket as _socket
        self.assertIn(_socket.gethostname().lower(), text)           # ...and which names the installer does make it for
        self.assertEqual(KIT.root_rows("SELECT user, host FROM mysql.user ORDER BY user, host"), accounts)    # nothing was removed or altered
        self.assertEqual((self.folders(), self.journal(), self.guard()), (["data"], None, "free"))

    # ----- review of the copied administrator accounts: ways to log in, attributes, rights, plug-ins - not only a hash -----
    def test_administrator_accounts_come_out_the_same_in_the_new_folder(self):
        KIT.root_sql("ALTER USER 'root'@'::1' ACCOUNT LOCK;\nFLUSH PRIVILEGES;\n")       # an attribute that is neither a right nor a password

        def administrators():
            hosts = sorted(r[0] for r in KIT.root_rows("SELECT host FROM mysql.user WHERE user = 'root'"))
            return {h: (KIT.root_rows(f"SHOW CREATE USER 'root'@'{h}'")[0][0], sorted(r[0] for r in KIT.root_rows(f"SHOW GRANTS FOR 'root'@'{h}'")))
                    for h in hosts}
        plugins = lambda: KIT.root_rows("SELECT plugin_name, plugin_status FROM information_schema.plugins WHERE plugin_type = 'AUTHENTICATION' ORDER BY 1")
        before, before_plugins, facts = administrators(), plugins(), trove._instance_facts(self.cfg, subprocess.run)
        self.assertEqual(len(before), 4)
        for host, (made, grants) in before.items():
            # what MariaDB's installer sets up on Windows: a password AND Windows authentication for an administrator
            self.assertIn("mysql_native_password", made, host)
            self.assertIn("gssapi", made, host)
            self.assertTrue(any("ALL PRIVILEGES ON *.*" in g and "WITH GRANT OPTION" in g for g in grants), host)
            self.assertTrue(any("GRANT PROXY" in g for g in grants), host)
        self.assertIn("ACCOUNT LOCK", before["::1"][0])
        self.assertIn(("gssapi", "ACTIVE"), [tuple(p) for p in before_plugins])
        self.play_on()
        self.restore()
        self.assertEqual(administrators(), before)                   # the whole definition and the rights, host by host
        self.assertEqual(plugins(), before_plugins)
        self.assertEqual(trove._instance_facts(self.cfg, subprocess.run), facts)
        self.is_the_backup()
        # the hash alone would not have been enough: a definition without the second way to log in is a difference
        one = dict(facts)
        self.assertNotEqual(one["admin"], __import__("hashlib").sha256(b"").hexdigest())


    # ----- final review: the folder of before is removed only when the restored world is in use and usable -----
    def test_discard_previous_only_when_the_database_in_use_is_the_restored_world(self):
        self.play_on()
        out = self.restore()
        name = out["previous"]
        before = os.path.join(self.mdb, name)
        kept = KIT.folder_hash(before)
        marker_file = os.path.join(KIT.data, trove.MARKER)
        good_marker = open(marker_file, encoding="utf-8").read()
        started = []
        real_start = launcher_setup.start_mariadb
        launcher_setup.start_mariadb = lambda *a, **k: started.append(a) or real_start(*a, **k)   # (to see that discard never starts one)

        def refused(word, start_hint=False):
            text = self.refused("check", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log)
            self.assertIn(word, text)
            self.assertIn("Nothing was removed", text)
            self.assertEqual("does not start the database" in text, start_hint, text)
            self.assertEqual(KIT.folder_hash(before), kept)          # not one byte of the folder of before is gone
            self.assertEqual(self.previous(), [name])
            self.assertEqual(started, [])                            # ...and nothing was started to find out
            self.assertIsNone(trove.busy(self.kit))
            return text
        try:
            # --- the database in use answers, but is not established as that restore's world ---
            os.remove(marker_file)                                   # "data" does not carry the restore's marker
            refused("does not carry that restore's marker")
            open(marker_file, "w", encoding="utf-8").write(json.dumps(dict(json.loads(good_marker), id="20200101-000000-00000000")))
            refused("does not carry that restore's marker")          # ...or carries another restore's
            open(marker_file, "w", encoding="utf-8").write("{ not json")
            refused("does not carry that restore's marker")
            open(marker_file, "w", encoding="utf-8").write(good_marker)
            # its world epoch is not the one that restore gave it
            epoch = KIT.epoch()
            KIT.root_sql(f"UPDATE server_variables SET value = value + 1 WHERE name = '{trove.EPOCH_VARS[0]}';\n", database=WORLD)
            refused("world epoch is another")
            KIT.root_sql(f"UPDATE server_variables SET value = {epoch[0]} WHERE name = '{trove.EPOCH_VARS[0]}';\n", database=WORLD)
            # a table a world needs is not there
            KIT.root_sql("SET foreign_key_checks = 0;\nRENAME TABLE delivery_box TO delivery_box_aside;\n", database=WORLD)
            self.assertIn("delivery_box", refused("does not hold a complete world"))
            KIT.root_sql("SET foreign_key_checks = 0;\nRENAME TABLE delivery_box_aside TO delivery_box;\n", database=WORLD)
            # the database that answers says it runs on another folder (the answer is replaced; isolated)

            def elsewhere(cmd, **kw):
                if b"@@datadir" in (kw.get("input") or b""):
                    return subprocess.CompletedProcess(cmd, 0, b"C:\\\\another\\\\place\\\\data\\\\\n", b"")
                return subprocess.run(cmd, **kw)
            text = self.refused("check", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log, run=elsewhere)
            self.assertIn("not on the database folder in use", text)
            self.assertEqual(KIT.folder_hash(before), kept)

            # --- the database in use is not running: it is NOT started for this ---
            KIT.stop_server()
            refused("is not running", start_hint=True)
            self.assertFalse(KIT.listening())
            # something answers on the port that is no database
            taken = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            taken.bind(("127.0.0.1", self.cfg["db_port"]))
            taken.listen(1)
            try:
                refused("did not answer", start_hint=True)
            finally:
                taken.close()

            # --- "data" is missing ---
            aside = os.path.join(self.mdb, "set-aside")
            os.rename(KIT.data, aside)
            refused("no database folder in use")
            self.assertFalse(os.path.exists(KIT.data))               # none was made
            # --- "data" is there and empty ---
            os.mkdir(KIT.data)
            refused("does not carry that restore's marker")
            self.assertEqual(os.listdir(KIT.data), [])
            # --- "data" is there, carries the right marker, and is not a database (nothing can run on it) ---
            open(marker_file, "w", encoding="utf-8").write(good_marker)
            refused("is not running", start_hint=True)
            self.assertEqual(os.listdir(KIT.data), [trove.MARKER])
            os.remove(marker_file)
            os.rmdir(KIT.data)
            # --- "data" is a link to the folder ---
            subprocess.run(["cmd", "/c", "mklink", "/J", KIT.data, aside], capture_output=True, check=True)
            refused("no database folder in use")
            subprocess.run(["cmd", "/c", "rmdir", KIT.data], capture_output=True)
            os.rename(aside, KIT.data)

            # --- the restored world is there but a table of it cannot be opened ---
            lost = os.path.join(KIT.tmp, "fishing_area.MAI")
            os.replace(os.path.join(KIT.data, WORLD, "fishing_area.MAI"), lost)
            KIT.start_server()
            started.clear()                                          # (that start was the test's own)
            refused("cannot be opened")
            KIT.stop_server()
            os.replace(lost, os.path.join(KIT.data, WORLD, "fishing_area.MAI"))

            # --- the restored world, running and complete: now, and only now, the folder goes ---
            KIT.start_server()
            started.clear()
            self.is_the_backup()
            self.assertEqual(KIT.folder_hash(before), kept)
            self.assertTrue(trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log))
            self.assertEqual((self.previous(), self.folders(), started), ([], ["data"], []))
            self.is_the_backup()
        finally:
            launcher_setup.start_mariadb = real_start

    def test_discard_previous_makes_every_check_under_the_lock(self):
        name = self.restore()["previous"]
        # while another holder has the lock nothing is looked at and nothing is removed
        with trove._Busy(self.kit, "backup"):
            seen = []
            import threading
            def other():
                try:
                    trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log, run=lambda *a, **k: self.fail("the database was asked without the lock"))
                    seen.append("WRONG: it ran")
                except trove.TroveRefusal as e:
                    seen.append(e.code)
            thread = threading.Thread(target=other)
            thread.start()
            thread.join()
        self.assertEqual((seen, self.previous()), (["busy"], [name]))
        # the lock is held while the checks are made and while the folder is removed
        held = []

        def watching(cmd, **kw):
            held.append(trove._busy["depth"] > 0 and trove._busy["path"] == trove._lock_path(self.kit))
            return subprocess.run(cmd, **kw)
        source = open(trove.__file__, encoding="utf-8").read()
        body = source[source.index("def discard_previous("):source.index("def restore_dump(")]
        self.assertLess(body.index("def action():"), body.index("require_no_restore(kit)"))       # nothing is checked before the lock
        self.assertEqual(body.count("return _locked(kit, action)"), 1)
        self.assertTrue(trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log, run=watching))
        self.assertGreater(len(held), 5)
        self.assertTrue(all(held))
        self.assertIsNone(trove.busy(self.kit))


    # ----- final review, second finding: every table the restored world had must still be there -----
    def test_discard_previous_needs_every_table_the_restored_world_had(self):
        self.play_on()
        name = self.restore()["previous"]
        before = os.path.join(self.mdb, name)
        kept = KIT.folder_hash(before)
        marker_file = os.path.join(KIT.data, trove.MARKER)
        good = json.loads(open(marker_file, encoding="utf-8").read())
        # what the restore recorded: every table of the world, XITrove's included
        self.assertEqual(good["xitrove"], "complete")
        self.assertEqual(sorted(good["tables"]), KIT.tables())
        for table in trove.TABLES + (trove.ADMIN_TABLE, "char_jobs", "char_exp", "char_skills", "chars"):
            self.assertIn(table, good["tables"])

        def refused(word):
            text = self.refused("check", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log)
            self.assertIn(word, text)
            self.assertIn("Nothing was removed", text)
            self.assertEqual((KIT.folder_hash(before), self.previous()), (kept, [name]))        # the folder of before: untouched
            self.assertIsNone(trove.busy(self.kit))
            return text

        def without(table):
            """The restored world loses one table (it is renamed, so that the test can give it back)."""
            KIT.root_sql(f"SET foreign_key_checks = 0;\nRENAME TABLE `{table}` TO `{table}_gone`;\n", database=WORLD)
            try:
                text = refused("tables the restored world had are missing")
                self.assertIn(table, text)
            finally:
                KIT.root_sql(f"SET foreign_key_checks = 0;\nRENAME TABLE `{table}_gone` TO `{table}`;\n", database=WORLD)
        # XITrove's own tables - the reviewer's case first - and character-progression tables outside the item tables
        for table in ("warehouse_item", "warehouse_account", "warehouse_char", "warehouse_log", trove.ADMIN_TABLE,
                      "char_jobs", "char_exp", "char_skills", "char_points", "char_merit", "char_spells", "server_variables"):
            with self.subTest(lost=table):
                self.assertNotIn(table, ("chars",))
                without(table)
        # all four warehouse tables at once (item tables and world epoch still there)
        KIT.root_sql("SET foreign_key_checks = 0;\n" + "".join(f"RENAME TABLE `{t}` TO `{t}_gone`;\n" for t in trove.TABLES), database=WORLD)
        text = refused("tables the restored world had are missing")
        for table in trove.TABLES:
            self.assertIn(table, text)
        KIT.root_sql("SET foreign_key_checks = 0;\n" + "".join(f"RENAME TABLE `{t}_gone` TO `{t}`;\n" for t in trove.TABLES), database=WORLD)
        # really dropped, not only renamed: the same answer
        KIT.root_sql("SET foreign_key_checks = 0;\nCREATE TABLE warehouse_item_copy LIKE warehouse_item;\nINSERT INTO warehouse_item_copy SELECT * FROM warehouse_item;\n"
                     "DROP TABLE warehouse_item;\n", database=WORLD)
        self.assertIn("warehouse_item", refused("tables the restored world had are missing"))
        KIT.root_sql("SET foreign_key_checks = 0;\nRENAME TABLE warehouse_item_copy TO warehouse_item;\n", database=WORLD)

        # a marker that does not say which tables the world has establishes nothing (fail closed)
        def with_marker(change):
            marker = json.loads(json.dumps(good))
            change(marker)
            open(marker_file, "w", encoding="utf-8").write(json.dumps(marker))
        for change in (lambda m: m.pop("tables"), lambda m: m.update(tables=[]), lambda m: m.update(tables="chars"), lambda m: m.update(tables=[1, 2]),
                       lambda m: m.pop("xitrove"), lambda m: m.update(xitrove="partial"),
                       # a record that says "this world has XITrove" and lists no warehouse tables, or the other way round
                       lambda m: m.update(tables=[t for t in m["tables"] if t not in trove.TABLES]),
                       lambda m: m.update(xitrove="none")):
            with_marker(change)
            refused("did not record which tables")
        open(marker_file, "w", encoding="utf-8").write(json.dumps(good))

        # a table added since the restore is no objection; contents are not compared (the world was played)
        KIT.root_sql("CREATE TABLE added_by_an_update (id INT PRIMARY KEY);\n", database=WORLD)
        self.play_on_again()
        self.assertTrue(trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log))
        self.assertEqual(self.previous(), [])

    def play_on_again(self):
        conn = KIT.connect()
        try:
            ct.run(conn, "UPDATE char_stats SET mlvl = 47 WHERE charid = ?", (CHAR,))
            conn.commit()
        finally:
            conn.close()

    def test_discard_previous_for_a_world_from_before_xitrove(self):
        """A world that legitimately has no warehouse tables: none are expected of it."""
        # (integration 2026-12-02: the server's module SQL ships warehouse_admin too, so a world from before XITrove has none of the five)
        KIT.root_sql("SET foreign_key_checks = 0;\n" + "".join(f"DROP TABLE IF EXISTS {t};\n" for t in trove.TABLES + (trove.ADMIN_TABLE,)), database=WORLD)
        backup = os.path.join(self.kit, "backups", "db-before-xitrove.sql")
        trove.dump_database(self.cfg, backup, kit=self.kit, running=False)
        name = self.restore(backup)["previous"]
        marker = trove._read_marker(KIT.data)
        self.assertEqual(marker["xitrove"], "none")
        self.assertFalse(any(t in marker["tables"] for t in trove.TABLES + (trove.ADMIN_TABLE,)))
        self.assertEqual(sorted(marker["tables"]), KIT.tables())
        kept = KIT.folder_hash(os.path.join(self.mdb, name))
        # ...but its own tables are: a character table gone is refused here too
        KIT.root_sql("SET foreign_key_checks = 0;\nRENAME TABLE char_jobs TO char_jobs_gone;\n", database=WORLD)
        text = self.refused("check", trove.discard_previous, self.cfg, name, kit=self.kit, log=self.log)
        self.assertIn("char_jobs", text)
        self.assertEqual(KIT.folder_hash(os.path.join(self.mdb, name)), kept)
        KIT.root_sql("SET foreign_key_checks = 0;\nRENAME TABLE char_jobs_gone TO char_jobs;\n", database=WORLD)
        self.assertTrue(trove.discard_previous(self.cfg, name, kit=self.kit, log=self.log))
        self.assertEqual(self.previous(), [])


if __name__ == "__main__":
    unittest.main()
