"""XITrove squad bags (2026-12-03): what the launcher's trove tool has to know about them.

The map server keeps the stacks in squad mates' bags in warehouse_squad_item and writes every change to warehouse_log
with a kind of its own (bput, btake: between an inventory and a bag; bmove, use, badd, brescue: stored rows only). The
launcher changes no bag. It must: check the new table's engine where it checks the others, go on working in a world
that has no such table, count the new kinds of log row (the account report, "lost since this backup"), treat a
restored character's transfers with a bag as the transfers they are, and never look a bag's row up among the trove's
merge records. And its Squads page must not delete a mate whose bag holds anything (launcher_squad.delete_mate).

Scratch databases on the test database server, as test_trove_guard.py. The bag operations are made by STAND-INS here
(the real ones are tested in the server repository: scripts/tests/modules/xitrove_bags.lua).
Run: python test_trove_bags.py"""
import os, re, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trovetest as tt
from trovetest import ct, trove
from test_trove_guard import Base, ACC, CHAR, setUpModule, tearDownModule  # noqa: F401  (the same worlds and clean-up)
import test_trove_merge as tm

SERVER_SQL = os.path.join(os.environ.get("XIFO_SERVER", ""), "modules", "custom", "sql", "xitrove.sql")
MATE = 77


def bag_ddl():
    """The CREATE TABLE statement of warehouse_squad_item, from the server's own SQL file."""
    with open(SERVER_SQL, encoding="utf-8") as handle:
        text = handle.read()
    found = re.search(r"CREATE TABLE IF NOT EXISTS `warehouse_squad_item` \(.*?\) ENGINE=InnoDB[^;]*;", text, re.S)
    assert found, "the server's xitrove.sql has no warehouse_squad_item table"
    return found.group(0)


def make_bag_table(conn):
    ct.run(conn, bag_ddl())
    conn.commit()


def give(conn, accid, charid, itemid, qty, mate=MATE):
    """STAND-IN for a deposit into a mate's bag: the launcher test's own deposit (a put: inventory, trove row, token, log
    row), then that stack is the bag's and the log row says 'bput', as the server writes it. -> (token, log id, bag row)"""
    token = tt.transfer(conn, accid, charid, "put", itemid, qty)
    cur = conn.cursor()
    cur.execute("SELECT id, item_row FROM warehouse_log WHERE accid = ? ORDER BY id DESC LIMIT 1", (accid,))
    log_id, row = cur.fetchone()
    cur.execute("INSERT INTO warehouse_squad_item (accid, owner_charid, mate_id, itemid, quantity, signature, extra, from_charid) "
                "SELECT accid, ?, ?, itemid, quantity, signature, extra, from_charid FROM warehouse_item WHERE id = ?", (charid, mate, row))
    bag_row = cur.lastrowid
    cur.execute("DELETE FROM warehouse_item WHERE id = ?", (row,))
    cur.execute("UPDATE warehouse_log SET op = 'bput', item_row = ?, params = CONCAT('bput|bag=', ?) WHERE id = ?", (bag_row, mate, log_id))
    conn.commit()
    cur.close()
    return token, log_id, bag_row


def stored_only(conn, accid, charid, op, itemid=4112, qty=1):
    """STAND-IN for a change of stored rows only (bmove, use, badd, brescue): one log row, no token (gen 0)."""
    cur = conn.cursor()
    cur.execute("UPDATE warehouse_account SET rev = rev + 1 WHERE accid = ?", (accid,))
    cur.execute("SELECT rev FROM warehouse_account WHERE accid = ?", (accid,))
    rev = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM warehouse_log")
    reqid = "s%d" % cur.fetchone()[0]
    cur.execute("INSERT INTO warehouse_log (accid, actor_charid, reqid, op, params, result, item_row, inv_slot, itemid, quantity, gen, rev) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, 0, ?)", (accid, charid, reqid, op, op + "|actor=%d" % charid, "row=0|slot=0|qty=%d|left=0|rev=%d" % (qty, rev),
                                                                 itemid, qty, rev))
    conn.commit()
    cur.close()


