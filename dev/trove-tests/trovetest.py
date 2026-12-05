"""Shared set-up for the XITrove launcher tests (launcher_trove.py): scratch worlds with XITrove's tables, and a
STAND-IN for the server's transfers.

The scratch databases are those of dev/coop-tests/cooptest.py (see there for how the database is chosen: the kit's
config.json or COOP_TEST_DB). They are created and dropped by the tests; the template database is only read.

`transfer()` writes what the server's C++ module writes in one transaction (the item moves between char_inventory and
warehouse_item, a new random token goes to warehouse_char and to the character's '[WH]gen', the revision rises, one
warehouse_log row). It is a simulation of the backend for launcher tests - the real backend is tested in the server
repository (xi_test), and test_real_world.py runs the launcher against rows the real backend wrote.
"""
import os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "coop-tests"))
import cooptest as ct                      # noqa: E402  (also puts the kit folder on sys.path)
import launcher_trove as trove             # noqa: E402

EXTRA_TABLES = trove.TABLES + ("server_variables",)


def make_world(name, with_trove=True):
    """ct.make_world plus (with_trove) XITrove's four tables and server_variables, copied from the template."""
    conn = ct.make_world(name)
    if with_trove:
        _args, template = ct.settings()
        admin = ct.connect()
        cur = admin.cursor()
        for table in EXTRA_TABLES:
            cur.execute(f"CREATE TABLE `{name}`.`{table}` LIKE `{template}`.`{table}`")
        admin.commit()
        cur.close()
        admin.close()
    return conn


def no_endless_waits():
    """On the disposable test database server only: a statement that waits for another connection's lock gives up
    after 30 seconds instead of a day, so a test that leaks a connection fails instead of hanging the run."""
    admin = ct.connect()
    try:
        ct.run(admin, "SET GLOBAL lock_wait_timeout = 30")
        ct.run(admin, "SET GLOBAL innodb_lock_wait_timeout = 30")
        admin.commit()
    finally:
        admin.close()


def q(conn):
    """A launcher_trove runner on a fresh cursor of this connection (the caller ends the transaction)."""
    return trove.cursor_runner(conn.cursor())


def rows(conn, sql, params=()):
    out = ct.run(conn, sql, params)
    conn.rollback()
    return out


def token_of(conn, charid):
    found = rows(conn, "SELECT value FROM char_vars WHERE charid = ? AND varname = '[WH]gen'", (charid,))
    return found[0][0] if found else None


def record_of(conn, accid, charid):
    found = rows(conn, "SELECT gen FROM warehouse_char WHERE accid = ? AND charid = ?", (accid, charid))
    return found[0][0] if found else None


def transfer(conn, accid, charid, op="put", itemid=4112, qty=1, token=None):
    """STAND-IN for one XITrove transfer of the server (see the module text). Returns the character's new token."""
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM warehouse_account WHERE accid = ?", (accid,))
    if cur.fetchone() is None:
        cur.execute("INSERT INTO warehouse_account (accid, owner_login, owner_created) SELECT id, login, timecreate FROM accounts WHERE id = ?", (accid,))
    cur.execute("SELECT accid FROM warehouse_account WHERE accid = ? FOR UPDATE", (accid,))
    cur.fetchall()
    row_id, slot = 0, 0
    if op == "put":
        cur.execute("SELECT slot, quantity FROM char_inventory WHERE charid = ? AND location = 0 AND itemId = ? LIMIT 1", (charid, itemid))
        found = cur.fetchone()
        assert found is not None and found[1] >= qty, "the stand-in transfer has nothing to deposit"
        slot = found[0]
        if found[1] == qty:
            cur.execute("DELETE FROM char_inventory WHERE charid = ? AND location = 0 AND slot = ?", (charid, slot))
        else:
            cur.execute("UPDATE char_inventory SET quantity = quantity - ? WHERE charid = ? AND location = 0 AND slot = ?", (qty, charid, slot))
        cur.execute("INSERT INTO warehouse_item (accid, itemid, quantity, from_charid) VALUES (?, ?, ?, ?)", (accid, itemid, qty, charid))
        row_id = cur.lastrowid
    else:
        cur.execute("SELECT id, quantity FROM warehouse_item WHERE accid = ? AND itemid = ? LIMIT 1", (accid, itemid))
        found = cur.fetchone()
        assert found is not None and found[1] >= qty, "the stand-in transfer has nothing to withdraw"
        row_id = found[0]
        if found[1] == qty:
            cur.execute("DELETE FROM warehouse_item WHERE id = ?", (row_id,))
        else:
            cur.execute("UPDATE warehouse_item SET quantity = quantity - ? WHERE id = ?", (qty, row_id))
        cur.execute("SELECT COALESCE(MAX(slot), 0) + 1 FROM char_inventory WHERE charid = ? AND location = 0", (charid,))
        slot = cur.fetchone()[0]
        cur.execute("INSERT INTO char_inventory (charid, location, slot, itemId, quantity) VALUES (?, 0, ?, ?, ?)", (charid, slot, itemid, qty))
    cur.execute("SELECT wc.gen FROM warehouse_char wc JOIN chars c ON c.charid = wc.charid AND c.timecreated <=> wc.char_created "
                "WHERE wc.accid = ? AND wc.charid = ?", (accid, charid))
    found = cur.fetchone()
    old = found[0] if found else 0
    new = token
    while new is None or new == old:
        new = random.SystemRandom().randint(1, 2000000000)
    cur.execute("INSERT INTO warehouse_char (accid, charid, char_created, gen) SELECT ?, charid, timecreated, ? FROM chars WHERE charid = ? "
                "ON DUPLICATE KEY UPDATE char_created = VALUES(char_created), gen = VALUES(gen)", (accid, new, charid))
    cur.execute("INSERT INTO char_vars (charid, varname, value) VALUES (?, '[WH]gen', ?) ON DUPLICATE KEY UPDATE value = VALUES(value)", (charid, new))
    cur.execute("UPDATE warehouse_account SET rev = rev + 1 WHERE accid = ?", (accid,))
    cur.execute("SELECT rev FROM warehouse_account WHERE accid = ?", (accid,))
    rev = cur.fetchone()[0]
    cur.execute("INSERT INTO warehouse_log (accid, actor_charid, reqid, op, params, result, item_row, inv_slot, itemid, quantity, gen, rev) "
                "VALUES (?, ?, ?, ?, 'stand-in', 'stand-in', ?, ?, ?, ?, ?, ?)",
                (accid, charid, "t%d-%d" % (rev, random.randint(1, 10 ** 9)), op, row_id, slot, itemid, qty, new, rev))
    conn.commit()
    cur.close()
    return new


