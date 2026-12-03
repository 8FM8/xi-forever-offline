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
# the auction house menus: hidden in the era, back when "Out of era items" is switched on
import sqlite3
db = sqlite3.connect(':memory:')
db.execute('CREATE TABLE item_basic (itemid INT, name TEXT, subid INT, aH INT, stackSize INT, BaseSell INT)')
db.execute('CREATE TABLE item_equipment (itemId INT, level INT, ilevel INT, su_level INT)')
db.execute('CREATE TABLE spell_list (spellid INT, name TEXT, jobs BLOB, content_tag TEXT)')
for itemid, name in [(2238, 'strobe'), (2413, 'coiler'), (3313, 'vivi-valve'), (9032, 'strobe_ii'), (2501, 'black_puppet_turban')]:
    db.execute('INSERT INTO item_basic VALUES (?, ?, 0, 61, 12, 100)', (itemid, name))
db.commit()
settings = copy.deepcopy(a.DEFAULTS)
settings['era']['stock_all_visible'] = False
a.hide_above_level(db, settings)
ah = dict(db.execute('SELECT itemid, aH FROM item_basic').fetchall())
check('Strobe stays in the menus', ah[2238] == 61)
check('the turbans stay in the menus', ah[2501] == 61)
check('Coiler, Vivi-Valve, Strobe II taken out of the menus', ah[2413] == ah[3313] == ah[9032] == 0)
a.hide_above_level(db, settings)
check('second start: still hidden, kept once', db.execute('SELECT COUNT(*) FROM ah_sim_hidden').fetchone()[0] == 3)
settings['era']['stock_all_visible'] = True
a.hide_above_level(db, settings)
ah = dict(db.execute('SELECT itemid, aH FROM item_basic').fetchall())
check('Out of era items on: back in the menus', ah[2413] == ah[3313] == ah[9032] == 61)
check('nothing left in ah_sim_hidden', db.execute('SELECT COUNT(*) FROM ah_sim_hidden').fetchone()[0] == 0)

print(f'{passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