class BagHistory(Base):
    def test_a_world_without_the_bag_table_is_complete_and_one_with_it_is_checked(self):
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        self.assertEqual(trove.schema_state(tt.q(self.home)), "complete")                  # no bag table: nothing is missing
        out = trove.preflight(tt.q(self.home), self.kit_home)
        self.home.rollback()
        self.assertTrue(out["start"], out)
        make_bag_table(self.home)
        give(self.home, ACC, CHAR, 4112, 3)
        out = trove.preflight(tt.q(self.home), self.kit_home)
        self.home.rollback()
        self.assertTrue(out["start"] and not out["reasons"], out)
        ct.run(self.home, "ALTER TABLE warehouse_squad_item ENGINE = MyISAM")
        self.home.commit()
        out = trove.preflight(tt.q(self.home), self.kit_home)
        self.home.rollback()
        self.assertTrue(any("InnoDB" in r and "warehouse_squad_item" in r for r in out["reasons"]), out)

    def test_the_account_report_counts_bag_changes_and_bag_stacks(self):
        make_bag_table(self.home)
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        give(self.home, ACC, CHAR, 4112, 3)
        give(self.home, ACC, CHAR, 4112, 2)
        stored_only(self.home, ACC, CHAR, "use", 4151)
        stored_only(self.home, ACC, CHAR, "use", 4151)
        stored_only(self.home, ACC, CHAR, "bmove")
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual((info["log"]["put"], info["log"]["bput"], info["log"]["use"], info["log"]["bmove"]), (1, 2, 2, 1))
        self.assertEqual((info["items"], info["bag_items"]), (1, 2))
        text = trove.report(info)
        line = [l for l in text.splitlines() if "revision" in l][0]
        self.assertIn("1 put, 0 take, 0 merge, 0 void, 2 bput, 1 bmove, 2 use", line)
        self.assertIn("stacks in squad bags 2", line)
        self.assertEqual(info["issues"], [])                                               # the fence holds through all of it

    def test_the_report_of_a_world_without_bags_reads_as_before(self):
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertNotIn("bag_items", info)
        line = [l for l in trove.report(info).splitlines() if "revision" in l][0]
        self.assertTrue(line.rstrip().endswith("1 put, 0 take, 0 merge, 0 void"), line)

    def test_what_a_restore_would_lose_names_bag_changes(self):
        make_bag_table(self.home)
        tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)
        give(self.home, ACC, CHAR, 4112, 4)
        stored_only(self.home, ACC, CHAR, "use", 4151)
        stored_only(self.home, ACC, CHAR, "bmove")
        stored_only(self.home, ACC, CHAR, "badd", 4151, 12)
        lost = trove._lost_between(tt.q(self.home), tt.q(self.second))                     # the other world has none of it
        self.home.rollback()
        self.second.rollback()
        self.assertEqual((lost["put"], lost["bput"], lost["use"], lost["bmove"], lost["badd"], lost["void"]), (1, 1, 1, 1, 1, 0))
        self.assertEqual(sum(lost.get(op, 0) for op in trove.TRANSFER_OPS), 2)             # the put and the bput are transfers
        self.assertEqual(trove._bag_changes(lost), 3)                                      # use, bmove, badd
        # a world without bag history keeps exactly the old shape
        self.assertEqual(trove._lost_between(tt.q(self.second), tt.q(self.home)), {"put": 0, "take": 0, "void": 0})
        self.assertEqual(trove._bag_changes({"put": 3, "take": 1, "void": 0}), 0)
        self.home.rollback()
        self.second.rollback()

    def test_a_restored_characters_transfers_with_a_bag_are_named_and_never_looked_up_among_merges(self):
        tm.make_merge_table(self.home)
        make_bag_table(self.home)
        first = tt.transfer(self.home, ACC, CHAR, "put", 4112, 5)                          # the token the restored copy carries
        _, log_bput, bag_row = give(self.home, ACC, CHAR, 4112, 4)
        stored_only(self.home, ACC, CHAR, "use", 4151)
        # a merge record that happens to carry the same row NUMBER as the bag's row (the trove's rows are numbered on their own)
        ct.run(self.home, "INSERT INTO warehouse_merge (accid, reqid, item_row, itemid, qty_before, qty_after, from_charid_before, stored_at_before) "
                          "VALUES (?, 'mx', ?, 4112, 5, 0, ?, NOW())", (ACC, bag_row, CHAR))
        ct.run(self.home, "INSERT INTO warehouse_log (accid, actor_charid, reqid, op, params, result, item_row, inv_slot, itemid, quantity, gen, rev) "
                          "VALUES (?, ?, 'mx', 'merge', 'merge', 'row=0', 0, 0, 0, 1, 0, 99)", (ACC, CHAR))
        ct.run(self.home, "UPDATE char_vars SET value = ? WHERE charid = ? AND varname = '[WH]gen'", (first, CHAR))
        self.home.commit()
        info = trove.inspect(tt.q(self.home), ACC, kit=self.kit_home)
        self.home.rollback()
        self.assertEqual([i["kind"] for i in info["issues"]], ["restored"])
        self.assertEqual([(u["op"], u["log_id"], u["quantity"]) for u in info["undone"]], [("bput", log_bput, 4)])   # not the use: it moved no inventory
        self.assertIn("squad mate's bag", info["undone"][0]["means"])
        self.assertFalse(info["undone"][0].get("merged"))                                  # the merge record is about a trove row
        self.assertNotIn("Merge Stacks", trove.report(info))


