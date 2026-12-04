"""ah_sim.py (2026-12-04, Hurami): an HQ is never cheaper than the piece below it; a hand price can stand in for the
market's (Hagun); ah_craft_prices.json closes crafting gaps, and dev/ah/make_craft_prices.py makes that file.
A stand-in database (sqlite in memory); nothing is written outside a temporary folder.
  python test_ah_hq_craft_prices.py
"""
import importlib.util
import json
import os
import random
import sqlite3
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import ah_sim  # noqa: E402

spec = importlib.util.spec_from_file_location("make_craft_prices", os.path.join(KIT, "dev", "ah", "make_craft_prices.py"))
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)

passed = failed = 0


def check(ok, label):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL:", label)


class Conn:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            CREATE TABLE item_basic (itemid INT, name TEXT, stackSize INT, BaseSell INT, aH INT);
            CREATE TABLE item_equipment (itemId INT, level INT, ilevel INT, su_level INT);
            CREATE TABLE auction_house (id INTEGER PRIMARY KEY, itemid INT, stack INT, seller INT, seller_name TEXT,
                date INT, price INT, buyer_name TEXT, sale INT, sell_date INT);
        """)

    def cursor(self):
        return self.db.cursor()


def run_sql(conn, sql, params=()):
    cur = conn.db.cursor()
    cur.execute(sql.replace("%s", "?"), params)
    return cur.fetchall()


ah_sim.query = run_sql
ah_sim.execute = lambda conn, sql, params=(): (run_sql(conn, sql, params), conn.db.commit())
ah_sim.out_of_era_scrolls = lambda conn, era: set()
tmp = tempfile.mkdtemp()
real_load = ah_sim.load_id_prices
ah_sim.load_id_prices = lambda name, here=None: real_load(name, tmp)
rate = [1.0]
ah_sim.price_rate = lambda here=None: rate[0]


def files(npc=None, famous=None, instead=None, craft=None):
    for name, data in ((ah_sim.NPC_PRICE_FILE, {"items": npc or {}}),
                       (ah_sim.FAMOUS_PRICE_FILE, {"items": famous or {}, "instead": instead or {}}),
                       (ah_sim.CRAFT_PRICE_FILE, {"items": craft or {}})):
        with open(os.path.join(tmp, name), "w") as f:
            json.dump({k: {str(i): p for i, p in v.items()} for k, v in data.items()}, f)


def table(rows, market, jitter=None, rate_now=1.0):
    """rows: (item id, name, stack size, vendor price, equipment level or None)."""
    conn = Conn()
    for itemid, name, size, sell, level in rows:
        conn.db.execute("INSERT INTO item_basic VALUES (?, ?, ?, ?, 1)", (itemid, name, size, sell))
        if level is not None:
            conn.db.execute("INSERT INTO item_equipment VALUES (?, ?, 0, 0)", (itemid, level))
    conn.db.commit()
    settings = json.loads(json.dumps(ah_sim.DEFAULTS))
    settings["era"]["stock_all_visible"] = True
    if jitter is not None:
        settings["stock"]["price_jitter"] = jitter
    rate[0] = rate_now
    try:
        return settings, ah_sim.eligible_items(conn, settings, {"source": "t", "fetched": 1, "items": {k: list(v) for k, v in market.items()}})
    finally:
        rate[0] = 1.0


SPREAD = 1.15 / 0.85
GEAR = [
    (1, "dragon_mail", 1, 5000, 70), (2, "dragon_mail_+1", 1, 5100, 70),                  # Horizon: the +1 sells for less
    (3, "hauberk", 1, 4000, 59), (4, "hauberk_+1", 1, 4100, 59),                          # Horizon: the +1 sells for far more
    (5, "kaman", 1, 300, 50), (6, "kaman_+1", 1, 310, 50), (7, "kaman_+2", 1, 320, 50),   # +1 and +2 both under the NQ
    (8, "partisan", 1, 900, 57), (9, "partisan_+1", 1, 910, 57),                          # the +1 has no price at all
    (10, "mythril_mace", 1, 500, 35), (11, "mythril_mace_+1", 1, 510, 35),                # an NPC sells the +1 for 20,000
    (12, "dusk_gloves", 1, 2000, 72), (13, "dusk_gloves_+1", 1, 2100, 72),                # hand prices, the +1 too low
    (14, "acid_bolt", 99, 2, None), (15, "acid_bolt_+1", 99, 3, None),                    # a stack of HQ ammunition
    (16, "cursed_cap", 1, 100, None), (17, "cursed_cap_-1", 1, 110, None),                # Horizon: the -1 under its NQ
    (18, "cursed_mitts", 1, 100, None), (19, "cursed_mitts_-1", 1, 110, None),            # the -1 has no price
    (20, "cursed_cuisses", 1, 100, None), (21, "cursed_cuisses_-1", 1, 110, None),        # Horizon: 17,500 and 1,090,000
    (22, "super_ether_+2", 1, 400, None), (23, "super_ether_+3", 1, 410, None),           # no "super_ether" in the table
    (24, "ring_+1", 1, 50, 10),                                                           # an HQ with nothing below it
]
MARKET = {1: [460000, None], 2: [200000, None], 3: [100000, None], 4: [1800000, None], 5: [15000, None], 6: [10000, None],
          7: [9000, None], 8: [33000, None], 10: [18000, None], 11: [9000, None], 14: [100, 6000], 15: [10, 800],
          16: [400000, None], 17: [300000, None], 20: [17500, None], 21: [1090000, None], 22: [24000, None], 23: [20000, None],
          24: [7777, None]}

print("== an HQ is never cheaper than the piece below it")
files(npc={11: 20000}, famous={12: 25000, 13: 20000})
settings, it = table(GEAR, MARKET)
check(it[2].fair == int(460000 * SPREAD) + 1 and it[2].source == "hq", f"Dragon Mail +1: lifted over the Dragon Mail's 460,000 ({it[2].fair}; Horizon said 200,000)")
check(it[1].fair == 460000 and it[1].source == "horizon", "the Dragon Mail itself is untouched")
check(it[4].fair == 1800000 and it[4].source == "horizon", "Hauberk +1 (already far above its NQ): untouched")
check(it[6].fair == int(15000 * SPREAD) + 1 and it[7].fair == int(it[6].fair * SPREAD) + 1, f"a +1 and a +2 both under the NQ: each a step above the one below ({it[5].fair}, {it[6].fair}, {it[7].fair})")
check(it[9].fair == 33000 * 2 and it[9].source == "hq", "a +1 with no price of its own: twice its NQ, as before")
check(it[11].fair == 20000 and it[10].fair == 18000, f"a +1 an NPC sells for 20,000 stops at the shop's price ({it[11].fair})")
check(it[13].fair == int(25000 * SPREAD) + 1, f"a hand-priced +1 below its hand-priced NQ is lifted as well ({it[13].fair})")
check(it[15].fair == int(it[14].fair * SPREAD) + 1 and ah_sim.STACK_LOW * it[15].fair * 99 <= it[15].stack_fair <= it[15].fair * 99,
      f"HQ ammunition: the stack follows the lifted single price ({it[15].fair}, {it[15].stack_fair})")
check(it[17].fair == int(400000 * SPREAD) + 1, f"a Cursed -1 that HorizonXI sold under its plain piece is lifted over it ({it[17].fair})")
check(it[19].fair == ah_sim.CURSED_MIN and it[19].source == "hq", "a Cursed -1 with no price: the 2,000,000 floor, as before")
check(it[21].fair == 1090000 and it[21].source == "horizon", "a Cursed -1 with a real price above its NQ (1,090,000) is left alone")
check(it[23].fair == int(24000 * SPREAD) + 1, "a +3 under its +2 is lifted (no plain item needed)")
check(it[24].fair == 7777, "an HQ with nothing below it on the auction house: untouched")

rng = random.Random(3)
pairs = [(2, 1), (6, 5), (7, 6), (13, 12), (17, 16), (23, 22), (9, 8)]
worst = min(min(ah_sim.listing_price(it[hq], False, settings, rng) for _ in range(400)) / max(ah_sim.listing_price(it[nq], False, settings, rng) for _ in range(400))
            for hq, nq in pairs)
check(worst >= 1.0, f"the cheapest listing of an HQ is never under the dearest listing of the piece below ({worst:.3f})")
for r in (0.5, 3.0, 10.0):
    _s, at = table(GEAR, MARKET, rate_now=r)
    check(all(at[hq].fair > at[nq].fair for hq, nq in pairs) and at[11].fair <= 20000, f"the same at the price rate {r}")
_s, wide = table(GEAR, MARKET, jitter=0.3)
check(wide[2].fair == int(460000 * 1.3 / 0.7) + 1, "a wider listing spread in ah_sim.json: a wider step")
items_only = {i: ah_sim.Item(i, n, 1, 10, 1, True, p, None, s) for i, n, p, s in ((1, "x", 500, "horizon"), (2, "x_+1", 100, "horizon"))}
ah_sim.hq_floor(items_only)
check(items_only[2].fair == int(500 * SPREAD) + 1, "hq_floor on its own (no spread given: 15%)")

print("== a hand price instead of the market's")
HAND = [(17829, "hagun", 1, 1875, 72), (12486, "emperor_hairpin", 1, 800, 24), (17440, "kraken_club", 1, 10250, 63), (4, "gold_ingot", 12, 4000, None)]
hand_market = {17829: [4900, None], 12486: [185000, None], 4: [20000, 200000]}
files(famous={12486: 1500000, 17440: 5000000}, instead={17829: 500000, 4: 30000})
_s, hd = table(HAND, hand_market)
check(hd[17829].fair == 500000 and hd[17829].source == "famous", f"Hagun: the hand price, not HorizonXI's 4,900 ({hd[17829].fair})")
check(hd[12486].fair == 185000 and hd[12486].source == "horizon", "the ordinary famous list still only fills gaps (Emperor Hairpin: the market's 185,000)")
check(hd[17440].fair == 5000000, "Kraken Club: as before")
check(hd[4].fair == 30000 and ah_sim.STACK_LOW * 30000 * 12 <= hd[4].stack_fair <= 30000 * 12, "a hand price on something that stacks: the stack follows it")
check(table(HAND, hand_market, rate_now=3.0)[1][17829].fair == 1500000, "the price rate applies to it")
files(famous={12486: 1500000}, instead={17829: 100})
check(table(HAND, hand_market)[1][17829].fair == 1876, "never at or under what an NPC pays")
check(real_load(ah_sim.FAMOUS_PRICE_FILE + "#instead", tmp) == {17829: 100} and real_load(ah_sim.FAMOUS_PRICE_FILE, tmp) == {12486: 1500000}
      and real_load("no_such_file.json#instead", tmp) == {}, "load_id_prices reads a named part of a file")

print("== craft prices (ah_craft_prices.json)")
CRAFT = [(100, "cerberus_hide", 12, 650, None), (101, "cerberus_mantle", 1, 9000, 75), (102, "analyzer", 12, 300, None),
         (103, "hagun", 1, 1875, 72), (104, "dusk_gloves", 1, 2000, 72), (105, "scope", 12, 5000, None), (106, "cerberus_mantle_+1", 1, 9100, 75)]
craft_market = {101: [1520000, None], 102: [18000, 150000], 103: [4900, None], 106: [1600000, None]}
files(npc={102: 19890}, famous={104: 25000}, instead={103: 500000}, craft={100: 757146, 102: 1238, 103: 9, 104: 9, 105: 9, 101: 2000000})
_s, cr = table(CRAFT, craft_market)
check(cr[100].fair == 757146 and cr[100].source == "craft", f"Cerberus Hide: the craft price, not the estimate ({cr[100].fair})")
check(cr[102].fair == 1238 and cr[102].source == "craft" and ah_sim.STACK_LOW * 1238 * 12 <= cr[102].stack_fair <= 1238 * 12,
      f"Analyzer: the craft price instead of the market's 18,000, and its stack follows ({cr[102].fair}, {cr[102].stack_fair})")
check(cr[103].fair == 500000 and cr[104].fair == 25000, "a hand price (either list) is never moved by a craft price")
check(cr[105].fair == 5001, "never at or under what an NPC pays")
check(cr[106].fair == int(2000000 * SPREAD) + 1, "an HQ still ends up above a craft-priced piece")
files(npc={100: 5000}, craft={100: 757146})
check(table(CRAFT, craft_market)[1][100].fair == 5000, "an NPC shop's price still caps it")
files(craft={100: 757146})
check(table(CRAFT, craft_market, rate_now=0.5)[1][100].fair == 378573, "the price rate applies to it")
files()
_s, plain = table(CRAFT, craft_market)
check(plain[100].source == "estimate" and plain[102].fair == 18000, "an empty file: as before")
os.remove(os.path.join(tmp, ah_sim.CRAFT_PRICE_FILE))
check(table(CRAFT, craft_market)[1][102].fair == 18000, "no file at all: as before")

print("== make_craft_prices.py: finding and closing gaps")
R = mcp.Recipe
recipes = [
    R(1, False, "Cerberus Mantle", "TOAU", 95, (100, 200, 4099), 101, 1),          # hide (a guess), thread (shop), crystal
    R(2, False, "Analyzer", "TOAU", 55, (300, 301, 301, 4096), 102, 12),           # all market; makes 12
    R(3, False, "Desk", "ROTZ", 96, (300, 300, 4096), 400, 1),                     # the result is a guess
    R(4, False, "Small Thing", None, 5, (301, 4096), 401, 1),                      # 5x, but only 4,000 gil: not a gap
    R(5, False, "Fair Thing", None, 50, (302, 4096), 402, 1),                      # +300,000, but only 2.5x: not a gap
    R(6, False, "Hand Thing", None, 50, (301, 4096), 403, 1),                      # the result has a hand price: stays
    R(7, False, "Unlisted", None, 50, (999, 4096), 101, 1),                        # a material that is not on the AH
    R(8, False, "One Per Synth", None, 50, (301, 4096), 404, 12),                  # 12 on paper, but it does not stack
]
BASE = {100: (5850, "estimate", None, 12), 200: (2700, "npc", 2700, 12), 4099: (155, "horizon", None, 12), 4096: (300, "horizon", None, 12),
        101: (1520000, "horizon", None, 1), 300: (4800, "horizon", None, 12), 301: (700, "horizon", None, 12), 102: (18000, "horizon", 19890, 12),
        400: (183750, "estimate", None, 1), 401: (5000, "horizon", None, 1), 302: (200000, "horizon", None, 12), 402: (500750, "horizon", None, 1),
        403: (900000, "famous", None, 1), 404: (35000, "horizon", None, 1),
        201: (1000, "estimate", 5000, 12), 405: (500000, "horizon", None, 1),          # a guessed price that a shop caps
        406: (4940, "npc", 4940, 12)}                                                  # priced at what a shop asks


def fake_table(craft):
    return {i: ah_sim.Item(i, "item%d" % i, size, 1, 1, False, craft.get(i, p) if s != "famous" else p, None, s, cap) for i, (p, s, cap, size) in BASE.items()}


prices = {i: v[0] for i, v in BASE.items()}
stacks = {i: v[3] for i, v in BASE.items()}
found = mcp.gaps(prices, stacks, recipes)
check([g[1].id for g in found] == [1, 6, 2, 3], f"the gaps, biggest first: mantle, hand thing, analyzer, desk ({[g[1].id for g in found]})")
check(found[2][2:] == (4800 + 700 * 2 + 300, 18000 * 12, 12), "the Analyzer: 12 made from 6,500 gil of materials")
soft, fixed = {100, 400}, {403}
plan = mcp.close(found[0], prices, soft, fixed, {})
check(plan[1] == "up" and list(plan[0]) == [100] and abs((plan[0][100] + 2700 + 155) * mcp.TARGET - 1520000) <= 4, f"the mantle: its guessed material goes up until the mantle is {mcp.TARGET:g}x the materials ({plan[0]})")
check(list(mcp.close(found[0], prices, soft | {4099, 200}, fixed, {})[0]) == [100, 200], "the crystal is never one of the materials that go up")
check(mcp.close(found[2], prices, soft, fixed, {}) == ({102: int(mcp.TARGET * 6500 / 12)}, "down"), "the Analyzer (all market prices): the result comes down")
both = R(10, False, "Guess From Guess", None, 60, (100, 4096), 400, 1)
check(mcp.close(mcp.gaps(prices, stacks, [both])[0], prices, soft, fixed, {}) == ({400: int(mcp.TARGET * 6150)}, "down"),
      "a guessed result made from a guessed material: the result comes down, the material is not pushed up to meet it")
check(mcp.close(found[3], prices, soft, fixed, {}) == ({400: int(mcp.TARGET * 9900)}, "down"), "the desk (a guessed result): the result comes down")
check(mcp.close(found[1], prices, soft, fixed, {}) is None, "a hand-priced result with market materials: nothing moves")
check(mcp.close(found[0], prices, soft, fixed, {100: "down"})[1] == "down" and mcp.close(found[2], prices, soft, fixed, {102: "up"}) is None,
      "a price that already moved one way is not moved back the other way")
two = R(9, False, "Two Guesses", None, 60, (100, 100, 400, 4096), 101, 1)
up = mcp.close(mcp.gaps(prices, stacks, [two])[0], prices, {100, 400}, set(), {})[0]
check(set(up) == {100, 400} and abs(up[100] * 2 + up[400] + 300 - 760000) <= 4 and abs(up[400] / up[100] - 183750 / 5850) < 0.01,
      "two guessed materials share the rise in proportion")

craft, why, left, before, after = mcp.settle(fake_table, recipes)
check(set(craft) == {100, 102, 400} and [g[1].id for g in left] == [6], f"settle: three prices moved, only the hand-priced gap is left ({sorted(craft)}, {[g[1].id for g in left]})")
check(after[101].fair == 1520000 and after[403].fair == 900000 and before[100].fair == 5850, "market and hand prices of results stay; 'before' is the table without craft prices")
check(all(str(craft[i]) and why[i].startswith(("up:", "down:")) for i in craft), "every moved price says why")
chain = [R(1, False, "Mantle", None, 95, (100, 4096), 101, 1), R(2, False, "Hide", None, 50, (301, 4096), 100, 1)]
c2, _w, l2, _b, a2 = mcp.settle(fake_table, chain)
check(not l2 or [g[1].id for g in l2] == [2], "a raised material that is itself made from cheap things: settles or is reported, never loops")
capped = mcp.settle(fake_table, [R(11, False, "Capped Material", None, 50, (201, 4096), 405, 1)])
check(capped[0] == {405: int(mcp.TARGET * 1300)} and not capped[2], "a guessed material that an NPC shop caps is not pushed up: the result comes down")
shop_thing = R(12, False, "Loudspeaker", "TOAU", 48, (300, 300, 300, 4096), 406, 12)
check(mcp.gaps(prices, stacks, [shop_thing]) == [] and [g[1].id for g in mcp.gaps(prices, stacks, [shop_thing], {406})] == [12],
      "12 of a shop-priced thing for +44,580: a gap only because its price is just the shop's ceiling")
check(mcp.gaps(prices, stacks, [R(13, False, "Small Shop Thing", None, 5, (301, 4096), 406, 6)], {406}) == [], "but not for +28,640")
sh = mcp.settle(fake_table, [shop_thing])
check(sh[0] == {406: int(mcp.TARGET * 14700 / 12)} and not sh[2], f"settle closes it: the result comes down ({sh[0]})")
check(mcp.settle(fake_table, [])[0] == {}, "no recipes: nothing to do")

print("== make_craft_prices.py: reading the server's files")
srv = tempfile.mkdtemp()
os.makedirs(os.path.join(srv, "sql"))
os.makedirs(os.path.join(srv, "modules", "phoenix", "sql"))
with open(os.path.join(srv, "sql", "item_basic.sql"), "w", encoding="utf-8") as f:
    f.write("SET @GENERAL_TYPE = 1;\nSET @AUTOMATON = 35;\nSET @FLAG_RARE = 32768;\nSET @FLAG_EX = 16384;\n"
            "INSERT INTO `item_basic` VALUES (2245,8484,'loudspeaker_ii','loudspeaker_ii','x',@GENERAL_TYPE,12,@FLAG_RARE | @FLAG_EX,@AUTOMATON,530);\n"
            "INSERT INTO `item_basic` VALUES (17829,0,'hagun','hagun','x',@GENERAL_TYPE,1,0,10,1875); -- a comment\n"
            "INSERT INTO `item_basic` VALUES (5,0,'lu_shang\\'s_rod','rod','x',@GENERAL_TYPE,1,0,0,10);\n"
            "INSERT INTO `item_basic` VALUES (6,0,'odd','odd','x',@GENERAL_TYPE,1,0,255,10);\n")
with open(os.path.join(srv, "sql", "item_equipment.sql"), "w", encoding="utf-8") as f:
    f.write("INSERT INTO `item_equipment` VALUES (17829,'hagun',72,0,4096,300,0,0,1,0,0,0);\n")
with open(os.path.join(srv, "modules", "phoenix", "sql", "pre_rmt_basesell_vendor_revert.sql"), "w", encoding="utf-8") as f:
    f.write("-- Loudspeaker\nUPDATE item_basic SET baseSell = 777 WHERE itemid = 2245;\nUPDATE item_basic SET baseSell = 1 WHERE itemid = 424242;\n")
with open(os.path.join(srv, "sql", "synth_recipes.sql"), "w", encoding="utf-8") as f:
    f.write("INSERT INTO `synth_recipes` VALUES (62551,0,2037,0,0,0,0,0,22,58,0,4096,4238,953,953,1887,0,0,0,0,0,2245,2245,2245,2245,12,12,12,12,'Loudspeaker II','TOAU');\n"
            "INSERT INTO `synth_recipes` VALUES (3049,0,0,70,0,0,0,0,0,0,0,4102,4244,489,0,0,0,0,0,0,0,17386,17386,17386,17386,1,1,1,1,'Lu Shang\\'s Fishing Rod',NULL); -- note\n"
            "INSERT INTO `synth_recipes` VALUES (39958,1,0,0,0,0,255,0,0,0,0,4100,4242,14000,0,0,0,0,0,0,0,2289,2289,2289,2289,3,3,3,3,'Vir Subligar (desynth)','COP');\n"
            "INSERT INTO `synth_recipes` VALUES (15026,0,0,0,103,0,0,0,0,0,0,4096,4238,1,2,3,3,0,0,0,0,658,658,658,658,1,1,1,1,'Damascus Ingot','SOA');\n")
rows = mcp.item_rows(srv)
check(rows == [(2245, "loudspeaker_ii", 12, 777, None, None, None, None), (17829, "hagun", 1, 1875, 17829, 72, 0, 0)],
      f"item rows as ah_sim.py's own SELECT gives them: auction house items only, Phoenix's vendor price in place ({rows})")
got = mcp.load_recipes(srv)
check([r.id for r in got] == [62551, 3049], "recipes: later content (SOA) and recipes nobody can make (skill 255) are left out")
check(got[0] == R(62551, False, "Loudspeaker II", "TOAU", 58, (953, 953, 1887, 4096), 2245, 12) and got[1].name == "Lu Shang's Fishing Rod" and got[1].tag is None,
      "a recipe: its materials with repeats, the crystal last, the result and how many")

print("== the kit's own files")
craft_path = os.path.join(KIT, ah_sim.CRAFT_PRICE_FILE)
if os.path.exists(craft_path):
    data = json.load(open(craft_path, encoding="utf-8"))
    kit_craft, hand = real_load(ah_sim.CRAFT_PRICE_FILE, KIT), set(real_load(ah_sim.FAMOUS_PRICE_FILE, KIT)) | set(real_load(ah_sim.FAMOUS_PRICE_FILE + "#instead", KIT))
    check(len(kit_craft) == len(data["items"]) > 0 and set(data["why"]) == set(data["items"]), "ah_craft_prices.json: every price is a number and says why")
    check(not set(kit_craft) & hand, "no craft price on a hand-priced item")
    check(real_load(ah_sim.FAMOUS_PRICE_FILE + "#instead", KIT).get(17829, 0) >= 100000, "ah_famous_prices.json: Hagun has a hand price in the 'instead' list")
else:
    print("   (no ah_craft_prices.json in this kit: skipped)")

print("== a new set of rules restocks")
check("+hqall" in ah_sim.PRICE_RULES and "+craft" in ah_sim.PRICE_RULES and ah_sim.PRICE_RULES in ah_sim.price_stamp({"source": "x", "fetched": 1}), "the price stamp carries the new rules")

print(f"\npassed {passed}, failed {failed}")
sys.exit(1 if failed else 0)
