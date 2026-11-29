#!/usr/bin/env python3
"""Writes ah_npc_prices.json: what NPC shops sell each item for, read from the server's own scripts. ah_sim.py never
prices an item above it, and its market never buys a player's listing above it, so nothing bought cheaply from an NPC
can be sold on at a profit. (2026-11-27, the user: "some items sold cheap from npcs were selling a lot on the ah")

  python make_npc_prices.py <server folder> [<out file>]      (default out file: ah_npc_prices.json next to ah_sim.py)

Read:
  * every NPC script in scripts/zones/*/npcs that opens a shop (xi.shop.general / nation / generalGuildStock / ...):
    each "{ xi.item.NAME, price" in it
  * scripts/globals/shop.lua (the outposts; not the curio moogles' key item prices): the same
  * every module file (modules/**/*.lua, not backups or tests) that opens a shop: the era vendor overrides in
    modules/era/lua/zones, the Celebratory Chest, Valeriano... (2026-11-28: these were missed before)
  * scripts/data/guild_shops.lua: the price on a FULL shelf (stock at targetStock, scripts/globals/guild_shops.lua
    calcBuyPrice), only items the guild really stocks. (2026-11-28) It was buyMax, the empty-shelf price, but our
    shop_house_rules.lua refills every guild to targetStock each day, so the everyday price is 10-20% of buyMax.
For each item the lowest price any shop asks is kept. Item names are turned into ids with scripts/enum/item.lua.

  --lua <file>   also write the same caps as a Lua table for the bot players (modules/custom/lua/bots_npc_prices.lua),
                 only items whose shop price is above what an NPC pays for them (item_basic.sql), as ah_sim.py does.
"""
import json
import os
import re
import sys

ENTRY = re.compile(r"\{\s*xi\.item\.([A-Z0-9_]+)\s*,\s*(\d+)([^}]*)\}")
GUILD = re.compile(r"\{\s*id\s*=\s*xi\.item\.([A-Z0-9_]+)\s*,\s*initial\s*=\s*(\d+)\s*,[^}]*?buyMax\s*=\s*(\d+)[^}]*?restockRate\s*=\s*(\d+)")
ENUM = re.compile(r"^\s*([A-Z0-9_]+)\s*=\s*(\d+)\s*,", re.M)
SHOP_CALL = re.compile(r"xi\.shop\.[A-Za-z]+\s*\(")


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def item_ids(server):
    return {name: int(value) for name, value in ENUM.findall(read(os.path.join(server, "scripts", "enum", "item.lua")))}


def shop_files(server):
    zones = os.path.join(server, "scripts", "zones")
    for zone in sorted(os.listdir(zones)):
        folder = os.path.join(zones, zone, "npcs")
        if os.path.isdir(folder):
            for name in sorted(os.listdir(folder)):
                if name.endswith(".lua"):
                    yield os.path.join(folder, name)
    yield os.path.join(server, "scripts", "globals", "shop.lua")
    modules = os.path.join(server, "modules")
    for root, dirs, names in os.walk(modules):
        dirs[:] = sorted(d for d in dirs if d not in ("tests", "test"))
        for name in sorted(names):
            if name.endswith(".lua"):
                yield os.path.join(root, name)


GUILD_LINE = re.compile(r"\{\s*id\s*=\s*xi\.item\.([A-Z0-9_]+)\s*,([^}]*)\}")


def guild_field(rest, key):
    match = re.search(r"\b" + key + r"\s*=\s*([0-9.]+)", rest)
    return float(match.group(1)) if match else None


def full_shelf_price(buy_max, price_floor, max_stock, stock):
    """scripts/globals/guild_shops.lua calcBuyPrice, at the given stock."""
    if price_floor <= 0:
        return buy_max
    knee = 2 / 3 * price_floor
    if stock <= knee:
        return buy_max * (125 - int(150 * stock / price_floor)) // 125
    return buy_max * (200 - int(100 * (stock - knee) / (max_stock - knee))) // 1000


def collect(server):
    ids, prices, unknown, files = item_ids(server), {}, set(), 0

    def keep(name, price):
        itemid = ids.get(name)
        if itemid is None:
            unknown.add(name)
            return
        if price > 0 and (itemid not in prices or price < prices[itemid]):
            prices[itemid] = price

    for path in shop_files(server):
        text = read(path)
        if not SHOP_CALL.search(text):
            continue
        files += 1
        for name, price, rest in ENTRY.findall(text):
            if "keyItem" in rest:      # (the curio moogles: that price only with a Rhapsody key item)
                continue
            keep(name, int(price))
    guild = os.path.join(server, "scripts", "data", "guild_shops.lua")
    if os.path.exists(guild):
        for name, rest in GUILD_LINE.findall(read(guild)):
            buy_max = guild_field(rest, "buyMax")
            if buy_max is None:
                continue
            initial, restock = guild_field(rest, "initial") or 0, guild_field(rest, "restockRate") or 0
            if initial <= 0 and restock <= 0:              # (initial 0 and no restock: the guild never has it)
                continue
            max_stock = guild_field(rest, "maxStock") or 0
            target = guild_field(rest, "targetStock") or 0
            floor = guild_field(rest, "priceFloor")
            floor = floor if floor is not None else 0.75 * max_stock
            price = int(buy_max)
            if max_stock > 0 and target > 0:
                price = full_shelf_price(int(buy_max), floor, max_stock, target)
            keep(name, max(1, price))
    return prices, unknown, files


ITEM_BASIC = re.compile(r"^INSERT INTO `item_basic` VALUES \((\d+),.*,(\d+)\);\s*$", re.M)


def write_lua(server, prices, path):
    base = {int(i): int(b) for i, b in ITEM_BASIC.findall(read(os.path.join(server, "sql", "item_basic.sql")))}
    kept = {i: p for i, p in sorted(prices.items()) if p > base.get(i, 0)}
    lines = ["-- Generated by the kit's dev/ah/make_npc_prices.py: the lowest NPC shop price of each item (shops, era",
             "-- vendor modules, guild shops on a full shelf). bots_craft.lua never prices, sells or buys above it, so",
             "-- nothing bought cheaply from an NPC can be sold to a bot player at a profit. Do not edit by hand.",
             "return {"]
    lines += [f"    [{i}] = {p}," for i, p in kept.items()]
    lines.append("}")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return len(kept)


def main(argv):
    lua_out = None
    if "--lua" in argv:
        at = argv.index("--lua")
        lua_out = argv[at + 1]
        argv = argv[:at] + argv[at + 2:]
    if len(argv) < 2:
        print(__doc__)
        return 2
    server = argv[1]
    out = argv[2] if len(argv) > 2 else os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "ah_npc_prices.json")
    prices, unknown, files = collect(server)
    data = {"about": "Lowest NPC shop price per item id, from the server's scripts (dev/ah/make_npc_prices.py). ah_sim.py caps "
                     "auction house prices at it.", "items": {str(k): v for k, v in sorted(prices.items())}}
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=0)
        handle.write("\n")
    print(f"{len(prices)} items from {files} shop files -> {out}")
    if lua_out:
        print(f"{write_lua(server, prices, lua_out)} items for the bot players -> {lua_out}")
    if unknown:
        print(f"names not in scripts/enum/item.lua (left out): {len(unknown)}: {', '.join(sorted(unknown)[:10])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
