-- Squad ability checks and merits (2026-11-30): a squad mate's job abilities get a player's checks (onAbilityCheck, run by
-- CTrustController::Ability for every job), the checks that ask for what a mate does not have have a squad branch, and getMerit
-- gives a squad mate its owner's merits for the mate's own job and level. Stand-in tests, no game, no server, no Ashita.
--   luajit test_squad_ability_checks.lua <server root>
-- What does NOT run here: the C++ itself (source shapes only below): checked in game on DEV.
local SERVER_ROOT = arg[1]
assert(SERVER_ROOT, 'usage: test_squad_ability_checks.lua server-root')
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = io.open(p, 'rb'); if not f then return nil end local s = f:read('*a'); f:close(); return s end

-- ---------------------------------------------------------------- the server's enums, and stand-ins for the rest
xi = {}
for _, e in ipairs({ 'effect', 'mod', 'job', 'merit', 'skill', 'inv', 'element', 'msg_basic' }) do
    dofile(SERVER_ROOT .. '/scripts/enum/' .. e .. '.codegen.lua')
end
dofile(SERVER_ROOT .. '/scripts/enum/item.lua')
dofile(SERVER_ROOT .. '/scripts/enum/job_ability.lua')
xi.objType = { PC = 1, NPC = 2, MOB = 0x10, PET = 0x08, TRUST = 0x20 }
xi.slot = { MAIN = 0, SUB = 1, RANGED = 2, AMMO = 3 }
xi.itemType = { WEAPON = 4 }
xi.jp = setmetatable({}, { __index = function() return 1 end })
xi.job_utils = {}
-- any other table a job_utils file reads at load time: a number for every name
local autoId = 1000
local function auto() return setmetatable({}, { __index = function(t, k) autoId = autoId + 1; rawset(t, k, autoId); return autoId end }) end
setmetatable(xi, { __index = function(t, k) local v = auto(); rawset(t, k, v); return v end })
package.preload['scripts/globals/quests'] = function() return true end
package.preload['scripts/globals/ability'] = function() return true end
utils = { clamp = function(v, lo, hi) return math.max(lo, math.min(hi, v)) end }

local J = SERVER_ROOT .. '/scripts/globals/job_utils/'
dofile(J .. 'thief.lua')
dofile(J .. 'ranger.lua')
dofile(J .. 'beastmaster.lua')
local T, Rn, B = xi.job_utils.thief, xi.job_utils.ranger, xi.job_utils.beastmaster

local function ability()
    local a = { recast = 300 }
    function a:getRecast() return self.recast end
    function a:setRecast(v) self.recast = v end
    return a
end

local function entity(kind, t)
    local e = t or {}
    function e:getObjType() return kind end
    function e:getMaster() return self.master end
    function e:getFreeSlotsCount() return self.free or 0 end
    function e:getJobPointLevel() return 0 end
    function e:getMod() return 0 end
    function e:getPet() return self.pet end
    function e:getWeaponSkillType(slot) return (self.weapons or {})[slot] or 0 end
    function e:getStorageItem() return nil end
    function e:getPartyWithTrusts() if kind ~= xi.objType.PC then error('player only') end return self.party or {} end
    return e
end

-- ================================================================= Steal
section('Steal: a squad mate\'s loot goes to its master, so the master\'s inventory decides')
do
    local owner = entity(xi.objType.PC, { free = 5 })
    local mate = entity(xi.objType.TRUST, { master = owner, free = 0 })
    check(T.checkSteal(mate, nil, ability()) == 0, 'the owner has room: the squad Thief may Steal (it has no inventory itself)')
    owner.free = 0
    check(T.checkSteal(mate, nil, ability()) == xi.msg.basic.FULL_INVENTORY, 'the owner is full: refused, as for a player')
    check(T.checkSteal(entity(xi.objType.PC, { free = 3 }), nil, ability()) == 0, 'a player with room: as before')
    check(T.checkSteal(entity(xi.objType.PC, { free = 0 }), nil, ability()) == xi.msg.basic.FULL_INVENTORY, 'a full player: as before')
end

-- ================================================================= Eagle Eye Shot
section('Eagle Eye Shot: a squad mate\'s worn ranged weapon and ammo')
do
    local function rng(ranged, ammo) return entity(xi.objType.TRUST, { weapons = { [xi.slot.RANGED] = ranged, [xi.slot.AMMO] = ammo } }) end
    check(Rn.checkEagleEyeShot(rng(xi.skill.ARCHERY, xi.skill.ARCHERY), nil, ability()) == 0, 'a bow and arrows: may go')
    check(Rn.checkEagleEyeShot(rng(xi.skill.MARKSMANSHIP, xi.skill.MARKSMANSHIP), nil, ability()) == 0, 'a gun and bullets: may go')
    check(Rn.checkEagleEyeShot(rng(xi.skill.ARCHERY, 0), nil, ability()) == xi.msg.basic.NO_RANGED_WEAPON, 'a bow and no arrows: refused')
    check(Rn.checkEagleEyeShot(rng(xi.skill.THROWING, 0), nil, ability()) == 0, 'a throwing weapon: may go')
    check(Rn.checkEagleEyeShot(rng(0, 0), nil, ability()) == xi.msg.basic.NO_RANGED_WEAPON, 'nothing: refused')
    check(Rn.checkEagleEyeShot(entity(xi.objType.PC), nil, ability()) == xi.msg.basic.NO_RANGED_WEAPON,
        'a player without a stored ranged weapon: refused, as before')
