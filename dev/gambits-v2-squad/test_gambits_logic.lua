-- Gambits 0.4.11 (2026-12-01, the owner): conditions joined by And / Or (orPrev, the ".O" wire suffix, ai.logic.OR groups,
-- share code format 3) and the condition "Dispellable buff" (DISPELLABLE). Stand-in tests, no game, no server, no Ashita.
--   luajit test_gambits_logic.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                 <server>/scripts/enum/job_ability.lua <kit>/addons-src/Gambits <work folder> <server root>
-- What does NOT run here: the C++ (the engine reads an ai.logic.OR group as before; HasDispelableEffect): checked in game on DEV.
local LUA_DIR, GAMBITS, JA_ENUM, ADDON_DIR, WORK, SERVER_ROOT = arg[1], arg[2], arg[3], arg[4], arg[5], arg[6]
assert(LUA_DIR and GAMBITS and JA_ENUM and ADDON_DIR and WORK and SERVER_ROOT,
       'usage: test_gambits_logic.lua lua-dir gambits.lua job_ability.lua addon-dir work-dir server-root')
package.path = ADDON_DIR .. '/?.lua;' .. package.path
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = io.open(p, 'rb'); if not f then return nil end local s = f:read('*a'); f:close(); return s end
local loadChunk = loadstring or load

-- ---------------------------------------------------------------- the server bits, from the server's own files
dofile(GAMBITS)
xi = rawget(_G, 'xi') or {}
for _, e in ipairs({ 'effect', 'mod', 'job', 'merit', 'skill', 'inv', 'element', 'msg_basic' }) do
    dofile(SERVER_ROOT .. '/scripts/enum/' .. e .. '.codegen.lua')
end
dofile(SERVER_ROOT .. '/scripts/enum/magic.lua')
dofile(SERVER_ROOT .. '/scripts/enum/item.lua')
dofile(JA_ENUM)
xi.effectFlag = xi.effectFlag or { DISPELABLE = 1, ERASABLE = 2, ROLL = 0x200 }
xi.mobFamily = { GOBLIN = 58 }
xi.objType = { PC = 1, TRUST = 0x20 }
xi.msg = xi.msg or {}
xi.msg.channel = { SYSTEM_3 = 121 }
xi.settings = { main = { RESTRICT_CONTENT = 1, ENABLE_COP = 1, ENABLE_ROTZ = 1, ENABLE_TOAU = 1, ENABLE_WOTG = 0 } }
SquadJobExpansionEngine = function() return 1 end
SquadRoleFilterEngine = function() return 1 end
SquadApplyWeaponSkills = function() return true end
SquadStatusTierEngine = function() return 1 end
SquadFeedbackEngine = function() return 1 end
SquadCondSubjectEngine = function() return 1 end
SquadPartyCountHp = function() return 1 end
SquadEcosystemEngine = function() return 1 end
local function corOn() SquadCorEngine = function() return 1 end end
local function corOff() SquadCorEngine = nil end
corOn()
GetAbility = function(id) return { id = id } end
GetSpell = function() return { getSpellFamily = function() return 0 end } end

package.preload['modules/custom/lua/squad_rulesets'] = function() return dofile(LUA_DIR .. '/squad_rulesets.lua') end
package.preload['modules/custom/lua/squad_ability_rules'] = function() return dofile(LUA_DIR .. '/squad_ability_rules.lua') end
package.preload['modules/custom/lua/squad_ja_jobs_data'] = function() return dofile(LUA_DIR .. '/squad_ja_jobs_data.lua') end
package.preload['modules/custom/lua/squad_rulesets_store'] = function() return dofile(LUA_DIR .. '/squad_rulesets_store.lua') end
package.preload['modules/custom/lua/squad_spell_jobs_data'] = function() return dofile(LUA_DIR .. '/squad_spell_jobs_data.lua') end
package.preload['modules/custom/lua/squad_ws'] = function() return dofile(LUA_DIR .. '/squad_ws.lua') end
package.preload['modules/custom/lua/squad_rulesets_data'] = function() return { format = 'xifo-ruleset-store', version = 1, sets = {} } end
local R = require('modules/custom/lua/squad_rulesets')

