-- Tests for the rest pose (servermenu 1.43): a resting squad mate is sat down in the client (pose 33), because the game
-- client never shows a pose on a squad mate. Same stand-in Ashita and ImGui as test_servermenu_camp.lua, plus a stand-in
-- memory manager (party, entities, positions).
--   texlua test_servermenu_restpose.lua [path to servermenu.lua]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local KIT = HERE .. '/../../addons-src'
io.stdout:setvbuf('no')
local PATH = arg[1] or (KIT .. '/servermenu/servermenu.lua')
local passed, failed = 0, 0
local function check(cond, label) if cond then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(name) io.write('\n== ', name, '\n') end
local function mkdir(path)
    path = path:gsub('[/\\]+$', '')
    if package.config:sub(1, 1) == '\\' then os.execute('mkdir "' .. path:gsub('/', '\\') .. '" 2>nul')
    else os.execute('mkdir -p "' .. path .. '"') end
end

-- the game's memory: you in slot 0, mates in slots 1-5 by their target index
local function memory()
    local M = { zone = 100, slots = { [1] = 1792, [2] = 1793 }, ent = {} }
    local function stub(t) return setmetatable(t, { __index = function() return function() return 0 end end }) end
    M.party = stub({
        GetMemberName = function(_, i) return i == 0 and 'Hurami' or 'Mate' end,
        GetMemberServerId = function(_, i) return i == 0 and 4242 or 0 end,
        GetMemberZone = function() return M.zone end,
        GetMemberIsActive = function(_, i) return (i == 0 or M.slots[i]) and 1 or 0 end,
        GetMemberTargetIndex = function(_, i) if i == 0 then return 1024 end return M.slots[i] or 0 end,
    })
    local function e(idx) M.ent[idx] = M.ent[idx] or { status = 0, server = 0, x = 10, y = 20 } return M.ent[idx] end
    M.entity = stub({
        GetStatus = function(_, i) return e(i).status end,
        GetStatusServer = function(_, i) return e(i).server end,
        SetStatus = function(_, i, v) e(i).status = v end,
        SetStatusServer = function(_, i, v) e(i).server = v end,
        GetLocalPositionX = function(_, i) return e(i).x end,
        GetLocalPositionY = function(_, i) return e(i).y end,
        GetLocalPositionZ = function() return 0 end,
    })
    M.player = stub({ GetLoginStatus = function() return 2 end, GetIsZoning = function() return 0 end })
    M.mm = stub({ GetParty = function() return M.party end, GetEntity = function() return M.entity end,
                  GetPlayer = function() return M.player end })
    M.e = e
    return M
end

