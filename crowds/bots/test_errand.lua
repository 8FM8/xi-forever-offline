-- Stand-in checks for the market errand of a full bag in the middle of a hunt (bots_hunt.lua through bots.lua, 2026-12-03):
-- alone it comes back to its camp with the time it had left; a party member leaves, comes back and is invited again
-- (the party's own timer); a leader hands the lead first; once per hunt; never with nothing to sell or in a fight.
-- The bag is looked at every 5 minutes (a look that falls in a fight waits for the fight's end), so waits are 8 minutes.
-- The world and the fake C++ API are test_hunt.lua's; the market is a stand-in for bots_craft.lua.
-- Run: luajit test_errand.lua <folder with bots.lua, bots_life.lua, bots_hunt.lua> [seed]
local DIR = arg[1] or '.'
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then passes = passes + 1; print('ok   ' .. name)
    else failures = failures + 1; print('FAIL ' .. name .. (detail and ('  -- ' .. tostring(detail)) or '')) end
end

math.randomseed(tonumber(arg[2]) or 3)
local timers, NOW = {}, 0
local printed = {}
local realPrint = print
print = function(s) printed[#printed + 1] = tostring(s); if not tostring(s):find('^%[bots%]') then realPrint(s) end end
os.time = function() return math.floor(NOW / 1000) end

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
-- the market (a stand-in for bots_craft.lua): a visit takes 20 seconds in town 230 and empties the bag
local market = { visits = {} }
package.preload['modules/custom/lua/bots_craft'] = function()
    local C = setmetatable({}, { __index = function() return function() return nil end end })
    function C.ready() return true end
    function C.choose() return 'town' end
    function C.hasSellables(b) return (b.junk or 0) > 0 end
    function C.start(b, st, kind)
        if kind ~= 'market' then return false end
        market.visits[#market.visits + 1] = { id = b.id, at = NOW, engaged = b:isEngaged(), zone = b.zone }
        st.task = { kind = 'market', doneAt = NOW + 20000 }
        b:setPos(0, 0, 0, 0, 230)
        return 'zoning'
    end
    function C.think(b, st)
        if st.task and NOW >= st.task.doneAt then b.free, b.junk, st.task = 20, 0, nil end
    end
    return C
end
for _, f in ipairs({ 'bots_life', 'bots_hunt' }) do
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
function E:getFreeSlotsCount() return self.free or 30 end
function E:setCharVar(k, v) self.vars[k] = v end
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
function BotMakeLeader(id, name) log('BotMakeLeader', id, name); local e = ents[id]
    if e.party and e.party.leader == e then for _, m in ipairs(e.party.members) do if m.name == name then e.party.leader = m end end end
    return true end
for _, n in ipairs({ 'BotStop', 'BotChat', 'BotEmote', 'BotAnswerInvite', 'BotPlace', 'BotLogin', 'BotLogout', 'BotCreate' }) do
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
local function said(pattern) local out = {} for _, l in ipairs(printed) do local m = { l:match(pattern) } if #m > 0 then out[#out + 1] = m end end return out end
local function visitsOf(id) local n = 0 for _, v in ipairs(market.visits) do if v.id == id then n = n + 1 end end return n end
local function waitFor(cond, maxMs) local t0 = NOW while not cond() and NOW - t0 < maxMs do advance(1000) end return cond() end
for _, zid in ipairs({ 100, 101 }) do for i = 1, 10 do mob(zid, i * 6, 0, (i % 3) + 1) end end
for _, zid in ipairs({ 102, 103, 104 }) do for i = 1, 12 do mob(zid, i * 6, 10, 12 + (i % 4)) end end

-- 1. alone: a full bag, something to sell -> the market, then back to the same camp with the time it had left
local war = newBot('Soloist', 1, 1, 230, 0)
advance(5000)
commands.bots.onTrigger(me, 'hunt', 'Soloist')
advance(60 * 1000)
local huntZone = war.zone
check('(it hunts in a starting area)', huntZone == 100 or huntZone == 101, huntZone)
war.free, war.junk = 0, 5
waitFor(function() return visitsOf(war.id) >= 1 end, 8 * 60 * 1000)
check('alone, a full bag: it goes to the auction house (between two fights)', visitsOf(war.id) == 1, visitsOf(war.id))
check('... never in the middle of a fight', market.visits[1] and not market.visits[1].engaged)
local went = said('%[bots%] Soloist has a full bag: off to the auction house, then back to its hunt %(alone, (%d+) min left%)')
waitFor(function() return #said('%[bots%] Soloist goes back to its hunt') > 0 end, 8 * 60 * 1000)
advance(2000)
local back = said('%[bots%] Soloist goes back to its hunt %((%d+) min left%)')
check('after the market it goes back to the same hunting area', war.zone == huntZone and #back == 1, war.zone)
check('... with the time it had left (the timer waited for it)', went[1] and back[1] and tonumber(back[1][1]) == tonumber(went[1][1]),
    (went[1] and went[1][1] or '?') .. ' -> ' .. (back[1] and back[1][1] or '?'))
local kills0 = war.kills or 0
advance(8 * 60 * 1000)
check('... and hunts there again', (war.kills or 0) > kills0 and (war.zone == huntZone), war.kills)
war.free, war.junk = 0, 5
advance(8 * 60 * 1000)
check('once per hunt: a full bag again does not send it back (no back and forth)', visitsOf(war.id) == 1, visitsOf(war.id))

-- 2. nothing to sell: it stays (a trip would be for nothing)
local stay = newBot('Keeper', 1, 1, 230, 0)
advance(5000)
for _ = 1, 6 do -- (until it really is out hunting: the command may find no free camp at once)
    commands.bots.onTrigger(me, 'hunt', 'Keeper')
    if waitFor(function() return stay.zone == 100 or stay.zone == 101 end, 30 * 1000) then break end
end
advance(30 * 1000)
stay.free, stay.junk = 0, 0
advance(8 * 60 * 1000)
check('a full bag with nothing to sell: it keeps hunting', visitsOf(stay.id) == 0 and (stay.zone == 100 or stay.zone == 101), stay.zone)

-- 3. a party of level 12 bots
local p = {}
for i, job in ipairs({ 1, 3, 6, 2 }) do p[i] = newBot('Party' .. string.char(96 + i), job, 12, 230, 0, i * 2, 0) end
for _ = 1, 40 do
    advance(20 * 1000)
    if count('BotInvite') >= 2 then break end
end
local leaderE
for _, c in ipairs(calls) do if c[1] == 'BotInvite' then leaderE = ents[c[3]] end end
advance(90 * 1000)
check('(a bot party hunts together)', leaderE and leaderE.party and #leaderE.party.members >= 3, leaderE and leaderE.party and #leaderE.party.members)
if leaderE and leaderE.party and #leaderE.party.members >= 3 then
    local partyZone = leaderE.zone
    local member
    for _, m in ipairs(leaderE.party.members) do if m ~= leaderE then member = m break end end
    for _, m in ipairs(leaderE.party.members) do m.engagedWith = nil end
    for _, m in ipairs(zone(partyZone).mobs) do m.hp = 0; m.diedAt = NOW + 10 * 60 * 1000 end -- (a quiet moment: no fights)
    member.free, member.junk = 0, 5
    waitFor(function() return visitsOf(member.id) >= 1 end, 8 * 60 * 1000)
    check('a party member with a full bag leaves the party and goes to the auction house', visitsOf(member.id) == 1 and member.party == nil, visitsOf(member.id))
    check('... the party keeps hunting without it (same leader, same area)', leaderE.party and leaderE.zone == partyZone and #leaderE.party.members >= 2)
    waitFor(function() return member.party ~= nil end, 8 * 60 * 1000)
    left = said('%[bots%] ' .. member.name .. ' goes back to its party %((%d+) min left')
    check('after the market it goes back to its party\'s area', #left == 1 and member.zone == partyZone, member.zone)
    check('... and its leader invites it again: it is back in the party', member.party == leaderE.party and count('BotInvite', function(c) return c[3] == leaderE.id and c[4] == member.id end) >= 1)
    member.free, member.junk = 0, 5
    advance(8 * 60 * 1000)
    check('... once per hunt for it too', visitsOf(member.id) == 1, visitsOf(member.id))

    -- 4. the leader's bag is full: it hands the lead to a member (camp and timer stay with the party) and comes back as a member
    local oldLeader = leaderE
    oldLeader.free, oldLeader.junk = 0, 5
    waitFor(function() return visitsOf(oldLeader.id) >= 1 end, 8 * 60 * 1000)
    local heir = oldLeader.party == nil and member.party and member.party.leader or nil
    check('the party leader with a full bag hands the lead to a member first', count('BotMakeLeader', function(c) return c[3] == oldLeader.id end) == 1 and heir and heir ~= oldLeader,
        count('BotMakeLeader', function(c) return c[3] == oldLeader.id end))
    check('... then goes to the auction house', visitsOf(oldLeader.id) == 1)
    check('... the party hunts on under the new leader, in the same area', heir and heir.zone == partyZone and heir.party and #heir.party.members >= 2)
    waitFor(function() return oldLeader.party ~= nil end, 8 * 60 * 1000)
    check('after the market the old leader comes back and is invited by the new one', oldLeader.party ~= nil and heir and oldLeader.party.leader == heir
        and count('BotInvite', function(c) return c[3] == heir.id and c[4] == oldLeader.id end) >= 1)

    -- 5. you join the bot party as a guest: nobody leaves you, full bag or not
    local lead = heir
    if lead and lead.party then
        local other
        for _, m in ipairs(lead.party.members) do if m ~= lead and m ~= oldLeader and m ~= member then other = m end end
        table.insert(lead.party.members, me); me.party = lead.party; me.zone, me.x, me.z = lead.zone, lead.x + 3, lead.z
        for _, m in ipairs(lead.party.members) do m.engagedWith = nil end
        local before = #market.visits
        lead.free, lead.junk = 0, 5
        if other then other.free, other.junk = 0, 5 end
        advance(8 * 60 * 1000)
        check('you are in the bot party: its leader and members stay with a full bag', #market.visits == before and lead.party ~= nil and lead.party.leader == lead,
            #market.visits - before)
        check('... and nobody handed the lead away', count('BotMakeLeader', function(c) return c[3] == lead.id end) == 0)
        for i, m in ipairs(lead.party.members) do if m == me then table.remove(lead.party.members, i) break end end
        me.party = nil; me.zone = 230
        waitFor(function() return visitsOf(lead.id) >= 1 end, 8 * 60 * 1000)
        check('... you leave: then the full bag sends it (the guard was your being there)', visitsOf(lead.id) == 1, visitsOf(lead.id))
    end
end

-- 6. no Lua errors from any of it
local errs = 0
for _, l in ipairs(printed) do if l:find('failed') or l:find('attempt to') then errs = errs + 1; realPrint('  ' .. l) end end
check('no errors logged', errs == 0, errs)

print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
