-- modules/custom/late/exp_band.lua with stand-ins (2026-11-29: Horizon's three bands).  texlua/luajit test_exp_band.lua <exp_band.lua>
local PATH = arg[1]
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; print('FAIL ' .. l) end end
local overrides = {}
package.preload['modules/module_utils'] = function()
    Module = { new = function() return { addOverride = function(_, path, fn) overrides[path] = fn end } end }
    return true
end
package.preload['scripts/globals/conquest'] = function() return true end
local NOW = 100000
os.time = function() return NOW end
xi = { keyItem = { CONQUEST_PROMOTION_VOUCHER = 999 }, settings = { main = { BYPASS_EXP_RING_ONE_PER_WEEK = 0, ALLOW_MULTIPLE_EXP_RINGS = 0 } }, effect = { DEDICATION = 249 }, itemUtils = {}, msg = { basic = { ITEM_UNABLE_TO_USE_2 = 92 } } }
local expCall
xi.itemUtils.addItemExpEffect = function(t, e, p, d, sub) expCall = { e, p, d, sub } end
local superCalled = 0
super = function() superCalled = superCalled + 1 end
NextConquestTally = function() return 999 end
npcUtil = { tradeHas = function(trade, id) return trade.item == id end, giveItem = function(p, id) p.items[id] = true; return true end }
local said, updated, menu = {}, nil, nil
local p = { cp = 2500, vars = {}, items = {} }
function p:printToPlayer(t) said[#said + 1] = t end
function p:getCP() return self.cp end
function p:delCP(n) self.cp = self.cp - n end
function p:getCharVar(k) return self.vars[k] or 0 end
function p:setCharVar(k, v) self.vars[k] = v end
function p:hasItem(id) return self.items[id] ~= nil end
function p:hasStatusEffect() return false end
function p:hasKeyItem(k) return self.ki and self.ki[k] or false end
function p:delKeyItem(k) self.ki[k] = nil end
function p:confirmTrade() for id in pairs(self.items) do self.items[id] = nil end end
function p:addItem(id) self.items[id] = true end
function p:updateEvent(...) updated = { ... } end
function p:timer(_, fn) fn(self) end
function p:customMenu(mn) menu = mn end
dofile(PATH)
local fin, upd, trade = overrides['xi.conquest.overseerOnEventFinish'], overrides['xi.conquest.overseerOnEventUpdate'], overrides['xi.conquest.overseerOnTrade']
local function pick(label) for _, o in ipairs(menu.options) do if o[1]:find(label, 1, true) then o[2](p) return true end end return false end
local function last() return said[#said] or '' end

-- the list
upd(p, 1, 32933, 0)
check(updated and updated[2] == 0 and updated[3] == 15761, 'the Chariot line goes on to the confirm')
upd(p, 1, 32930, 0); fin(p, 1, 32930, 0, 0, 0)
check(superCalled == 2, 'other lines go to the overseer as usual')
fin(p, 1, 32934, 0, 0, 0)
check(menu and #menu.options == 5, 'the Empress line opens the band list (3 bands, info, never mind)')
check(menu.options[2][1]:find('Emperor Band') and menu.options[2][1]:find('1100'), 'the Emperor Band is in it: ' .. menu.options[2][1])
pick('How do they differ'); check(last():find('one purchase or recharge') ~= nil, 'the differences')

-- Emperor: +75%, 150 min, 2250, 5 charges, 1 h
pick('Emperor Band')
check(p.cp == 1400 and p:hasItem(15763) and p.vars.CONQUEST_RING_RECHARGE == 1, 'Emperor bought for 1100, the period marked')
local ec, eu = overrides['xi.items.emperor_band.onItemCheck'], overrides['xi.items.emperor_band.onItemUse']
check(ec(p) == 0, 'it can be used'); eu(p)
check(expCall[2] == 75 and expCall[3] == 9000 and expCall[4] == 2250, 'Emperor use: +75%, 150 min, 2250')
check(ec(p) ~= 0 and last():find('1h 00m') ~= nil, 'then an hour: ' .. last())
for _ = 1, 4 do NOW = NOW + 3601; eu(p) end
NOW = NOW + 3601
check(ec(p) ~= 0 and last():find('no charges') ~= nil, '5 charges, then none')
fin(p, 1, 32933, 0, 0, 0); pick('Chariot Band')
check(p.cp == 1400 and last():find('Only one at a time') ~= nil, 'only one band at a time')
trade(p, {}, { item = 15763 }, 0, 0)
check(p.cp == 1400 and last():find('already bought or recharged') ~= nil, 'no recharge in the period it was bought')
p.vars.CONQUEST_RING_RECHARGE = 0; p.cp = 5000
trade(p, {}, { item = 15763 }, 0, 0)
check(p.cp == 3900 and p.vars['[ExpBand]Uses'] == 0 and ec(p) == 0, 'next period: a full recharge is 1100')
trade(p, {}, { item = 15763 }, 0, 0)
check(last():find('already bought or recharged') ~= nil, 'once per period')

-- Empress: 10 charges, 15 min; a part-used recharge costs its share
p.items = {}; p.vars = {}; p.cp = 5000
fin(p, 1, 32934, 0, 0, 0); pick('Empress Band')
local mc, mu = overrides['xi.items.empress_band.onItemCheck'], overrides['xi.items.empress_band.onItemUse']
mu(p)
check(expCall[2] == 50 and expCall[3] == 10800 and expCall[4] == 1000, 'Empress use: +50%, 180 min, 1000')
check(mc(p) ~= 0 and last():find('15 min') ~= nil, 'then 15 minutes: ' .. last())
NOW = NOW + 901; mu(p); NOW = NOW + 901; mu(p); NOW = NOW + 901
p.vars.CONQUEST_RING_RECHARGE = 0
trade(p, {}, { item = 15762 }, 0, 0)
check(p.cp == 4000 - 300, '3 of 10 charges used: 300 CP (' .. p.cp .. ')')

-- Chariot: +100%, 240 min, 4000, 3 charges, 16 h
p.items = {}; p.vars = {}; p.cp = 1199
fin(p, 1, 32933, 0, 0, 0); pick('Chariot Band')
check(not p:hasItem(15761) and last():find('1200') ~= nil, 'Chariot costs 1200')
p.cp = 1200; fin(p, 1, 32933, 0, 0, 0); pick('Chariot Band')
local cc, cu = overrides['xi.items.chariot_band.onItemCheck'], overrides['xi.items.chariot_band.onItemUse']
check(p.cp == 0 and p:hasItem(15761), 'Chariot bought')
cu(p)
check(expCall[2] == 100 and expCall[3] == 14400 and expCall[4] == 4000, 'Chariot use: +100%, 240 min, 4000')
check(cc(p) ~= 0 and last():find('16h 00m') ~= nil, 'then 16 hours: ' .. last())
-- the tutorial's voucher pays for one band
p.items = {}; p.vars = {}; p.cp = 0; p.ki = { [999] = true }
fin(p, 1, 32933, 0, 0, 0)
check(menu.options[3][1]:find('voucher') ~= nil, 'the list says the voucher pays: ' .. menu.options[3][1])
pick('Chariot Band')
check(p:hasItem(15761) and p.cp == 0 and not p.ki[999] and p.vars.CONQUEST_RING_RECHARGE == 1, 'free with the voucher, voucher gone, period marked')
print(passed .. ' passed, ' .. failed .. ' failed')
