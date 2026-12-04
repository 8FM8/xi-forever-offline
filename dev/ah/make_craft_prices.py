#!/usr/bin/env python3
"""Writes ah_craft_prices.json: the prices that close the auction house's crafting gaps. (2026-12-04, Hurami: "lets fix
these" - a Cerberus Mantle that sells for 1,520,000 was made from a Cerberus Hide priced at 5,850; twelve Loudspeaker IIs
worth 355,680 came out of 18,500 gil of materials.) The simulator's market buys whatever a player lists at its price, so
a recipe whose result sells for far more than its materials is gil without end.

  python dev\\ah\\make_craft_prices.py <server folder> [<out file>]     (default: ah_craft_prices.json next to ah_sim.py)

Reads the server's sql/synth_recipes.sql, item_basic.sql, item_equipment.sql (and Phoenix's vendor price changes) and
prices every item exactly as ah_sim.py does, at rate 1 and with the default settings. A recipe is a gap when its result
sells for GAP_RATIO times its materials or more AND for GAP_GIL more than them (GAP_GIL_SHOP is enough when the
result's price is only what an NPC shop asks for it: that is a ceiling, not what crafted ones would fetch). Only recipes
that can be made count (the content XI: Forever Offline can switch on, skill MAX_SKILL or less) and only those whose
materials and result are all on the auction house. Each gap is closed to TARGET times the materials:
  * the result's price is a guess (no market, shop or hand price): the result comes down;
  * else, materials whose price is a guess go up, in proportion (the result's market price is what is known);
  * else the result comes down (twelve attachments from one synthesis are not worth twelve shop prices).
A hand price (ah_famous_prices.json) is never moved. The new prices go through ah_sim.py again, round after round,
until no gap is left. Run it again when the recipes or any price file change; ah_sim.py's price stamp (PRICE_RULES) has
to change too for players' simulators to restock.
"""
import collections
import datetime
import json
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", ".."))

GAP_RATIO = 3.0
GAP_GIL = 100000
GAP_GIL_SHOP = 30000
TARGET = 2.0
MAX_SKILL = 110                                       # (the dump marks recipes nobody can make with 255)
TAGS = (None, "ROTZ", "COP", "TOAU", "WOTG")          # the content XI: Forever Offline can switch on
SOFT = ("estimate", "formula", "fallback", "hq")      # a price with no market, shop or hand price behind it

Recipe = collections.namedtuple("Recipe", "id desynth name tag skill ingredients result quantity")   # ingredients: the crystal last


def split_values(text):
    """The fields of one SQL VALUES (...) tuple: commas outside quotes."""
    out, cur, quote, i = [], [], False, 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == "'":
                quote = False
            else:
                cur.append(ch)
        elif ch == "'":
            quote = True
        elif ch == ",":
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur).strip())
    return out


def rows_of(path):
    """(variables, [fields]) of a dump: its SET @NAME = n lines and its INSERT INTO ... VALUES (...) lines."""
    variables, rows = {}, []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("SET @"):
                m = re.match(r"SET @(\w+)\s*=\s*(\d+)", line)
                if m:
                    variables[m.group(1)] = int(m.group(2))
            elif line.startswith("INSERT INTO"):
                m = re.search(r"VALUES \((.*)\);", line)
                if m:
                    rows.append(split_values(m.group(1)))
    return variables, rows


def number(field, variables):
    total = 0
    for part in field.split("|"):
        part = part.strip()
        if part.startswith("@"):
            total |= variables[part[1:]]
        elif part and part != "NULL":
            total |= int(part)
    return total


def item_rows(server):
    """What ah_sim.py's own SELECT gives it: (item id, name, stack size, vendor price, equipment id or None, level,
    item level, su level) for every item with an auction house category."""
    variables, rows = rows_of(os.path.join(server, "sql", "item_basic.sql"))
    items = {int(f[0]): [f[2], max(1, number(f[6], variables)), number(f[9], variables), number(f[8], variables)] for f in rows}
    revert = os.path.join(server, "modules", "phoenix", "sql", "pre_rmt_basesell_vendor_revert.sql")
    if os.path.exists(revert):                         # (Phoenix puts 213 vendor prices back to what they were)
        with open(revert, "r", encoding="utf-8", errors="replace") as f:
            for price, itemid in re.findall(r"UPDATE item_basic SET baseSell = (\d+) WHERE itemid = (\d+)", f.read()):
                if int(itemid) in items:
                    items[int(itemid)][2] = int(price)
    equip = {}
    for f in rows_of(os.path.join(server, "sql", "item_equipment.sql"))[1]:
        equip[int(f[0])] = (int(f[2]), int(f[3]), int(f[11]))
    return [(i, name, stack, sell, i if i in equip else None, *(equip.get(i) or (None, None, None)))
            for i, (name, stack, sell, ah) in sorted(items.items()) if ah > 0 and ah != 255]


def load_recipes(server):
    """The recipes that can be made here."""
    out = []
    for f in rows_of(os.path.join(server, "sql", "synth_recipes.sql"))[1]:
        if len(f) < 31:
            continue
        v = [int(x) for x in f[:29]]
        tag = None if f[30] == "NULL" else f[30]
        skill = max(v[3:11])
        if tag in TAGS and skill <= MAX_SKILL:
            out.append(Recipe(v[0], bool(v[1]), f[29], tag, skill, tuple(x for x in v[13:21] if x) + (v[11],), v[21], v[25]))
    return out