class SquadsPage(Base):
    def test_a_mate_with_things_in_its_bag_is_not_deleted_by_the_launcher(self):
        import launcher_squad as sq
        ct.run(self.home, "CREATE TABLE IF NOT EXISTS squad_mate (id int unsigned NOT NULL AUTO_INCREMENT, charid int unsigned NOT NULL, "
                          "slot tinyint unsigned NOT NULL, name varchar(15) NOT NULL DEFAULT 'Squad', PRIMARY KEY (id)) ENGINE=InnoDB")
        ct.run(self.home, "CREATE TABLE IF NOT EXISTS squad_job (squad_id int unsigned NOT NULL, job tinyint unsigned NOT NULL, PRIMARY KEY (squad_id, job)) ENGINE=InnoDB")
        ct.run(self.home, "CREATE TABLE IF NOT EXISTS squad_equip (squad_id int unsigned NOT NULL, job tinyint unsigned NOT NULL, slot tinyint unsigned NOT NULL, "
                          "PRIMARY KEY (squad_id, job, slot)) ENGINE=InnoDB")
        ct.run(self.home, "INSERT INTO squad_mate (id, charid, slot, name) VALUES (?, ?, 1, 'Vega'), (?, ?, 2, 'Altair')", (MATE, CHAR, MATE + 1, CHAR))
        self.home.commit()
        # a world without the bag table: the mate is deleted as before
        self.assertEqual(sq.bag_stacks(self.home, MATE + 1), 0)
        sq.delete_mate(self.home, MATE + 1)
        self.assertEqual([tuple(r) for r in tt.rows(self.home, "SELECT id FROM squad_mate ORDER BY id")], [(MATE,)])
        # with things in its bag: refused, the mate and its bag stay
        make_bag_table(self.home)
        give(self.home, ACC, CHAR, 4112, 4)
        self.assertEqual(sq.bag_stacks(self.home, MATE), 1)
        with self.assertRaises(ValueError) as refused:
            sq.delete_mate(self.home, MATE)
        self.assertIn("1 stack in its bag", str(refused.exception))
        self.assertEqual([tuple(r) for r in tt.rows(self.home, "SELECT id FROM squad_mate ORDER BY id")], [(MATE,)])
        self.assertEqual([tuple(r) for r in tt.rows(self.home, "SELECT COUNT(*) FROM warehouse_squad_item WHERE mate_id = ?", (MATE,))], [(1,)])
        # the bag emptied: it can be deleted
        ct.run(self.home, "DELETE FROM warehouse_squad_item WHERE mate_id = ?", (MATE,))
        self.home.commit()
        sq.delete_mate(self.home, MATE)
        self.assertEqual([tuple(r) for r in tt.rows(self.home, "SELECT id FROM squad_mate ORDER BY id")], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
