"""XITrove Merge Stacks (2026-12-03): what the launcher's trove tool has to know about it.

The server joins an account's plain partial stacks; that writes one warehouse_log row (op 'merge') and, per changed
stack, one row of warehouse_merge. The launcher does not merge anything. It must: count the new kind of log row where it
counts the others (the summary, the account report, "lost since this backup"), check the new table's engine where it
checks the others, go on working in a world that has no such table (a world from before Merge Stacks), and say so when
a stack it names in the analysis of a restored character was changed by a later merge.

Scratch databases on the test database server, as test_trove_guard.py. The merge itself is made by a STAND-IN here (the
real one is tested in the server repository: scripts/tests/modules/xitrove_merge.lua). Run: python test_trove_merge.py"""
import os, re, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trovetest as tt
from trovetest import ct, trove
from test_trove_guard import Base, ACC, CHAR, setUpModule, tearDownModule  # noqa: F401  (the same worlds and clean-up)

SERVER_SQL = os.path.join(os.environ.get("XIFO_SERVER", ""), "modules", "custom", "sql", "xitrove.sql")


def merge_ddl():
    """The CREATE TABLE statement of warehouse_merge, from the server's own SQL file (the one a world is made with)."""
    with open(SERVER_SQL, encoding="utf-8") as handle:
        text = handle.read()
    found = re.search(r"CREATE TABLE IF NOT EXISTS `warehouse_merge` \(.*?\) ENGINE=InnoDB[^;]*;", text, re.S)
    assert found, "the server's xitrove.sql has no warehouse_merge table"
    return found.group(0)


def make_merge_table(conn):
    ct.run(conn, merge_ddl())
    conn.commit()