do -- xi.squad.levelsFor from squad.lua itself (the catalog asks it for a mate's levels)
    local src = assert(readAll(LUA_DIR .. '/squad.lua'))
    local a = assert(src:find('local function jobLevel%('))
    local b = assert(src:find('\nxi%.squad%.levelsFor = levelsFor', a))
    xi.squad = xi.squad or {}
    xi.squad.levelsFor = assert(loadChunk('local SUB_UNLOCK_LEVEL = ' .. src:match('local SUB_UNLOCK_LEVEL = (%d+)')
        .. '\n' .. src:sub(a, b) .. '\nreturn levelsFor', '=squad.lua levelsFor'))()
end

-- squad.lua's rule builder: ruleArg .. applyRules, as the file has them, with stand-ins for what they call
local gambits = {}
local builder
do
    local src = assert(readAll(LUA_DIR .. '/squad.lua'))
    local a = assert(src:find('local function ruleArg%('))
    local b = assert(src:find('\n%-%- Runs one part', a))
    local function cond(id, arg) return { id, type(arg) == 'string' and xi.effect[arg] or (arg or 0) } end
    local function both(x, y) if x == nil or y == nil then return nil end return { x, y } end
    local env = setmetatable({
        cond = cond, both = both, profileLevel = 75,
        spell = function(name) return xi.magic.spell[name] and { ai.r.MA, ai.s.SPECIFIC, xi.magic.spell[name] } or nil end,
        family = function(name) return { ai.r.MA, ai.s.HIGHEST, xi.magic.spellFamily[name] or 0 } end,
        addGambit = function(mob, target, condition, action, retry)
            if condition == nil or action == nil then
                return
            end

            gambits[#gambits + 1] = { target = target, condition = condition, action = action, retry = retry }
        end,
    }, { __index = _G })
    local text = src:sub(a, b) .. '\nreturn { ruleCondition = ruleCondition, ruleAction = ruleAction, applyRules = applyRules }'
    local chunk
    if setfenv then
        chunk = assert(loadChunk(text, '=squad.lua rules'))
        setfenv(chunk, env)
    else
        chunk = assert(load(text, '=squad.lua rules', 't', env))
    end
    builder = chunk()
end
squadScrollsOn = function() return false end
GetSquadUnlocks = function() return {} end

local srv = { cv = {}, lv = {}, printed = {}, party = {} }
function srv:getID() return 1 end
function srv:getCharVar(k) return self.cv[k] or 0 end
function srv:setCharVar(k, v) self.cv[k] = v end
function srv:getLocalVar(k) return self.lv[k] or 0 end
function srv:setLocalVar(k, v) self.lv[k] = v end
function srv:printToPlayer(text) self.printed[#self.printed + 1] = text end
function srv:getPartyWithTrusts() return self.party end
function srv:getMainLvl() return 75 end
function srv:getMainJob() return 1 end
function srv:hasJob() return true end
function srv:getObjType() return xi.objType.PC end
GetSquad = function() return { { slot = 1, id = 101, name = 'Ruri', mjob = 17, sjob = 0, jobs = { [17] = { level = 75 } } } } end

local G = dofile(LUA_DIR .. '/gambits_squad.lua')
local function run(line) srv.printed = {}; G.handle(srv, line); return srv.printed end
local function F(line) return G.splitPlain(line, '|') end
local function problems(rule) return table.concat(R.ruleProblems(rule), '; ') end
local function has(text, part) return text ~= nil and string.find(text, part, 1, true) ~= nil end
local function r(t) t.id, t.on = t.id or 'r1', true; return t end

SquadRoleCondEngine = function() return 1 end
SquadRoleNotEngine = function() return 1 end
SquadLogicEngine = function() return 1 end
local DATA = dofile(ADDON_DIR .. '/gambits_data.lua')
local M = dofile(ADDON_DIR .. '/squad_editor.lua')
M.init({ now = function() return 100 end, queue_command = function() end, addon_data = DATA,
         get_pref = function() return nil end, set_pref = function() end })
local S = M._S
S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64,
             caps = { live = true, subj = true, pchp = true, ecosys = true, cor1 = true, rcond = true, prmulti = true, logic1 = true } }
local function catalogFor(flags)
    local lines = run('catm 30 1' .. (flags and (' ' .. flags) or ''))
    local items, endF = {}, nil
    for _, l in ipairs(lines) do local ff = F(string.sub(l, 1, 150)); if ff[3] == 'end' then endF = ff else items[#items + 1] = ff end end
    return M.parse_catalog(items, endF)
end
local cat = catalogFor('jmfso')
local C = dofile(ADDON_DIR .. '/share_code.lua')

-- ================================================================= Dispellable buff
section('Dispellable buff (the owner, 2026-12-01)')
do
    check(ai.c.DISPELLABLE == 64, 'DISPELLABLE = 64 (gambits.lua)')
    local h = readAll(SERVER_ROOT .. '/src/map/ai/helpers/gambits_container.h') or ''
    check(h:find('DISPELLABLE        = 64', 1, true), 'gambits_container.h has the same number')
    local sc = readAll(SERVER_ROOT .. '/src/map/status_effect_container.cpp') or ''
    check(sc:find('HasEffectFlag(xi::StatusEffectFlag::Dispelable) && PStatusEffect->GetDuration() > 0s', 1, true),
        'the engine check: the Dispelable flag and a duration (Dispel\'s own filter)')
    local du = r({ target = 'TARGET', cond = { 'DISPELLABLE' }, action = { 'spell', 'DISPEL' } })
    check(problems(du) == '', 'Enemy: Dispellable buff -> Dispel is valid: ' .. problems(du))
    check(problems(r({ target = 'PARTY', conds = { { 'DISPELLABLE', nil, of = 'ENEMY' } }, action = { 'spell', 'DISPEL' } })) == '',
        '... about Its enemy too')
    check(cat.conds.DISPELLABLE ~= nil and M.SUBJECT_OF.DISPELLABLE and M.SUBJECT_OF.DISPELLABLE.subj.key == 'DISPEL'
        and M.cond_label('DISPELLABLE') == 'Has a dispellable buff', 'offered in the catalog, as the type "Dispellable buff"')
    local ex
    for _, e in ipairs(M.examples_for(cat)) do if e.key == 'dispel' then ex = e end end
    check(ex and problems(G.decodeRule(M.encode_rule(ex.rules[1]), 1)) == '', 'the Dispel example is offered and valid')
    SquadLogicEngine = nil
    check(has(problems(du), 'updated map server'), 'an older xi_map: refused')
    check(catalogFor('jmfso').conds.DISPELLABLE == nil, '... and not offered')
    SquadLogicEngine = function() return 1 end
end

-- ================================================================= And / Or
section('And / Or between conditions (the owner, 2026-12-01)')
do
    -- the server: the rule, its groups, the checks
    local rule = r({ target = 'PARTY', conds = { { 'HPP_LT', 50 }, { 'NOT_STATUS', 'REGEN' }, { 'NOT_STATUS', 'REFRESH', orPrev = true } },
                     action = { 'family', 'CURE' } })
    check(problems(rule) == '', 'HP below 50 and (missing Regen or missing Refresh) is valid: ' .. problems(rule))
    local groups = R.condGroups(R.condList(rule))
    check(#groups == 2 and #groups[1] == 1 and #groups[2] == 2, 'the groups: { HP } and { Regen, Refresh }')
    check(has(problems(r({ target = 'PARTY', conds = { { 'HPP_LT', 50, orPrev = true } }, action = { 'family', 'CURE' } })), 'first condition'),
        'the first condition cannot be "or"')
    check(has(problems(r({ target = 'PARTY', conds = { { 'OUT_OF_COMBAT' }, { 'HPP_LT', 50, orPrev = true } }, action = { 'family', 'CURE' } })),
        'Out of combat'), 'Out of combat cannot be in an "or" group')
    check(has(problems(r({ target = 'PARTY', conds = { { 'HPP_LT', 50 }, { 'MPP_LT', 50, orPrev = 1 } }, action = { 'family', 'CURE' } })),
        'orPrev is true'), 'orPrev is true or left out')
    SquadLogicEngine = nil
    check(has(problems(rule), 'updated map server'), 'an older xi_map: "or" is refused')
    SquadLogicEngine = function() return 1 end
    check(has(G.caps(), 'logic1'), 'hello caps carry logic1')

    -- squad.lua builds the engine's groups (ai.logic.OR)
    local function build(rl)
        gambits = {}
        builder.applyRules({}, { rl }, false)
        return gambits[1]
    end
    local g = build({ on = true, target = 'PARTY', conds = { { 'HPP_LT', 50 }, { 'NOT_STATUS', 'REGEN' }, { 'NOT_STATUS', 'REFRESH', orPrev = true } },
                      action = { 'family', 'CURE' } })
    local cnd = g and g.condition
    check(cnd and #cnd == 2 and cnd[1][1] == ai.c.HPP_LT and cnd[2].logic == 1 and #cnd[2].conditions == 2
        and cnd[2].conditions[1][1] == ai.c.NOT_STATUS and cnd[2].conditions[2][1] == ai.c.NOT_STATUS,
        'the engine gets { HP below 50, OR(missing Regen, missing Refresh) }')
    local g2 = build({ on = true, target = 'SELF', conds = { { 'HPP_LT', 30 }, { 'MPP_LT', 20, orPrev = true } }, action = { 'family', 'CURE' } })
    check(g2 and type(g2.condition[1]) == 'table' and g2.condition[1].logic == 1 and #g2.condition == 1,
        'a rule that is one "or" group goes in a list (a bare group would be read as no condition)')
    local g3 = build({ on = true, target = 'SELF', conds = { { 'HPP_LT', 30 }, { 'MPP_LT', 20 } }, action = { 'family', 'CURE' } })
    check(g3 and #g3.condition == 2 and g3.condition[1][1] == ai.c.HPP_LT and g3.condition[2].logic == nil,
        'without "or": exactly as before (two "and" conditions)')

    -- the wire, both ways
    local row = { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', cond2 = 'NOT_STATUS', arg2 = 'REGEN', cond3 = 'NOT_STATUS', arg3 = 'REFRESH',
                  or3 = true, kind = 'family', name = 'CURE' }
    local w = M.encode_rule(row)
    check(w and has(w, 'NOT_STATUS.O,REFRESH'), 'on the wire: NOT_STATUS.O (' .. tostring(w) .. ')')
    local back = G.decodeRule(w, 1)
    check(back and problems(back) == '' and R.condList(back)[3].orPrev == true and R.condList(back)[2].orPrev == nil,
        'the server reads it: the third condition is "or" with the second')
    local again = M.decode_rule(w)
    check(again and again.or3 == true and again.or2 == nil and M.encode_rule(again) == w, 'the editor reads it back exactly')
    local subj = { on = true, target = 'TARGET', cond = 'NOT_HAS_TOP_ENMITY', cond2 = 'IN_ROLE_MAGE', of2 = 'ENEMY_TARGET', or2 = true,
                   kind = 'ja', name = 'PROVOKE' }
    check(has(M.encode_rule(subj), 'IN_ROLE_MAGE.TO'), 'with a subject: IN_ROLE_MAGE.TO')
    check(M.decode_rule('1,PARTY,HPP_LT.O,50,,,f,CURE,,,,,,,,') == nil, 'a first condition marked "or" is not read')

    -- the editor
    check(M.rule_summary(row, cat):find('and (', 1, true) and M.rule_summary(row, cat):find(' or ', 1, true),
        'the rule list says "... and (... or ...)": ' .. M.rule_summary(row, cat))
    check(M.check_draft({ name = 'X', job = 'WHM', rules = { row } }, cat) == nil, 'the editor accepts it')
    S.server.caps.logic1 = nil
    check(has(M.check_draft({ name = 'X', job = 'WHM', rules = { row } }, cat) or '', 'server update'), 'without logic1: refused')
    S.server.caps.logic1 = true
    local rm = { on = true, target = 'SELF', cond = 'HPP_LT', arg = '30', cond2 = 'MPP_LT', arg2 = '20', or2 = true, kind = 'family', name = 'CURE' }
    M.set_condition(rm, 1, nil, cat)
    check(rm.cond == 'MPP_LT' and rm.or1 == nil and rm.or2 == nil and rm.cond2 == nil, 'removing the first row: the next one moves up, not "or"')
    local ooc = { on = true, target = 'PARTY', cond = 'OUT_OF_COMBAT', cond2 = 'HPP_LT', arg2 = '50', or2 = true, kind = 'family', name = 'CURE' }
    check(has(M.check_draft({ name = 'X', job = 'WHM', rules = { ooc } }, cat) or '', 'Out of combat'), 'the editor refuses "or" next to Out of combat')

    -- share codes
    local code = C.encode({ job = 'WHM', name = 'Or test', rules = { row } })
    check(code and code:sub(1, 3) == 'GS3', 'a code with "or" is format 3: ' .. tostring(code and code:sub(1, 3)))
    local dec = code and C.decode(code)
    check(dec and dec.rules[1].or3 == true and dec.rules[1].or2 == nil and M.encode_rule(dec.rules[1]) == w, '... and reads back exactly')
    local plain = C.encode({ job = 'WHM', name = 'Plain', rules = { { on = true, target = 'PARTY', cond = 'HPP_LT', arg = '50', kind = 'family', name = 'CURE' } } })
    check(plain and plain:sub(1, 3) == 'GS1', 'a code without it stays format 1')
    local et = C.encode({ job = 'PLD', name = 'Prov', rules = { { on = true, target = 'TARGET', cond = 'NOT_HAS_TOP_ENMITY', cond2 = 'IN_ROLE_MAGE',
        of2 = 'ENEMY_TARGET', kind = 'ja', name = 'PROVOKE' } } })
    local etBack = et and C.decode(et)
    check(et and et:sub(1, 3) == 'GS3' and etBack and etBack.rules[1].of2 == 'ENEMY_TARGET', 'Its enemy\'s target now travels in share codes (format 3)')

    -- the engine: an "or" group is added once
    local lb = readAll(SERVER_ROOT .. '/src/map/lua/lua_base_entity.cpp') or ''
    local body = lb:match('auto extractPredicates = %[%]%(const sol::table& conditionsTable%)(.-)auto extractReactions') or ''
    local _, n = body:gsub('predicateGroups%.emplace_back%(logic, wrappedPredicates%)', '')
    check(n == 1, 'addGambit adds a wrapped group once (it was twice): ' .. n)
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
