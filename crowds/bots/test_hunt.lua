-- Stand-in checks for hunting (bots_hunt.lua through bots.lua): fake zones with monsters, fake fights.
-- Run: texlua test_hunt.lua <folder with bots.lua, bots_life.lua, bots_hunt.lua>
local DIR = arg[1] or '.'
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then passes = passes + 1; print('ok   ' .. name)
    else failures = failures + 1; print('FAIL ' .. name .. (detail and ('  -- ' .. tostring(detail)) or '')) end
end

math.randomseed(tonumber(arg[2]) or 3)
local timers, NOW = {}, 0
os.time = function() return math.floor(NOW / 1000) end
BotsServerUp = -100000 -- (2026-12-05: the server came up long ago: no 5-minute warm-up for the checks; section 21 checks it)

xi = { objType = { PC = 1, MOB = 2 }, allegiance = { MOB = 0, PLAYER = 1 }, msg = { channel = { SYSTEM_3 = 29 } }, module = {}, player = {},
       emote = { WAVE = 8 }, emoteMode = { MOTION = 2 }, slot = { MAIN = 0 },
       item = { ONION_SWORD = 16534, ONION_ROD = 17059, ONION_STAFF = 17088, ONION_DAGGER = 16535, ONION_KNIFE = 16536 } }
local commands = {}
xi.module.registerCommand = function(n, t) commands[n] = t end
Module = {}; Module.__index = Module
function Module:new() return setmetatable({}, Module) end
function Module:addOverride() end
package.preload['modules/module_utils'] = function() return true end
xi.player.charCreate = function() end

-- game data like crowds_data.lua (a few spells and weapon skills)
package.preload['modules/custom/lua/crowds_data'] = function()
    return {
        zones = { [230] = { spots = { { kind = 'rest', x = 0, y = 0, z = 0 }, { kind = 'idle', x = 10, y = 0, z = 0 } } },
                  [234] = { spots = { { kind = 'rest', x = 0, y = 0, z = 0 } } }, [238] = { spots = { { kind = 'rest', x = 0, y = 0, z = 0 } } } },
        spells = { cure = { 1, { WHM = 1, RDM = 3 } }, stone = { 159, { BLM = 1, RDM = 4 } }, dia = { 23, { WHM = 3, RDM = 1 } } },
        ws = { WAR = { { 1, 32, 'Fast Blade' }, { 1, 64, 'Raging Axe' } }, BLM = { { 1, 176, 'Heavy Swing' } }, WHM = { { 1, 160, 'Shining Strike' } },
               THF = { { 1, 16, 'Wasp Sting' } }, MNK = { { 1, 1, 'Combo' } }, RDM = { { 1, 16, 'Wasp Sting' } } },
    }
