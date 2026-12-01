-- Stand-in checks for "Bots get Signet" (bots_signet.lua). Run with LuaJIT: test_signet.lua <the server's modules/custom/lua folder>
local DIR = (arg and arg[1]) or '.'
local failed, n = 0, 0
local function ok(name, cond)
    n = n + 1
    print((cond and 'ok   ' or 'FAIL ') .. name)
    if not cond then failed = failed + 1 end
end

local T, ISBOT = 1000, true
os.time = function() return T end
BotIsBot = function() return ISBOT end
xi = { effect = { SIGNET = 253 }, effectFlag = { INFLUENCE = 1 } }
local bot = {}
function bot:getID() return 1 end
function bot:isDead() return self.dead end
function bot:hasStatusEffect() return self.signet end
function bot:delStatusEffectsByFlag() end
function bot:addStatusEffect(_, p) assert(p.duration == 0 and p.origin == bot); self.signet = true; self.added = (self.added or 0) + 1 end
function bot:delStatusEffectSilent() self.signet = nil end

local S = dofile(DIR .. '/bots_signet.lua')
local function tick(on) T = T + 60; S.tick(bot, on) end
S.tick(bot, true); tick(true) ok('on: gets Signet within a minute', bot.signet)
tick(true) ok('not given twice', bot.added == 1)
bot.signet = nil; S.tick(bot, true) ok('waits between looks', not bot.signet)
tick(true) ok('lost: given again', bot.signet)
tick(false) ok('off: taken away', not bot.signet)
bot.dead = true; tick(true) ok('dead: waits', not bot.signet)
bot.dead = nil; tick(true) ok('raised: gets it', bot.signet)
bot.signet = nil; ISBOT = false; tick(true) ok('a real player gets nothing', not bot.signet)
bot.signet = true; tick(false) ok('a real player loses nothing', bot.signet) ISBOT = true

-- 1500 bots, 10 minutes: how many are looked at in one second
do
    local M, looks, peak, total, per = dofile(DIR .. '/bots_signet.lua'), 0, 0, 0, {}
    local id
    local e = { getID = function() return id end, hasStatusEffect = function() looks = looks + 1; per[id] = (per[id] or 0) + 1 return true end }
    for _ = 1, 600 do
        T, looks = T + 1, 0
        for i = 1, 1500 do id = i M.tick(e, true) end
        peak, total = math.max(peak, looks), total + looks
    end
    local even = true
    for i = 1, 1500 do even = even and per[i] == 10 end
    ok(string.format('1500 bots: each looked at once a minute, %d a second on average, %d at most', total / 600, peak), even and peak < 60)
end

print(string.format('%d checks, %d failed', n, failed))
if failed > 0 then error('checks failed') end
