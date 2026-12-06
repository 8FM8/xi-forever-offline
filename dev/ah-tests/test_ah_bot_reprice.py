"""ah_sim.py reprice_bot_listings (2026-12-03, DelicateCode): a bot player's listing that never sells is priced lower, as a
player would relist it. Above the NPC shop's price -> the shop's price at once; unsold 2 days -> the fair price, then 10% lower
each further 2 days, never at or below what a shop pays. Only unsold listings of bot accounts change, only their price and
date; nothing is ever paid out (the real auction_house_buy trigger is copied here and must never fire). A stand-in database
(sqlite in memory); nothing is written anywhere else.
  python test_ah_bot_reprice.py
"""
import os
import random
import sqlite3
import sys
import time

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import ah_sim  # noqa: E402

passed = failed = 0


def check(ok, label):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


class Conn:
    """Answers ah_sim's own SQL on sqlite (the same tables, in memory), with the server's payout trigger."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            CREATE TABLE accounts (id INT, login TEXT, password TEXT);
            CREATE TABLE chars (charid INT, accid INT, charname TEXT);
            CREATE TABLE auction_house (id INTEGER PRIMARY KEY, itemid INT, stack INT, seller INT, seller_name TEXT,
                date INT, price INT, buyer_name TEXT, sale INT, sell_date INT);
            CREATE TABLE delivery_box (charid INT, itemid INT, quantity INT);
            -- server/sql/triggers.sql auction_house_buy: a sale pays the seller (gil into the delivery box)
            CREATE TRIGGER auction_house_buy BEFORE UPDATE ON auction_house
            WHEN OLD.seller != 0 AND NEW.sale != 0
            BEGIN INSERT INTO delivery_box VALUES (NEW.seller, 65535, NEW.sale); END;
        """)

    def cursor(self):
        return self.db.cursor()

    def commit(self):
        self.db.commit()


def run_sql(conn, sql, params=()):
    cur = conn.db.cursor()
    cur.execute(sql.replace("%s", "?"), params)
    return cur.fetchall()


ah_sim.query = run_sql
ah_sim.execute = lambda conn, sql, params=(): (run_sql(conn, sql, params), conn.db.commit())

DAY = 86400
NOW = 2_000_000_000
settings = ah_sim.merge(ah_sim.DEFAULTS, {})
# items: id -> Item(itemid, name, stack_size, basesell, level, equipment, fair, stack_fair, source, cap)
items = {
    1000: ah_sim.Item(1000, "sheep_meat", 12, 10, 0, False, 50, 540, "npc", 50),     # an NPC shop sells it for 50
    1001: ah_sim.Item(1001, "wolf_hide", 12, 100, 0, False, 483, 5000, "npc", 483),
    1002: ah_sim.Item(1002, "bronze_sword", 1, 20, 1, True, 300, None, "horizon", None),  # no shop sells it
    1003: ah_sim.Item(1003, "cheap_ore", 12, 40, 0, False, 45, 500, "horizon", None),
}
BOT, BOT2, PLAYER, LOOKALIKE = 16000001, 16000002, 21000, 21001


def world():
    c = Conn()
    c.db.executemany("INSERT INTO accounts VALUES (?, ?, ?)", [
        (900, "bot_900", ah_sim.BOT_PASSWORD), (901, "bot_901", ah_sim.BOT_PASSWORD),
        (1, "Hurami", "$2b$10$hashedhashedhashed"), (2, "bot_fan", "$2b$10$anotherhash")])
    c.db.executemany("INSERT INTO chars VALUES (?, ?, ?)", [(BOT, 900, "Botty"), (BOT2, 901, "Botina"), (PLAYER, 1, "Hurami"),
                                                            (LOOKALIKE, 2, "Botfan")])
    return c


