-- Tests for the Gear view's list (servermenu 1.46, 2026-12-01): the search over names AND stats, the sort choices and the
-- one-line stats. The three helpers (X.statsLine, X.statValue, X.gearRows) are read out of servermenu.lua and run on their
-- own; the drawing is checked in game. Also: the server lists up to 150 pieces per slot (squad.lua).
--   luajit test_servermenu_gear.lua [servermenu.lua] [server squad.lua]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local MENU = arg[1] or (HERE .. '/../../addons-src/servermenu/servermenu.lua')
local SQUAD = arg[2]
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end
local loadChunk = loadstring or load

local src = readAll(MENU)
local function grab(name)
    local a = assert(src:find('\nfunction ' .. name .. '%('), 'missing ' .. name)
    local b = assert(src:find('\nend\n', a, true), 'no end for ' .. name)
    return src:sub(a + 1, b + 4)
end

X = {}
local chunk = assert(loadChunk(grab('X.statsLine') .. grab('X.statAt') .. grab('X.readableText') .. grab('X.statsFirst') .. grab('X.statValue') .. grab('X.gearRows'), '=gear helpers'))
chunk()
X.ELEMENT_SYMBOLS = assert(loadChunk('return ' .. src:match('X%.ELEMENT_SYMBOLS = (%b{})')))()

section('1.49: Level is highest level first, whatever the server\'s order')
local given = X.gearRows({ { id = 1, level = 10, name = 'Ryl.Ftm. Bandana' }, { id = 2, level = 70, name = 'Cactuar Ribbon' },
    { id = 3, level = 70, name = "Maat's Cap" }, { id = 4, level = 39, name = 'Dobson Bandana' } }, '', 'level',
    function(item) return item.name, '' end)
check(given[1].item.id == 2 and given[2].item.id == 3 and given[3].item.id == 4 and given[4].item.id == 1,
    'a given Lv10 piece the server sent first goes below Lv70 and Lv39; same level: by name')
check(src:find("addon.version = '1.52';", 1, true) ~= nil, 'servermenu 1.52')

section('1.48: a stat where a word starts; element symbols as names')
check(X.statAt('magic def:35 hp+22', 'agi') == nil, '"agi" is not found inside "Magic"')
check(X.statAt('agi+3 dex+3', 'agi') == 1 and X.statAt('def:23 "agi"+2', 'agi') ~= nil, '"agi" at a word start (also after a quote)')
check(X.statValue('Magic DEF:35 HP+22', 'agi') == nil and X.statValue('Magic DEF:35 AGI+4', 'agi') == 4, 'the sort value skips "Magic" too')
local rowsAgi = X.gearRows({ { id = 1, level = 73, name = 'Blood Mask' }, { id = 2, level = 70, name = 'Maats Cap' } }, 'agi', 'stat',
    function(item) return item.name, item.id == 1 and 'Magic DEF:35 HP+22' or 'AGI+7 STR+7' end)
