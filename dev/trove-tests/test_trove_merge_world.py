"""XITrove Merge Stacks and the whole-world backup / restore (2026-12-03), on a launcher installation of the test run's
own (worldtest.py, as test_trove_dirrestore.py): a world that holds merge history - a 'merge' row in warehouse_log and
the rows of warehouse_merge - is backed up and restored like every other world; a backup from before the merge puts the
world back to before it and says that a merge is among what is lost.

The restore itself is not changed by Merge Stacks and is tested in test_trove_dirrestore.py; these are the cases the
new table and the new kind of log row add. The merge is made by a STAND-IN (test_trove_merge.merge).
Run: python test_trove_merge_world.py"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_trove_dirrestore as d
import test_trove_merge as tm
from trovetest import ct, trove
import trovetest as tt

ACC, CHAR, WORLD = d.ACC, d.CHAR, d.WORLD


def setUpModule():
    d.setUpModule()


def tearDownModule():
    d.tearDownModule()


class MergeWorld(d.World):
    def merged(self):
        """The world in use gets the merge table and one merge (its two stored stacks of 5 and 2 become one of 7)."""
        conn = d.KIT.connect()
        try:
            tm.make_merge_table(conn)
            return tm.merge(conn, ACC, CHAR)
        finally:
            conn.close()

    def rows(self, sql):
        return [list(r) for r in d.KIT.root_rows(sql, database=WORLD)]

    def test_a_backup_and_a_restore_carry_the_merge_and_its_record(self):
        log_id, kept, gone = self.merged()
        backup = os.path.join(self.kit, "backups", "db-with-merge.sql")
        trove.dump_database(self.cfg, backup, reason="test", kit=self.kit, running=False)
        conn = d.KIT.connect()
        try:
            tt.transfer(conn, ACC, CHAR, "put", 4112, 3)             # played on after the backup
        finally:
            conn.close()
        seen = []
        out = self.restore(dump=backup, operator="tester", confirm=lambda info: seen.append(info) or True)
        self.assertEqual(out["outcome"], "restored")
        self.assertEqual(out["lost"], {"put": 1, "take": 0, "void": 0})          # the merge is IN the backup: not lost
        self.assertIn("1 XITrove transfer(s) and 0 cancellation(s)", seen[0]["text"])
        self.assertNotIn("merge", seen[0]["text"])
        # the world in use is the backup: the merge's log row, its record of both stacks, and the one joined stack
        self.assertEqual(self.rows("SELECT op, quantity, gen FROM warehouse_log WHERE op = 'merge'"), [["merge", "1", "0"]])
        self.assertEqual(self.rows("SELECT item_row, qty_before, qty_after FROM warehouse_merge ORDER BY item_row"),
                         [[str(kept), "5", "7"], [str(gone[0]), "2", "0"]])
        self.assertEqual(self.rows("SELECT id, quantity FROM warehouse_item"), [[str(kept), "7"]])
        s = d.KIT.summary()
        self.assertEqual([(a["puts"], a["takes"], a["merges"], a["voids"]) for a in s["accounts"]], [(2, 0, 1, 1)])
        self.assertEqual(trove.fence_issues(trove.cli_runner(self.cfg, database=WORLD, root=True)), [])
        self.assertEqual(d.KIT.broken(), [])
        self.assertEqual(self.admin_rows(), [("restore", "tester")])
        self.open_again()
        # the launcher's check before a start: the merge table is there, InnoDB, and nothing is wrong with the world
        out = trove.preflight(trove.cli_runner(self.cfg, database=WORLD, root=True), self.kit)
        self.assertTrue(out["start"] and not [r for r in out["reasons"] if "InnoDB" in r or "missing" in r], out)

    def test_a_backup_from_before_the_merge_puts_the_world_back_and_names_the_merge_as_lost(self):
        self.merged()
        seen = []
        out = self.restore(operator="tester", confirm=lambda info: seen.append(info) or True)       # the pristine backup: no merge, no merge table
        self.assertEqual(out["outcome"], "restored")
        self.assertEqual(out["lost"], {"put": 0, "take": 0, "void": 0, "merge": 1})
        self.assertIn("0 XITrove transfer(s), 1 merge(s) of stored stacks and 0 cancellation(s)", seen[0]["text"])
        self.is_the_backup()                                         # two stacks again (5 and 2), three log rows, the fence holds
        self.assertEqual(self.rows("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = 'warehouse_merge'"),
                         [["0"]])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM warehouse_log WHERE op = 'merge'"), [["0"]])
        detail = self.rows("SELECT detail FROM warehouse_admin WHERE action = 'restore'")[0][0]
        self.assertIn("1 merge", detail)
        self.open_again()

    def test_a_merge_table_that_is_not_innodb_is_not_restored_from(self):
        self.merged()
        d.KIT.root_sql("ALTER TABLE warehouse_merge ENGINE = MyISAM;\n", database=WORLD)
        backup = os.path.join(self.kit, "backups", "db-merge-myisam.sql")
        try:
            trove.dump_database(self.cfg, backup, reason="test", kit=self.kit, running=False)
        except Exception as e:                                       # noqa: BLE001 (a refusal to back such a world up is as good)
            self.skipTest(f"the backup itself is refused: {e}")
        before = d.KIT.summary()
        text = self.refused("backup", self.restore, dump=backup)
        self.assertIn("warehouse_merge", text)
        self.assertIn("InnoDB", text)
        self.assertEqual(d.KIT.summary(), before)                    # nothing was changed
        self.assertIsNone(self.journal())


if __name__ == "__main__":
    unittest.main(verbosity=2)