def listing(c, itemid, stack, seller, price, age_days, sale=0):
    cur = c.db.cursor()
    cur.execute("INSERT INTO auction_house (itemid, stack, seller, seller_name, date, price, buyer_name, sale, sell_date) "
                "VALUES (?, ?, ?, 'x', ?, ?, NULL, ?, 0)", (itemid, stack, seller, NOW - int(age_days * DAY), price, sale))
    c.db.commit()
    return cur.lastrowid


def row(c, rid):
    return c.db.execute("SELECT price, date, sale FROM auction_house WHERE id = ?", (rid,)).fetchone()


# 1. above the NPC shop's price: down to it at once (single and stack), listing date reset (a relist)
c = world()
a = listing(c, 1000, 0, BOT, 56, 1)          # sheep meat at 56, shop sells it for 50
b = listing(c, 1000, 1, BOT, 700, 1)         # a stack at 700, 12 from the shop cost 600
d = listing(c, 1001, 0, BOT2, 553, 0.1)      # wolf hide 553, shop 483
changes = ah_sim.reprice_bot_listings(c, settings, items, NOW)
check(row(c, a)[0] == 50 and row(c, b)[0] == 600 and row(c, d)[0] == 483, "above the shop's price: down to it at once (single, stack)")
check(row(c, a)[1] == NOW, "... the listing date is reset (as a relist)")
check(len(changes) == 3 and all(new < old for _i, old, new in changes), "... three changes reported, each lower")

# 2. a fair listing younger than 2 days is left alone; 2 days old: to fair, then 10% lower each further 2 days
# (2026-12-06: 2, was 7 - the search server sends a listing back after 3 days, before a 7-day reprice ever came)
check(settings["bot_listings"]["reprice_after_days"] < 3, "the reprice comes before the search server's 3-day expiry")
c = world()
young = listing(c, 1002, 0, BOT, 300, 1.5)
old_above = listing(c, 1002, 0, BOT, 330, 2)
old_fair = listing(c, 1002, 0, BOT, 300, 2.5)
ah_sim.reprice_bot_listings(c, settings, items, NOW)
check(row(c, young)[0] == 300 and row(c, young)[1] == NOW - int(1.5 * DAY), "1.5 days old at the fair price: left alone (price and date)")
check(row(c, old_above)[0] == 300, "2 days old above fair: down to fair")
check(row(c, old_fair)[0] == 270, "2.5 days old at fair: 10% lower")
check(ah_sim.reprice_bot_listings(c, settings, items, NOW) == [], "run again at once: nothing more (no churn, once per period)")
later = ah_sim.reprice_bot_listings(c, settings, items, NOW + 2 * DAY)
check(row(c, old_above)[0] == 270 and row(c, old_fair)[0] == 243 and len(later) == 3, "2 days later, still unsold: 10% lower again")

# 3. never at or below what a shop pays (basesell + 1); at that floor it stays, date untouched
c = world()
floor = listing(c, 1003, 0, BOT, 42, 30)      # shop pays 40: floor 41
ah_sim.reprice_bot_listings(c, settings, items, NOW)
check(row(c, floor)[0] == 41, "never at or below what a shop pays: stops at shop pay + 1")
d0 = row(c, floor)[1]
ah_sim.reprice_bot_listings(c, settings, items, NOW + 30 * DAY)
check(row(c, floor)[0] == 41 and row(c, floor)[1] == d0, "... at the floor: no more changes, date untouched")
stack_floor = listing(c, 1003, 1, BOT, 600, 60)   # stack: fair 500, floor 40 x 12 + 1 = 481
steps = []
for k in range(12):
    ah_sim.reprice_bot_listings(c, settings, items, NOW + k * 7 * DAY)
    steps.append(row(c, stack_floor)[0])
check(steps[:3] == [500, 481, 481] and steps[-1] == 481, f"a stack: fair, then down to 12 x shop pay + 1 and no lower ({steps[:3]})")
below = listing(c, 1003, 0, BOT, 30, 60)          # already under what a shop pays (an old listing): the floor never raises it
ah_sim.reprice_bot_listings(c, settings, items, NOW)
check(row(c, below)[0] == 30, "a price already under the floor is never raised")

