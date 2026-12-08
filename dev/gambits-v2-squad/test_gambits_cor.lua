-- Squad Corsair Gambits (2026-11-30): the roll conditions ROLL_BELOW / ROLL_BELOW_LUCKY / ROLL_UNLUCKY (Double-Up to a number you
-- choose), rolls for party roles as a Bard's songs (SQUAD_ROLL_ROLES, xi.squad.rollRecipient), and corsair.lua's squad branch
-- (the owner's merits, free Quick Draw cards). Stand-in tests, no game, no server, no Ashita.
--   luajit test_gambits_cor.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                               <server>/scripts/enum/job_ability.lua <kit>/addons-src/Gambits <work folder> <server root>
-- What does NOT run here: the C++ (the conditions themselves: squad_roll_pick_tests.cpp; the ability checks for a squad Corsair,
-- the roll filter, Wild Card and Random Deal for squad mates): checked in game on DEV.
local LUA_DIR, GAMBITS, JA_ENUM, ADDON_DIR, WORK, SERVER_ROOT = arg[1], arg[2], arg[3], arg[4], arg[5], arg[6]
assert(LUA_DIR and GAMBITS and JA_ENUM and ADDON_DIR and WORK and SERVER_ROOT,
       'usage: test_gambits_cor.lua lua-dir gambits.lua job_ability.lua addon-dir work-dir server-root')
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

-- ================================================================= the engine's numbers
section('gambits.lua: the roll conditions (as gambits_container.h)')
check(ai.c.ROLL_BELOW == 51 and ai.c.ROLL_BELOW_LUCKY == 52 and ai.c.ROLL_UNLUCKY == 53, 'ROLL_BELOW 51, ROLL_BELOW_LUCKY 52, ROLL_UNLUCKY 53')
do
    local h = readAll(SERVER_ROOT .. '/src/map/ai/helpers/gambits_container.h') or ''
    check(h:find('ROLL_BELOW         = 51', 1, true) and h:find('ROLL_BELOW_LUCKY   = 52', 1, true) and h:find('ROLL_UNLUCKY       = 53', 1, true),
        'gambits_container.h has the same numbers')
    check(xi.ja.DOUBLE_UP == 123, 'Double-Up is job ability 123 (squad_jobs.lua J.DOUBLE_UP)')
end

-- ================================================================= the Rule Set checks
section('squad_rulesets.lua: Roll below N / lucky / unlucky')
do
    local du = r({ target = 'SELF', cond = { 'ROLL_BELOW', 9 }, action = { 'ja', 'DOUBLE_UP' } })
    check(problems(du) == '', 'Self: Roll below 9 -> Double-Up is valid: ' .. problems(du))
    check(problems(r({ target = 'SELF', cond = { 'ROLL_BELOW', 11 }, action = { 'ja', 'DOUBLE_UP' } })) == '', '... below 11 too')
    check(has(problems(r({ target = 'SELF', cond = { 'ROLL_BELOW', 1 }, action = { 'ja', 'DOUBLE_UP' } })), '2-11'), 'below 1 is refused (2-11)')
    check(has(problems(r({ target = 'SELF', cond = { 'ROLL_BELOW', 12 }, action = { 'ja', 'DOUBLE_UP' } })), '2-11'), 'below 12 is refused')
    check(problems(r({ target = 'SELF', cond = { 'ROLL_BELOW_LUCKY' }, action = { 'ja', 'DOUBLE_UP' } })) == '', 'below its lucky number is valid')
    check(problems(r({ target = 'SELF', cond = { 'ROLL_UNLUCKY' }, action = { 'ja', 'DOUBLE_UP' } })) == '', 'unlucky is valid')
    check(has(problems(r({ target = 'SELF', cond = { 'ROLL_UNLUCKY', 3 }, action = { 'ja', 'DOUBLE_UP' } })), 'takes no value'),
        'unlucky takes no value')
    check(problems(r({ target = 'MASTER', conds = { { 'ROLL_BELOW', 7, of = 'SELF' } }, action = { 'ja', 'DOUBLE_UP' } })) == '',
        'the roll condition may be about Self while the rule\'s target is someone else')
    corOff()
    check(has(problems(du), 'updated map server'), 'an older xi_map: the roll conditions are refused')
    corOn()
end

-- ================================================================= squad.lua builds them
section('squad.lua: the rule reaches the engine')
do
    local function build(rule)
        gambits = {}
        builder.applyRules({}, { rule }, false)
        return gambits[1]
    end

    local g = build({ on = true, target = 'SELF', cond = { 'ROLL_BELOW', 9 }, action = { 'ja', 'DOUBLE_UP' } })
    check(g and g.condition[1] == 51 and g.condition[2] == 9 and g.action[1] == ai.r.JA and g.action[3] == 123,
        'Roll below 9 -> Double-Up: condition 51, argument 9, job ability 123')
    local l = build({ on = true, target = 'SELF', cond = { 'ROLL_BELOW_LUCKY' }, action = { 'ja', 'DOUBLE_UP' } })
    check(l and l.condition[1] == 52 and l.condition[2] == 0, 'below its lucky number: condition 52, no argument')
    local u = build({ on = true, target = 'SELF', cond = { 'ROLL_UNLUCKY' }, action = { 'ja', 'DOUBLE_UP' } })
    check(u and u.condition[1] == 53, 'unlucky: condition 53')
end

-- ================================================================= the catalog
section('!gsq catm: the roll conditions are offered with the map server')
do
    local function cEntries(lines)
        local out = {}
        for _, l in ipairs(lines) do
            local ff = F(l)
            if ff[3] == 'cat' and ff[5] == 'c' then for e in (ff[6] .. ','):gmatch('([^,]+),') do out[e] = true end end
        end
        return out
    end

    local o = cEntries(run('catm 2 1 jmfso'))
    check(o['ROLL_BELOW:r:2:11'] and o['ROLL_BELOW_LUCKY:n'] and o['ROLL_UNLUCKY:n'], 'catm "jmfso" offers ROLL_BELOW (2-11), lucky, unlucky')
    local old = cEntries(run('catm 3 1 jm'))
    check(not old['ROLL_BELOW:r:2:11'] and not old['ROLL_UNLUCKY:n'], 'an older editor (catm "jm"): not offered')
    corOff()
    local off = cEntries(run('catm 4 1 jmfso'))
    check(not off['ROLL_BELOW:r:2:11'] and not off['ROLL_BELOW_LUCKY:n'], 'an older xi_map: not offered')
    corOn()
end

-- ================================================================= rolls for party roles (squad_jobs.lua)
section('squad_jobs.lua: a roll for party roles reaches only them, as a Bard\'s songs')
local J = dofile(LUA_DIR .. '/squad_jobs.lua')
do
    local function entity(id, job, role)
        local e = { id = id, job = job, lv = { SQUAD_ROLE = role or 0 }, effects = {} }
        function e:getID() return self.id end
        function e:getMainJob() return self.job end
        function e:getLocalVar(k) return self.lv[k] or 0 end
        function e:setLocalVar(k, v) self.lv[k] = v end
        function e:getStatusEffect(eff) return self.effects[eff] end
        return e
    end

    local cor = entity(500, 17)
    local war, blm, pld = entity(501, 1), entity(502, 4), entity(503, 7)
    local blmAsMelee = entity(504, 4, J.ROLE.melee)

    J.analyse(cor, {
        { on = true, target = 'MELEE', cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } },
        { on = true, target = 'CASTER', cond = { 'NOT_STATUS', 'WARLOCKS_ROLL' }, action = { 'ja', 'WARLOCKS_ROLL' } },
        { on = true, target = 'SELF', cond = { 'NOT_STATUS', 'CORSAIRS_ROLL' }, action = { 'ja', 'CORSAIRS_ROLL' } },
        { on = true, target = 'SELF', cond = { 'ROLL_BELOW', 9 }, action = { 'ja', 'DOUBLE_UP' } },
    })
    check(cor.lv.SQUAD_ROLL_ROLES == 1, 'roll rules for Melee / Mage set SQUAD_ROLL_ROLES')
    check(cor.lv.SQUAD_SONG_ROLES == 0, '... and not the songs\' flag')
    local chaos, warlock, corsair = xi.ja.CHAOS_ROLL, xi.ja.WARLOCKS_ROLL, xi.ja.CORSAIRS_ROLL
    check(J.rollRecipient(cor, war, chaos) and not J.rollRecipient(cor, pld, chaos), 'Chaos Roll -> Melee: the Warrior gets it; the Paladin is Tank by job (2026-12-01)')
    check(not J.rollRecipient(cor, blm, chaos), '... the Black Mage does not')
    check(J.rollRecipient(cor, blmAsMelee, chaos), '... a Black Mage set to the melee party role does')
    check(J.rollRecipient(cor, blm, warlock) and not J.rollRecipient(cor, war, warlock), 'Warlock\'s Roll -> Mage: the Black Mage only')
    check(J.rollRecipient(cor, war, corsair) and J.rollRecipient(cor, blm, corsair), 'Corsair\'s Roll for Self: everyone, as always')
    check(J.rollRecipient(cor, blm, xi.ja.FIGHTERS_ROLL), 'a roll no rule names: everyone')

    cor.effects[xi.effect.DOUBLE_UP_CHANCE] = { getSourceTypeParam = function() return chaos end }
    check(J.rollRecipient(cor, war, xi.ja.DOUBLE_UP) and not J.rollRecipient(cor, blm, xi.ja.DOUBLE_UP),
        'Double-Up on Chaos Roll: the same members as Chaos Roll')
    cor.effects[xi.effect.DOUBLE_UP_CHANCE] = nil
    check(J.rollRecipient(cor, blm, xi.ja.DOUBLE_UP), 'Double-Up without a chance: nobody is held back (the check refuses it anyway)')
    check(xi.squad.rollRecipient(cor, blm, chaos) == false and xi.squad.rollRecipient(nil, blm, chaos) == true,
        'xi.squad.rollRecipient: the same, and an error never takes a roll away')

    local mixed = entity(510, 17)
    J.analyse(mixed, {
        { on = true, target = 'MELEE', cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } },
        { on = true, target = 'PARTY', cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } },
    })
    check(J.rollRecipient(mixed, blm, chaos), 'Chaos Roll for Melee and for Party: everyone (a roll is never taken away by a split)')

    local filt = entity(520, 17)
    J.analyse(filt, { { on = true, target = 'MELEE', exclude = { 'TANK' }, cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } } })
    check(J.rollRecipient(filt, war, chaos) and not J.rollRecipient(filt, pld, chaos), 'Melee without Tank: the Warrior, not the Paladin')

    local plain = entity(530, 17)
    J.analyse(plain, { { on = true, target = 'SELF', cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } } })
    check(plain.lv.SQUAD_ROLL_ROLES == 0 and J.rollRecipient(plain, blm, chaos), 'only Self roll rules: no filter')

    corOff()
    local older = entity(540, 17)
    J.analyse(older, { { on = true, target = 'MELEE', cond = { 'NOT_STATUS', 'CHAOS_ROLL' }, action = { 'ja', 'CHAOS_ROLL' } } })
    check(older.lv.SQUAD_ROLL_ROLES == 0, 'an older xi_map: no roll filter is asked for')
    corOn()

    J.analyse(cor, nil)
    check(cor.lv.SQUAD_ROLL_ROLES == 0 and J.rollRecipient(cor, blm, chaos), 'no Rule Set any more: the filter is gone')
    check(J.rollId('CHAOS_ROLL') == chaos and J.rollId('PHANTOM_ROLL') == nil and J.rollId('DOUBLE_UP') == nil, 'rollId: rolls only')
