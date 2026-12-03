-- Squad range steps (2026-11-30): !squad range melee | close | near | mid | long | far | auto (squad.lua SQUAD_RANGE_SPEC) and the
-- Squads menu's Range list (servermenu 1.44, cap range7). The stored numbers 1-3 keep their meaning. Reads the files only.
--   lua test_squad_ranges.lua <server>/modules/custom/lua/squad.lua [path to servermenu.lua]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local SQUAD = assert(arg[1], 'usage: test_squad_ranges.lua <squad.lua> [servermenu.lua]')
local MENU = arg[2] or (HERE .. '/../../addons-src/servermenu/servermenu.lua')
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end
local loadChunk = loadstring or load

section('squad.lua: the range table')
local sq = readAll(SQUAD)
local specSrc = sq:match('\n(SQUAD_RANGE_SPEC = %b{})')
check(specSrc ~= nil, 'SQUAD_RANGE_SPEC is a global table in squad.lua')
local spec = specSrc and assert(loadChunk(specSrc .. '\nreturn SQUAD_RANGE_SPEC'))() or { byName = {}, name = {}, yalms = {}, text = {} }
local want = { auto = { 0, nil }, melee = { 1, 0 }, mid = { 2, 15 }, far = { 3, 20 }, close = { 4, 6 }, near = { 5, 10 }, long = { 6, 18 } }
for name, w in pairs(want) do
    check(spec.byName[name] == w[1], string.format('%s is stored as %d', name, w[1]))
    check(spec.yalms[w[1]] == w[2], string.format('%s stands %s yalms out', name, tostring(w[2])))
    check(spec.name[w[1]] == name and type(spec.text[w[1]]) == 'string', name .. ' has its name and a line')
end
check(spec.byName.mid == 2 and spec.byName.far == 3 and spec.byName.melee == 1, 'the old numbers keep their meaning (saved settings stay)')

section('squad.lua: the command, the distance, ranged attacks and the cap')
check(sq:find("local choice = SQUAD_RANGE_SPEC.byName[string.lower(arg2 or '')]", 1, true), '!squad range reads the table')
check(sq:find('local rangeYalms = SQUAD_RANGE_SPEC.yalms[rangeChoice]', 1, true)
    and sq:find('mob:setMobMod(xi.mobMod.TRUST_DISTANCE, rangeYalms == 0 and xi.trust.movementType.MELEE or rangeYalms)', 1, true),
    'the mate stands at the table\'s distance')
check(sq:find('if rangeYalms ~= nil and rangeYalms > 0 and customSet == nil', 1, true), 'every range but melee shoots with a bow or gun (as mid and far did)')
check(sq:find(',restpose,idlefun,range7', 1, true), 'the panel caps say range7')
check(not sq:find('{ xi.trust.movementType.MELEE, 15, 20 })[rangeChoice]', 1, true), 'the old three-step list is gone')

section('servermenu 1.44: the Range list')
local sm = readAll(MENU)
check(sm:find("addon.version = '1.52';", 1, true), 'version 1.52 (1.44 brought the Range list)')
check(sm:find("X.RANGES7     = { 'auto', 'melee', 'close', 'near', 'mid', 'long', 'far' };", 1, true), 'seven steps, by distance')
check(sm:find('function X.rangeList() return (X.caps and X.caps.range7) and X.RANGES7 or RANGES; end', 1, true),
    'the new steps only with the server\'s cap range7 (an older server knows four)')
check(sm:find("X.RANGE_VALUE = { auto = 0, melee = 1, mid = 2, far = 3, close = 4, near = 5, long = 6 };", 1, true),
    'the menu stores the server\'s numbers')
check(sm:find("combo('range' .. mate.slot, X.RANGE_NAME[opt.range or 0] or 'auto', X.rangeList(), 120, RANGE_HELP)", 1, true),
    'the card\'s Range combo shows the stored step')
for _, n in ipairs({ 'close', 'near', 'long' }) do
    check(sm:find('\n    ' .. n .. ' +=', 1) ~= nil, n .. ' has a tooltip')
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
