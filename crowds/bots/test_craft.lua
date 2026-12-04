-- Stand-in checks for personalities, crafting, HELM and the auction house (bots_craft.lua through bots.lua).
-- Run: texlua test_craft.lua <folder with bots.lua, bots_life.lua, bots_hunt.lua, bots_craft.lua> [seed]
local DIR = arg[1] or '.'
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then passes = passes + 1; print('ok   ' .. name)
    else failures = failures + 1; print('FAIL ' .. name .. (detail and ('  -- ' .. tostring(detail)) or '')) end
end

math.randomseed(tonumber(arg[2]) or 5)
local timers, NOW = {}, 0
os.time = function() return math.floor(NOW / 1000) end

xi = { objType = { PC = 1, MOB = 2 }, allegiance = { MOB = 0 }, msg = { channel = { SYSTEM_3 = 29 } }, module = {}, player = {},
       emote = { WAVE = 8 }, emoteMode = { MOTION = 2 }, slot = { MAIN = 0 }, item = {},
       helmType = { HARVESTING = 1, EXCAVATION = 2, LOGGING = 3, MINING = 4 } }
xi.helm = { dataTable = {
    [1] = { tool = 1020, zone = { [115] = {}, [109] = {} } }, [2] = { tool = 605, zone = { [117] = {} } },
    [3] = { tool = 1021, zone = { [101] = {}, [104] = {} } }, [4] = { tool = 605, zone = { [172] = {}, [143] = {} } } } }
local commands = {}
xi.module.registerCommand = function(n, t) commands[n] = t end
Module = {}; Module.__index = Module
function Module:new() return setmetatable({}, Module) end
function Module:addOverride() end
package.preload['modules/module_utils'] = function() return true end
xi.player.charCreate = function() end

-- crafting data like bots_craft_data.lua: cooking (8) recipes at 1-12, a smithing one, prices
package.preload['modules/custom/lua/bots_craft_data'] = function()
    return {
        recipes = {
            { 8, 1, 4096, { 4364, 4509 }, 4370, 1, 'Roast Mushroom' },   -- (ids made up for the test)
            { 8, 3, 4096, { 4364, 4364 }, 4371, 1, 'Mushroom Soup' },
            { 8, 5, 4097, { 4372 }, 4373, 1, 'Fish Broth' },
            { 8, 8, 4096, { 4370, 4509 }, 4374, 1, 'Fancy Mushroom' },   -- needs a crafted part
            { 8, 11, 4096, { 4375 }, 4376, 1, 'Hard Bread' },
            { 2, 2, 4096, { 640, 640 }, 649, 1, 'Copper Ingot' },
            { 2, 3, 4096, { 14242 }, 12832, 1, 'Bronze Subligar' },      -- (a smith refines rusty gear)
        },
        items = {
            [4096] = { 300, 3600, 12, 1 }, [4097] = { 200, 2400, 12, 1 }, [4364] = { 40, 480, 12, 1 }, [4509] = { 10, 120, 12, 1 },
            [4370] = { 400, 4800, 12, 1 }, [4371] = { 600, 7200, 12, 1 }, [4372] = { 30, 360, 12, 1 }, [4373] = { 500, 6000, 12, 1 },
            [4374] = { 2000, 0, 1, 1 }, [4375] = { 20, 240, 12, 1 }, [4376] = { 300, 3600, 12, 1 }, [640] = { 100, 1200, 12, 1 },
            [649] = { 800, 9600, 12, 1 }, [12345] = { 5000, 0, 1, 1 }, [770] = { 1500, 0, 1, 1 },
            [4098] = { 100, 1000, 12, 1 }, [9001] = { 30, 360, 12, 1 },   -- a crystal no recipe here uses, a cheap stackable
            [14242] = { 150, 0, 1, 1 }, [12832] = { 300, 0, 1, 1 },
            [9201] = { 150, 1800, 12, 1 },
            [9300] = { 1000, 0, 1, 1 },                                     -- worth 1,000, but a shop sells it for 900                                  -- like a goblin mask: no shop price, a market price
            [9002] = { 30, 0, 1, 1 }, [9003] = { 500, 0, 1, 1 },           -- junk gear (30 gil), armor a shop pays 600 for
            [17391] = { 100, 0, 1, 1 }, [17396] = { 4, 48, 12, 1 },        -- fishing rod, bait
        },
        fishing = { [232] = { { 4401, 1, 1000 }, { 4472, 5, 400 }, { 4480, 60, 100 } } },
        made = { [4370] = true, [4371] = true, [4373] = true, [4374] = true, [4376] = true, [649] = true },
    }
end
package.preload['modules/custom/lua/crowds_data'] = function()
    return { zones = { [230] = { spots = { { kind = 'rest', x = 0, y = 0, z = 0 }, { kind = 'ah', x = 20, y = 0, z = 0 }, { kind = 'idle', x = 40, y = 0, z = 0 } } },
                       [231] = { spots = { { kind = 'idle', x = 0, y = 0, z = 0 } } }, [232] = { spots = { { kind = 'idle', x = 7, y = 0, z = 7 } } } }, spells = {}, ws = {} }
