-- Stand-in checks for "Bots get Signet": bots_signet.lua, its switch in extras.lua (!extras bot_signet) and the hook in
-- bots_extras.lua. Nothing on disk is read or written but the three server files.
-- Run with LuaJIT:  luajit test_signet.lua <the server's modules/custom/lua folder>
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
xi = { effect = { SIGNET = 253 }, effectFlag = { INFLUENCE = 0x01000000 } }

-- a stand-in bot: remembers what was done to it
local function newBot(id)
    local b = { id = id, calls = {} }
    function b:getID() return self.id end
    function b:isDead() return self.dead end
    function b:hasStatusEffect(e) return e == xi.effect.SIGNET and self.signet or false end
    function b:delStatusEffectsByFlag(flag, silent) self.calls[#self.calls + 1] = { 'byFlag', flag, silent }; self.sanction = nil end
    function b:addStatusEffect(e, p) self.calls[#self.calls + 1] = { 'add', e, p }; self.signet = true; self.added = (self.added or 0) + 1 end
    function b:delStatusEffectSilent(e) self.calls[#self.calls + 1] = { 'del', e }; self.signet = nil end
    return b
end

-----------------------------------
-- bots_signet.lua
-----------------------------------
local S = dofile(DIR .. '/bots_signet.lua')
local bot = newBot(1)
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

do -- how it is given and taken (as the conquest guards do it, xi.conquest.bestowSignet)
    local b = newBot(2)
    b.sanction = true
    S.tick(b, true); T = T + 60; S.tick(b, true)
    local first, second = b.calls[1] or {}, b.calls[2] or {}
    ok('Sanction and Sigil go first (influence effects, silently)', first[1] == 'byFlag' and first[2] == xi.effectFlag.INFLUENCE and first[3] == true and not b.sanction)
    local p = second[3] or {}
    ok('then Signet: silent, never runs out, from the bot itself', second[1] == 'add' and second[2] == xi.effect.SIGNET and p.duration == 0 and p.silent == true and p.origin == b)
    local before = #b.calls
    T = T + 60; S.tick(b, true)
    ok('has it: nothing more is done', #b.calls == before)
    T = T + 60; S.tick(b, false)
    local last = b.calls[#b.calls] or {}
    ok('off: taken away silently, nothing else', #b.calls == before + 1 and last[1] == 'del' and last[2] == xi.effect.SIGNET)
    T = T + 60; S.tick(b, false)
    ok('off and has none: nothing is done', #b.calls == before + 1)
end

do -- each bot has its own minute
    local a, b = newBot(3), newBot(4)
    S.tick(a, true); S.tick(b, true); T = T + 60; S.tick(a, true); S.tick(b, true)
    ok('two bots: each gets its own', a.signet and b.signet and a.added == 1 and b.added == 1)
end

do -- the bots part of the server (bots.cpp) is missing: BotIsBot does not exist
    local keep = BotIsBot
    BotIsBot = nil
    local b = newBot(5)
    S.tick(b, true); T = T + 60
    local okCall = pcall(S.tick, b, true)
    ok('no BotIsBot: no error, nobody gets anything', okCall and not b.signet)
    BotIsBot = keep
end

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

-----------------------------------
-- extras.lua: the switch (extras_config.lua and !extras are stand-ins here)
-----------------------------------
local CONFIG, written = nil, nil -- the text of extras_config.lua (nil = no file), and what !extras saved
local realLoadfile, realOpen = loadfile, io.open
loadfile = function(path, ...)
    if tostring(path):find('extras_config%.lua$') then
        return CONFIG and loadstring(CONFIG) or nil
    end
    return realLoadfile(path, ...)
end
io.open = function(path, mode, ...)
    if tostring(path):find('extras_config%.lua$') then
        written = ''
        return { write = function(_, s) written = written .. s end, close = function() CONFIG = written end }
    end
    return realOpen(path, mode, ...)
end
local command
xi.module = { registerCommand = function(name, cmd) if name == 'extras' then command = cmd end end }

local function freshExtras(config)
    CONFIG = config
    return dofile(DIR .. '/extras.lua')
end

local E = freshExtras(nil)
local listed = false
for _, key in ipairs(E.keys()) do listed = listed or key == 'bot_signet' end
ok('bot_signet is one of the switches, with its line for !extras', listed and E.about('bot_signet') ~= '')
ok('no extras_config.lua: on', E.on('bot_signet'))
E = freshExtras('return { bot_gates = true }')
ok('an older extras_config.lua without it: on', E.on('bot_signet'))
E = freshExtras('return { bot_signet = false, bot_gates = true }')
ok('the launcher switched it off: off', not E.on('bot_signet') and E.on('bot_gates'))
E = freshExtras('return { bot_signet = true }')
ok('the launcher switched it on: on', E.on('bot_signet'))

local said = {}
local you = { printToPlayer = function(_, text) said[#said + 1] = text end }
ok('!extras is registered', command ~= nil)
if command then
    command.onTrigger(you, 'bot_signet', 'off')
    ok('!extras bot_signet off: off, and saved', not E.on('bot_signet') and (written or ''):find('bot_signet = false', 1, true) ~= nil)
    command.onTrigger(you, 'bot_signet', 'on')
    ok('!extras bot_signet on: on again', E.on('bot_signet') and (written or ''):find('bot_signet = true', 1, true) ~= nil)
    said = {}
    command.onTrigger(you, '', '')
    local line = false
    for _, text in ipairs(said) do line = line or text:find('bot_signet: ON', 1, true) ~= nil end
    ok('!extras lists it', line)
    command.onTrigger(you, 'all', 'off')
    ok('!extras all off: it is off too', not E.on('bot_signet'))
    command.onTrigger(you, 'all', 'on')
end
ok('an unknown name is never on', not E.on('bot_signets'))

-----------------------------------
-- bots_extras.lua: the hook, once a second per bot (stand-ins for its other parts)
-----------------------------------
local socialTicks = 0
local function loadHook(signetPart)
    for _, name in ipairs({ 'extras', 'bots_social', 'bots_memory', 'bots_story', 'bots_gates', 'bots_signet' }) do
        package.loaded['modules/custom/lua/' .. name] = nil
        package.preload['modules/custom/lua/' .. name] = nil
    end
    package.preload['modules/custom/lua/extras'] = function() return E end
    package.preload['modules/custom/lua/bots_social'] = function() return { setup = function() end, tick = function() socialTicks = socialTicks + 1 end } end
    package.preload['modules/custom/lua/bots_signet'] = signetPart
    local realPrint = print
    print = function() end -- (bots_extras says which parts it could not load)
    local X = dofile(DIR .. '/bots_extras.lua')
    print = realPrint
    return X
end

local X = loadHook(function() return dofile(DIR .. '/bots_signet.lua') end)
local h = newBot(10)
X.tick(h, {}); T = T + 60; X.tick(h, {})
ok('hook, switch on: the bot gets Signet', h.signet)
command.onTrigger(you, 'bot_signet', 'off')
T = T + 60; X.tick(h, {})
ok('hook, !extras bot_signet off: taken away within a minute', not h.signet)
command.onTrigger(you, 'bot_signet', 'on')
socialTicks = 0
X = loadHook(function() return { tick = function() error('broken') end } end)
local okCall = pcall(X.tick, h, {})
ok('hook, a broken bots_signet.lua: no error, emotes still run', okCall and socialTicks == 1)
socialTicks = 0
X = loadHook(nil)
okCall = pcall(X.tick, h, {})
ok('hook, no bots_signet.lua (an older server): no error, emotes still run', okCall and socialTicks == 1)

loadfile, io.open = realLoadfile, realOpen
print(string.format('%d checks, %d failed', n, failed))
if failed > 0 then error('checks failed') end