end

-- ================================================================= Tame
section('Tame: a trust is in a party with trusts, refused without an error')
do
    local ok, msg = pcall(B.checkTame, entity(xi.objType.TRUST), nil, ability())
    check(ok and msg == xi.msg.basic.UNABLE_TO_USE_JA, 'a squad Beastmaster: refused (no getPartyWithTrusts on a trust)')
    local player = entity(xi.objType.PC, { party = {} })
    check(B.checkTame(player, nil, ability()) == 0, 'a player alone: as before')
end

-- ================================================================= C++ (source shapes, NOT the C++ itself)
section('C++: the check runs for every squad mate, and the bindings answer for squad mates')
do
    local tc = readAll(SERVER_ROOT .. '/src/map/ai/controllers/trust_controller.cpp') or ''
    check(tc:find('if (PAbility != nullptr && POwner->GetLocalVar("SQUAD_ID") != 0)', 1, true)
        and (tc:find('luautils::OnAbilityCheck(POwner, PTarget, &checked, &PMsgTarget) != 0', 1, true) -- (2026-12-06) on a copy
            or tc:find('luautils::OnAbilityCheck(POwner, PTarget, PAbility, &PMsgTarget) != 0', 1, true)),  -- (an older server)
        'CTrustController::Ability runs onAbilityCheck for every squad mate (not only Corsairs)')
    check(not tc:find('PAbility->getJob() == xi::Job::COR && POwner->GetLocalVar("SQUAD_ID")', 1, true), '... the Corsair-only test is gone')
    local lb = readAll(SERVER_ROOT .. '/src/map/lua/lua_base_entity.cpp') or ''
    local jug = lb:match('auto CLuaBaseEntity::hasJugPet%(%) %-> bool(.-)\n}\n') or ''
    check(jug:find('m_PBaseEntity->objtype != TYPE_PC && !IsSquadMate(m_PBaseEntity)', 1, true), 'hasJugPet answers for a squad Beastmaster')
    local eq = lb:match('auto CLuaBaseEntity::getEquipID%(SLOTTYPE slot%) %-> uint16(.-)\n}\n') or ''
    check(eq:find('IsSquadMate(m_PBaseEntity) && slot <= SLOT_AMMO', 1, true) and eq:find('m_Weapons[slot]', 1, true),
        'getEquipID reads a squad mate\'s weapons and ammo (Angon, Throwing Tomahawk)')
    local gm = lb:match('auto CLuaBaseEntity::getMerit%(uint16 merit%) %-> int32(.-)\n}\n') or ''
    check(gm:find('GetMeritValueFor(static_cast<xi::Merit>(merit), PMate)', 1, true), 'getMerit: the owner\'s merits for the mate')
    local mc = readAll(SERVER_ROOT .. '/src/map/merit.cpp') or ''
    check(mc:find('return GetMeritValueFor(merit, PChar);', 1, true)
        and mc:find('auto CMeritPoints::GetMeritValueFor(const xi::Merit merit, const CBattleEntity* PChar) -> int32', 1, true),
        'GetMeritValue is GetMeritValueFor for the player itself (one rule for both)')
    local te = readAll(SERVER_ROOT .. '/src/map/entities/trust_entity.cpp') or ''
    local ss = te:match('auto CTrustEntity::shieldSize%(%) %-> int8(.-)\n}\n') or ''
    check(ss:find('if (isSquadMate())', 1, true) and ss:find('squadEquip(SLOT_SUB)', 1, true) and ss:find('PSub->IsShield()', 1, true),
        'a squad mate\'s shield size is the worn sub slot item, else none (Shield Bash without a shield is refused)')
    local be = readAll(SERVER_ROOT .. '/src/map/entities/battle_entity.cpp') or ''
    check(be:find('luautils::callGlobal<sol::table>("xi.combat.abilityAoE.calculateTypeAndRadius", this, PAbility)', 1, true)
        and be:find('findWithinArea(this, AOE_RADIUS::ATTACKER, radius, FINDFLAGS_NONE', 1, true),
        'a squad mate\'s ability area uses ability_aoe.lua\'s radius (a squad Corsair\'s rolls: 20 yalms)')
    local aoe = readAll(SERVER_ROOT .. '/scripts/combat/basic/ability_aoe.lua') or ''
    -- (2026-12-05, squad positioning: 26 yalms, as the songs; a server without that change still has 20)
    check(aoe:find('rollRadius = math.max(rollRadius, 26)', 1, true) or aoe:find('rollRadius = math.max(rollRadius, 20)', 1, true),
        '... which gives squad rolls 20 yalms or more (26 since 2026-12-05)')
    local bu = readAll(SERVER_ROOT .. '/src/map/utils/battleutils.cpp') or ''
    check(bu:find('GetMeritValueFor(xi::Merit::LoadedDeck, PChar)', 1, true), 'Random Deal: Loaded Deck for the Corsair\'s own job and level')
end

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