# 4. never touched: real players' listings, a player account named bot_..., sold listings, unknown items; nothing paid out
c = world()
player = listing(c, 1000, 0, PLAYER, 90, 30)
lookalike = listing(c, 1000, 0, LOOKALIKE, 90, 30)
sold = listing(c, 1000, 0, BOT, 90, 30, sale=90)
c.db.execute("DELETE FROM delivery_box")
unknown = listing(c, 4242, 0, BOT, 99999, 30)
bot_ok = listing(c, 1000, 0, BOT, 90, 30)
ah_sim.reprice_bot_listings(c, settings, items, NOW)
check(row(c, player)[0] == 90, "a real player's listing is never touched")
check(row(c, lookalike)[0] == 90, "a player account called bot_... (not a bot's password) is never touched")
check(row(c, sold) == (90, NOW - 30 * DAY, 90), "a sold listing is never touched")
check(row(c, unknown)[0] == 99999, "an item the simulator has no price for is left alone")
check(row(c, bot_ok)[0] == 50, "(the bot's own listing next to them: above the shop and 30 days old -> the shop's price, not lower yet)")
check(c.db.execute("SELECT COUNT(*) FROM delivery_box").fetchone()[0] == 0, "nothing is ever paid out (the payout trigger never fires)")

# 5. dry run and switches
c = world()
x = listing(c, 1000, 0, BOT, 90, 30)
dry = ah_sim.reprice_bot_listings(c, settings, items, NOW, dry_run=True)
check(len(dry) == 1 and row(c, x)[0] == 90, "dry run: reports, changes nothing")
off = ah_sim.merge(settings, {"bot_listings": {"fix_above_shop": False, "reprice_after_days": 0}})
check(ah_sim.reprice_bot_listings(c, off, items, NOW) == [] and row(c, x)[0] == 90, "both switches off: nothing changes")
only_shop = ah_sim.merge(settings, {"bot_listings": {"reprice_after_days": 0}})
y = listing(c, 1002, 0, BOT, 400, 400)
ah_sim.reprice_bot_listings(c, only_shop, items, NOW)
check(row(c, x)[0] == 50 and row(c, y)[0] == 400, "weekly repricing off: only the above-shop fix")

# 6. what it is for: after the fix the market buys it (buy_player_listings, its usual wait)
c = world()
stuck = listing(c, 1000, 0, BOT, 56, 3)
random.seed(1)
check(ah_sim.buy_player_listings(c, settings, items, NOW) == 0, "(at 56 over the shop's 50: the market never buys it)")
ah_sim.reprice_bot_listings(c, settings, items, NOW)
bought = ah_sim.buy_player_listings(c, settings, items, NOW + settings["buying"]["max_delay_seconds"] + 1)
check(bought == 1 and row(c, stuck)[2] == 50, "after the fix the market buys it at the shop's price")
check(c.db.execute("SELECT quantity FROM delivery_box WHERE charid = ?", (BOT,)).fetchone() == (50,), "... and the bot is paid once (the trigger, on the sale)")

# 7. speed: 5,000 unsold bot listings, all stuck
c = world()
c.db.executemany("INSERT INTO auction_house (itemid, stack, seller, seller_name, date, price, buyer_name, sale, sell_date) "
                 "VALUES (1000, 0, ?, 'x', ?, 60, NULL, 0, 0)", [(BOT, NOW - DAY)] * 5000)
t0 = time.perf_counter()
n = len(ah_sim.reprice_bot_listings(c, settings, items, NOW))
first = time.perf_counter() - t0
t0 = time.perf_counter()
again = len(ah_sim.reprice_bot_listings(c, settings, items, NOW))
second = time.perf_counter() - t0
print(f"speed: 5,000 stuck listings fixed in {first * 1000:.0f} ms; the next cycle (nothing to do) took {second * 1000:.1f} ms")
check(n == 5000 and again == 0, "5,000 stuck listings fixed in one cycle, none the next")

print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