end
xi.inv = xi.inv or { INVENTORY = 0 }
xi.crowds = { zoneSpots = function(z) local d = require('modules/custom/lua/crowds_data'); return (d.zones[z] or {}).spots or {} end }
package.preload['modules/custom/lua/bots_config'] = function() return { enabled = true, roster = 0, online = 0 } end
-- (2026-12-03) the lowest NPC shop price of an item (bots_npc_prices.lua): 9300 is sold by a shop for 900
package.preload['modules/custom/lua/bots_npc_prices'] = function() return { [9300] = 900 } end
for _, f in ipairs({ 'bots_life', 'bots_hunt', 'bots_craft' }) do
    package.preload['modules/custom/lua/' .. f] = function() return dofile(DIR .. '/' .. f .. '.lua') end
end

-- the world: entities, zones, inventories
local E = {}; E.__index = E
local ents, zones = {}, {}
local function zone(id)
    if not zones[id] then
        local z = { id = id, mobs = {}, npcs = {} }
        function z:getID() return self.id end
        function z:getMobs() return self.mobs end
        function z:getPlayers() local t = {} for _, e in pairs(ents) do if e.kind == 1 and e.zone == self.id and not e.gone then t[#t + 1] = e end end return t end
        function z:isNavigablePoint() return true end
        function z:queryEntitiesByName(n) local t = {} for _, e in ipairs(self.npcs) do if e.name == n then t[#t + 1] = e end end return t end
        zones[id] = z
    end
    return zones[id]
end
function GetZone(id) return zone(id) end
local function ent(t)
    t.vars = t.vars or {}; t.hp = t.hp or 100; t.mp = 50; t.tp = 0; t.lvl = t.lvl or 1; t.inv = t.inv or {}; t.gil = t.gil or 0; t.skills = {}; t.ranks = {}
    ents[t.id] = t
    return setmetatable(t, E)
end
function E:getID() return self.id end
function E:getName() return self.name end
function E:getObjType() return self.kind end
function E:getZoneID() return self.zone end
function E:getZone() return zone(self.zone) end
function E:isDead() return self.hp <= 0 end
function E:isAlive() return self.hp > 0 end
function E:isEngaged() return false end
function E:getTarget() return nil end
function E:getPos() return { x = self.x or 0, y = 0, z = self.z or 0, rot = 0 } end
function E:getMainJob() return 1 end
function E:getMainLvl() return self.lvl end
function E:getNation() return self.nation or 0 end
function E:getHPP() return self.hp end
function E:getMPP() return 50 end
function E:getMaxMP() return 0 end
function E:getTP() return 0 end
function E:getStatus() return self.status or 0 end
function E:getPartyLeader() return self.party and self.party.leader or self end
function E:getParty() return self.party and self.party.members or { self } end
function E:getPartySize() return self.party and #self.party.members or 1 end
function E:getCharVar(k) return self.vars[k] or 0 end
function E:setCharVar(k, v) self.vars[k] = v end
function E:timer(ms, fn) table.insert(timers, { at = NOW + ms, e = self, fn = fn }) end
function E:getGil() return self.gil end
local gilLog = {} -- (2026-12-03) every gil a bag gets: { bot id, amount }
function E:addGil(n) self.gil = self.gil + n; gilLog[#gilLog + 1] = { self.id, n } end
function E:delGil(n) assert(self.gil >= n, 'gil below 0'); self.gil = self.gil - n end
function E:addItem(id, n) self.inv[id] = (self.inv[id] or 0) + (n or 1); return true end
function E:getFreeSlotsCount() local n = 0 for _, q in pairs(self.inv) do if q > 0 then n = n + 1 end end return 30 - n end
function E:getEquipID(slot) return slot == 0 and (self.weapon or 0) or (self.worn and self.worn[slot]) or 0 end
-- (2026-12-03) the gear it wears, as the server keeps it: an equip slot points at one bag place (self.worn[equip slot]
-- = item id; the weapon is equip slot 0). The first bag place holding that item is the worn one
function E:getStorageItem(_, _, equipSlot)
    local id = (equipSlot == 0 and self.weapon) or (self.worn and self.worn[equipSlot])
    if not id or id == 0 then return nil end
    for _, r in ipairs(BotInventory(self.id)) do
        if r.id == id then return { getLocationID = function() return 0 end, getSlotID = function() return r.slot end } end
    end
    return nil
end
function E:getCharSkillLevel(skill) return self.skills[skill] or 0 end
function E:getSkillRank(skill) return self.ranks[skill] or 0 end
function E:setSkillRank(skill, r) self.ranks[skill] = r end
function E:getAnimation() return 0 end
function E:setAnimation(a) self.anim = a end
function E:setSkillLevel(sk, v) self.skills[sk] = v end
local delLog = {} -- (2026-12-03) every item taken out of a bag: { bot id, time, item, amount }
local function wornPlace(e, id) -- (2026-12-03) the bag place of the worn copy of an item, if it wears one
    for es = 0, 15 do
        local it = e:getStorageItem(0, 0, es)
        if it and e:getEquipID(es) == id then return it.getSlotID() end
    end
    return nil
end
local wornRefused = 0 -- (2026-12-03) the server refuses to delete a worn item ("kept item in slot")
function E:delItem(id, n)
    if wornPlace(self, id) then wornRefused = wornRefused + 1; return false end -- (as the server: it takes the first place, the worn one)
    assert((self.inv[id] or 0) >= (n or 1), 'delItem: not that many')
    self.inv[id] = math.max(0, (self.inv[id] or 0) - (n or 1))
    delLog[#delLog + 1] = { self.id, NOW, id, n or 1 }
    return true
end
function E:delItemAt(id, n, _, slot)
    if wornPlace(self, id) == slot then wornRefused = wornRefused + 1; return false end
    assert((self.inv[id] or 0) >= (n or 1), 'delItemAt: not that many')
    self.inv[id] = math.max(0, (self.inv[id] or 0) - (n or 1))
    delLog[#delLog + 1] = { self.id, NOW, id, n or 1 }
    return true
end
function E:setPos(x, y, z, r, zid)
    self.x, self.z = x, z
    if zid and zid ~= self.zone then self.zone = zid; self.zoned = (self.zoned or 0) + 1; self.visits = self.visits or {}; self.visits[zid] = true; if BotIsBot(self.id) then xi.bots.onZoneIn(self) end end
end
local said = {}
function E:printToPlayer(t) said[#said + 1] = t end
function GetPlayerByID(id) local e = ents[id]; return (e and e.kind == 1) and e or nil end
function GetNPCByID(id) local e = ents[id]; return (e and e.kind == 3) and e or nil end
function GetMobByID() return nil end

-- fake C++ API
local bots, calls = {}, {}
local function log(name, ...) calls[#calls + 1] = { name, NOW, ... } end
local function count(name, pred) local n = 0 for _, c in ipairs(calls) do if c[1] == name and (not pred or pred(c)) then n = n + 1 end end return n end
function BotPlayerOnline() return true end
function BotIsBot(id) return bots[id] ~= nil end
function BotIsOnline(id) return bots[id] ~= nil end
-- (2026-12-03) shop prices (the item table's base price): set ones, else an eighth of the fair price; 9004 has no fair price
local SHOP = { [9002] = 40, [9003] = 600, [9004] = 25, [17391] = 18, [4096] = 15, [4097] = 15, [4098] = 15, [9001] = 5, [640] = 5, [1126] = 0, [14242] = 15, [9200] = 0, [9201] = 0, [4700] = 20 }
function GetReadOnlyItem(id)
    local d = require('modules/custom/lua/bots_craft_data').items[id]
    local base = SHOP[id] or (d and math.floor(d[1] / 8)) or 0
    return { getBasePrice = function() return base end }
end
for i = 9100, 9127 do SHOP[i] = 10 end -- 28 kinds of junk with no known auction price
function BotList() local t = {} for id in pairs(bots) do local e = ents[id]; t[id] = { name = e.name, online = true, zone = e.zone } end return t end
local STACK = 12
local function stackOf(item) -- (2026-12-03) the item's real stack size (1 for gear, rods...), 12 when the test data does not say
    local d = require('modules/custom/lua/bots_craft_data').items[item]
    return d and d[3] or STACK
end
function BotInventory(id)
    local e, t, slot = ents[id], {}, 0
    for item, q in pairs(e.inv) do
        local size = stackOf(item)
        while q > 0 do
            slot = slot + 1
            local n = math.min(q, size)
            t[#t + 1] = { slot = slot, id = item, qty = n, stack = size, ah = true }
            q = q - n
        end
    end
    return t
end
local lastSynth, synthGapOk, recipesUsed = {}, true, {}
function BotSynth(id, crystal, ings)
    local e = ents[id]
    log('BotSynth', id, crystal, table.concat(ings, ','))
    if lastSynth[id] and NOW - lastSynth[id] < 15000 then synthGapOk = false end
    lastSynth[id] = NOW
    local need = { [crystal] = 1 }
    for _, i in ipairs(ings) do need[i] = (need[i] or 0) + 1 end
    for i, q in pairs(need) do if (e.inv[i] or 0) < q then return false end end
    for i, q in pairs(need) do e.inv[i] = e.inv[i] - q end
    -- the result and a skill-up (cooking 56): as the server would
    local d = require('modules/custom/lua/bots_craft_data')
    for _, r in ipairs(d.recipes) do
        if r[3] == crystal and table.concat(r[4], ',') == table.concat(ings, ',') then
            e.inv[r[5]] = (e.inv[r[5]] or 0) + r[6]
            local skill = ({ 49, 50, 51, 52, 53, 54, 55, 56 })[r[1]]
            local cap = ((e.ranks[skill] or 0) + 1) * 100
            if r[2] > (e.skills[skill] or 0) / 10 then e.skills[skill] = math.min(cap, (e.skills[skill] or 0) + 5) end
            recipesUsed[#recipesUsed + 1] = { lvl = r[2], skill = (e.skills[skill] or 0) / 10 }
        end
    end
    return true
end
local ah = {}   -- listings { id, stack, price, seller, sold }
function BotAucCount(id) local n = 0 for _, l in ipairs(ah) do if l.seller == id and not l.sold then n = n + 1 end end return n end
function BotAucSell(id, item, price, stack)
    local e = ents[id]
    local q = stack and STACK or 1
    if (e.inv[item] or 0) < q then return false end
    e.inv[item] = e.inv[item] - q
    ah[#ah + 1] = { id = item, stack = stack, price = price, seller = id }
    log('BotAucSell', id, item, price, stack)
    return true
end
function BotAucListings(id) local t = {} for _, l in ipairs(ah) do if not l.sold and l.seller ~= id then t[#t + 1] = { id = l.id, stack = l.stack, price = l.price, seller = l.seller } end end return t end
function BotAucBuy(id, item, price, stack)
    local e = ents[id]
    for _, l in ipairs(ah) do
        if not l.sold and l.id == item and l.stack == stack and l.price <= price and e.gil >= l.price then
            l.sold = true; e.gil = e.gil - l.price; e:addItem(item, stack and STACK or 1)
            local seller = ents[l.seller]; if seller then seller.gil = seller.gil + l.price end
            log('BotAucBuy', id, item, l.price, l.seller)
            return true
        end
    end
    return false
end
local trades = {}
function BotTrade(id, npc, item, qty)
    local e = ents[id]
    log('BotTrade', id, npc:getID(), item)
    local dx, dz = (e.x - npc.x), (e.z - npc.z)
    if dx * dx + dz * dz > 36 then trades.far = (trades.far or 0) + 1; return false end
    if (e.inv[item] or 0) < 1 then return false end
    if math.random() < 0.3 then e.inv[item] = e.inv[item] - 1 end -- the tool breaks sometimes
    e:addItem(770, 1)
    return true
end
local moving = {}
function BotMoveTo(id, x, y, z) log('BotMoveTo', id, x, z); local e = ents[id]; e.x, e.z = x, z; moving[id] = NOW + 3000; return true end
function BotIsMoving(id) return (moving[id] or 0) > NOW end
for _, n in ipairs({ 'BotFollow', 'BotStop', 'BotChat', 'BotEmote', 'BotAnswerInvite', 'BotMakeLeader', 'BotPlace', 'BotLogin', 'BotLogout',
    'BotCreate', 'BotHeal', 'BotAttack', 'BotAttackOff', 'BotCast', 'BotWeaponSkill', 'BotHomepoint', 'BotInvite', 'BotLeaveParty' }) do
    _G[n] = function(...) log(n, ...); return true end
end

local function advance(ms)
    local stop = NOW + ms
    local nextTick = (math.floor(NOW / 1000) + 1) * 1000
    while true do
        table.sort(timers, function(a, b) return a.at < b.at end)
        local t = timers[1]
        if (not t or t.at > stop) and nextTick > stop then break end
        if t and t.at <= nextTick and t.at <= stop then
            table.remove(timers, 1); NOW = t.at; t.fn(t.e)
        else
            NOW = nextTick; nextTick = nextTick + 1000; xi.bots.onTick()
        end
    end
    NOW = stop
end

dofile(DIR .. '/bots.lua')
local me = ent({ id = 1, name = 'Hurami', kind = 1, zone = 230, x = 500, z = 500, gil = 100000 })
local nextId = 16000000
local function newBot(name, zid, vars)
    nextId = nextId + 1
    bots[nextId] = true
    local b = ent({ id = nextId, name = name, kind = 1, zone = zid or 230, x = 5, z = 5, vars = vars or {} })
    xi.bots.onLogin(b)
    return b
end

-- 1. personality
local cook = newBot('Cookie', 230, {})
check('a new bot gets a personality and some gil from home', cook.vars['[Bot]Style'] > 0 and cook.vars['[Bot]Craft'] >= 1 and cook.gil >= 1500, cook.gil)
local style1, gil1 = cook.vars['[Bot]Style'], cook.gil
xi.bots.onLogin(cook)
check('its personality and gil stay the same at the next login', cook.vars['[Bot]Style'] == style1 and cook.gil == gil1)
local styles = {}
for i = 1, 100 do local b = newBot('Pers' .. i); styles[b.vars['[Bot]Style']] = true; b.gone = true; bots[b.id] = nil end
local nStyles = 0
for _ in pairs(styles) do nStyles = nStyles + 1 end
check('there are different personalities (5 styles)', nStyles == 5, nStyles)

-- 2. crafting
cook.vars['[Bot]Craft'] = 8
cook.vars['[Bot]Style'] = 2 -- crafter
cook.gil = 20000
commands.bots.onTrigger(me, 'craft', 'Cookie')
check('!bots craft: it starts a recipe of its craft just above its skill', said[#said]:find('crafting %(cooking') ~= nil, said[#said])
check('it bought what it was missing (gil went down)', cook.gil < 20000, cook.gil)
advance(4 * 60 * 1000)
local synths = count('BotSynth', function(c) return c[3] == cook.id end)
check('it synthesizes several times', synths >= 3, synths)
check('never two syntheses closer than 15 s', synthGapOk)
local allAbove = true
for _, r in ipairs(recipesUsed) do if r.lvl < 1 then allAbove = false end end
check('it skills up (cooking above 0 now)', (cook.skills[56] or 0) > 0, cook.skills[56])
cook.skills[56] = 100 -- at the Amateur cap (10.0)
for _ = 1, 6 do
    commands.bots.onTrigger(me, 'craft', 'Cookie')
    advance(4 * 60 * 1000)
end
check('at its rank\'s cap it ranks up (as if it passed the test item)', (cook.ranks[56] or 0) >= 1, cook.ranks[56])
check('then it crafts the next level\'s recipes (Hard Bread, level 11)', count('BotSynth', function(c) return c[3] == cook.id and c[5] == '4375' end) >= 1)

-- 3. the auction house
cook.inv[12345] = 1      -- something good it looted
cook.weapon = 16534; cook.inv[16534] = 1
local before = #ah
commands.bots.onTrigger(me, 'market', 'Cookie')
local dbgMsg = said[#said]
advance(90 * 1000)
local listedOwn, listedEquip, listedCrystal, priceOk = 0, 0, 0, true
for i = before + 1, #ah do
    local l = ah[i]
    if l.seller == cook.id then
        listedOwn = listedOwn + 1
        if l.id == 16534 then listedEquip = listedEquip + 1 end
        if l.id >= 4096 and l.id <= 4103 then listedCrystal = listedCrystal + 1 end
        local d = require('modules/custom/lua/bots_craft_data').items[l.id]
        local fair = l.stack and d[2] or d[1]
        if l.price < fair * 0.7 or l.price > fair * 1.3 then priceOk = false end
    end
end
check('it puts things up for sale (or already has 6 up)', listedOwn >= 1 or BotAucCount(cook.id) == 6, listedOwn .. ' / ' .. dbgMsg .. ' / zone ' .. cook.zone .. ' listed ' .. BotAucCount(cook.id))
check('never its equipped weapon or its crystals', listedEquip == 0 and listedCrystal == 0)
check('at about the fair price (70-130%)', priceOk)
check('never more than 6 listings', BotAucCount(cook.id) <= 6, BotAucCount(cook.id))

-- you sell things: a bargain (below fair) and one far too expensive
ah[#ah + 1] = { id = 4364, stack = true, price = 300, seller = me.id }      -- cooking material it needs, fair 480
ah[#ah + 1] = { id = 649, stack = false, price = 5000, seller = me.id }      -- fair 800: too expensive
local myGil = me.gil
local buyer = newBot('Trader')
buyer.vars['[Bot]Style'] = 4; buyer.vars['[Bot]Craft'] = 8; buyer.vars['[Bot]Thrift'] = 2; buyer.gil = 30000
for _ = 1, 4 do commands.bots.onTrigger(me, 'market', 'Trader'); advance(90 * 1000) end
check('a bot buys your bargain listing (and the gil reaches you)', count('BotAucBuy', function(c) return c[4] == 4364 and c[6] == me.id end) == 1 and me.gil == myGil + 300, me.gil - myGil)
check('it does not buy your overpriced listing', count('BotAucBuy', function(c) return c[4] == 649 and c[6] == me.id end) == 0)
local spentOk = true
for _, c in ipairs(calls) do if c[1] == 'BotAucBuy' and c[5] > 30000 * 0.3 + 1 then spentOk = false end end
check('it never spends more than 30% of its gil on one buy', spentOk)

-- 3b. stacks (2026-12-01, rules of 2026-12-03): crystals its craft uses: 2 or 3 stacks kept, other crystals: 1 stack;
-- its craft's materials kept for crafting; the rest sold (whole stacks; a cheap part stack waits to fill up)
local C = require('modules/custom/lua/bots_craft')
local function listed(bot, item)
    local n, rows = 0, 0
    for _, r in ipairs(C.sellables(bot)) do if r.id == item then n = n + r.qty; rows = rows + 1 end end
    return n, rows
end
local stacky = newBot('Stacky')
stacky.vars['[Bot]Style'] = 2; stacky.vars['[Bot]Craft'] = 8; stacky.vars['[Bot]Thrift'] = 2 -- a cook at cooking 0
stacky.inv = { [4096] = 24, [4098] = 12 }
check('crystals: 2 stacks of its craft\'s crystal and 1 of another are never put up', listed(stacky, 4096) == 0 and listed(stacky, 4098) == 0)
stacky.inv = { [4096] = 48, [4098] = 24 }
check('crystals: above that it may sell whole stacks', listed(stacky, 4096) > 0 and listed(stacky, 4098) > 0)
stacky.inv = { [4096] = 53 }
local wholeOnly = true
for _, r in ipairs(C.sellables(stacky)) do if r.id == 4096 and r.qty ~= 12 then wholeOnly = false end end
local upCrys = select(1, listed(stacky, 4096))
check('crystals: only whole stacks, and never into its reserve', wholeOnly and upCrys >= 12 and 53 - upCrys >= 24, upCrys)
local keptOk, sold3, sold4, keptOther = true, 0, 0, true
local usedBy = { [4096] = { [2] = true, [8] = true }, [4097] = { [8] = true }, [4098] = {} } -- (the test's recipes)
for i = 1, 40 do
    local b = newBot('Crys' .. i); b.vars['[Bot]Craft'] = 1 + i % 8
    for _, cr in ipairs({ 4096, 4097, 4098 }) do
        local own = usedBy[cr][b.vars['[Bot]Craft']]
        b.inv = { [cr] = 36 }
        if own and listed(b, cr) > 0 then sold3 = sold3 + 1 end
        b.inv = { [cr] = 60 }
        while true do -- it sells one stack at a time while it may
            local r
            for _, x in ipairs(C.sellables(b)) do if x.id == cr then r = x end end
            if not r then break end
            b.inv[cr] = b.inv[cr] - 12
        end
        if own then
            if b.inv[cr] < 24 or b.inv[cr] > 36 then keptOk = false end
            if b.inv[cr] == 36 then sold4 = sold4 + 1 end
        elseif b.inv[cr] ~= 12 then
            keptOther = false
        end
    end
    b.gone = true; bots[b.id] = nil
end
check('crystals: of those its craft uses it always keeps 2 or 3 stacks', keptOk)
check('crystals: some bots sell at 3 stacks, others wait for 4', sold3 > 3 and sold4 > 3, sold3 .. ' / ' .. sold4)
check('crystals: of the others it keeps 1 stack', keptOther)
stacky.inv = { [4364] = 24 } -- a cooking material: 2 per Mushroom Soup, so it keeps 20 (10 syntheses)
check('its craft\'s materials: 2 stacks kept when a session needs 20', listed(stacky, 4364) == 0)
stacky.inv = { [4364] = 40 }
while listed(stacky, 4364) > 0 do stacky.inv[4364] = stacky.inv[4364] - 12 end -- one stack per market step, as there
check('its craft\'s materials: the stacks above that go up, 20 or more stay', stacky.inv[4364] == 28, stacky.inv[4364])
stacky.inv = { [640] = 30 }   -- copper ore: not a cooking material
check('not its craft\'s: whole stacks go up, the part stack waits to fill up', listed(stacky, 640) == 24, listed(stacky, 640))
stacky.inv = { [9001] = 30 }  -- 30 gil each: only full stacks
check('cheap things: only full stacks', listed(stacky, 9001) == 24, listed(stacky, 9001))
stacky.inv = { [9002] = 1, [9003] = 1, [9004] = 1, [17391] = 3 }
check('never on the auction house: a 30-gil piece, armor a shop pays more for, unknown junk, its fishing rods',
    listed(stacky, 9002) == 0 and listed(stacky, 9003) == 0 and listed(stacky, 9004) == 0 and listed(stacky, 17391) == 0)
local okNoCheap = true
for _, l in ipairs(ah) do if l.seller ~= me.id and l.price < 100 then okNoCheap = false end end
check('no bot listing so far asks under 100 gil', okNoCheap)

-- at the auction house: 4 stacks of fire crystals, one goes up and it keeps the rest
stacky.inv = { [4096] = 48 }; stacky.gil = 5000
local ahBefore = #ah
for _ = 1, 2 do commands.bots.onTrigger(me, 'market', 'Stacky'); advance(90 * 1000) end
local crysUp = 0
for i = ahBefore + 1, #ah do if ah[i].seller == stacky.id and ah[i].id == 4096 then crysUp = crysUp + 1; check('a crystal listing is a whole stack', ah[i].stack == true) end end
check('at the auction house it lists a crystal stack (or two) and keeps 2 or 3', crysUp >= 1 and stacky.inv[4096] >= 24, crysUp .. ' up, ' .. tostring(stacky.inv[4096]) .. ' kept')

-- buying: a cook short of fire crystals buys a stack at the fair price; one with plenty does not
local shortCook, richCook = newBot('ShortCook'), newBot('RichCook')
for _, b in ipairs({ shortCook, richCook }) do b.vars['[Bot]Style'] = 2; b.vars['[Bot]Craft'] = 8; b.vars['[Bot]Thrift'] = 3; b.gil = 30000 end
shortCook.inv = { [4096] = 3 }; richCook.inv = { [4096] = 30 }
for _, b in ipairs({ shortCook, richCook }) do
    ah[#ah + 1] = { id = 4096, stack = true, price = 3600, seller = me.id } -- fair 3600: no bargain
    for _ = 1, 2 do commands.bots.onTrigger(me, 'market', b.name); advance(90 * 1000) end
end
check('a cook short of crystals buys a stack at the fair price', count('BotAucBuy', function(c) return c[3] == shortCook.id and c[4] == 4096 end) == 1)
check('a cook with plenty does not buy more (it would only sell them again)', count('BotAucBuy', function(c) return c[3] == richCook.id and c[4] == 4096 end) == 0)

-- 3c. at the market (2026-12-03): junk to a shop (at most 4 a step), good things to the auction house, a full bag gets room
local gearLooks = {}
C.setGear({ check = function(b, force) -- (as bots_gear.lua: it notes when it last looked)
    b.vars['[Bot]GearAt'] = math.floor(NOW / 1000)
    if b.name == 'Junky' then gearLooks[#gearLooks + 1] = { b.id, force, NOW } end
end, useful = function() return false end })
local junky = newBot('Junky')
junky.vars['[Bot]Style'] = 4; junky.vars['[Bot]Craft'] = 8; junky.vars['[Bot]Thrift'] = 2; junky.gil = 1000
junky.inv = { [9002] = 1, [9003] = 1, [9004] = 1, [17391] = 3, [17396] = 30, [1126] = 5, [12345] = 1 }
junky.vars['[Bot]GearAt'] = math.floor(NOW / 1000) - 3601 -- (its last gear look: over an hour ago)
local del0, gilLog0 = #delLog, #gilLog
commands.bots.onTrigger(me, 'market', 'Junky'); advance(120 * 1000)
check('junk goes to a shop: the 30-gil piece, the armor a shop pays 600 for, unknown junk, 2 of its 3 rods',
    (junky.inv[9002] or 0) == 0 and (junky.inv[9003] or 0) == 0 and (junky.inv[9004] or 0) == 0 and junky.inv[17391] == 1)
local shopGil = 0
for i = gilLog0 + 1, #gilLog do if gilLog[i][1] == junky.id then shopGil = shopGil + gilLog[i][2] end end
check('it gets the shop\'s price for them', shopGil == 40 + 600 + 25 + 36, shopGil)
check('never sold: its bait, its seals', junky.inv[17396] == 30 and junky.inv[1126] == 5)
local perStep, maxStep = {}, 0
for i = del0 + 1, #delLog do local d = delLog[i]; if d[1] == junky.id then perStep[d[2]] = (perStep[d[2]] or 0) + 1 end end
for _, n in pairs(perStep) do maxStep = math.max(maxStep, n) end
check('at most 4 shop sales in one step', maxStep <= 4, maxStep)
check('a market visit is also a look at gear upgrades', #gearLooks == 1 and gearLooks[1][1] == junky.id, #gearLooks)
junky.vars['[Bot]GearAt'] = math.floor(NOW / 1000)

-- (2026-12-03) a bot with a rod in its hand and 13 more in its bag (Dorard, in game): the spares are not worn
local rodder = newBot('Rodder')
rodder.vars['[Bot]Style'] = 4; rodder.vars['[Bot]Craft'] = 8; rodder.gil = 1000
rodder.vars['[Bot]GearAt'] = math.floor(NOW / 1000)
rodder.inv = { [17391] = 14 }; rodder.worn = { [2] = 17391 }
for _ = 1, 2 do commands.bots.onTrigger(me, 'market', 'Rodder'); advance(120 * 1000) end -- (4 shop sales a step: a short visit
-- can leave a few for the next one)
check('a rod in its hand, 13 in its bag: the 13 spares go to a shop (in 1-2 visits), the one it holds stays', rodder.inv[17391] == 1, rodder.inv[17391])
check('and it never tries to sell the one in its hand (the server would refuse it)', wornRefused == 0, wornRefused)
commands.bots.onTrigger(me, 'market', 'Junky'); advance(120 * 1000)
check('... not more than once an hour', #gearLooks == 1, #gearLooks)

local fully = newBot('Fully')
fully.vars['[Bot]Style'] = 4; fully.vars['[Bot]Craft'] = 8; fully.vars['[Bot]Thrift'] = 2; fully.gil = 1000
fully.inv = {}
for i = 9100, 9127 do fully.inv[i] = 1 end -- 28 kinds of junk: 2 free places
check('(a bag with 2 free places)', fully:getFreeSlotsCount() == 2, fully:getFreeSlotsCount())
del0 = #delLog
commands.bots.onTrigger(me, 'market', 'Fully'); advance(240 * 1000)
check('a nearly full bag: it stays until it has room again (8 or more free)', fully:getFreeSlotsCount() >= 8, fully:getFreeSlotsCount())
perStep, maxStep = {}, 0
for i = del0 + 1, #delLog do local d = delLog[i]; if d[1] == fully.id then perStep[d[2]] = (perStep[d[2]] or 0) + 1 end end
for _, n in pairs(perStep) do maxStep = math.max(maxStep, n) end
check('... still at most 4 shop sales a step', maxStep <= 4, maxStep)
local junkListed = false
for _, l in ipairs(ah) do if l.seller == fully.id then junkListed = true end end
check('... and none of that junk on the auction house', not junkListed)

-- 3d. what it has no use for, by craft or by job (2026-12-03): rusty gear only a smith keeps (two syntheses' worth),
-- part stacks wait only while there is room, nothing is ever thrown away, scrolls of its own job's spells
-- are learned (a stand-in for bots_party.lua's P.scrollUse, checked in test_scrolls.lua)
local function plan(bot)
    local a, s, _, l = C.sellPlan(bot)
    local out = { ah = {}, shop = {}, learn = {} }
    for _, r in ipairs(a) do out.ah[r.id] = (out.ah[r.id] or 0) + r.qty end
    for _, r in ipairs(s) do out.shop[r.id] = (out.shop[r.id] or 0) + r.qty end
    for _, r in ipairs(l or {}) do out.learn[r.id] = (out.learn[r.id] or 0) + r.qty end
    return out
end
local smith, cook2 = newBot('Smithy'), newBot('Cooky')
smith.vars['[Bot]Craft'] = 2; cook2.vars['[Bot]Craft'] = 8
smith.inv = { [14242] = 5 }; cook2.inv = { [14242] = 5 }
local ps, pc = plan(smith), plan(cook2)
check('rusty subligars: a smith (it refines them) keeps two syntheses\' worth, sells the other 3', (ps.ah[14242] or 0) + (ps.shop[14242] or 0) == 3, (ps.ah[14242] or 0) + (ps.shop[14242] or 0))
check('... a cook has no use for them: all 5 go', (pc.ah[14242] or 0) + (pc.shop[14242] or 0) == 5, (pc.ah[14242] or 0) + (pc.shop[14242] or 0))
cook2.inv = { [640] = 6, [9001] = 7, [9200] = 1, [9201] = 3 }
local pr = plan(cook2)
check('a roomy bag: part stacks wait to fill up', not pr.ah[640] and not pr.shop[640] and not pr.shop[9001])
for _, id in ipairs({ 1126, 1127, 2955, 2956, 2957, 1551, 1552, 1131, 1177, 1130 }) do cook2.inv[id] = 1 end -- (seals and orbs: kept)
check('(20 free places or fewer)', cook2:getFreeSlotsCount() <= 20, cook2:getFreeSlotsCount())
pr = plan(cook2)
check('... then a part stack worth it goes to the auction house as singles, a cheap one to a shop', pr.ah[640] == 6 and pr.shop[9001] == 7, tostring(pr.ah[640]) .. ' / ' .. tostring(pr.shop[9001]))
check('... a thing no shop pays for and the auction house prices under 100 is kept, never thrown away', (cook2.inv[9200] or 0) == 1 and not pr.shop[9200] and not pr.ah[9200])
check('... loot no recipe uses but the market prices (goblin masks): a part stack goes up as singles', pr.ah[9201] == 3, pr.ah[9201])
check('... never seals or orbs', not pr.shop[1126] and not pr.ah[1126])
local SCROLL_USE = { [4609] = 'learn', [4610] = 'later' }
xi.bots.scrollUse = function(_, id) return SCROLL_USE[id] end
local learnedNow = {}
xi.bots.learnScroll = function(b, id) if SCROLL_USE[id] == 'learn' and b:delItem(id, 1) then learnedNow[#learnedNow + 1] = id; return true end return false end
cook2.inv = { [4609] = 1, [4610] = 1, [4700] = 1 }
pr = plan(cook2)
check('scrolls: its own job\'s spell is learned, one a few levels ahead kept, another job\'s sold',
    pr.learn[4609] == 1 and not pr.shop[4610] and not pr.ah[4610] and not pr.learn[4610] and ((pr.shop[4700] or 0) + (pr.ah[4700] or 0)) == 1)
commands.bots.onTrigger(me, 'market', 'Cooky'); advance(120 * 1000)
check('at the market it learns the spell (the scroll is used up), keeps the later one', learnedNow[1] == 4609 and (cook2.inv[4609] or 0) == 0 and cook2.inv[4610] == 1)
xi.bots.scrollUse, xi.bots.learnScroll = nil, nil

-- 3e. (2026-12-03) the price mood never lifts a listing over what an NPC shop sells the item for (no one buys that)
local capper = newBot('Capper')
capper.vars['[Bot]Style'] = 4; capper.vars['[Bot]Craft'] = 8; capper.vars['[Bot]Thrift'] = 3; capper.gil = 1000 -- (a hard bargainer: asks the most)
capper.inv = { [9300] = 6 }
local capAh0 = #ah
for _ = 1, 4 do commands.bots.onTrigger(me, 'market', 'Capper'); advance(120 * 1000) end
local capped, over, highest = 0, 0, 0
for i = capAh0 + 1, #ah do
    local l = ah[i]
    if l.seller == capper.id and l.id == 9300 then capped = capped + 1; highest = math.max(highest, l.price); if l.price > 900 then over = over + 1 end end
end
check('a greedy bot lists a 1,000-gil item a shop sells for 900: never above 900', capped >= 2 and over == 0, capped .. ' listed, highest ' .. highest)

-- 4. HELM: a level 5 logger goes to East Ronfaure (101)
for i = 1, 4 do
    local npc = ent({ id = 17500000 + i, name = 'Logging_Point', kind = 3, zone = 101, x = 100 + i * 30, z = 50 })
    table.insert(zone(101).npcs, npc)
end
local nearYou = ent({ id = 17500010, name = 'Logging_Point', kind = 3, zone = 101, x = 900, z = 900 })
table.insert(zone(101).npcs, nearYou)
local logger = newBot('Woody')
logger.lvl = 5; logger.gil = 10000; logger.vars['[Bot]Helm'] = 2 -- LOGGING
me.zone, me.x, me.z = 101, 905, 900
commands.bots.onTrigger(me, 'gather', 'Woody')
check('!bots gather: it buys hatchets and goes to a logging area for its level', logger.zone == 101 and (logger.inv[1021] or 0) >= 6, logger.zone)
advance(6 * 60 * 1000)
local tradesDone = count('BotTrade', function(c) return c[3] == logger.id end)
check('it trades its hatchet to the logging points', tradesDone >= 5, tradesDone)
check('it always walks up to the point first (within 6 yalms)', not trades.far, trades.far)
check('never the point next to you', count('BotTrade', function(c) return c[4] == nearYou.id end) == 0)
check('it gets real items from the points', (logger.inv[770] or 0) >= 1)
advance(40 * 60 * 1000)
check('out of tools or time: back home to its town', logger.visits and (logger.visits[230] or logger.visits[231] or logger.visits[232]), logger.zone)
me.zone, me.x, me.z = 230, 500, 500


-- 6. fishing (no minigame): rod + bait, a dock in its nation's port, the place's own fish, skill-ups
local fisher = newBot('Fishy', 230)
fisher.gil = 5000; fisher.vars['[Bot]Craft'] = 8
commands.bots.onTrigger(me, 'fish', 'Fishy')
check('!bots fish: it buys a rod and bait and goes to its port', fisher.zone == 232 and (fisher.inv[17391] or 0) == 1 and (fisher.inv[17396] or 0) >= 30, fisher.zone)
advance(20 * 60 * 1000)
local caught = (fisher.inv[4401] or 0) + (fisher.inv[4472] or 0) + (fisher.inv[4480] or 0)
check('it catches fish that live there', caught >= 5, caught)
check('mostly the common ones (skill 1-5), not the skill 60 fish', (fisher.inv[4480] or 0) < caught / 4)
check('its fishing skill goes up', (fisher.skills[48] or 0) > 0, fisher.skills[48])
check('bait gets used', (fisher.inv[17396] or 0) < 36)
check('fishing animation while it waits', fisher.anim ~= nil)

-- 5. on their own: bots in town pick things to do from their personality
calls = {}
local town = {}
for i = 1, 12 do local b = newBot('Town' .. i); b.gil = 15000; b.lvl = 20; b.vars['[Bot]Craft'] = 8; town[#town + 1] = b end
advance(40 * 60 * 1000)
local busy = { craft = 0, market = 0 }
for _, c in ipairs(calls) do
    if c[1] == 'BotSynth' then busy.craft = busy.craft + 1 end
    if c[1] == 'BotAucSell' or c[1] == 'BotAucBuy' then busy.market = busy.market + 1 end
end
check('on their own, some bots craft', busy.craft >= 1, busy.craft)
commands.bots.onTrigger(me, 'where', 'Cookie')
check('!bots where shows the personality, craft level and gil', said[#said]:find('cooking') ~= nil and said[#said]:find('gil') ~= nil, said[#said])
local neg = false
for _, e in pairs(ents) do if e.gil and e.gil < 0 then neg = true end end
check('no bot ever goes below 0 gil', not neg)

print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