def gaps(prices, stacks, recipes, shop=()):
    """The recipes to close, biggest first: [(gain, recipe, cost of the materials, what the result sells for, how many)].
    shop: the items whose price is only an NPC shop's price."""
    out = []
    for r in recipes:
        if r.result not in prices or any(i not in prices for i in r.ingredients):
            continue
        made = min(r.quantity, stacks.get(r.result, 1))          # (the server never hands out more than one stack)
        cost = sum(prices[i] for i in r.ingredients)
        value = prices[r.result] * made
        if value >= GAP_RATIO * cost and value - cost >= (GAP_GIL_SHOP if r.result in shop else GAP_GIL):
            out.append((value - cost, r, cost, value, made))
    return sorted(out, key=lambda g: (-g[0], g[1].id))


def close(gap, prices, soft, fixed, moved):
    """How to close one gap: ({item: new price}, "up" or "down"), or None when nothing may move."""
    _gain, r, cost, value, made = gap
    lower = ({r.result: max(1, int(TARGET * cost / made))}, "down")
    can_lower = r.result not in fixed and moved.get(r.result) != "up"
    if r.result in soft and can_lower:
        return lower
    counts = collections.Counter(r.ingredients[:-1])
    up = {i: n for i, n in counts.items() if i in soft and moved.get(i) != "down"}
    if up:
        base = sum(prices[i] * n for i, n in up.items())
        factor = (base + value / TARGET - cost) / base
        return {i: int(prices[i] * factor) + 1 for i in up}, "up"
    return lower if can_lower else None


def settle(table, recipes, rounds=40):
    """table(craft prices) -> {item id: ah_sim Item}. Returns (craft prices, why, gaps left, prices before, prices after)."""
    before = table({})
    soft = {i for i, it in before.items() if it.source in SOFT and not it.cap}
    fixed = {i for i, it in before.items() if it.source == "famous"}
    shop = {i for i, it in before.items() if it.source == "npc"}
    stacks = {i: it.stack_size for i, it in before.items()}
    craft, why, moved, now = {}, {}, {}, before
    for _ in range(rounds):
        prices = {i: it.fair for i, it in now.items()}
        touched = set()
        for gap in gaps(prices, stacks, recipes, shop):
            r = gap[1]
            if touched & (set(r.ingredients) | {r.result}):
                continue                                         # (one of its prices has just moved: next round)
            plan = close(gap, prices, soft, fixed, moved)
            if plan is None:
                continue
            for i, price in plan[0].items():
                craft[i], moved[i] = price, plan[1]
                why[i] = ("up: %s (recipe %d) sells for %d and is made from it" % (r.name, r.id, gap[3] // gap[4]) if plan[1] == "up"
                          else "down: %d from %d gil of materials (recipe %d, %s)" % (gap[4], gap[2], r.id, r.name))
            touched |= set(plan[0])
        if not touched:
            break
        now = table(craft)
    return craft, why, gaps({i: it.fair for i, it in now.items()}, stacks, recipes, shop), before, now


def market(server, kit=KIT):
    """table(craft prices) for settle(): ah_sim.py's own pricing, at rate 1, out of era items off."""
    sys.modules.setdefault("mariadb", types.ModuleType("mariadb"))
    sys.path.insert(0, kit)
    import ah_sim
    rows = item_rows(server)
    real_load = ah_sim.load_id_prices
    ah_sim.query = lambda conn, sql, params=(): rows
    ah_sim.out_of_era_scrolls = lambda conn, era: set()
    ah_sim.price_rate = lambda here=None: 1.0
    settings = ah_sim.load_settings(here=kit)
    settings["era"]["stock_all_visible"] = False
    data = ah_sim.load_price_file(settings, kit)

    def table(craft):
        ah_sim.load_id_prices = lambda name, here=None: dict(craft) if name == ah_sim.CRAFT_PRICE_FILE else real_load(name, kit)
        try:
            return ah_sim.eligible_items(None, settings, data)
        finally:
            ah_sim.load_id_prices = real_load
    return table


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    server = argv[1]
    out_path = argv[2] if len(argv) > 2 else os.path.join(KIT, "ah_craft_prices.json")
    recipes = load_recipes(server)
    craft, why, left, before, now = settle(market(server), recipes)
    data = {"about": "Auction house prices that close crafting gaps: a recipe whose result sold for %g times its materials "
                     "or more and %d gil more than them (%d when the result's price was only an NPC shop's) is brought to "
                     "%g times (dev/ah/make_craft_prices.py; ah_sim.py uses each price in place of the market's or its "
                     "own estimate, never in place of a hand price). Made by that script: run it again rather than "
                     "editing this." % (GAP_RATIO, GAP_GIL, GAP_GIL_SHOP, TARGET),
            "made": datetime.date.today().isoformat(),
            "items": {str(i): craft[i] for i in sorted(craft)},
            "why": {str(i): why[i] for i in sorted(why)}}
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=0)
        f.write("\n")
    print("%d recipes; %d prices moved:" % (len(recipes), len(craft)))
    for i in sorted(craft, key=lambda i: -abs(now[i].fair - before[i].fair)):
        print("  %-30s %9d -> %9d   %s" % (before[i].name[:30], before[i].fair, now[i].fair, why[i]))
    print("gaps left: %d" % len(left))
    for gain, r, cost, value, made in left:
        print("  recipe %d %s: %d x %s sells for %d, materials %d" % (r.id, r.name, made, before[r.result].name, value, cost))
    print("wrote", out_path)
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