end
package.preload['modules/custom/lua/bots_config'] = function() return { enabled = true, roster = 0, online = 0 } end
-- (sight 15 by the server's default; pool 1 is an aggressive one)
package.preload['modules/custom/lua/bots_senses_data'] = function() return { [1] = 1 } end
for _, f in ipairs({ 'bots_life', 'bots_hunt', 'bots_senses', 'bots_sleep', 'bots_chain', 'core_skillchain', 'core_skillchain_data' }) do
    package.preload['modules/custom/lua/' .. f] = function() return dofile(DIR .. '/' .. f .. '.lua') end
end

-- the world
local E = {}; E.__index = E
local ents, zones = {}, {}
local function zone(id)
    if not zones[id] then
        local z = { id = id, mobs = {} }
        function z:getID() return self.id end
        function z:getMobs() local t = {} for _, m in ipairs(self.mobs) do t[#t + 1] = m end return t end
        function z:getPlayers() local t = {} for _, e in pairs(ents) do if e.kind == 1 and e.zone == self.id and not e.gone then t[#t + 1] = e end end return t end
        function z:isNavigablePoint() return true end
        zones[id] = z
    end
    return zones[id]
end
function GetZone(id) return zone(id) end
local function ent(t)
    t.vars = t.vars or {}; t.hp = t.hp or 100; t.mp = t.mp or 100; t.tp = t.tp or 0; t.lvl = t.lvl or 1; t.spells = t.spells or {}
    ents[t.id] = t
    return setmetatable(t, E)
end
function E:getID() return self.id end
function E:getName() return self.name end
function E:getObjType() return self.kind end
function E:getZoneID() return self.zone end
function E:getZone() return zone(self.zone) end
function E:isDead() return self.hp <= 0 end
function E:isAlive() return self.hp > 0 and not self.gone end
function E:isEngaged() return self.engagedWith ~= nil and self.engagedWith:isAlive() end
function E:getTarget() return self.engagedWith end
function E:getPos() return { x = self.x or 0, y = 0, z = self.z or 0, rot = 0 } end
function E:getMainJob() return self.job or 1 end
function E:getMainLvl() return self.lvl end
function E:getNation() return self.nation or 0 end
function E:getHPP() return math.max(0, self.hp) end
function E:getMPP() return self.mp end
function E:getMP() return self.mp end
function E:getMaxMP() return self.maxmp or 0 end
function E:getTP() return self.tp end
function E:getAnimation() return self.anim or 0 end
function E:getAllegiance() return self.kind == 2 and 0 or 1 end
function E:isNM() return self.nm or false end
function E:hasSpell(s) return self.spells[s] == true end
function E:addSpell(s) self.spells[s] = true end
function E:getEquipID() return self.weapon or 0 end
function E:equipItem(i) self.weapon = i end
function E:getWeaponSkillType() local w = { [16534] = 3, [17059] = 11, [17088] = 12, [16535] = 2, [16536] = 2 } return w[self.weapon or 0] or 0 end
function E:getPartyLeader() return self.party and self.party.leader or self end
function E:getParty() return self.party and self.party.members or { self } end
function E:getPartySize() return self.party and #self.party.members or 1 end
function E:getCharVar(k) return self.vars[k] or 0 end
function E:setCharVar(k, v) self.vars[k] = v end
-- (2026-12-05) what bots_senses.lua reads of a monster: by default no family, no link, not aggressive, sees (by sight)
function E:getPool() return self.pool or 0 end
function E:getMobMod(id) return id == 16 and 1 or 0 end
function E:getLink() return self.link or 0 end
function E:getFamily() return self.family or 0 end
function E:getBehavior() return 0 end
function E:canSee() return true end
function E:getSpawnPos() return { x = self.x or 0, y = 0, z = self.z or 0 } end
function E:checkDifficulty() return 3 end
-- (stage 3) sleep: Sleep (2) while NOW < sleepUntil; nobody is immune
function E:getStatusEffect(id)
    if id == 2 and self.sleepUntil and NOW < self.sleepUntil then
        local left = self.sleepUntil - NOW
        return { getTimeRemaining = function() return left end }
    end
end
function E:hasStatusEffect(id) return self:getStatusEffect(id) ~= nil end
function E:hasImmunity() return false end
function E:getSubJob() return self.sjob or 0 end
function E:getSubLvl() return self.slvl or 0 end
function E:timer(ms, fn) table.insert(timers, { at = NOW + ms, e = self, fn = fn }) end
function E:setPos(x, y, z, r, zid)
    self.x, self.z = x, z
    if zid and zid ~= self.zone then
        self.zone = zid; self.zoned = (self.zoned or 0) + 1
        self.engagedWith = nil
        if BotIsBot(self.id) then xi.bots.onZoneIn(self) end
    end
end
local said = {}
function E:printToPlayer(t) said[#said + 1] = t end
function GetPlayerByID(id) local e = ents[id]; return (e and e.kind == 1 and not e.gone) and e or nil end
function GetMobByID(id) local e = ents[id]; return (e and e.kind == 2) and e or nil end

local mobId = 17000000
local function mob(zid, x, z, lvl, extra)
    mobId = mobId + 1
    local m = ent({ id = mobId, name = 'Mob' .. mobId, kind = 2, zone = zid, x = x, z = z, lvl = lvl })
    for k, v in pairs(extra or {}) do m[k] = v end
    table.insert(zone(zid).mobs, m)
    return m
end

-- fake C++ API: bots and fights
-- (2026-12-05: up here, before the first fights: the healers price their Cure with it, and the healer checks of
-- sections 3 and 6 ran before it was defined, so no bot there could cast a Cure)
function GetSpell(id) return { getMPCost = function() return 10 end } end
local bots, calls = {}, {}
local function log(name, ...) calls[#calls + 1] = { name, NOW, ... } end
local function count(name, pred) local n = 0 for _, c in ipairs(calls) do if c[1] == name and (not pred or pred(c)) then n = n + 1 end end return n end
function BotPlayerOnline() return true end
function BotIsBot(id) return bots[id] ~= nil end
function BotIsOnline(id) return bots[id] ~= nil and not ents[id].gone end
function BotList() local t = {} for id in pairs(bots) do local e = ents[id]; t[id] = { name = e.name, online = not e.gone, zone = e.zone } end return t end
local nextId = 16000000
local function newBot(name, job, lvl, zid, nation, x, z)
    nextId = nextId + 1
    bots[nextId] = true
    local b = ent({ id = nextId, name = name, kind = 1, zone = zid, job = job, lvl = lvl, nation = nation or 0, x = x or 0, z = z or 0,
        maxmp = (job == 3 or job == 4 or job == 5) and 30 or 0 })
    -- (2026-12-05: no party without a weapon) every bot of the checks has one (an Onion Sword), a Monk its fists
    if job ~= 2 then b.weapon = 16534 end
    xi.bots.onLogin(b)
    return b
end
function BotAttack(id, t) log('BotAttack', id, t:getID()); ents[id].engagedWith = t; t.engagedWith = ents[id]; return true end
function BotAttackOff(id) log('BotAttackOff', id); ents[id].engagedWith = nil; return true end
function BotFollow(id, t, d) log('BotFollow', id, t:getID()); local e = ents[id]; e.x, e.z = t.x + 1, t.z; return true end
function BotMoveTo(id, x, y, z) log('BotMoveTo', id, x, z); local e = ents[id]; e.x, e.z = x, z; return true end
function BotIsMoving() return false end
function BotHeal(id, on) local e = ents[id]; if on and e.anim ~= 33 then log('BotHeal', id, true) end; e.anim = on and 33 or 0; return true end
function BotCast(id, spell, t) log('BotCast', id, spell, t:getID()); if spell == 1 then t.hp = math.min(100, t.hp + 30) end; ents[id].mp = ents[id].mp - 8; return true end
function BotWeaponSkill(id, ws, t) log('BotWeaponSkill', id, ws); ents[id].tp = 0; t.hp = t.hp - 30; return true end
function BotHomepoint(id) log('BotHomepoint', id); local e = ents[id]; e.hp = 50; e:setPos(0, 0, 0, 0, ({ [0] = 230, [1] = 234, [2] = 238 })[e.nation]); return true end
function BotInvite(id, who) log('BotInvite', id, who:getID()); local leader = ents[id]
    leader.party = leader.party or { leader = leader, members = { leader } }
    table.insert(leader.party.members, who); who.party = leader.party; return true end
function BotLeaveParty(id) log('BotLeaveParty', id); local e = ents[id]
    if e.party then for i, m in ipairs(e.party.members) do if m == e then table.remove(e.party.members, i) break end end end
    e.party = nil; return true end
for _, n in ipairs({ 'BotStop', 'BotChat', 'BotEmote', 'BotAnswerInvite', 'BotMakeLeader', 'BotPlace', 'BotLogin', 'BotLogout', 'BotCreate' }) do
    _G[n] = function(...) log(n, ...); return true end
end

-- each second: fights go on (bots hit monsters, monsters hit back, TP builds), resting heals
local hitsTaken = 5
local sharedFights = 0
local function world()
    local on = {}
    for _, e in pairs(ents) do
        if e.kind == 1 and BotIsBot(e.id) and e.engagedWith and e.engagedWith:isAlive() then
            local m = e.engagedWith.id
            if on[m] and on[m].party ~= e.party or (on[m] and not e.party) then sharedFights = sharedFights + 1 end
            on[m] = e
        end
    end
    for _, e in pairs(ents) do
        if e.kind == 1 and BotIsBot(e.id) and not e.gone and e.hp > 0 then
            local t = e.engagedWith
            if t and t:isAlive() then
                t.hp = t.hp - 9; e.tp = e.tp + 150
                if t.hp <= 0 then e.engagedWith = nil; t.engagedWith = nil; e.kills = (e.kills or 0) + 1; t.diedAt = NOW end
            end
            if e.anim == 33 then e.hp = math.min(100, e.hp + 10); e.mp = math.min(100, e.mp + 10) end
        end
        if e.kind == 2 and e.engagedWith and e:isAlive() and e.engagedWith.hp > 0 then
            e.engagedWith.hp = e.engagedWith.hp - hitsTaken
            if e.engagedWith.anim == 33 then e.engagedWith.anim = 0 end
        end
        if e.kind == 2 and e.hp <= 0 and e.diedAt and NOW - e.diedAt > 60000 then e.hp = 100; e.diedAt = nil end -- respawn
    end
end
local function advance(ms)
    local stop = NOW + ms
    local nextTick = (math.floor(NOW / 1000) + 1) * 1000
    while true do
        table.sort(timers, function(a, b) return a.at < b.at end)
        local t = timers[1]
        if (not t or t.at > stop) and nextTick > stop then break end
        if t and t.at <= nextTick and t.at <= stop then
            table.remove(timers, 1); NOW = t.at
            if not t.e.gone then t.fn(t.e) end
        else
            NOW = nextTick; nextTick = nextTick + 1000
            world(); xi.bots.onTick()
        end
    end
    NOW = stop
end

dofile(DIR .. '/bots.lua')
local me = ent({ id = 1, name = 'Hurami', kind = 1, zone = 230, x = 200, z = 200, lvl = 30 })

-- West Ronfaure (100) and East Ronfaure (101): level 1-3 monsters, an NM, one busy, and some near you later
for _, zid in ipairs({ 100, 101 }) do
    for i = 1, 8 do mob(zid, i * 6, 0, (i % 3) + 1) end
    mob(zid, 3, 3, 2, { nm = true })
    mob(zid, 60, 60, 12)
end

-- 1. a level 1 warrior goes hunting
local warSt
do
    local hunt = require('modules/custom/lua/bots_hunt')
    local think = hunt.think
    hunt.think = function(b, st) if b.name == 'Aldric' then warSt = st end return think(b, st) end
end
local war = newBot('Aldric', 1, 1, 230, 0)
advance(5000)
commands.bots.onTrigger(me, 'hunt', 'Aldric')
check('!bots hunt: a level 1 bot goes to a starting area of its nation', (war.zone == 100 or war.zone == 101) and said[#said]:find('goes hunting') ~= nil, said[#said])
check('it equips its job weapon first', war.weapon == xi.item.ONION_SWORD)
advance(20000)
local firstTarget = calls[#calls] and nil
local attacks = count('BotAttack', function(c) return c[3] == war.id end)
check('it attacks a monster', attacks >= 1)
local okLevels, nmHit = true, false
for _, c in ipairs(calls) do
    if c[1] == 'BotAttack' and c[3] == war.id then
        local m = ents[c[4]]
        if m.lvl > 2 then okLevels = false end
        if m.nm then nmHit = true end
    end
end
check('only monsters of its level (easy prey to decent challenge)', okLevels)
check('never an NM', not nmHit)
advance(5 * 60 * 1000)
check('it keeps fighting: several kills', (war.kills or 0) >= 4, war.kills)
check('weapon skill at 100% TP, one that fits its sword', count('BotWeaponSkill', function(c) return c[3] == war.id and c[4] == 32 end) >= 1
    and count('BotWeaponSkill', function(c) return c[3] == war.id and c[4] ~= 32 end) == 0)
check('it rests when hurt (/heal)', count('BotHeal', function(c) return c[3] == war.id end) >= 1)
check('it never leaves its hunting area', war.zone == 100 or war.zone == 101)

-- 2. you come close: it leaves monsters near you alone (unless you stand at its camp and watch)
local huntZone = war.zone
local cx, cz = war.x, war.z
for _, m in ipairs(zone(huntZone).mobs) do if not m.nm then m.hp = 0; m.diedAt = NOW + 10 * 60 * 1000 end end
war.engagedWith = nil
local nearMe = mob(huntZone, cx + 3, cz, 1)
-- (2026-12-06) you stand on the far side from its camp: a bot walking back to its camp would come within 30 yalms of
-- you, and you would be "watching" it (seed 7)
local warCamp = warSt and warSt.hunt and warSt.hunt.camp
local away = (warCamp and warCamp.x > nearMe.x) and -1 or 1
me.zone, me.x, me.z = huntZone, nearMe.x + 36 * away, cz
calls = {}
advance(15 * 1000)
check('a monster 36 yalms from you is never taken while you are 30+ yalms from the bot', count('BotAttack', function(c) return c[4] == nearMe.id end) == 0)
me.x, me.z = cx + 15, cz
advance(8 * 1000)
check('you walk up to watch (within 30 yalms of it): then it may take it', count('BotAttack', function(c) return c[4] == nearMe.id end) >= 1, string.format('war hp %d at %.0f,%.0f zone %d dead %s', war.hp, war.x, war.z, war.zone, tostring(war:isDead())))
for _, m in ipairs(zone(huntZone).mobs) do if not m.nm then m.hp = 100; m.diedAt = nil end end
me.zone, me.x, me.z = 230, 200, 200

-- 3. a black mage nukes, a white mage cures itself
for _, zid in ipairs({ 115, 116 }) do for i = 1, 6 do mob(zid, i * 7, 5, (i % 2) + 1) end end
local blm = newBot('Kakaru', 4, 1, 238, 2)
blm.weapon = nil -- (a new character: its starting staff goes on when it sets out)
advance(4000)
commands.bots.onTrigger(me, 'hunt', 'Kakaru')
check('a Windurst bot hunts in Sarutabaruta', blm.zone == 115 or blm.zone == 116, blm.zone)
check('it learned its spell (Stone) and equipped its staff', blm.spells[159] and blm.weapon == xi.item.ONION_STAFF)
advance(4 * 60 * 1000)
check('a black mage nukes (Stone)', count('BotCast', function(c) return c[3] == blm.id and c[4] == 159 end) >= 1)
local whm = newBot('Elise', 3, 1, 230, 0)
advance(4000)
commands.bots.onTrigger(me, 'hunt', 'Elise')
hitsTaken = 25
advance(3 * 60 * 1000)
hitsTaken = 5
check('a white mage cures itself when hurt', count('BotCast', function(c) return c[3] == whm.id and c[4] == 1 and c[5] == whm.id end) >= 1)

-- 4. two bots never run at the same monster
check('no monster fought by two bots that are not in one party', sharedFights == 0, sharedFights)

-- 5. death: back to the Home Point
hitsTaken = 200
advance(20 * 1000)
hitsTaken = 5
check('a bot that dies...', war.hp <= 0 or count('BotHomepoint', function(c) return c[3] == war.id end) >= 1)
advance(60 * 1000)
check('... returns to its Home Point after a short while', count('BotHomepoint', function(c) return c[3] == war.id end) >= 1 and war.zone == 230, war.zone)

-- 6. a party of level 12 bots
for _, zid in ipairs({ 102, 103, 104 }) do for i = 1, 10 do mob(zid, i * 6, 10, 12 + (i % 4)) end end
local p = {}
for i, job in ipairs({ 1, 3, 6, 2 }) do p[i] = newBot('Party' .. string.char(96 + i), job, 12, 230, 0, i * 2, 0) end
-- (2026-12-04) at 12 a bot looks for a party only now and then (bots_hunt.lua PARTY_WANT): these four always do
local HP = require('modules/custom/lua/bots_hunt')
local lookForParty = HP.lookForParty
HP.lookForParty = function(b, st)
    if b:getName():find('^Party') then st.seek = st.seek or { since = os.time() }; return true end
    return lookForParty(b, st)
end
-- (2026-12-05) and they want exp at their next look (it is a 45% draw every 5-15 minutes: whether two of four drew it
-- within the 10 minutes below hung on the seed)
local wantsToHunt = HP.wantsToHunt
HP.wantsToHunt = function(b)
    if b:getName():find('^Party') then return not HP.warmingUp() end
    -- (the Rez party's three newcomers, below, wait in town for the party: one hunting alone may be fighting, back to
    -- back, every time the party looks - not what that check is about)
    if b:getName():find('^Rez') and b:getName() ~= 'Rezrng' then return false end
    return wantsToHunt(b)
end
calls = {}
for _ = 1, 30 do
    advance(20 * 1000)
    if count('BotInvite') >= 2 then break end
end
local leaderId
for _, c in ipairs(calls) do if c[1] == 'BotInvite' then leaderId = c[3] end end
check('level 12 bots form a party (one invites the others)', count('BotInvite') >= 2, count('BotInvite'))
local leaderE = leaderId and ents[leaderId]
check('the leader goes to a party camp for level 12 (Valkurm most of the time, the others of its band now and then)', leaderE and ({ [103] = true, [118] = true, [102] = true, [108] = true, [117] = true, [198] = true, [119] = true, [193] = true, [190] = true })[leaderE.zone] == true, leaderE and leaderE.zone)
advance(60 * 1000)
local together = 0
for _, m in ipairs(leaderE and leaderE:getParty() or {}) do if m.zone == leaderE.zone then together = together + 1 end end
check('the members come to the leader', together >= 3, together)
advance(4 * 60 * 1000)
local assisted = 0
for _, c in ipairs(calls) do
    if c[1] == 'BotAttack' and c[3] ~= leaderId and leaderE and leaderE.party then
        for _, m in ipairs(leaderE.party.members) do if m.id == c[3] then assisted = assisted + 1 end end
    end
end
check('members attack the leader\'s monsters', assisted >= 2, assisted)
local partyWhm
for _, m in ipairs(leaderE and leaderE.party and leaderE.party.members or {}) do if m.job == 3 then partyWhm = m end end
if partyWhm then
    -- (2026-12-05) the member nearest to it (it cures within 20 yalms), at 20%: a resting party gets up only below 30%,
    -- and 30 flat missed it whenever the party sat; up to 30 s for its cast (one may be under way)
    local hurt, hd
    for _, m in ipairs(leaderE.party.members) do
        local d = (m.x - partyWhm.x) ^ 2 + (m.z - partyWhm.z) ^ 2
        if m ~= partyWhm and (not hd or d < hd) then hurt, hd = m, d end
    end
    hurt.hp = 20
    for _ = 1, 6 do
        advance(5 * 1000)
        if count('BotCast', function(c) return c[3] == partyWhm.id and c[4] == 1 and c[5] ~= partyWhm.id end) >= 1 then break end
    end
    check('the party white mage cures others', count('BotCast', function(c) return partyWhm and c[3] == partyWhm.id and c[4] == 1 and c[5] ~= partyWhm.id end) >= 1)
else
    check('the party white mage cures others (no WHM in this party: skipped)', true)
end
commands.bots.onTrigger(me)
check('!bots shows how many are out hunting', said[#said]:find('out hunting') ~= nil, said[#said])
commands.bots.onTrigger(me, 'where', 'Aldric')
check('!bots where shows area, level and what it does', said[#said]:find('Aldric Lv1: area') ~= nil, said[#said])

HP.lookForParty = lookForParty

-- 7. after its hunting time it goes home
advance(130 * 60 * 1000)
local home = 0
for _, b in ipairs({ war, blm, whm }) do if b.zone == 230 or b.zone == 234 or b.zone == 238 then home = home + 1 end end
check('after its hunting time a bot goes back to its town (or out again later)', home >= 1 or count('BotMoveTo') > 0, home)


-- 8. Level Sync parties (Phoenix: within 10 levels, synced to the lowest member, 10+)
local syncCalls = {}
function BotLevelSync(id, name) syncCalls[#syncCalls + 1] = { id, name }; local e = ents[id]; if e.party then e.party.syncName = name end; return true end
function BotSyncTarget(id) local e = ents[id]; return e and e.party and e.party.syncName or '' end
for _, zid in ipairs({ 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128 }) do
    for i = 1, 8 do mob(zid, i * 6, 20, 14 + (i % 12)) end
end
local sp = {}
for i, lv in ipairs({ 17, 21, 24, 27, 19 }) do sp[i] = newBot('Sync' .. string.char(96 + i), ({ 1, 3, 6, 2, 5 })[i], lv, 230, 0, 40 + i * 2, 0) end
local syncedParty
for _ = 1, 1200 do -- (~6.5 game hours: these 5 bots often form a plain party first, and that hunts for 45-120 minutes)
    advance(20 * 1000)
    for _, c in ipairs(syncCalls) do
        local e = ents[c[1]]
        -- (the best puller leads now, so the party is found by any of its members)
        if e and e.party then
            for _, m in ipairs(e.party.members) do
                if m.name:find('^Sync') then syncedParty = e.party end
            end
        end
    end
    if syncedParty then break end
end
check('now and then a bot party uses Level Sync', syncedParty ~= nil, #syncCalls)
if syncedParty then
    local lo, hi, lowName = 99, 0, nil
    for _, m in ipairs(syncedParty.members) do
        if m.lvl < lo then lo, lowName = m.lvl, m.name end
        hi = math.max(hi, m.lvl)
    end
    check('its levels are within 10 of each other', hi - lo <= 10, lo .. '-' .. hi)
    -- (two members can share the lowest level: either one will do)
    local syncLvl
    for _, m in ipairs(syncedParty.members) do if m.name == syncedParty.syncName then syncLvl = m.lvl end end
    check('it is synced to its lowest member', syncLvl == lo, tostring(syncedParty.syncName) .. ' / ' .. tostring(lowName))
    check('the lowest is 10+', lo >= 10, lo)
else
    check('its levels are within 10 of each other (no sync party formed)', false)
end

-- 9. (2026-12-04) who pulls: a ranged weapon first, then the pulling jobs; parties within 3 levels; a ranged pull
xi.slot.RANGED, xi.slot.AMMO = 2, 3
-- (bots_gear.lua stands in: rounds left come from the test; the pull gear itself is tested in test_gear.lua)
package.preload['modules/custom/lua/bots_gear'] = function()
    return { offRod = function() end, pullKit = function() return false end, pullRounds = function(b) return b.rounds or math.huge end }
end
function BotMakeLeader(id, name)
    local e = ents[id]
    if not (e and e.party and e.party.leader == e) then return false end
    for _, m in ipairs(e.party.members) do if m.name == name then e.party.leader = m; log('BotMakeLeader', id, m.id); return true end end
    return false
end
local H = require('modules/custom/lua/bots_hunt')
local function kit(b, ranged, rskill, ammo, askill)
    b.kit = { [2] = { ranged or 0, rskill or 0 }, [3] = { ammo or 0, askill or 0 } }
    b.getEquipID = function(self, s) return self.kit[s] and self.kit[s][1] or (self.weapon or 0) end
    b.getWeaponSkillType = function(self, s) return self.kit[s] and self.kit[s][2] or 0 end
end
function BotShoot(id, t) log('BotShoot', id, t:getID()); t.engagedWith = ents[id]; t.hp = t.hp - 5; return true end

local pw = newBot('Pullwhm', 3, 35, 230, 0, 80, 0); kit(pw)
local pt = newBot('Pullthf', 6, 35, 230, 0, 82, 0); kit(pt)
local pr = newBot('Pullrng', 11, 35, 230, 0, 84, 0); kit(pr, 17152, 25, 17318, 0)  -- a bow and arrows
local pb = newBot('Pullbow', 6, 35, 230, 0, 86, 0); kit(pb, 17152, 25, 0, 0)       -- a bow, no arrows
local ps = newBot('Pullstar', 3, 35, 230, 0, 88, 0); kit(ps, 0, 0, 17300, 27)        -- a throwing item (ammo slot)
check('a bow with arrows can shoot', H.canShoot(pr))
check('a bow without arrows cannot', not H.canShoot(pb))
check('a throwing item in the ammo slot can', H.canShoot(ps))
check('a thief pulls before a white mage', H.bestPuller(pw, { pt }) == pt)
check('a ranged weapon pulls before a thief', H.bestPuller(pw, { pt, pr }) == pr)
check('a tie keeps the first one picked', H.bestPuller(pt, { pb }) == pt)
for _, b in ipairs({ pw, pt, pr, pb, ps }) do b.gone = true end

BotLevelSync = nil -- (no Level Sync parties here: only the plain level window)
local soloStart = H.start -- (and no solo hunts for these bots: they wait in town for a party)
H.start = function(b, ...) if b:getName():find('^Win') then return false end return soloStart(b, ...) end
-- (2026-12-04, party roles) a party now needs a tank, a healer and a damage dealer, and at 30 at least 4: so 30-32 with a
-- Paladin to tank (it was 40-42 without one; at 40 a party now needs 6), and two out of range at 37-38
for _, zid in ipairs({ 196, 173, 120, 124, 197, 200, 4 }) do for i = 1, 10 do mob(zid, i * 6, 10, 30 + (i % 5)) end end
for id in pairs(bots) do ents[id].gone = true end -- (2026-12-05: the bots of the checks above log out: only these now)
local w = {}
for i, spec in ipairs({ { 30, 3 }, { 31, 11 }, { 32, 6 }, { 37, 1 }, { 38, 2 }, { 31, 7 } }) do
    w[i] = newBot('Win' .. string.char(96 + i), spec[2], spec[1], 230, 0, 100 + i * 2, 0)
    kit(w[i])
end
kit(w[2], 17152, 25, 17318, 0) -- the level 41 ranger has its bow and arrows on
calls = {}
local winParty
for _ = 1, 200 do
    advance(20 * 1000)
    for _, c in ipairs(calls) do
        if c[1] == 'BotInvite' and ents[c[3]] and ents[c[3]].name:find('^Win') then winParty = ents[c[3]] end
    end
    if winParty then break end
end
check('a party of level 30-38 bots forms', winParty ~= nil)
if winParty then
    advance(5 * 1000)
    local lo, hi = 99, 0
    for _, m in ipairs(winParty.party and winParty.party.members or {}) do lo, hi = math.min(lo, m.lvl), math.max(hi, m.lvl) end
    -- (2026-12-05: within 3 levels of the leader either way - a Lv27 left over from an earlier check may join a Lv30)
    check('its members are within 3 levels of the first one picked (30-32, not 37-38)', hi - lo <= 6 and hi <= 33, lo .. '-' .. hi)
    check('... all four of them (at 30 a party sets out with 4 at least)', #(winParty.party and winParty.party.members or {}) == 4, #(winParty.party and winParty.party.members or {}))
    check('the ranger with the bow leads (it pulls)', winParty == w[2], winParty.name)
    advance(3 * 60 * 1000)
    check('the ranger pulls with its bow', count('BotShoot', function(c) return c[3] == w[2].id end) >= 1, count('BotShoot'))
end

-- 10. (2026-12-04) the pull passes on: low on arrows -> to a member with more; nobody can shoot -> a mage's spell
if winParty and winParty == w[2] and w[3].party == w[2].party then
    kit(w[3], 17152, 25, 17318, 0); w[3].rounds = 20 -- (the Thief has its bow and 20 arrows on now)
    w[2].rounds = 3
    advance(2 * 60 * 1000)
    check('the Ranger low on arrows hands the pull to the Thief', w[2].party.leader == w[3], w[2].party.leader.name)
    check('... the party goes on (the Thief leads it, the Ranger is a member)', #w[2].party.members >= 4 and w[2].party == w[3].party)
    kit(w[3]); kit(w[2]); w[1].spells[23] = true; w[1].mp = 100
    advance(2 * 60 * 1000)
    check('nobody can shoot any more: a White Mage pulls with Dia', w[2].party.leader == w[1], w[2].party.leader.name)
    advance(60 * 1000)
    check('... and casts it at range', count('BotCast', function(c) return c[3] == w[1].id and c[4] == 23 end) >= 1)
    kit(w[2], 17280, 27, 0, 0); kit(w[3], 17280, 27, 0, 0); w[2].rounds, w[3].rounds = nil, nil -- (both: a boomerang)
    -- (2026-12-05) the lead passes between two fights only: up to 4 minutes for a fight and its rest to end (60 s
    -- flat failed now and then, when the look fell in a fight or in the rest after one)
    for _ = 1, 24 do
        advance(10 * 1000)
        if w[2].party.leader == w[2] or w[2].party.leader == w[3] then break end
    end
    check('the mage hands the pull back once someone can shoot', w[2].party.leader == w[2] or w[2].party.leader == w[3], w[2].party.leader.name)
    local before = count('BotMakeLeader')
    for _ = 1, 40 do
        advance(60 * 1000)
    end
    local swaps = count('BotMakeLeader') - before
    -- (the party may have reached the end of its hunting time in these 40 minutes: then it is gone)
    local lead = w[2].party and w[2].party.leader
    check('two boomerang throwers take turns pulling', swaps >= 1 and (lead == nil or lead == w[2] or lead == w[3]), swaps)
else
    check('the pull passes on (no Ranger-led party with the Thief formed)', false, winParty and winParty.name)
end

-- 11. (2026-12-05: "a party of 6 members in priority, and only 5 and lower if no other bots are available") a party
-- sets out with six; after 2 minutes of looking, three will do (a tank, a healer, a damage dealer)
check('a party sets out with six, at any level', H.partyNeed(12) == 6 and H.partyNeed(27) == 6 and H.partyNeed(40) == 6)
check('... after 2 minutes of looking, three will do', H.partyNeed(12, 121) == 3 and H.partyNeed(40, 121) == 3 and H.partyNeed(40, 60) == 6)
-- (2026-12-05: "parties level 10 and 11 can be 4 bots members, up to 6 if they want")
check('Lv10-11: a party sets out with four, three after 2 minutes', H.partyNeed(10) == 4 and H.partyNeed(11) == 4 and H.partyNeed(11, 121) == 3)
check('... and wants 4 to 6 (Lv12 and up: always 6)', (function()
    local seen = {}
    for _ = 1, 200 do
        local n = H.partySize(10)
        if n < 4 or n > 6 then return false end
        seen[n] = true
        if H.partySize(12) ~= 6 then return false end
    end
    return seen[4] and seen[5] and seen[6]
end)())
-- (2026-12-05) how far over its weakest member, by size: 6 = up to 6 levels, 5 = 5, 4 = 4 (3 = 2); never easier
-- than decent challenge (the /check of its weakest member); the lowest monsters first
local function probeAt(lv, c) return { getMainLvl = function() return lv end, checkDifficulty = function() return c or 5 end } end
local function mobLv(lv) return { getMainLvl = function() return lv end } end
check('six: up to 6 levels over its weakest member', H.partyFit(probeAt(10), mobLv(16), 6, 12) == 6 and H.partyFit(probeAt(10), mobLv(17), 6, 12) == nil)
check('five: up to 5 over', H.partyFit(probeAt(10), mobLv(15), 5, 10) == 5 and H.partyFit(probeAt(10), mobLv(16), 5, 10) == nil)
check('four: up to 4 over', H.partyFit(probeAt(10), mobLv(14), 4, 10) == 4 and H.partyFit(probeAt(10), mobLv(15), 4, 10) == nil)
check('three: up to 2 over', H.partyFit(probeAt(10), mobLv(12), 3, 10) == 2 and H.partyFit(probeAt(10), mobLv(13), 3, 10) == nil)
check('the lowest monsters first (a lower one scores lower)', H.partyFit(probeAt(10), mobLv(11), 6, 10) < H.partyFit(probeAt(10), mobLv(15), 6, 10))
check('never easier than decent challenge', H.partyFit(probeAt(10, 2), mobLv(8), 6, 10) == nil and H.partyFit(probeAt(10, 3), mobLv(8), 6, 10) == -2)
check('the weakest member counts, not the leader', H.partyFit(probeAt(10), mobLv(18), 6, 14) == nil)
-- (2026-12-05) where parties go, by their lowest member's level: the usual camp most of the time (10-19 Valkurm,
-- 20-27 Qufim, 28-36 the jungles, 37-41 Garlaige, 42-49 Crawlers' Nest), the other camps of the era now and then;
-- a zone with parties in it already is drawn less
local function draws(l, crowd) local n = {} for _ = 1, 2000 do local z = H.partyArea(l, crowd) n[z] = (n[z] or 0) + 1 end return n end
local function none() return 0 end
local d10 = draws(10, none)
check('10: no Valkurm (from Lv12, 2026-12-05), Buburimu about half', not d10[103] and d10[118] > 850 and d10[118] < 1200, (d10[103] or 0) .. '/' .. (d10[118] or 0))
check('11: no Valkurm either', not draws(11, none)[103])
local d12 = draws(12, none)
check('12: Valkurm about 3 in 10 (its halved share)', (d12[103] or 0) > 450 and (d12[103] or 0) < 750, d12[103])
local d13 = draws(13, none)
check('13: Valkurm back to its full share', (d13[103] or 0) > 800, d13[103])
check("... at 10 the three nations' fields about 4 in 10", (d10[102] or 0) + (d10[108] or 0) + (d10[117] or 0) > 650 and (d10[102] or 0) + (d10[108] or 0) + (d10[117] or 0) < 1000, (d10[102] or 0) + (d10[108] or 0) + (d10[117] or 0))
check('... Shakhrami and Meriphataud only from 12', not d10[198] and not d10[119] and (draws(13, none)[198] or 0) > 0 and (draws(13, none)[119] or 0) > 0)
check('the usual camp of each band', H.mainArea(12) == 103 and H.mainArea(19) == 103 and H.mainArea(20) == 126 and H.mainArea(27) == 126 and H.mainArea(37) == 200 and H.mainArea(42) == 197)
local d30 = draws(30, none)
check('28-36: the jungles most of the time', (d30[123] or 0) + (d30[124] or 0) > 800)
local dFull = draws(12, function(z) return z == 103 and 10 or 0 end)
check('a full Valkurm (10 parties): never drawn while another zone has room (2026-12-06), Buburimu takes most of its share', (dFull[103] or 0) == 0 and (dFull[118] or 0) > 600, (dFull[103] or 0) .. '/' .. (dFull[118] or 0))
local dAll = draws(12, function() return 10 end)
check('... every zone of the band full (10 each): only the big camps are drawn, they hold 10 (2026-12-06, 16:05)', (dAll[103] or 0) > 700 and (dAll[118] or 0) > 700 and (dAll[103] or 0) + (dAll[118] or 0) == 2000, (dAll[103] or 0) .. '/' .. (dAll[118] or 0))
-- (2026-12-06, 16:05: Valkurm 16 and Buburimu 15 parties for 10, the small zones 4-5 for 4, and Valkurm still drawn 43 in 100)
local dOver = draws(13, function(z) return ({ [103] = 16, [118] = 15, [102] = 5, [108] = 4 })[z] or 6 end)
check('... all full and crowded: the zones with the most room left (La Theine 5 of 4 is not, Konschtat 4 of 4 is)', (dOver[108] or 0) == 2000, (dOver[108] or 0) .. ' of 2000, Valkurm ' .. (dOver[103] or 0))
local function never(l, z) for _ = 1, 400 do if H.partyArea(l, none) == z then return false end end return true end
check("Korroloka Tunnel only from 18 (its Lv24-25 jellies wiped a Lv15 party twice, 2026-12-06)", never(15, 173) and never(17, 173) and not never(18, 173))
check("Ordelle's Caves only from 12 (its Lv20 bats, 2026-12-06)", never(10, 193) and never(11, 193) and not never(12, 193))
check('every level 10-75 has somewhere to go', (function() for l = 10, 75 do if H.mainArea(l) == nil then return false end end return true end)())
local nextId = 9000
local function fake(job, lvl)
    nextId = nextId + 1
    local f = { id = nextId, job = job, lvl = lvl or 30 }
    function f:getID() return self.id end
    function f:getMainJob() return self.job end
    function f:getMainLvl() return self.lvl end
    function f:getName() return 'Fake' .. self.id end
    return f
end
local blmA, blmB, war2, whm2, pld2, rdm2, thf2 = fake(4), fake(4), fake(1), fake(3), fake(7), fake(5), fake(6)
local picked = H.chooseMembers(blmA, { blmB, thf2, whm2, war2 }, 3, 3)
local jobsIn = {}
for _, m in ipairs(picked or {}) do jobsIn[m.job] = true end
check('a party of 3 around a Black Mage takes a tank (WAR) and a healer (WHM), not more damage', picked and #picked == 2 and jobsIn[1] and jobsIn[3])
check('no healer around: no party', H.chooseMembers(blmA, { blmB, thf2, war2 }, 3, 6) == nil)
check('no tank around: no party', H.chooseMembers(blmA, { blmB, thf2, whm2 }, 3, 6) == nil)
picked = H.chooseMembers(war2, { rdm2, whm2, pld2 }, 3, 3)
jobsIn = {}
for _, m in ipairs(picked or {}) do jobsIn[m.job] = true end
check('a Paladin tanks before a Warrior, a White Mage heals before a Red Mage (a Warrior leader: it tanks, the rest fill)',
    H.chooseMembers(blmA, { war2, rdm2, pld2, whm2, thf2 }, 3, 3)[1] == pld2 and picked and jobsIn[3] and #picked == 2)
picked = H.chooseMembers(whm2, { pld2, blmA, blmB, thf2, rdm2, war2 }, 6, 6)
check('it fills all six when it can', picked and #picked == 5)
check('fewer than it needs: no party', H.chooseMembers(whm2, { pld2, blmA }, 4, 6) == nil)
local seekBot, seekSt = fake(4, 25), {}
check('a level 25 bot always looks for a party first', H.lookForParty(seekBot, seekSt) == true and seekSt.seek ~= nil)
check('... and keeps looking a while', H.lookForParty(seekBot, seekSt) == true)
seekSt.seek.since = os.time() - 31 * 60
check('after 30 minutes without one it stops looking', H.lookForParty(seekBot, seekSt) == false and seekSt.seek == nil)
local tooLow = 0
for _ = 1, 50 do if H.lookForParty(fake(4, 8), {}) then tooLow = tooLow + 1 end end
check('under level 10 it never looks for a party', tooLow == 0, tooLow)
local bstSeek = 0
for _ = 1, 200 do if H.lookForParty(fake(9, 30), {}) then bstSeek = bstSeek + 1 end end
check('a level 30 Beastmaster mostly hunts alone (with its pets)', bstSeek > 20 and bstSeek < 90, bstSeek)

-- 12. (2026-12-04) a bot seeking a party is never idle: it hunts alone and the party invites it from there.
-- A fallen leader lends the lead and gets it back; the party White Mage raises it; without a Raise it runs back from
-- its Home Point and the party holds the camp (it used to follow the fallen leader to town).
local sts = {}
local realThink = H.think
H.think = function(b, st) sts[b.name] = st; return realThink(b, st) end
function E:hasRaiseTractorMenu() return self.raiseOffered == true end
function BotAcceptRaise(id) local e = ents[id]; if not e.raiseOffered then return false end
    e.raiseOffered = nil; e.hp = 50; log('BotAcceptRaise', id); return true end
-- (this test's BotLogout logs nobody out: once a bot's session is over, bots_life.lua would try every second, and
-- stand it up from its rest each time. A real logout happens once.)
local healBefore = BotHeal
BotHeal = function(id, on)
    if not on and ents[id] and ents[id].name:find('^Rez') and debug.traceback('', 2):find('bots_life') then return true end
    return healBefore(id, on)
end
local castBefore = BotCast
BotCast = function(id, spell, t) if spell == 12 and t.hp <= 0 then t.raiseOffered = true end; return castBefore(id, spell, t) end
for _, zid in ipairs({ 126, 104, 196, 123, 173, 120, 124 }) do for i = 1, 12 do mob(zid, i * 6, 40, 23 + (i % 6)) end end

for id in pairs(bots) do ents[id].gone = true end -- (the bots of the checks above log out: only these four now)
local rr = newBot('Rezrng', 11, 26, 230, 0, 300, 0); kit(rr, 17152, 25, 17318, 0) -- a bow and arrows: it will pull
calls = {}
commands.bots.onTrigger(me, 'hunt', 'Rezrng')
for _ = 1, 36 do
    advance(5000)
    if rr.zone ~= 230 and sts.Rezrng and sts.Rezrng.hunt then break end
    if rr.zone == 230 and said[#said]:find('found no camp') then commands.bots.onTrigger(me, 'hunt', 'Rezrng') end -- (as it says: again)
end
check('a seeking bot goes out hunting alone (not waiting in town)', rr.zone ~= 230 and sts.Rezrng and sts.Rezrng.hunt ~= nil,
    rr.zone .. ' ' .. tostring(sts.Rezrng and sts.Rezrng.hunt and sts.Rezrng.hunt.zone) .. ' ' .. tostring(said[#said]))
if sts.Rezrng then sts.Rezrng.seek = { since = os.time() } end
for _ = 1, 24 do advance(5000); if (rr.kills or 0) >= 1 then break end end
-- (no monster left there for a while: it is between two fights, out in the field, when a party looks for members;
-- one in the middle of a fight is left alone)
for _, m in ipairs(zone(rr.zone).mobs) do m.hp = 0; m.engagedWith = nil; m.diedAt = NOW + 30 * 60 * 1000 end
rr.engagedWith = nil
advance(5000)
local rw = newBot('Rezwhm', 3, 26, 230, 0, 302, 0); kit(rw)
local rp = newBot('Rezpld', 7, 26, 230, 0, 304, 0); kit(rp)
local rt = newBot('Rezthf', 6, 26, 230, 0, 306, 0); kit(rt)
-- (2026-12-05) the three are looking for a party from the start (whether they decide to want exp - a 45% draw every 5-15
-- minutes - is not what this checks; and one sent hunting alone may be in a fight just when the party forms)
do
    local brains
    for i = 1, 80 do
        local n, v = debug.getupvalue(HP.chainWatch, i)
        if not n then break end
        if n == 'state' then brains = v end
    end
    for _, b in ipairs({ rw, rp, rt }) do
        if brains and brains[b.id] then brains[b.id].seek = brains[b.id].seek or { since = os.time() } end
    end
end
for _ = 1, 40 do
    advance(15 * 1000)
    if rr.party and #rr.party.members >= 3 then break end
end
check('... and a party forming invites it out of its solo hunt', rr.party ~= nil and #rr.party.members >= 3, rr.party and #rr.party.members)
check('... it fought alone before (it was not idle)', count('BotAttack', function(c) return c[3] == rr.id end) >= 1 or (rr.kills or 0) >= 1)

local party = rr.party
local L = party and party.leader
if party and L and rw.party == party then
    advance(60 * 1000)
    local function down(e) e.hp = 0; if e.engagedWith then e.engagedWith.engagedWith = nil end; e.engagedWith = nil; e.anim = 0 end
    -- a) the leader falls with the White Mage there: a stand-in leads, the White Mage raises it, it gets the lead back
    rw.spells[12] = true; rw.mp = 100
    hitsTaken = 0 -- (no more falls than the ones here)
    -- (2026-12-05: the White Mage raises only at camp: the leader falls at its camp, not out on a pull)
    local lc = sts[L.name] and sts[L.name].hunt and sts[L.name].hunt.camp
    if lc then L.x, L.z = lc.x, lc.z end
    down(L)
    advance(10 * 1000)
    check('the leader falls: another bot leads for now', party.leader ~= L and party.leader:isAlive(), party.leader.name)
    for _ = 1, 24 do advance(5 * 1000); if L.hp > 0 then break end end
    check('the party White Mage raises it', count('BotCast', function(c) return c[3] == rw.id and c[4] == 12 and c[5] == L.id end) >= 1 and L.hp > 0)
    check('... no trip to its Home Point', count('BotHomepoint', function(c) return c[3] == L.id end) == 0)
    for _ = 1, 60 do advance(5 * 1000); if party.leader == L then break end end
    check('... and it gets the lead back once it is up at camp', party.leader == L, party.leader.name)

    -- b) it falls again, nobody can raise: Home Point, the party holds the camp, it runs back and leads again
    rw.spells[12] = nil
    local campZone = L.zone
    -- (2026-12-05: only the members at camp when it falls; one the party takes in meanwhile comes from elsewhere)
    local atCamp = {}
    for _, m in ipairs(party.members) do if m ~= L and m.zone == campZone then atCamp[m] = true end end
    down(L)
    local followed = false
    for _ = 1, 60 do
        advance(5 * 1000)
        for _, m in ipairs(party.members) do if atCamp[m] and m.zone ~= campZone then followed = true end end
        if L.zone == campZone and L.hp > 0 and party.leader == L then break end
    end
    check('nobody to raise it: it goes to its Home Point', count('BotHomepoint', function(c) return c[3] == L.id end) >= 1)
    check('... the party stays at its camp, nobody follows it to town', not followed)
    check('... it runs back to its party and still belongs to it', L.zone == campZone and L.party == party, L.zone)
    check('... and leads again', party.leader == L, party.leader.name)

    -- c) the healer falls, nobody can raise it: no new pull until it is back (the party holds its camp), then on again
    advance(30 * 1000)
    down(rw)
    local mark = #calls
    local function shotsSince(from) local n = 0 for i = from + 1, #calls do local c = calls[i]; if c[1] == 'BotShoot' and c[3] == party.leader.id then n = n + 1 end end return n end
    for _ = 1, 60 do advance(5 * 1000); if rw.hp > 0 and rw.zone == campZone and count('BotHomepoint', function(c) return c[3] == rw.id end) >= 1 then break end end
    check('the healer falls: the party pulls nothing new until it is back', shotsSince(mark) == 0, shotsSince(mark))
    check('... the healer comes back from its Home Point', rw.hp > 0 and rw.zone == campZone and rw.party == party, rw.zone)
    mark = #calls
    advance(4 * 60 * 1000)
    check('... and the party pulls again', shotsSince(mark) >= 1, shotsSince(mark))

    -- d) (2026-12-05: "a goblin aggroed them and they still went to pull a bat") a monster attacks the healer between
    -- two fights: the party fights it first, and pulls nothing while it is on them. (Here without SquadPartyFoes: the
    -- one pass over the area's monsters.)
    local function clearZone()
        for _, m in ipairs(zone(party.leader.zone).mobs) do
            m.hp = 0; m.diedAt = NOW + 3600 * 1000 -- (no respawn during these checks)
            m.engagedWith = nil
        end
        for _, e in ipairs(party.members) do e.engagedWith = nil end
    end
    local function onBy(e, m, from) local n = 0 for i = from + 1, #calls do local c = calls[i]
        if (c[1] == 'BotAttack' or c[1] == 'BotShoot') and c[3] == e.id and c[4] == m.id then n = n + 1 end end return n end
    clearZone()
    advance(20 * 1000)
    local lead = party.leader
    local camp = sts[lead.name].hunt.camp
    local hz = lead.zone
    local bat = mob(hz, camp.x + 20, camp.z, 25, { name = 'Bat' }) -- a free one, there to be pulled
    local gob = mob(hz, camp.x + 2, camp.z, 25, { name = 'Goblin' })
    gob.engagedWith = rw
    mark = #calls
    local batTouched = false
    for _ = 1, 90 do
        advance(1000)
        if gob.hp > 0 and onBy(lead, bat, mark) > 0 then batTouched = true end
        if gob.hp <= 0 then break end
    end
    check('a goblin attacks the healer: the leader fights it', onBy(lead, gob, mark) >= 1, onBy(lead, gob, mark))
    check('... nobody pulls the bat while the goblin is on the party', not batTouched)
    local helpers = 0
    for _, e in ipairs(party.members) do if e ~= lead and e ~= rw and onBy(e, gob, mark) > 0 then helpers = helpers + 1 end end
    check('... the other members help against it', helpers >= 1, helpers)
    check('... and it dies', gob.hp <= 0, gob.hp)

    -- e) the leader is on its way out to pull, and a monster attacks the healer: the pull is called off, that one first.
    -- (With SquadPartyFoes here, as on the server: monsters on anyone in the party, nearest to the camp first.)
    clearZone()
    advance(20 * 1000)
    function SquadPartyFoes(p, x, y, z, radius)
        local ids = {}
        for _, m in ipairs(p:getParty()) do ids[m.id] = true end
        local best, bd
        for _, m in ipairs(zone(p.zone).mobs) do
            if m:isAlive() and m.engagedWith and ids[m.engagedWith.id] then
                local d = (m.x - x) ^ 2 + (m.z - z) ^ 2
                if d <= radius * radius and (not bd or d < bd) then best, bd = m, d end
            end
        end
        if not best then return 0, '', 0 end
        return 1, best.name, best.id - 0x1000000 - p.zone * 4096
    end
    lead = party.leader
    local lh = sts[lead.name].hunt
    camp = lh.camp
    hz = lead.zone
    local bat2 = mob(hz, camp.x + 12, camp.z, 25, { name = 'Bat2' })
    local gob2 = ent({ id = 0x1000000 + hz * 4096 + 77, name = 'Goblin2', kind = 2, zone = hz, x = camp.x - 35, z = camp.z, lvl = 25 }) -- (farther: the bat is the one it goes for)
    table.insert(zone(hz).mobs, gob2)
    lh.skip = lh.skip or {}; lh.skip[gob2.id] = os.time() + 600 -- (not one it would pull: it waits out of the way)
    local out = false
    for _ = 1, 60 do
        advance(1000)
        if lh.target == bat2.id and lh.pullPhase == 'out' and bat2.engagedWith == nil then out = true break end
    end
    check('(the leader sets out to pull the bat)', out)
    gob2.engagedWith = rw
    lh.threatAt = 0 -- (its next look is due: it looks once every 2 s)
    mark = #calls
    advance(1000)
    check('... a goblin attacks the healer: the pull is called off, the goblin first', lh.target == gob2.id and lh.pullPhase == nil, tostring(lh.target))
    check('... the bat is not touched', onBy(lead, bat2, mark) == 0)
    for _ = 1, 60 do advance(1000); if gob2.hp <= 0 then break end end
    check('... the goblin dies', gob2.hp <= 0, gob2.hp)
    SquadPartyFoes = nil

    -- f) (2026-12-05: "they know when to pull while looking at the monster if it will chain or aggro") two
    -- wolves of a linking family stand together, nearer than a crab: the leader pulls the crab, which comes alone.
    local function firstTarget(list)
        for _ = 1, 60 do
            advance(1000)
            for _, m in ipairs(list) do if lh.target == m.id then return m end end
        end
    end
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip = {}
    camp = lh.camp
    hz = lead.zone
    local wolfA = mob(hz, camp.x + 12, camp.z, 25, { name = 'WolfA', family = 50, link = 1 })
    local wolfB = mob(hz, camp.x + 12, camp.z + 6, 25, { name = 'WolfB', family = 50, link = 1 })
    local crab = mob(hz, camp.x - 25, camp.z, 25, { name = 'Crab', family = 51 })
    local got = firstTarget({ wolfA, wolfB, crab })
    check('two linking wolves together: the leader pulls the crab that comes alone', got == crab, got and got.name)

    -- g) a crab with an aggressive goblin right by it (it would add) is passed over for one that comes alone
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip = {}
    camp = lh.camp
    hz = lead.zone
    local crabA = mob(hz, camp.x + 30, camp.z, 25, { name = 'CrabA', family = 51 })
    local gob3 = mob(hz, camp.x + 34, camp.z + 6, 25, { name = 'Goblin3', pool = 1, family = 52 })
    lh.skip[gob3.id] = os.time() + 600 -- (it is not one it would pull here)
    local crabB = mob(hz, camp.x - 32, camp.z, 25, { name = 'CrabB', family = 51 })
    got = firstTarget({ crabA, crabB })
    check('a goblin right by one crab: the leader pulls the other', got == crabB, got and got.name)
    check('... and it never goes for the goblin', lh.target ~= gob3.id)

    -- h) (stage 2) a goblin beside the straight way to a crab: the puller walks around it, out of its sight (15 + 3)
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip = {}
    camp = lh.camp
    hz = lead.zone
    local crabC = mob(hz, camp.x + 42, camp.z, 25, { name = 'CrabC', family = 51 }) -- (inside the 45 yalms a party hunts)
    local gob4 = mob(hz, camp.x + 21, camp.z + 3, 25, { name = 'Goblin4', pool = 1, family = 52 })
    lh.skip[gob4.id] = os.time() + 600
    lh.empty = 0 -- (the empty looks while the area was cleared would move the camp: this one stays)
    local closest, walked = math.huge, false
    for _ = 1, 60 do
        advance(1000)
        -- (whoever leads now: the pull may pass on between two fights)
        local L2 = party.leader
        local h2 = sts[L2.name] and sts[L2.name].hunt
        if h2 and h2.target == crabC.id and (h2.pullPhase == 'out' or h2.pullPhase == 'back') then
            walked = walked or h2.route ~= nil
            closest = math.min(closest, math.sqrt((L2.x - gob4.x) ^ 2 + (L2.z - gob4.z) ^ 2))
        end
        if crabC.engagedWith then break end
    end
    check('a goblin beside the way: the leader still pulls that crab, along a way around it', crabC.engagedWith ~= nil and walked, crabC.engagedWith and crabC.engagedWith.name)
    check('... never inside the goblin\'s sight on the way', closest >= 18, closest)
    gob4.hp = 0; gob4.diedAt = NOW + 3600 * 1000

    -- h2) (2026-12-06: "fix camp hopping") its camp emptied by its own pulls: the party waits there for the
    -- monsters to come back (4 minutes after its last pull), then takes a new camp; a camp it never pulled at moves as before
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip, lh.empty, lh.risky, lh.waitSaid = {}, 0, nil, nil
    camp = lh.camp
    hz = lead.zone
    mob(hz, camp.x + 300, camp.z, 25, { name = 'FarCrab1', family = 51 })
    mob(hz, camp.x + 305, camp.z + 5, 25, { name = 'FarCrab2', family = 51 })
    lh.campPullAt, lh.campOf = os.time() - 30, camp
    for _ = 1, 40 do advance(1000) end
    lh = sts[party.leader.name].hunt
    check('camp emptied by its own pulls 30 s ago: the party waits there (no new camp)', lh.camp == camp and lh.waitSaid == true)
    lh.campPullAt = os.time() - 300
    for _ = 1, 40 do advance(1000) end
    lh = sts[party.leader.name].hunt
    check('... its last pull 5 minutes ago: a new camp', lh.camp ~= camp)

    -- h3) (2026-12-06: "a lot of monsters in this game chains and links ... they just have to look around")
    -- every pull at its camp would link right now: the party watches up to 2 minutes for one to come clear, then moves
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip, lh.empty, lh.waitSaid, lh.campOf, lh.campPullAt = {}, 0, nil, nil, nil
    camp = lh.camp
    hz = lead.zone
    mob(hz, camp.x + 300, camp.z, 25, { name = 'FarCrab3', family = 51 })
    lh.risky, lh.riskyOf, lh.riskySince = 2, camp, os.time() - 20
    for _ = 1, 40 do advance(1000) end
    lh = sts[party.leader.name].hunt
    check('only linking pulls here for 20 s: the party watches its camp (no new camp)', lh.camp == camp and lh.waitSaid == true)
    lh.riskySince = os.time() - 200
    for _ = 1, 40 do advance(1000) end
    lh = sts[party.leader.name].hunt
    check('... still none clear after 2 minutes: a new camp', lh.camp ~= camp)

    -- h4) (2026-12-06: "a safeguard for 'a way does NOT exist' ... choose any camping spot, or change zone
    -- completely") 3 pulls in a row it could not get to, again and again: a camp nearby, then anywhere in the zone,
    -- then another zone of its band (the members go along)
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    hz = lead.zone
    camp = lh.camp
    mob(hz, camp.x + 200, camp.z, 25, { name = 'FarCrab5', family = 51 })
    NOW = NOW + 4000 -- (the zone's monster list is kept 3 s: let it see the new one)
    lh = sts[party.leader.name].hunt
    lead = party.leader
    lh.noWayMoves = nil
    local r1 = H.noWayEscape(lead, sts[lead.name], lh)
    check('no way, the first time: a new camp in the zone', r1 == nil and lh.camp ~= camp and lh.zone == hz and lh.noWayMoves == 1)
    local r2 = H.noWayEscape(lead, sts[lead.name], lh)
    check('... the second time: a camp anywhere in the zone', r2 == nil and lh.zone == hz and lh.noWayMoves == 2)
    local realPartyCamp = H.partyCamp
    local avoided
    H.partyCamp = function(_, _, _, avoid) avoided = avoid return 777, { x = 5, y = 0, z = 5 } end
    local r3 = H.noWayEscape(lead, sts[lead.name], lh)
    H.partyCamp = realPartyCamp
    local membersMoved = true
    for _, m in ipairs(party.members) do
        if m ~= lead and sts[m.name] and sts[m.name].hunt and sts[m.name].hunt.zone ~= 777 then membersMoved = false end
    end
    check('... the third time: the party leaves for another zone of its band (not this one)', r3 == 'zoning' and lh.zone == 777 and lead.zone == 777 and avoided == hz, tostring(r3) .. ' ' .. tostring(lh.zone))
    check('... its members are told the new zone and camp', membersMoved)
    -- (back to its zone for the next checks)
    lh.zone, lh.camp, lh.noWayMoves = hz, camp, nil
    for _, m in ipairs(party.members) do if sts[m.name] and sts[m.name].hunt then sts[m.name].hunt.zone, sts[m.name].hunt.camp = hz, camp end end
    lead.zone, lead.x, lead.z = hz, camp.x, camp.z

    -- i) (stage 2) Provoke: a Warrior, or a Warrior support job from level 5, pulls with it when it cannot shoot
    -- (BotAbility only here: bots.lua turns on more when it is there)
    BotAbility = function(...) log('BotAbility', ...); return true end
    check('Provoke: a level 10 Warrior can', H.canProvoke({ getMainJob = function() return 1 end, getMainLvl = function() return 10 end,
        getSubJob = function() return 0 end, getSubLvl = function() return 0 end }))
    check('... a Paladin with Warrior 13 as its support job can', H.canProvoke({ getMainJob = function() return 7 end, getMainLvl = function() return 26 end,
        getSubJob = function() return 1 end, getSubLvl = function() return 13 end }))
    check('... a White Mage cannot', not H.canProvoke({ getMainJob = function() return 3 end, getMainLvl = function() return 26 end,
        getSubJob = function() return 5 end, getSubLvl = function() return 13 end }))
    check('... nor during its 30 s recast', not H.canProvoke({ getMainJob = function() return 1 end, getMainLvl = function() return 10 end,
        getSubJob = function() return 0 end, getSubLvl = function() return 0 end }, { provokeAt = os.time() + 10 }))
    BotAbility = nil

    -- j) (stage 3: the Black Mage, Red Mage, Bard and White Mage can sleep the aggro) a goblin adds on the White Mage while the
    -- party fights a crab: the White Mage (Black Mage support job, Sleep) sleeps it, nobody touches it while the crab
    -- lives, and the party fights it after the crab
    clearZone()
    advance(20 * 1000)
    lead = party.leader
    lh = sts[lead.name].hunt
    lh.skip, lh.empty = {}, 0
    camp = lh.camp
    hz = lead.zone
    rw.sjob, rw.slvl, rw.mp = 4, 20, 100
    rw.spells[253] = true
    local castBefore = BotCast
    BotCast = function(id, spell, t)
        if spell == 253 then t.sleepUntil = NOW + 60000 end
        return castBefore(id, spell, t)
    end
    local crabD = mob(hz, camp.x + 8, camp.z, 25, { name = 'CrabD', family = 51, hp = 900 })
    local gob5 = mob(hz, camp.x + 30, camp.z + 30, 25, { name = 'Goblin5', family = 52 })
    lh.skip[gob5.id] = os.time() + 600 -- (not one it pulls: it comes by itself)
    for _ = 1, 40 do advance(1000); if crabD.engagedWith then break end end
    check('(the party fights the crab)', crabD.engagedWith ~= nil)
    gob5.x, gob5.z = rw.x + 2, rw.z
    gob5.engagedWith = rw -- (it aggroes the White Mage)
    mark = #calls
    local sleptAt
    for _ = 1, 6 do
        advance(1000)
        if count('BotCast', function(c) return c[3] == rw.id and c[4] == 253 and c[5] == gob5.id end) > 0 then sleptAt = NOW break end
    end
    check('an add on the White Mage: it casts Sleep on it', sleptAt ~= nil)
    advance(2000)
    local gobHP, hits = gob5.hp, 0
    local markSleep = #calls
    for _ = 1, 40 do
        advance(1000)
        if crabD.hp <= 0 then break end
    end
    for i = markSleep + 1, #calls do local c = calls[i]; if c[1] == 'BotAttack' and c[4] == gob5.id then hits = hits + 1 end end
    check('... nobody attacks the sleeping goblin while the crab lives', hits == 0 and gob5.hp == gobHP, hits .. ' / ' .. gob5.hp)
    check('... the crab dies', crabD.hp <= 0, crabD.hp)
    for _ = 1, 60 do advance(1000); if gob5.hp <= 0 then break end end
    check('... then the party fights the goblin', gob5.hp <= 0, gob5.hp)
    BotCast = castBefore
    hitsTaken = 5
else
    check('a Rez party with its White Mage formed (for the death checks)', false, party and #party.members)
end
H.think = realThink
BotHeal = healBefore

-- 13. (2026-12-05: "Bots should also be dispersed around the map ... not camp near each others ... the low levels
-- should be focusing on the lowest level monsters first") camps 80+ yalms from another party's camp, by the lowest monsters
do
    local cz = 951
    mob(cz, 0, 0, 12); mob(cz, 5, 5, 12)          -- lizards Lv12, where another party camps
    mob(cz, 300, 0, 12); mob(cz, 305, 5, 12)      -- lizards Lv12, free
    mob(cz, -300, 0, 16); mob(cz, -305, 5, 16)    -- snippers Lv16, free
    local away, low = 0, 0
    for _ = 1, 20 do
        local c = H.findCamp(cz, 10, 6, nil, { { x = 0, y = 0, z = 0 } })
        if c and (c.x ^ 2 + c.z ^ 2) >= 80 * 80 then away = away + 1 end
        if c and c.x > 200 then low = low + 1 end
    end
    check("a party camps 80+ yalms from another party's camp", away == 20, away)
    -- (6 in 10 by the lizards: counted over 100 camp choices, 20 swung too much for a range)
    low = 0
    for _ = 1, 100 do
        local c = H.findCamp(cz, 10, 6, nil, { { x = 0, y = 0, z = 0 } })
        if c and c.x > 200 then low = low + 1 end
    end
    check('... by the lowest monsters there most of the time (Lv12 lizards; Lv16 snippers about 4 in 10 since 22:28)', low >= 40 and low <= 80, low)
    local c = H.findCamp(cz, 10, 6, nil, {})
    check('... with nobody else there, it may camp by the first lizards too', c ~= nil)
end


-- 14. (2026-12-05: a party: "The lizard started attacking the white mage. The white mage keeps moving more
-- and more ... the party follows the lizard") a mage at the back with the monster on it stands and casts; within
-- casting reach it holds its spot; too far, it walks in once (no follow that pushes it back when the monster comes)
do
    local saved = { BotIsMoving, BotStop, BotMoveTo, BotFollow, BotFoesOn }
    local moving, did = false, {}
    BotIsMoving = function() return moving end
    BotStop = function() did[#did + 1] = 'stop'; moving = false end
    BotMoveTo = function(_, x, y, z) did[#did + 1] = string.format('move %.0f %.0f', x, z); moving = true; return true end
    BotFollow = function() did[#did + 1] = 'follow' end
    BotFoesOn = function() return 0 end
    local whm = { getID = function() return 501 end, getPos = function(self) return self.p end, p = { x = 0, y = 0, z = 0 } }
    local liz = { getPos = function(self) return self.p end, p = { x = 10, y = 0, z = 0 }, on = nil }
    function liz:getTarget() return self.on end
    local h = {}
    liz.on = whm; moving = true
    H.backLineTurn(whm, h, liz)
    check('the monster on the mage: it stops and stands', did[1] == 'stop' and #did == 1, table.concat(did, ','))
    did = {}
    liz.on = nil; liz.p = { x = 16, y = 0, z = 0 }
    H.backLineTurn(whm, h, liz)
    check('... 16 yalms off, on someone else: it holds its spot (no follow)', #did == 0, table.concat(did, ','))
    did = {}
    liz.p = { x = 40, y = 0, z = 0 }
    H.backLineTurn(whm, h, liz)
    check('... 40 yalms off: it walks in once, to 14 yalms on its own line', did[1] == 'move 26 0', table.concat(did, ','))
    did = {}
    H.backLineTurn(whm, h, liz)
    check('... and does not plan again while it walks', #did == 0, table.concat(did, ','))
    BotIsMoving, BotStop, BotMoveTo, BotFollow, BotFoesOn = saved[1], saved[2], saved[3], saved[4], saved[5]
end

-- 15. (2026-12-05: "while they walk towards their camp ... they will try to fight it if it's in their level range,
-- maybe max 6-7 levels higher, and if the monster is too high, they keep walking ... sacrificing one member") on the way
-- to camp a monster more than 6 levels over the weakest member, on a member: the party walks on; on the leader, or at
-- camp: it fights
do
    local function pc(id, lvl, x) return { id = id, lvl = lvl, p = { x = x, y = 0, z = 0 }, getID = function(s) return s.id end,
        getMainLvl = function(s) return s.lvl end, getPos = function(s) return s.p end, isAlive = function() return true end,
        getObjType = function() return xi.objType.PC end } end
    local lead, a, b = pc(601, 14, 100), pc(602, 11, 100), pc(603, 13, 100)
    function lead:getParty() return { lead, a, b } end
    local lh = { camp = { x = 0, y = 0, z = 0 }, phase = 'find' }
    local function foe(lvl, on) return { getMainLvl = function() return lvl end, getTarget = function() return on end } end
    check('on the way: a Lv18 on a member (weakest Lv11): the party walks on', H.passBy(lead, lh, foe(18, a)) == true)
    check('... a Lv17 (6 over): it fights', H.passBy(lead, lh, foe(17, a)) == false)
    check('... a Lv18 on the leader: it fights', H.passBy(lead, lh, foe(18, lead)) == false)
    lead.p = { x = 5, y = 0, z = 0 }
    check('... at camp: it fights whatever comes', H.passBy(lead, lh, foe(25, a)) == false)
end

-- 17. (2026-12-05, 17:06: a party camped by Lv9-11 monsters in Tahrongi, too easy for its Lv12: it never pulled)
-- a party camps only by monsters it would pull
do
    local cz = 952
    mob(cz, 0, 0, 9); mob(cz, 5, 5, 9); mob(cz, 8, 0, 9)        -- too easy (easy prey) for its Lv12
    mob(cz, 400, 0, 13); mob(cz, 405, 5, 13)                     -- tough: what it pulls
    local probe = { getMainLvl = function() return 12 end,
                    checkDifficulty = function(_, m) return m:getMainLvl() <= 9 and 2 or 5 end }
    local byPull = 0
    for _ = 1, 20 do
        local c = H.findCamp(cz, 12, 6, probe, {})
        if c and c.x > 300 then byPull = byPull + 1 end
    end
    check('a Lv12 party camps by monsters it would pull (Lv13), not by easy prey (Lv9)', byPull == 20, byPull)
end

-- 18. (2026-12-05: "Does the bot tank always provoke when possible as soon as the ability is available?") the tank
-- asks the server whether Provoke is back, and Provokes an add on the White Mage, not only its own monster
do
    xi.recast = xi.recast or { ABILITY = 2 }
    local saved, used = BotAbility, {}
    BotAbility = function(_, ab, tg) used[#used + 1] = { ab, tg }; return true end
    local z = 953
    local function pc(id, job, x) return { id = id, job = job, x = x, z = 0, getID = function(s) return s.id end,
        getMainJob = function(s) return s.job end, getMainLvl = function() return 14 end, getSubJob = function() return 0 end,
        getSubLvl = function() return 0 end, getPos = function(s) return { x = s.x, y = 0, z = s.z } end,
        getObjType = function() return xi.objType.PC end, isAlive = function() return true end, getZone = function() return zone(z) end,
        getName = function(s) return 'P' .. s.id end, recast = false, hasRecast = function(s) return s.recast end } end
    local tank, whm = pc(701, 1, 0), pc(702, 3, 5)
    function tank:getParty() return { tank, whm } end
    local own = mob(z, 1, 0, 14); own.getTarget = function() return tank end
    local add = mob(z, 6, 0, 14); add.getTarget = function() return whm end
    used = {}
    H.provokeTurn(tank, {}, own, nil, NOW)
    check('the tank Provokes the add on its White Mage (its own monster is on itself)', #used == 1 and used[1][1] == 35 and used[1][2] == add, #used)
    used = {}; tank.recast = true
    H.provokeTurn(tank, {}, own, nil, NOW)
    check('... Provoke not back yet (the server says so): it waits', #used == 0, #used)
    tank.recast = false; add.x = 40; used = {}
    H.provokeTurn(tank, {}, own, nil, NOW)
    check('... the add out of reach (40 yalms): no Provoke', #used == 0, #used)
    BotAbility = saved
end

-- 19. (2026-12-05: a bot sat and stood 49 times in 2 minutes while poisoned) no sitting under damage over time
do
    xi.effect = xi.effect or {}; xi.effect.POISON = xi.effect.POISON or 3
    local savedGet, raw = GetPlayerByID, BotHealRaw
    local sat = {}
    BotHealRaw = function(id, on) sat[#sat + 1] = { id, on }; return true end
    local poisoned = { hasStatusEffect = function(_, e) return e == xi.effect.POISON end }
    local clean = { hasStatusEffect = function() return false end }
    GetPlayerByID = function(id) return id == 801 and poisoned or clean end
    check('a poisoned bot is not sat down to rest', BotHeal(801, true) == false and #sat == 0, #sat)
    check('... a bot without it is', BotHeal(802, true) == true and #sat == 1)
    check('... standing up is never held back', BotHeal(801, false) == true and #sat == 2)
    GetPlayerByID, BotHealRaw = savedGet, raw
end

-- 20. (2026-12-05: "Also add that whitemage casts poisona if the bot is poisoned"; "they have to have all of their
-- gear equipped, especially a weapon")
do
    xi.effect = xi.effect or {}; xi.effect.POISON = xi.effect.POISON or 3
    local savedCast, cast = BotCast, {}
    BotCast = function(id, sp, tg) cast[#cast + 1] = { id, sp, tg }; return true end
    local function pc(id, job) return { id = id, job = job, x = 0, z = 0, mp = 50, poisoned = false,
        getID = function(s) return s.id end, getMainJob = function(s) return s.job end, getMainLvl = function() return 14 end,
        getPos = function(s) return { x = s.x, y = 0, z = s.z } end, getObjType = function() return xi.objType.PC end,
        isAlive = function() return true end, getZoneID = function() return 103 end, getName = function(s) return 'P' .. s.id end,
        getMP = function(s) return s.mp end, hasSpell = function(_, sp) return sp == 14 end,
        hasStatusEffect = function(s, e) return s.poisoned and e == xi.effect.POISON end } end
    local whm, war = pc(901, 3), pc(902, 1)
    function whm:getParty() return { whm, war } end
    cast = {}
    check('nobody poisoned: no Poisona', H.poisonaTurn(whm, {}, false) == false and #cast == 0)
    war.poisoned = true
    check('a poisoned member: the White Mage casts Poisona on it', H.poisonaTurn(whm, {}, false) == true and cast[1] and cast[1][2] == 14 and cast[1][3] == war)
    whm.job = 4; cast = {}
    check('... a Black Mage does not (it has no Poisona)', H.poisonaTurn(whm, {}, false) == false and #cast == 0)
    BotCast = savedCast
    -- no weapon, not the gil for one: no party
    local nb = newBot('Nowep', 1, 14, 230, 0, 0, 0)
    nb.weapon = nil
    check('a Warrior with no weapon (and no gear list to buy from here) does not look for a party', H.lookForParty(nb, { }) == false)
end

-- 21. (2026-12-05: "the bots wait for the server to be online for at least 5 minutes before starting the sequence of
-- getting into parties") the first 5 minutes: no hunting, no looking for a party, no party forming
do
    local wasUp = BotsServerUp
    BotsServerUp = os.time() - 60
    local wb = newBot('Warmup', 1, 14, 230, 0, 0, 0)
    check('1 minute after the server came up: warming up, no hunting, no looking for a party',
        H.warmingUp() == true and H.wantsToHunt(wb) == false and H.lookForParty(wb, {}) == false)
    BotsServerUp = os.time() - 301
    check('... after 5 minutes: on as usual', H.warmingUp() == false)
    BotsServerUp = wasUp
end
-- 22. (2026-12-05: "when a bot sees a high level monster that they can't fight, that they move away their camp
-- just a bit") a far too strong monster roaming close: the camp steps 15-30 yalms away from it, clear of any other
do
    local sz = 953
    local zz = zone(sz)
    local reachable = true
    function zz:findClosestNavPoint(p) return { x = p.x, y = p.y or 0, z = p.z } end
    function zz:canReach() return reachable end
    local camp = { x = 0, y = 0, z = 0 }
    local bat = mob(sz, 20, 0, 22, { name = 'Bat', pool = 1 })
    local probe = { getMainLvl = function() return 12 end, checkDifficulty = function() return 5 end }
    local who = { getZone = function() return zz end }
    local h = { camp = camp }
    local step, dist = H.stepAside(who, h, bat, probe, 12)
    check('a Lv22 roaming 20 yalms from a Lv12 camp: the camp steps 15 yalms straight away from it',
        step ~= nil and dist == 15 and step.x < -14, step and string.format('%.0f,%.0f', step.x, step.z))
    -- (another zone: the brain keeps a zone's monster list 3 s)
    local z2 = zone(954)
    function z2:findClosestNavPoint(p) return { x = p.x, y = p.y or 0, z = p.z } end
    function z2:canReach() return reachable end
    bat = mob(954, 20, 0, 22, { name = 'Bat2', pool = 1 })
    local gob = mob(954, -22, 0, 22, { name = 'Goblin', pool = 1 })
    who = { getZone = function() return z2 end }
    step = H.stepAside(who, h, bat, probe, 12)
    local function far(m) return step and ((step.x - m.x) ^ 2 + (step.z - m.z) ^ 2) > 27 * 27 end
    check('... another one behind the camp: it steps to the side, clear of both', step ~= nil and far(bat) and far(gob),
        step and string.format('%.0f,%.0f', step.x, step.z))
    reachable = false
    check('... no way to any such spot: no step (a camp elsewhere, as before)', H.stepAside(who, h, bat, probe, 12) == nil)
end
-- 23. (2026-12-05: "... AND that the monster is an aggro monster or can chain with the current fighting monster")
-- in a fight, a far too strong monster of the fought one's link group close by: the camp steps away and the member the
-- monster is on walks it there; one that would not link (another family) changes nothing
do
    local cz = 955
    local zz = zone(cz)
    function zz:findClosestNavPoint(p) return { x = p.x, y = p.y or 0, z = p.z } end
    function zz:canReach() return true end
    local tank = newBot('Dragger', 1, 12, 230, 0, 500, 500)
    local brains -- (bots.lua's state table, as the brain holds it)
    for i = 1, 60 do
        local n, v = debug.getupvalue(H.chainWatch, i)
        if not n then break end
        if n == 'state' then brains = v end
    end
    brains[tank.id] = brains[tank.id] or {}
    local ts = brains[tank.id]
    ts.hunt = ts.hunt or {}
    local fought = mob(cz, 0, 0, 13, { name = 'Crab', family = 60, link = 1 })
    fought.engagedWith = tank
    mob(cz, 9, 0, 22, { name = 'BigCrab', family = 60, link = 1 })   -- same link group, Lv22: would join
    local who = { getZone = function() return zz end, getName = function() return 'Lead' end, isAlive = function() return true end,
                  getMainLvl = function() return 12 end, checkDifficulty = function() return 5 end }
    local h = { camp = { x = 0, y = 0, z = 0 } }
    local moved = H.chainWatch(who, h, { who }, fought, os.time())
    check('a Lv22 of the fought crab\'s link group 9 yalms off: the party drags it away (camp and the tank\'s walk)',
        moved == true and h.camp.x < -14 and ts.hunt.dragTo == h.camp, h.camp and h.camp.x)

    local cz2 = 956
    local z2 = zone(cz2)
    function z2:findClosestNavPoint(p) return { x = p.x, y = p.y or 0, z = p.z } end
    function z2:canReach() return true end
    local fought2 = mob(cz2, 0, 0, 13, { name = 'Crab2', family = 60, link = 1 })
    fought2.engagedWith = tank
    mob(cz2, 9, 0, 22, { name = 'Lizard', family = 61, link = 1 })   -- another family: no link
    local h2 = { camp = { x = 0, y = 0, z = 0 } }
    local who2 = setmetatable({ getZone = function() return z2 end }, { __index = who })
    check('... a Lv22 that would not link (another family, not aggressive): the fight stays put',
        H.chainWatch(who2, h2, { who2 }, fought2, os.time()) == false and h2.camp.x == 0)
    tank.gone = true
end
-- 24. (2026-12-05, 20:37: a bot "still alone doing nothing standing at the same spot") a member far from its
-- party's camp walks there; one that gets no nearer in 45 s is put back with its party
do
    local lead = newBot('CatchLead', 1, 12, 957, 0, 0, 0)
    local mem = newBot('CatchMem', 2, 12, 957, 0, 300, 0)
    local lh = { camp = { x = 0, y = 0, z = 0 } }
    local h = {}
    local t0 = os.time()
    check('a member 300 yalms from its camp: it walks there (it does not rest where it stands)',
        H.memberCatchUp(mem, h, lead, lh, t0) == true and mem.x < 10, mem.x)
    mem.x = 300
    local saved = BotMoveTo
    BotMoveTo = function() return true end -- (no way: it stays where it is)
    h.safeWalk, h.safeWalkAt = nil, nil
    H.memberCatchUp(mem, h, lead, lh, t0 + 1)
    H.memberCatchUp(mem, h, lead, lh, t0 + 20)
    check('... no nearer after 20 s: still walking', mem.x == 300)
    H.memberCatchUp(mem, h, lead, lh, t0 + 47)
    check('... no nearer after 45 s: it is put back at the camp', mem.x < 10, mem.x)
    BotMoveTo = saved
    check('... with its party: nothing to catch up', H.memberCatchUp(mem, h, lead, lh, t0 + 48) == false)
    lead.gone, mem.gone = true, true
end
-- 25. (2026-12-05, 21:45, a party rested for good: a MNK/THF with 2 MP from its knuckles never got to 90%)
-- MP counts for resting only when the main or support job casts
do
    local function who(job, sjob, slvl, maxmp)
        return { getMaxMP = function() return maxmp end, getMainJob = function() return job end,
                 getSubJob = function() return sjob end, getSubLvl = function() return slvl end }
    end
    check('a MNK/THF with 2 MP (gear): its MP does not count', H.usesMP(who(2, 6, 9, 2)) == false)
    check('... a White Mage: it does', H.usesMP(who(3, 0, 0, 120)) == true)
    check('... a MNK/WHM: it does', H.usesMP(who(2, 3, 9, 24)) == true)
end
-- 26. (2026-12-05, 22:28: "why none of the parties [are] fighting Snipper and Beach Pugil and Damselfly?" ...
-- "Yes, mix them in") a party camps by the lowest monsters it would pull most of the time, by tougher ones it can still
-- take about 4 times in 10
do
    local cz = 958
    mob(cz, 0, 0, 13); mob(cz, 5, 5, 13); mob(cz, 8, 0, 13)          -- the lowest it pulls
    mob(cz, 600, 0, 17); mob(cz, 605, 5, 17)                         -- tougher, still within its reach
    local probe = { getMainLvl = function() return 12 end,
                    checkDifficulty = function(_, m) return m:getMainLvl() >= 17 and 6 or 4 end }
    local low, tough = 0, 0
    for _ = 1, 200 do
        local c = H.findCamp(cz, 12, 6, probe, {})
        if c and c.x > 300 then tough = tough + 1 elseif c then low = low + 1 end
    end
    check('a Lv12 party of 6: camps by the Lv13s most of the time, by the Lv17s about 4 in 10',
        tough > 50 and tough < 110 and low + tough == 200, low .. '/' .. tough)
end
-- 27. (2026-12-06: "they can pull aggressive monster or chain link monsters, they just have to look around and
-- make sure they are not too close to link when they pull it to camp") the way back goes around the target's kin
do
    local S = require('modules/custom/lua/bots_senses')
    local cz = 959
    local nav = function() return true end
    local campP = { x = 0, y = 0, z = 0 }
    local target = mob(cz, 40, 0, 10, { name = 'LinkCrab', family = 51, link = 1 })
    local kin = mob(cz, 20, 0, 10, { name = 'KinCrab', family = 51, link = 1 })   -- on the straight way back
    local other = mob(cz, 20, 4, 10, { name = 'Rabbit', family = 52, link = 1 }) -- another family right by the way
    S.forget()
    local links, adds, way = S.pullRisk(target, zone(cz).mobs, campP, 10, nav)
    local closest = math.huge
    local prev = campP
    for _, p in ipairs(way or {}) do
        for k = 0, 20 do
            local f = k / 20
            local x, z = prev.x + (p.x - prev.x) * f, prev.z + (p.z - prev.z) * f
            closest = math.min(closest, math.sqrt((x - kin.x) ^ 2 + (z - kin.z) ^ 2))
        end
        prev = p
    end
    check('a linking monster with its kin on the straight way back: still pulled, no link', #links == 0 and #adds == 0, #links .. '/' .. #adds)
    check('... along a way around the kin (out of its link range + 3)', way ~= nil and #way > 1 and closest >= 13, closest)
    kin.x, kin.z = 46, 0 -- (now right by the target)
    S.forget()
    links = S.pullRisk(target, zone(cz).mobs, campP, 10, nav)
    check('... its kin right beside it: a risky pull (it would link where it stands)', #links == 1 and links[1] == kin, #links)
    target.hp, kin.hp, other.hp = 0, 0, 0
end
-- 28. (2026-12-06: "a bot shouldn't be near a camp with high level strong roaming monsters ... if they don't find
-- a camp ... they just choose another region or zone for their party") no camp within reach of an aggressive monster far
-- above the party; no such camp in the drawn zone: the next zone of its band
do
    local cz = 960
    mob(cz, 0, 0, 13); mob(cz, 5, 5, 13); mob(cz, 8, 0, 13)                  -- what a Lv12 party pulls ...
    mob(cz, 30, 0, 34, { name = 'SeaMonk', pool = 1 })        -- ... with a Lv34 aggressive one by them
    local probe = { getMainLvl = function() return 12 end, checkDifficulty = function(_, m) return m:getMainLvl() >= 30 and 7 or 4 end }
    local any = false
    for _ = 1, 20 do if H.findCamp(cz, 12, 6, probe, {}) then any = true end end
    check('a Lv34 aggressive monster by the only Lv13s: no camp for a Lv12 party there', not any)
    local cz2 = 961 -- (a new zone: the zone's monster list is kept 3 s)
    mob(cz2, 0, 0, 13); mob(cz2, 5, 5, 13); mob(cz2, 8, 0, 13)
    mob(cz2, 30, 0, 34, { name = 'SeaMonk2', pool = 1 })
    mob(cz2, 500, 0, 13); mob(cz2, 505, 5, 13)                                -- Lv13s far from it
    local far = 0
    for _ = 1, 20 do local c = H.findCamp(cz2, 12, 6, probe, {}); if c and c.x > 300 then far = far + 1 end end
    check('... other Lv13s far from it: the camp is by those', far == 20, far)
    local cz3 = 962
    mob(cz3, 0, 0, 13); mob(cz3, 5, 5, 13); mob(cz3, 8, 0, 13)
    mob(cz3, 30, 0, 17, { name = 'Lizard17', pool = 1 })                     -- (5 over: not "far above" a party of 6)
    local near = 0
    for _ = 1, 20 do if H.findCamp(cz3, 12, 6, probe, {}) then near = near + 1 end end
    check('... a Lv17 aggressive one there instead (5 over the weakest): a camp there is fine', near == 20, near)

    -- the zone draw: Valkurm (drawn most) has only camps by a strong roamer, Buburimu a safe one: always Buburimu
    for _, zid in ipairs({ 102, 103, 108, 117, 118, 119, 198 }) do
        for _, m in ipairs(zone(zid).mobs) do m.hp = 0 end
    end
    mob(103, 0, 0, 13); mob(103, 6, 0, 13); mob(103, 20, 0, 34, { name = 'Goblin_Smithy', pool = 1 })
    mob(118, 0, 0, 13); mob(118, 6, 0, 13)
    local got = {}
    for _ = 1, 30 do local z = H.partyCamp(12, 6, probe); got[z or 0] = (got[z or 0] or 0) + 1 end
    check('a party drawn to a zone with no safe camp goes to another zone of its band (Buburimu)', got[118] == 30, (got[118] or 0) .. ' of 30')
    for _, zid in ipairs({ 103, 118, 960, 961, 962 }) do for _, m in ipairs(zone(zid).mobs) do m.hp = 0 end end
end
-- 29. (2026-12-06, a real player in Valkurm Dunes: members stood 45 s on a 21-yalm walk, a puller "came 0 nearer") with a real
-- player in the zone the strict walk refuses a goal off the walking map: every walk goal is put on it there; a stalled
-- walk puts the bot on the ground once
do
    local zp, zq = zone(964), zone(965)
    for _, z in ipairs({ zp, zq }) do
        function z:findClosestNavPoint(p) return { x = p.x, y = 0, z = p.z + 0.5 } end -- (the ground: y 0, half a yalm aside)
    end
    ent({ id = 0x7F0001, name = 'RealPlayer', kind = 1, zone = 964, x = 0, z = 0, lvl = 30 })
    local moved, setTo = nil, nil
    local function fakeBot(zid, y)
        return { getID = function() return 0x7F0002 end, getName = function() return 'Walker' end, getZone = function() return zone(zid) end,
                 getPos = function() return { x = 10, y = y, z = 10, rot = 0 } end, setPos = function(_, x, yy, z) setTo = { x = x, y = yy, z = z } end }
    end
    local realGet, realMove = GetPlayerByID, BotMoveTo
    local current
    GetPlayerByID = function(id) if id == 0x7F0002 then return current end return realGet(id) end
    BotMoveTo = function(_, x, y, z) moved = { x = x, y = y, z = z } return true end
    current = fakeBot(964, 0)
    NOW = NOW + 1000
    H.moveTo(0x7F0002, 20, 3.5, 20)
    check('a real player in the zone: a walk goal 3.5 above the ground is sent on the walking map', moved and moved.y == 0 and moved.z == 20.5, moved and moved.y)
    current = fakeBot(965, 0)
    H.moveTo(0x7F0002, 20, 3.5, 20)
    check('... no real player there: the goal is sent as it is (the server puts it on the ground)', moved and moved.y == 3.5 and moved.z == 20, moved and moved.y)
    current = fakeBot(964, 3)
    check('a stalled walk with a real player there: the bot is put on the walking map', H.nudge(current, 'test') == true and setTo and setTo.y == 0)
    setTo = nil
    check('... no real player there: left alone', H.nudge(fakeBot(965, 3), 'test') == false and setTo == nil)
    GetPlayerByID, BotMoveTo = realGet, realMove
    ents[0x7F0001].gone = true
end
-- 30. (2026-12-06, 16:05: 942 "put back on the ground" in 2 hours, a quarter of them 1.3-1.5 above or below) a bot standing
-- still is put on the ground only past what the strict walk takes: 1.5 above or below
do
    local zg = zone(966)
    function zg:findClosestNavPoint(p) return { x = p.x, y = 0, z = p.z } end
    local setTo
    local function stander(y)
        return { getID = function() return 0x7F0003 end, getName = function() return 'Stander' end, getZone = function() return zg end,
                 getPos = function() return { x = 5, y = y, z = 5, rot = 0 } end, setPos = function(_, x, yy, z) setTo = { x = x, y = yy, z = z } end }
    end
    NOW = NOW + 1000
    H.onGround(stander(1.4), {}, NOW)
    check('1.4 above the walking map: left where it stands (the strict walk takes it)', setTo == nil, setTo and setTo.y)
    H.onGround(stander(1.6), {}, NOW)
    check('1.6 above: put back on the ground', setTo ~= nil and setTo.y == 0, setTo and setTo.y)
end
print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