end

-- ================================================================= corsair.lua for a squad Corsair
section('corsair.lua: a squad Corsair uses its owner\'s merits, and its Quick Draw cards are free')
do
    xi.slot = xi.slot or { MAIN = 0, SUB = 1, RANGED = 2, AMMO = 3 }
    utils = utils or { clamp = function(v, lo, hi) return math.max(lo, math.min(hi, v)) end }
    package.preload['scripts/globals/spells/damage_spell'] = function() return true end
    xi.job_utils = nil
    dofile(SERVER_ROOT .. '/scripts/globals/job_utils/corsair.lua')
    local C = xi.job_utils.corsair

    local owner = { merits = { [xi.merit.SNAKE_EYE] = 15 } }
    function owner:getObjType() return xi.objType.PC end
    function owner:getMerit(m) return self.merits[m] or 0 end

    local function corsair(isSquad, hasCards)
        local e = { added = {}, deleted = 0 }
        function e:getObjType() return isSquad and xi.objType.TRUST or xi.objType.PC end
        function e:getLocalVar(k) return (k == 'SQUAD_ID' and isSquad) and 7 or 0 end
        function e:getMaster() return owner end
        -- (squad ability checks) getMerit answers for a squad mate itself (the C++ binding: the owner's upgrades for the mate's job)
        function e:getMerit(m) if isSquad then return owner:getMerit(m) end return 4 end
        function e:getWeaponSkillType() return xi.skill.MARKSMANSHIP end
        function e:hasItem() return hasCards end
        function e:addStatusEffect(id, p) self.added[#self.added + 1] = { id = id, p = p } end
        return e
    end

    local fireShot = { getID = function() return xi.ja.FIRE_SHOT end }
    check(C.checkQuickDraw(corsair(true, false), fireShot) == 0, 'a squad Corsair with a gun and no cards: Quick Draw may go')
    check(C.checkQuickDraw(corsair(false, false), fireShot) == xi.msg.basic.CANNOT_PERFORM, 'a player without cards: refused, as before')
    check(C.checkQuickDraw(corsair(false, true), fireShot) == 0, 'a player with cards: fine, as before')

    local mate = corsair(true, false)
    C.useSnakeEye(mate, nil)
    check(mate.added[1] and mate.added[1].p.power == 5, 'Snake Eye of a squad Corsair: its owner\'s merit (15 - 10 = 5)')
    local player = corsair(false, false)
    C.useSnakeEye(player, nil)
    check(player.added[1] and player.added[1].p.power == -6, 'a player: its own merit, as before (4 - 10)')

    local src = readAll(SERVER_ROOT .. '/scripts/globals/job_utils/corsair.lua') or ''
    check(src:find('if not isSquadMate(actor) and not actor:delItem(data.cardAmmo, 1) then', 1, true), 'no card is taken from a squad Corsair')
    check(select(2, src:gsub(':getMerit%(', '')) == 1, 'every merit goes through meritOf (the only getMerit call is inside it)')
    local lb = readAll(SERVER_ROOT .. '/src/map/lua/lua_base_entity.cpp') or ''
    local gm = lb:match('auto CLuaBaseEntity::getMerit%(uint16 merit%) %-> int32(.-)\n}\n') or ''
    check(gm:find('IsSquadMate(m_PBaseEntity)', 1, true) and gm:find('GetMeritValueFor(static_cast<xi::Merit>(merit), PMate)', 1, true),
        'getMerit (C++): a squad mate gets its owner\'s merits for its own job and level')
end

-- ================================================================= the editor
section('editor 0.4.5: Phantom Roll below / lucky / unlucky')
local M = dofile(ADDON_DIR .. '/squad_editor.lua')
M.init({ now = function() return 100 end, queue_command = function() end })
local S = M._S
local function catalogFor(flags)
    local lines = run('catm 30 1' .. (flags and (' ' .. flags) or ''))
    local items, endF = {}, nil
    for _, l in ipairs(lines) do local ff = F(string.sub(l, 1, 150)); if ff[3] == 'end' then endF = ff else items[#items + 1] = ff end end
    return M.parse_catalog(items, endF)
end
do
    S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64, caps = { live = true, subj = true, pchp = true, ecosys = true } }
    local cat = catalogFor('jmfso')
    check(cat ~= nil and cat.conds.ROLL_BELOW ~= nil and cat.conds.ROLL_BELOW.kind == 'r' and cat.conds.ROLL_UNLUCKY ~= nil,
        'the catalog parses with the roll conditions')

    local function offers(job)
        S.draft = { job = job, rules = {} }
        for _, subj in ipairs(M.subjects_for(1, 'SELF', cat, false, nil)) do
            if subj.key == 'ROLL' then return true end
        end
        return false
    end
    check(offers('COR'), 'a Corsair Rule Set offers "Phantom Roll"')
    check(not offers('WAR'), 'a Warrior Rule Set does not')

    local row = { on = true, target = 'SELF', cond = 'ROLL_BELOW', arg = '9', kind = 'ja', name = 'DOUBLE_UP' }
    local w = M.encode_rule(row)
    check(w == '1,SELF,ROLL_BELOW,9,,,j,DOUBLE_UP,', 'Roll below 9 -> Double-Up on the wire: ' .. tostring(w))
    check(problems(G.decodeRule(w, 1)) == '', 'the server accepts it')
    check(M.check_draft({ name = 'X', job = 'COR', rules = { row } }, cat) == nil, 'the editor accepts it')

    M.set_condition(row, 1, 'ROLL_BELOW_LUCKY', cat)
    check(row.cond == 'ROLL_BELOW_LUCKY' and row.arg == nil, 'switching to "below its lucky number" drops the number')
    check(problems(G.decodeRule(M.encode_rule(row), 1)) == '', '... and the server accepts it')
    M.set_condition(row, 1, 'ROLL_BELOW', cat)
    check(row.arg == '9', 'back to "below": the default 9')
    M.set_condition(row, 1, 'ROLL_UNLUCKY', cat)
    check(row.arg == nil and M.cond_label('ROLL_UNLUCKY') == 'Roll is its unlucky number', 'unlucky: no number, its label')

    local hpRow = { on = true, target = 'SELF', cond = 'HPP_LT', arg = '40', kind = 'ja', name = 'DOUBLE_UP' }
    M.set_condition(hpRow, 1, 'HPP_GTE', cat)
    check(hpRow.arg == '40', 'other subjects keep their value when the comparison changes (HP below -> at least)')
    check(has(M.SUBJECT_HELP.ROLL, 'stop on'), 'the Phantom Roll tooltip says you choose the number to stop on')

    -- Basic Corsair: the Double-Up version with the server's cap cor1, the old one without
    check(has(G.caps(), 'cor1'), 'hello caps carry cor1 with the map server')
    corOff()
    check(not has(G.caps(), 'cor1'), '... not without it')
    corOn()
    S.server.caps.cor1 = true
    local list = M.templates_for('COR')
    check(#list == 1 and list[1].name == 'Basic Corsair' and list[1].rules[1].name == 'DOUBLE_UP', 'cap cor1: one Basic Corsair, Double-Up first')
    S.draft = nil
    -- (r65) the Starter menu offers Stock Corsair now (test_gambits_jobexp.lua); this checks the Basic Corsair template
    local realStartersFor = M.starters_for
    M.starters_for = M.templates_for
    local d, why = M.new_from_template('COR', 1, cat)
    M.starters_for = realStartersFor
    check(d and #d.rules == #list[1].rules, 'it fills a draft with every rule: ' .. tostring(why))
    check(d and M.check_draft(d, cat) == nil, 'the editor accepts it: ' .. tostring(d and M.check_draft(d, cat)))
    for i, rule in ipairs(list[1].rules) do
        local back = G.decodeRule(M.encode_rule(rule), i)
        check(back and problems(back) == '', string.format('Basic Corsair rule %d: the server accepts it %s', i, back and problems(back) or 'not decoded'))
    end
    check(list[1].rules[3].target == 'MELEE' and list[1].rules[3].name == 'CHAOS_ROLL', 'Chaos Roll for the melee members')
    S.server.caps.cor1 = nil
    local old = M.templates_for('COR')
    check(#old == 1 and old[1].rules[1].name == 'CHAOS_ROLL', 'without cor1: the old Basic Corsair (no Double-Up)')
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