check(#rowsAgi == 1 and rowsAgi[1].item.id == 2, 'search "agi": Blood Mask (Magic DEF) is not listed')
check(X.statsFirst('Magic DEF:35 AGI+4', 'agi') == 'AGI+4 Magic DEF:35', 'statsFirst moves AGI, not Magic')
check(X.readableText('DEF:2 \239\031+4 \239\032+4') == 'DEF:2 Fire+4 Ice+4', 'element symbols become Fire / Ice')
check(X.readableText('\239\037+5 \239\038+5') == 'Light+5 Dark+5', 'Light / Dark')
check(X.readableText('plain') == 'plain' and X.readableText(nil) == nil, 'other text is left alone')
check(src:find('lines[#lines + 1] = X.readableText(tostring(desc))', 1, true) ~= nil, 'the item text is made readable where it is read')

section('the version and the server limit')
check(src:find("addon.version = '1.52';", 1, true) ~= nil, 'servermenu 1.52 (1.49 brought the level sort)')
-- (1.47) the stats column: the width left after SameLine is used as it is (not minus the column's x again: "DEF:23...")
check(src:find("dimText(fit(shown ~= '' and shown or '-', math.max(px(60), contentWidth() - px(8))));", 1, true) ~= nil
    and not src:find('contentWidth() - statX', 1, true), 'the stats column gets the whole width left of the row')
check(src:find("'name or stat: str, haste, acc...'", 1, true) ~= nil and src:find("combo('gearsort'", 1, true) ~= nil,
    'a Search bar with a hint, and a Sort choice')
if SQUAD then
    local sq = readAll(SQUAD)
    check(sq:find('SQUAD_CAMPX.GEAR_LIST_MAX = 150', 1, true) and not sq:find('math.min(#found, 40)', 1, true),
        'the server lists up to 150 pieces per slot (was 40)')
end

section('one line of stats')
check(X.statsLine('Ryl.Ftm. Bandana\nLv10\nDEF:3 HP+5', 1, 'x') == 'DEF:3 HP+5', 'the name and level lines are left out')
check(X.statsLine('Hat\nDEF:5\nHaste+1%', 1, 'x') == 'DEF:5 Haste+1%', 'a description over two lines becomes one')
check(X.statsLine(nil) == '' and X.statsLine('') == '', 'no stats: empty')

section('the searched stat\'s number')
check(X.statValue('DEF:3 STR+2 DEX+1', 'str') == 2, 'str in "STR+2" is 2')
check(X.statValue('DEF:12 HP+15', 'def') == 12, 'def in "DEF:12" is 12')
check(X.statValue('Haste+2%', 'haste') == 2, 'haste in "Haste+2%" is 2')
check(X.statValue('AGI-3', 'agi') == -3, 'a minus stays a minus')
check(X.statValue('DEF:3', 'str') == nil, 'a stat the piece does not have: nil')

section('the searched stat first (1.47)')
check(X.statsFirst('DEF:23 HP+10 STR+7', 'str') == 'STR+7 DEF:23 HP+10', '"str": STR+7 moves to the front')
check(X.statsFirst('DEF:23 HP+10 STR+7', '') == 'DEF:23 HP+10 STR+7', 'no search: as it is')
check(X.statsFirst('DEF:3 HP+5', 'bandana') == 'DEF:3 HP+5', 'a name search: as it is')
check(X.statsFirst('DEF:5 Haste+1% STR+2 Accuracy+3', 'acc') == 'Accuracy+3 DEF:5 Haste+1% STR+2', '"acc": Accuracy first')

section('the rows: search, sort')
local items = {
    { id = 1, level = 10, name = 'Ryl.Ftm. Bandana' },
    { id = 2, level = 7, name = 'Leather Bandana' },
    { id = 3, level = 6, name = "Traveler's Hat" },
    { id = 4, level = 5, name = 'Bone Hairpin' },
}
local STATS = { [1] = 'DEF:3 HP+5', [2] = 'DEF:2 STR+1', [3] = 'DEF:2 STR+3', [4] = 'DEF:1 MP+5' }
local function labelOf(item) return item.name, STATS[item.id] end
local all = X.gearRows(items, '', 'level', labelOf)
check(#all == 4 and all[1].item.id == 1 and all[4].item.id == 4, 'no search, by level: all four in the server\'s order')
local band = X.gearRows(items, 'bandana', 'level', labelOf)
check(#band == 2 and band[1].item.id == 1 and band[2].item.id == 2, 'search "bandana": the two bandanas')
local str = X.gearRows(items, 'str', 'level', labelOf)
check(#str == 2 and str[1].item.id == 2, 'search "str" (a stat): the two pieces with STR, by level')
local strBest = X.gearRows(items, 'str', 'stat', labelOf)
check(#strBest == 2 and strBest[1].item.id == 3 and strBest[1].value == 3, 'sort by the searched stat: STR+3 first')
local byName = X.gearRows(items, '', 'name', labelOf)
check(byName[1].item.id == 4 and byName[4].item.id == 3, 'by name: Bone Hairpin first, Traveler\'s Hat last')
check(#X.gearRows(items, 'zzz', 'level', labelOf) == 0, 'a search that matches nothing: no rows')
local same = X.gearRows(items, '', 'stat', labelOf)
check(same[1].item.id == 1, 'sort by stat without a search: the server\'s order')

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
