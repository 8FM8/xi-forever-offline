"""Adds the "thin" list to ah_prices.json from the kept PSXI answer (ah_prices_raw.json), without downloading anything:
for each item with both a single and a stack price, which of the two has fewer recent sales behind it (ah_sim.thin_sides;
ah_sim.market_pair lets that one give way when the two disagree). "python ah_sim.py prices" writes the list itself; this
is for a price file fetched before 2026-12-04. The prices themselves are not touched.
  python make_thin_list.py            (in the kit: python dev\\ah\\make_thin_list.py)
"""
import json
import os
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import ah_sim  # noqa: E402


def main(kit=KIT):
    price_path, raw_path = os.path.join(kit, "ah_prices.json"), os.path.join(kit, "ah_prices_raw.json")
    with open(raw_path, "r", encoding="utf-8-sig") as f:
        payload = json.load(f)
    with open(price_path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if {str(k): v for k, v in sorted(ah_sim.parse_psxi(payload).items())} != data.get("items"):
        raise SystemExit("ah_prices_raw.json is not the answer ah_prices.json was made from: nothing changed.")
    data["thin"] = ah_sim.thin_sides(payload)
    with open(price_path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    print("ah_prices.json: %d items; thin single price: %d, thin stack price: %d"
          % (len(data["items"]), len(data["thin"]["single"]), len(data["thin"]["stack"])))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else KIT)