def void(conn, accid, charid, reqid):
    """STAND-IN for a cancellation: one warehouse_log row, no token, no revision."""
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM warehouse_account WHERE accid = ?", (accid,))
    if cur.fetchone() is None:
        cur.execute("INSERT INTO warehouse_account (accid, owner_login, owner_created) SELECT id, login, timecreate FROM accounts WHERE id = ?", (accid,))
    cur.execute("INSERT INTO warehouse_log (accid, actor_charid, reqid, op, params, result, item_row, inv_slot, itemid, quantity, gen, rev) "
                "SELECT ?, ?, ?, 'void', 'void', 'voided=1', 0, 0, 0, 0, 0, rev FROM warehouse_account WHERE accid = ?", (accid, charid, reqid, accid))
    conn.commit()
    cur.close()


def everything(conn, charid, accid):
    """Every row a refused operation must leave exactly as it was: the character's rows and the account's trove."""
    out = {}
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.columns WHERE table_schema = DATABASE() AND column_name = 'charid' ORDER BY table_name")
    for (table,) in cur.fetchall():
        cur.execute(f"SELECT * FROM `{table}` WHERE charid = ? ORDER BY 1, 2", (charid,))
        out[table] = [tuple(r) for r in cur.fetchall()]
    for table, key in (("warehouse_account", "accid"), ("warehouse_item", "accid"), ("warehouse_char", "accid"), ("warehouse_log", "accid")):
        cur.execute("SELECT 1 FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = ?", (table,))
        if cur.fetchone():
            cur.execute(f"SELECT * FROM `{table}` WHERE `{key}` = ? ORDER BY 1, 2", (accid,))
            out[table] = [tuple(r) for r in cur.fetchall()]
    cur.execute("SELECT * FROM chars WHERE charid = ?", (charid,))
    out["chars"] = [tuple(r) for r in cur.fetchall()]
    cur.close()
    conn.rollback()
    return {table: found for table, found in out.items() if found}      # (an empty table made meanwhile is not a change)


def set_switch(kit, on):
    """The launcher's XITrove switch of one PC (rates.json in that PC's kit folder)."""
    import json
    with open(os.path.join(kit, "rates.json"), "w", encoding="utf-8") as handle:
        json.dump({"xitrove": bool(on)}, handle)


class Pc:
    """`with Pc(kit_folder):` - the launcher code inside runs as on that PC (its settings and its backups folder)."""

    def __init__(self, kit):
        self.kit = kit

    def __enter__(self):
        self.was = trove.KIT_DIR
        trove.KIT_DIR = self.kit
        return self

    def __exit__(self, *_exc):
        trove.KIT_DIR = self.was
        return False