local function boot()
    local W = { handlers = {}, clock = 100, printed = {} }
    W.chat = { sent = {}, input = false }
    function W.chat:QueueCommand(mode, command) self.sent[#self.sent + 1] = command end
    function W.chat:IsInputOpen() return self.input end
    addon = {}
    W.dir = os.tmpname(); os.remove(W.dir); mkdir(W.dir); W.dir = W.dir .. '/'
    W.M = memory()
    ashita = { events = { register = function(name, id, fn) W.handlers[name] = fn end }, time = { get_tick64 = function() return W.clock * 1000 end },
               fs = { create_directory = function(path) mkdir(path) end } }
    AshitaCore = { GetChatManager = function() return W.chat end, GetInstallPath = function() return W.dir end,
                   GetMemoryManager = function() return W.M.mm end }
    function string.args(s) local t = {} for w in s:gmatch('%S+') do t[#t + 1] = w end return t end
    package.loaded['common'] = true
    package.loaded['imgui'] = nil
    package.preload['imgui'] = function()
        local im = setmetatable({}, { __index = function() return function() end end })
        function im.Begin() return true end
        function im.BeginChild() return true end
        function im.GetWindowPos() return 0, 0 end
        function im.GetWindowWidth() return 620 end
        return im
    end
    print = function(...) local parts = {} for i = 1, select('#', ...) do parts[#parts + 1] = tostring((select(i, ...))) end W.printed[#W.printed + 1] = table.concat(parts, ' ') end
    setmetatable(_G, nil)
    assert(loadfile(PATH))()
    W.handlers.load()
    function W.frame(dt) W.clock = W.clock + (dt or 0.1); W.handlers.d3d_present() end
    function W.run(seconds, step) step = step or 0.25 for _ = 1, math.floor(seconds / step + 0.5) do W.frame(step) end end
    function W.line(text) local e = { message = '[Hurami] : ' .. text, blocked = false } W.handlers.text_in(e) return e end
    function W.count(fragment) local n = 0 for _, s in ipairs(W.chat.sent) do if s:find(fragment, 1, true) then n = n + 1 end end return n end
    return W
end

local CAPS = 'squadpanel:cap|reapply1,campmove,camprange,gearlock,weapontype,restpose'
local OLD_CAPS = 'squadpanel:cap|reapply1,campmove,camprange,gearlock,weapontype'
local MATE = 'squadpanel:1|Kyo|PLD|20|WAR|10|tank|balanced|1|14'
local function answer(W, caps) W.line(MATE); W.line(caps); W.line('squadpanel:end'); W.frame() end

section('no answer read yet: the menu asks for its panel once, by itself')
local W = boot()
W.run(12)
check(W.count('!squad panel') == 1, 'one !squad panel at the start (got ' .. W.count('!squad panel') .. ')')
check(W.count('!squad restpose') == 0, 'no !squad restpose before the server offered it')
W.run(30)
check(W.count('!squad panel') == 1, 'and not again while the menu stays closed')

section('the server offers restpose: asked once in the zone')
answer(W, CAPS)
W.run(6)
check(W.count('!squad restpose on') == 1, '!squad restpose on is sent')
W.run(20)
check(W.count('!squad restpose on') == 1, 'only once in this zone')
check(W.line('squadpanel:restpose|1').blocked, 'the answer is kept out of the chat log')

section('a mate sits down and stands up')
local e = W.M.e(1792)
check(W.line('squadpanel:rest|1792|1').blocked, 'the rest line is kept out of the chat log')
W.frame()
check(e.status == 33 and e.server == 33, 'the mate is sat down with the /heal pose (' .. e.status .. ', ' .. e.server .. ')')
check(W.M.e(1793).status == 0, 'the other mate stays standing')
e.status = 0; W.frame()
check(e.status == 33, 'a pose the game reset is set again')
W.line('squadpanel:rest|1792|0'); W.frame()
check(e.status == 0 and e.server == 0, 'it stands up when the server says so')

section('a sitting mate that moves stands up at once and stays up')
W.line('squadpanel:rest|1792|1'); W.frame()
check(e.status == 33, 'sitting')
e.x = e.x + 1; W.frame()
check(e.status == 0, 'stood up as it moves (no gliding while seated)')
W.run(2)
check(e.status == 0, 'still up while the server has not said it again')
W.line('squadpanel:rest|1792|0'); W.line('squadpanel:rest|1792|1'); W.frame()
check(e.status == 33, 'sits again when the server says it sits again')

section('the pose number: /sit when idle, /heal takes over, then up')
W.line('squadpanel:rest|1792|0'); W.frame()
check(e.status == 0, 'standing first')
W.line('squadpanel:rest|1792|47'); W.frame()
check(e.status == 47 and e.server == 47, 'idle: the /sit pose (' .. e.status .. ')')
W.line('squadpanel:rest|1792|33'); W.frame()
check(e.status == 33, 'resting takes over: the /heal pose')
W.line('squadpanel:rest|1792|0'); W.frame()
check(e.status == 0, 'and up again')
W.line('squadpanel:rest|1792|47'); W.frame()
e.x = e.x + 1; W.frame()
check(e.status == 0, 'a seated (/sit) mate that moves stands up too')
W.line('squadpanel:rest|1792|0'); W.frame()

section('the Idle setting line')
check(W.line('squadpanel:idle|0').blocked, 'the idle line is kept out of the chat log')

section('a dismissed mate is forgotten, a pose another add-on set is left alone')
W.M.slots[1] = nil; W.frame()
e.status = 47; W.frame()
check(e.status == 47, 'no longer touched once it left the party')
W.M.e(1793).status = 47; W.frame()
check(W.M.e(1793).status == 47, 'a mate the server never said sits is never stood up by the menu')

section('a new zone: the server is asked again, the old mates are forgotten')
W.M.slots[1] = 1792; e.status = 0
W.line('squadpanel:rest|1792|1'); W.frame()
check(e.status == 33, 'sitting before the zone change')
W.M.zone = 101; W.frame()
e.status = 0; W.frame()
check(e.status == 0, 'the index is a new entity after the zone: not sat down')
W.run(6)
check(W.count('!squad restpose on') == 2, 'restpose on again in the new zone')

section('an older server (no restpose word): nothing is asked')
W = boot()
answer(W, OLD_CAPS)
W.run(20)
check(W.count('!squad restpose') == 0, 'no !squad restpose to a server that does not offer it')
check(W.count('!squad panel') == 0, 'and no extra panel ask: an answer was already read')

-- (2026-12-03, DEV r52) the cap line reached the game's 150-byte chat line: newer words come on a cap2 line; the menu
-- adds both lines' words (a word only on cap2 must count, and cap2 must not wipe out the cap line's words)
section('cap2: words on a second line add to the cap line')
W = boot()
W.line(MATE); W.line(OLD_CAPS); W.line('squadpanel:cap2|restpose,withyou'); W.line('squadpanel:end'); W.frame()
W.run(6)
check(W.count('!squad restpose on') == 1, 'restpose read from the cap2 line (and the cap line\'s words kept)')
W = boot()
W.line(MATE); W.line(OLD_CAPS); W.line('squadpanel:end'); W.frame()
W.run(6)
check(W.count('!squad restpose') == 0, 'without it: nothing (no word left over from another answer)')

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
