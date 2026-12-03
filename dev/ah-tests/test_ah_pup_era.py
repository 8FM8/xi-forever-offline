"""(Hurami, 2026-12-03) automaton attachments that came after the era are not stocked while "Out of era items" is off.
python test_ah_pup_era.py
"""
import copy
import os
import sys

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import ah_sim as a
passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print('FAIL:', name)


era = copy.deepcopy(a.DEFAULTS['era'])
era['stock_all_visible'] = False
for itemid, name in [(2238, 'Strobe'), (2322, 'Attuner'), (2412, 'Hammermill')]:
    check(name + ' stocked in the era', a.in_era(itemid, False, 0, 0, 0, era))
for itemid in sorted(a.LATER_AUTOMATON_IDS):
    check(f'{itemid} left out in the era', not a.in_era(itemid, False, 0, 0, 0, era))
check('Strobe II (9032) left out in the era', not a.in_era(9032, False, 0, 0, 0, era))
on = dict(era, stock_all_visible=True)
check('Coiler stocked with Out of era items on', a.in_era(2413, False, 0, 0, 0, on))
check('allow_ids still wins', a.in_era(2414, False, 0, 0, 0, dict(era, allow_ids=[2414])))
print(f'{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
