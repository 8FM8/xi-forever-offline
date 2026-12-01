-- Gambits 0.4.6 / servermenu 1.45 (2026-12-01): All status effects with search and everyday names (Discord Jaymz), another
-- job's Rule Sets read-only, and source checks for the server batch (ranged slots, weapon-granted weapon skills, the camp's
-- puller: dropped pull, opener, focus). Stand-in tests, no game, no server, no Ashita. The same set-up as test_gambits_cor.lua.
--   luajit test_gambits_browse_effects.lua <server>/modules/custom/lua <server>/scripts/globals/gambits.lua
--                                          <server>/scripts/enum/job_ability.lua <kit>/addons-src/Gambits <work folder> <server root>
local LUA_DIR, GAMBITS, JA_ENUM, ADDON_DIR, WORK, SERVER_ROOT = arg[1], arg[2], arg[3], arg[4], arg[5], arg[6]
assert(LUA_DIR and GAMBITS and JA_ENUM and ADDON_DIR and WORK and SERVER_ROOT,
       'usage: test_gambits_browse_effects.lua lua-dir gambits.lua job_ability.lua addon-dir work-dir server-root')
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
package.preload['modules/custom/lua/squad_rulesets_data'] = function() return { format = 'xifo-ruleset-store', version = 1, sets = {
    { format = 'xifo-ruleset', version = 1, num = 1, id = 'custom.war.pulls', name = 'WAR pulls', job = 'WAR', readonly = false,
      rules = { { id = 'r1', on = true, target = 'TARGET', cond = { 'NOT_HAS_TOP_ENMITY' }, action = { 'ja', 'PROVOKE' } },
                { id = 'r2', on = false, target = 'SELF', cond = { 'HPP_LT', 50 }, action = { 'ja', 'BERSERK' } } } } } } end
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
local DATA = dofile(ADDON_DIR .. '/gambits_data.lua')
local M = dofile(ADDON_DIR .. '/squad_editor.lua')
local sent, sentLog, clock = {}, {}, 100
M.init({ now = function() return clock end, queue_command = function(l) sent[#sent + 1] = l end, addon_data = DATA,
         get_pref = function() return nil end, set_pref = function() end })
local S = M._S
S.server = { version = 12, maxRules = 32, maxLine = 120, maxChunks = 64,
             caps = { live = true, subj = true, pchp = true, ecosys = true, cor1 = true, rcond = true } }

local function serve(rounds)
    for _ = 1, rounds or 60 do
        clock = clock + 0.3
        M.tick()
        local pending = sent
        sent = {}
        for _, l in ipairs(pending) do
            sentLog[#sentLog + 1] = l
            local body = l:match('^/say !gsq (.*)$')
            if body then
                M.text_in('Tester : !gsq ' .. body, 'Tester : !gsq ' .. body)
                srv.printed = {}
                G.handle(srv, body)
                for _, ans in ipairs(srv.printed) do M.text_in(ans, ans) end
            end
        end

        if not M.busy() and #sent == 0 then
            break
        end
    end
end

-- ================================================================= R8: every status effect, everyday names
section('editor 0.4.6-0.4.8: All effects, search, everyday names (Discord Jaymz)')
do
    local function has(list, name) for _, v in ipairs(list) do if v == name then return true end end return false end
    local all = M.all_effects('')
    local n = 0
    for _ in pairs(DATA.effects) do n = n + 1 end
    local late = 0
    for name in pairs(DATA.effects) do if M.late_effect(name) then late = late + 1 end end
    check(#all == n - late and n > 600 and late > 20, string.format('All effects: every effect but the late ones (%d of %d, %d left out)', #all, n, late))
    check(not has(all, 'ABYSSEA_AGI') and not has(all, 'GEO_HASTE') and has(all, 'PROTECT'), '... no Abyssea or Geomancer effects, Protect stays')
    check(not M.search_ready('') and not M.search_ready('u') and M.search_ready('ut'), 'the other effects appear from 2 letters of search')
    check(M.effect_matches('COPY_IMAGE', 'Utsu') and not M.effect_matches('RERAISE', 'Utsu') and M.effect_matches('RERAISE', ''),
        '0.4.10: a search keeps only the matches (Reraise is not an Utsu match)')
    local inCommon = false
    for _, n in ipairs(M.COMMON_EFFECTS) do inCommon = inCommon or n == 'COPY_IMAGE' end
    check(inCommon, '0.4.10: Copy Image (Utsusemi shadows) is a common effect')
    check(has(M.all_effects('utsu'), 'COPY_IMAGE'), 'search "utsu" finds Copy Image (Utsusemi shadows)')
    check(has(M.all_effects('Copy image'), 'COPY_IMAGE'), 'search by its own name too')
    check(has(M.all_effects('gravity'), 'WEIGHT') and has(M.all_effects('paralyze'), 'PARALYSIS'), 'gravity -> Weight, paralyze -> Paralysis')
    check(#M.all_effects('utsu') < 10, 'a search narrows the list')
    check(M.effect_from_text('Utsusemi') == 'COPY_IMAGE' and M.effect_from_text('utsusemi shadows') == 'COPY_IMAGE',
        'typing "Utsusemi" in Custom is Copy Image')
    check(M.effect_from_text('Protect') == 'PROTECT' and M.effect_from_text('Sleep') == 'SLEEP_I', 'other names: as before, Sleep -> Sleep I')
    check(string.find(M.effect_label('COPY_IMAGE'), 'Utsusemi', 1, true) ~= nil and M.effect_label('PROTECT') == M.pretty('PROTECT'),
        'the label: "Copy Image (Utsusemi shadows)", others unchanged')
    for name in pairs(M.EFFECT_ALIASES) do
        check(DATA.effects[name] ~= nil, 'everyday name for a real effect: ' .. name)
    end
    for word, name in pairs(M.EFFECT_ALIAS_ID) do
        check(DATA.effects[name] ~= nil, 'typed word ' .. word .. ' -> a real effect ' .. name)
    end
end

-- ================================================================= R9: another job's Rule Sets, read-only
section('editor 0.4.6: Show another job\'s Rule Sets (read-only)')
do
    S.mates = { { slot = 1, name = 'Ruri', job = 'THF', level = 75, chosen = 0, out = false } }
    S.mateSlot = 1
    local draft = { num = 0, job = 'THF', name = 'mine', rules = {}, dirty = true }
    local sets = { { num = 9, job = 'THF', rules = 0, flags = 'o', name = 'Thief' } }
    local cat = { conds = {} }
    S.draft, S.sets, S.cat, S.catJob, S.selectedSet = draft, sets, cat, 'THF', 9
    sentLog, sent = {}, {}

    check(M.browse_start('WAR', 'THF') == true and S.browse ~= nil and S.browse.job == 'WAR', 'Show WAR: browsing starts')
    serve()
    local b = S.browse
    check(b and b.sets and #b.sets == 1 and b.sets[1].name == 'WAR pulls', 'the WAR sets are listed: ' .. tostring(b and b.sets and b.sets[1] and b.sets[1].name))
    check(M.browse_open(b and b.sets and b.sets[1] and b.sets[1].num), 'a set is opened')
    serve()
    check(b and b.rules and #b.rules == 2 and b.rules[1].target ~= nil, 'its two rules are read: ' .. tostring(b and b.rules and #b.rules))
    check(b and b.rules and b.rules[2].on == false, 'an off rule stays off')
    local text = b and b.rules and M.rule_summary(b.rules[1], nil) or ''
    check(text ~= '' and string.find(text, 'Provoke', 1, true) ~= nil, 'a rule reads as text without the mate\'s catalog: ' .. text)

    check(S.draft == draft and S.draft.dirty == true and S.sets == sets and S.cat == cat and S.catJob == 'THF' and S.selectedSet == 9,
        'the mate\'s draft, sets, catalog and selection are untouched')
    local onlyReads = #sentLog > 0
    for _, l in ipairs(sentLog) do
        onlyReads = onlyReads and (l:find('^/say !gsq list ') or l:find('^/say !gsq get ') or l:find('^/say !gsq cat ')) ~= nil
    end
    check(onlyReads, 'only list / get / cat were sent (' .. #sentLog .. ' lines)')
    check(b and b.cat ~= nil and b.cat.conds ~= nil, '0.4.12: the WAR catalog was read too (the names in the editor panel)')
    check(type(M.browse_view) == 'function' and M.count_words(1, 'rule') == '1 rule' and M.count_words(3, 'rule') == '3 rules',
        '0.4.12: the set opens in the editor panel; "1 rule" / "3 rules"')

    check(M.browse_start('THF', 'THF') == true and S.browse == nil, 'Show THF (the mate\'s job): back to the normal panel')
    M.browse_start('WAR', 'THF')
    serve()
    M.switch_mate(2)
    check(S.browse == nil, 'another mate: browsing ends')
end

-- ================================================================= the server and menu pieces (source)
section('source: pull opener, camp focus, dropped pull, weapon skills, ranged slots')
do
    local sm = readAll(ADDON_DIR .. '/../servermenu/servermenu.lua') or ''
    check(sm:find("addon.version = '1.45';", 1, true) and sm:find("payload:match('^pullopen|(%d)$')", 1, true)
        and sm:find("X.caps.pullopener", 1, true) and sm:find("campCommand('camp opener ' .. X.OPENER_WORD[pickO])", 1, true),
        'servermenu 1.45: the Opener combo, its pullopen line and cap')
    local sq = readAll(LUA_DIR .. '/squad.lua') or ''
    check(sq:find("elseif what == 'opener' then", 1, true) and sq:find(",range7,pullopener')", 1, true)
        and sq:find("trust:setLocalVar('SQUAD_PULL_OPENER', player:getCharVar('SQUAD_PULLOPEN_'", 1, true), 'squad.lua: !squad camp opener, cap, per mate')
    check(sq:find("'camp is under attack, coming back to help'", 1, true) and sq:find('c.foesBase = math.min(c.foesBase or n, n)', 1, true),
        'squad.lua: the puller drops its pull when a new monster is on the party at camp')
    check(sq:find("player:setLocalVar('SQUAD_CAMP_FOCUS', foe:getTargID())", 1, true), 'squad.lua: the monster brought is the camp\'s focus')
    local tc = readAll(SERVER_ROOT .. '/src/map/ai/controllers/trust_controller.cpp') or ''
    check(tc:find('auto campFocus(CCharEntity* PMaster, const position_t& camp) -> CBattleEntity*', 1, true)
        and tc:find('const bool  useProvoke   = openerChoice == 3 && knowsProvoke(PTrust);', 1, true), 'trust_controller.cpp: camp focus and the opener')
    local sc = readAll(SERVER_ROOT .. '/modules/custom/cpp/squad.cpp') or ''
    check(sc:find('const bool granted = (meleeMatch && id == mainGranted) || (rangedMatch && id == rangedGranted);', 1, true),
        'squad.cpp: a weapon\'s own weapon skill (Mandau: Mercy Stroke)')
    local am = readAll(SERVER_ROOT .. '/scripts/globals/aftermath.lua') or ''
    check(am:find("weapon = itemId ~= 0 and GetReadOnlyItem(itemId) or nil", 1, true), 'aftermath.lua: squad mates get Aftermath')
    local be = readAll(SERVER_ROOT .. '/src/map/entities/battle_entity.cpp') or ''
    check(be:find('auto CBattleEntity::RangedSlotWeapon(SLOTTYPE slot) const -> CItemWeapon*', 1, true), 'battle_entity.cpp: an empty ranged stand-in is no weapon')
    local bu = readAll(SERVER_ROOT .. '/src/map/utils/battleutils.cpp') or ''
    check(bu:find('else if (PEntity != nullptr && PEntity->isSquadMate())', 1, true), 'battleutils.cpp: a squad mate\'s ranged TP from what it wears')
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