def merge(conn, accid, charid, itemid=4112):
    """STAND-IN for one Merge Stacks request of the server: every stack of `itemid` into the lowest row. Returns
    (the merge's warehouse_log id, the row that stays, the rows that went)."""
    cur = conn.cursor()
    cur.execute("SELECT accid FROM warehouse_account WHERE accid = ? FOR UPDATE", (accid,))
    cur.fetchall()
    cur.execute("SELECT id, quantity, from_charid, stored_at FROM warehouse_item WHERE accid = ? AND itemid = ? ORDER BY id", (accid, itemid))
    rows = cur.fetchall()
    assert len(rows) >= 2, "the stand-in merge needs two stacks"
    total = sum(r[1] for r in rows)
    reqid = "m%d" % rows[0][0]
    cur.execute("UPDATE warehouse_item SET quantity = ? WHERE id = ?", (total, rows[0][0]))
    cur.execute("INSERT INTO warehouse_merge (accid, reqid, item_row, itemid, qty_before, qty_after, from_charid_before, stored_at_before) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (accid, reqid, rows[0][0], itemid, rows[0][1], total, rows[0][2], rows[0][3]))
    for r in rows[1:]:
        cur.execute("DELETE FROM warehouse_item WHERE id = ?", (r[0],))
        cur.execute("INSERT INTO warehouse_merge (accid, reqid, item_row, itemid, qty_before, qty_after, from_charid_before, stored_at_before) "
                    "VALUES (?, ?, ?, ?, ?, 0, ?, ?)", (accid, reqid, r[0], itemid, r[1], r[2], r[3]))
    cur.execute("UPDATE warehouse_account SET rev = rev + 1 WHERE accid = ?", (accid,))
    cur.execute("SELECT rev FROM warehouse_account WHERE accid = ?", (accid,))
    rev = cur.fetchone()[0]
    freed = len(rows) - 1
    cur.execute("INSERT INTO warehouse_log (accid, actor_charid, reqid, op, params, result, item_row, inv_slot, itemid, quantity, gen, rev) "
                "VALUES (?, ?, ?, 'merge', ?, ?, 0, 0, 0, ?, 0, ?)",
                (accid, charid, reqid, "merge|actor=%d" % charid, "row=0|slot=0|qty=%d|left=1|rev=%d|freed=%d" % (freed, rev, freed), freed, rev))
    log_id = cur.lastrowid
    conn.commit()
    cur.close()
    return log_id, rows[0][0], [r[0] for r in rows[1:]]


class MergeHistory(Base):
    def stored(self):
        """Two deposits of the same item (two stacks: 5 and 3), then the merge. -> the tokens after each deposit, the
        merge's log id, the row that stays, the row that went."""
        make_merge_table(self.home)
        t1 = tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        t2 = tt.transfer(self.home, ACC, CHAR, "put", 4112, 3)
        log_id, kept, gone = merge(self.home, ACC, CHAR)
        return t1, t2, log_id, kept, gone[0]

    def test_the_summary_counts_merges_and_a_merge_changes_it(self):
        make_merge_table(self.home)
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 3)
        before = trove.summary(tt.q(self.home))
        self.home.rollback()
        merge(self.home, ACC, CHAR)
        after = trove.summary(tt.q(self.home))
        self.home.rollback()
        acc = after["accounts"][0]
        self.assertEqual((acc["puts"], acc["takes"], acc["merges"], acc["voids"]), (2, 0, 1, 0))
        self.assertEqual(before["accounts"][0]["merges"], 0)
        # "two equal summaries mean nothing was committed in between" still holds: a merge is one more log row
        self.assertNotEqual(before, after)
        self.assertEqual(after["max_log_id"], before["max_log_id"] + 1)
        self.assertEqual(after["items"], before["items"] - 1)
        self.assertEqual(after["accounts"][0]["rev"], before["accounts"][0]["rev"] + 1)

    def test_the_account_report_names_merges(self):
        self.stored()
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual(info["log"], {"put": 2, "take": 0, "merge": 1, "void": 0})
        self.assertEqual(info["items"], 1)
        text = trove.report(info)
        self.assertIn("2 put, 0 take, 1 merge, 0 void", text)
        self.assertEqual(info["issues"], [])                     # a merge leaves the fence as it was
        self.assertEqual(self.fence(self.home), [])

    def test_a_merge_does_not_touch_the_characters_token(self):
        t1, t2, _log, _kept, _gone = self.stored()
        self.assertEqual(tt.token_of(self.home, CHAR), t2)
        self.assertEqual(tt.record_of(self.home, ACC, CHAR), t2)
        out = trove.preflight(tt.q(self.home), self.kit_home)
        self.home.rollback()
        self.assertTrue(out["enable"] and out["start"] and not out["reasons"], out)

    def test_the_merge_table_must_be_innodb_and_may_be_missing(self):
        self.stored()
        check = lambda: (trove.preflight(tt.q(self.home), self.kit_home), self.home.rollback())[0]
        self.assertTrue(check()["enable"])
        ct.run(self.home, "ALTER TABLE warehouse_merge ENGINE = MyISAM")
        self.home.commit()
        out = check()
        self.assertFalse(out["enable"])
        self.assertTrue(out["start"])
        self.assertIn("InnoDB", out["reasons"][0])
        self.assertIn("warehouse_merge", out["reasons"][0])
        # a world from before Merge Stacks has no such table: XITrove is complete without it
        ct.run(self.home, "DROP TABLE warehouse_merge")
        self.home.commit()
        self.assertEqual(trove.schema_state(tt.q(self.home)), "complete")
        self.home.rollback()
        out = check()
        self.assertTrue(out["enable"] and not out["reasons"], out)
        # ...and its report still works (the log may hold merge rows of a table that is gone: they are counted)
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual(info["log"]["merge"], 1)
        self.assertIn("1 merge", trove.report(info))

    def test_a_world_without_any_merge_reads_as_before(self):
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)       # no merge table at all in this world
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual(info["log"], {"put": 1, "take": 0, "merge": 0, "void": 0})
        self.assertIn("1 put, 0 take, 0 merge, 0 void", trove.report(info))
        acc = trove.summary(tt.q(self.home))["accounts"][0]
        self.home.rollback()
        self.assertEqual(acc["merges"], 0)

    def test_lost_since_a_backup_counts_merges(self):
        self.stored()
        make_merge_table(self.second)                            # "the backup": the same world before the merge
        lost = trove._lost_between(tt.q(self.home), tt.q(self.second))
        self.home.rollback()
        self.second.rollback()
        self.assertEqual(lost, {"put": 2, "take": 0, "merge": 1, "void": 0})
        journal = {"dump": "x.sql", "dump_sha256": "0" * 64, "dump_made": "2026-12-03", "lost": lost, "names": {"before": "data-before"},
                   "new_epoch": [1, 2]}
        self.assertIn("1 merge", trove._audit_record(journal)[1])

    def test_a_restored_character_whose_stack_was_merged_later(self):
        t1, t2, log_id, kept, gone = self.stored()
        # the character is put back to how it was after its FIRST deposit (it carries that token again)
        ct.run(self.home, "UPDATE char_vars SET value = ? WHERE charid = ? AND varname = '[WH]gen'", (t1, CHAR))
        self.home.commit()
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual([i["kind"] for i in info["issues"]], ["restored"])
        # what the restored copy does not know of: the second deposit (a stack of 3) - and that stack is gone: the
        # merge joined it into the first one
        self.assertEqual(len(info["undone"]), 1)
        u = info["undone"][0]
        self.assertEqual((u["op"], u["quantity"], u["row"]), ("put", 3, gone))
        self.assertEqual(u["merged"], [{"log_id": log_id, "before": 3, "after": 0}])
        text = trove.report(info)
        self.assertIn("that row was changed later by Merge Stacks (log %d): 3 -> removed" % log_id, text)
        # the stack that stayed is told too, when it is the one a transfer named
        ct.run(self.home, "UPDATE char_vars SET value = 1 WHERE charid = ? AND varname = '[WH]gen'", (CHAR,))
        self.home.commit()
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        by_row = {u["row"]: u for u in info["undone"]}
        self.assertEqual(by_row[kept]["merged"], [{"log_id": log_id, "before": 5, "after": 8}])
        self.assertIn("5 -> 8", trove.report(info))
        # in a world without the merge table the same analysis works, without that remark
        ct.run(self.home, "DROP TABLE warehouse_merge")
        self.home.commit()
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual(len(info["undone"]), 2)
        self.assertTrue(all("merged" not in u for u in info["undone"]))
        self.assertNotIn("Merge Stacks", trove.report(info))


if __name__ == "__main__":
    unittest.main(verbosity=2)
