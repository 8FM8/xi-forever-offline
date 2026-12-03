-- squadpass 1.0: squad mates beside you stop holding you up. SIMULATION: the real squadpass.lua with a stand-in
-- Ashita (a party list, characters with positions and render flags, a clock). It checks which characters get the
-- "does not block" mark (0x40 in the main render flags) and when; it cannot tell whether the game then lets you
-- through, which needs a look in the game. Nothing is written outside a temporary folder.
--   luajit test_squadpass.lua
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local ADDON = HERE .. '/../../addons-src/squadpass/squadpass.lua'
io.stdout:setvbuf('no')
local passed, failed = 0, 0
local function check(c, label) if c then passed = passed + 1 else failed = failed + 1 io.write('FAIL: ', label, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local win = package.config:sub(1, 1) == '\\'
local function mkdir(p) if win then os.execute('mkdir "' .. p:gsub('/', '\\') .. '" 2>nul') else os.execute('mkdir -p "' .. p .. '"') end end
local function slurp(p) local f = io.open(p, 'rb') if not f then return nil end local s = f:read('*a') f:close() return s end
local function put(p, text) local f = assert(io.open(p, 'w')) f:write(text) f:close() end
local realPrint, realClock = print, os.clock
local PASS = 0x40

-- ---------------------------------------------------------------- a world: one loaded squadpass and its stand-ins
-- chars[index] = { id, name, x, y, z, flags }; party[slot] = { index, id, zone } (slot 0 is you)
local function world(opts)
    opts = opts or {}
    local W = { handlers = {}, clock = 100, said = {}, chars = {}, party = {}, writes = 0, zone = 100 }
    W.dir = os.tmpname(); os.remove(W.dir); mkdir(W.dir)
    if opts.settings then
        mkdir(W.dir .. '/config/addons/squadpass')
        put(W.dir .. '/config/addons/squadpass/settings.txt', opts.settings)
    end
    local ent = {}
    function ent:GetRenderFlags0(i) local c = W.chars[i] return c and c.flags or 0 end
    function ent:SetRenderFlags0(i, v)
        W.writes = W.writes + 1
        assert(type(v) == 'number' and v >= 0 and v <= 0xFFFFFFFF and v == math.floor(v), 'flags written as ' .. tostring(v))
        if W.chars[i] then W.chars[i].flags = v end
    end
    function ent:GetServerId(i) if W.broken then error('no reader') end local c = W.chars[i] return c and c.id or 0 end
    function ent:GetName(i) local c = W.chars[i] return c and c.name or '' end
    function ent:GetLocalPositionX(i) local c = W.chars[i] return c and c.x or 0 end
    function ent:GetLocalPositionY(i) local c = W.chars[i] return c and c.y or 0 end
    function ent:GetLocalPositionZ(i) local c = W.chars[i] return c and c.z or 0 end
    local party = {}
    function party:GetMemberIsActive(s) return W.party[s] and 1 or 0 end
    function party:GetMemberTargetIndex(s) return W.party[s] and W.party[s].index or 0 end
    function party:GetMemberServerId(s) return W.party[s] and W.party[s].id or 0 end
    function party:GetMemberZone(s) return W.party[s] and (W.party[s].zone or W.zone) or 0 end
    local manager = {}
    function manager:GetParty() return party end
    function manager:GetEntity() return ent end
    local env = setmetatable({}, { __index = _G })
    env.addon = {}
    env.AshitaCore = {}
    function env.AshitaCore:GetMemoryManager() return manager end
    function env.AshitaCore:GetInstallPath() return (W.dir:gsub('/', '\\')) end
    env.ashita = { events = { register = function(event, _, fn) W.handlers[event] = fn end },
                   fs = { create_directory = function(p) mkdir((p:gsub('\\', '/'))) end } }
    env.print = function(text) W.said[#W.said + 1] = tostring(text) end
    env.os = setmetatable({ clock = function() return W.clock end }, { __index = os })
    env.io = setmetatable({ open = function(p, mode) return io.open((p:gsub('\\', '/')), mode) end }, { __index = io })
    env.require = function(name)
        if name == 'common' then return true end
        return require(name)
    end
    local chunk = assert(loadfile(ADDON))
    setfenv(chunk, env)
    chunk()
    W.addon = env.addon
    function W.frame(dt) W.clock = W.clock + (dt or 0); W.handlers.d3d_present() end
    function W.wait(seconds) for _ = 1, math.floor(seconds / 0.05 + 0.5) do W.frame(0.05) end end
    function W.cmd(text)
        local e = { command = setmetatable({}, { __index = { args = function()
            local out = {} for word in text:gmatch('%S+') do out[#out + 1] = word end return out end } }), blocked = false }
        W.handlers.command(e)
        return e.blocked
    end
    function W.through(i) return bit.band(W.chars[i].flags, PASS) ~= 0 end
    function W.lastSaid() return W.said[#W.said] or '' end
    function W.settings() return slurp(W.dir .. '/config/addons/squadpass/settings.txt') end
    W.handlers.load()
    return W
end

-- you at the origin with one squad mate (0x700), a player in the party (0x401), and bystanders
local function scene(opts)
    local W = world(opts)
    W.chars[0x400] = { id = 12, name = 'Kiko', x = 0, y = 0, z = 0, flags = 0x200 }
    W.chars[0x401] = { id = 13, name = 'Friend', x = 0.5, y = 0, z = 0, flags = 0x200 }
    W.chars[0x700] = { id = 0x1064700, name = 'Gregor', x = 6, y = 0, z = 0, flags = 0x200 }
    W.chars[0x701] = { id = 0x1064701, name = 'Stranger', x = 0.5, y = 0.5, z = 0, flags = 0x200 }   -- someone else's mate
    W.chars[0x123] = { id = 0x1064123, name = 'Goblin', x = 0.8, y = 0, z = 0, flags = 0x200 }
    W.party[0] = { index = 0x400, id = 12 }
    W.party[1] = { index = 0x401, id = 13 }
    W.party[2] = { index = 0x700, id = 0x1064700 }
    return W
end

section('the add-on')
do
    local W = scene()
    check(W.addon.name == 'squadpass' and W.addon.version == '1.0', 'it names itself squadpass 1.0')
    check(type(W.addon.desc) == 'string' and #W.addon.desc > 10, 'it has a description for the Addons page')
    for _, event in ipairs({ 'load', 'unload', 'd3d_present', 'command' }) do
        check(type(W.handlers[event]) == 'function', 'it listens for ' .. event)
    end
    check(W.handlers.packet_in == nil and W.handlers.packet_out == nil, 'it reads and sends no packets')
end

section('beside you for a moment (the default)')
do
    local W = scene()
    W.wait(3)
    check(not W.through(0x700), 'a mate 6 yalms away stays solid')
    check(W.writes == 0, 'and nothing is written while nothing changes')
    W.chars[0x700].x = 1.0                    -- you run into it
    W.frame(0.05)
    check(not W.through(0x700), 'beside you: still solid at first')
    W.wait(0.8)
    check(not W.through(0x700), 'still solid after 0.85 seconds')
    W.wait(0.3)
    check(W.through(0x700), 'after a second beside you it lets you through')
    check(W.chars[0x700].flags == 0x240, 'only the one mark is added to its flags')
    local writes = W.writes
    W.wait(2)
    check(W.writes == writes, 'the mark is not written again every frame')
    W.chars[0x700].x = 3.0                    -- you walk through and a little past
    W.wait(1)
    check(W.through(0x700), 'it still lets you through while you are within 3.5 yalms')
    W.chars[0x700].x = 4.0
    W.frame(0.05)
    check(not W.through(0x700), 'once you step away it is solid again')
    check(W.chars[0x700].flags == 0x200, 'and its flags are as they were')
    W.chars[0x700].x = 1.0
    W.wait(0.5)
    check(not W.through(0x700), 'coming back, the second starts again')
    W.wait(0.6)
    check(W.through(0x700), 'and it lets you through again')
end

section('only squad mates in your party')
do
    local W = scene()
    W.chars[0x700].x = 1.0
    W.wait(5)
    check(W.through(0x700), 'your squad mate lets you through')
    check(not W.through(0x401), 'a player in your party is never touched (the game handles players)')
    check(not W.through(0x701), 'a squad mate that is not in your party is never touched')
    check(not W.through(0x123), 'a monster is never touched')
    check(not W.through(0x400), 'you are never touched')
    -- an alliance member's mate (slot 7) counts
    W.chars[0x702] = { id = 0x1064702, name = 'Ally', x = 0, y = 1.5, z = 0, flags = 0x200 }
    W.party[7] = { index = 0x702, id = 0x1064702 }
    W.wait(1.2)
    check(W.through(0x702), 'a squad mate in your alliance lets you through too')
    -- the party list names a number another character has since taken
    W.chars[0x703] = { id = 0x1064999, name = 'Newcomer', x = 0, y = -1, z = 0, flags = 0x200 }
    W.party[3] = { index = 0x703, id = 0x1064703 }
    W.wait(2)
    check(not W.through(0x703), 'a number taken by another character is left alone')
    -- a party member in another area has no number here
    W.party[4] = { index = 0, id = 0x1064704 }
    W.wait(1)
    check(true, 'a mate in another area is skipped without an error')
    check(#W.said == 0, 'and nothing is said in the chat log by itself')
end

section('height')
do
    local W = scene()
    W.chars[0x700].x, W.chars[0x700].z = 0.5, -10   -- on the floor above, right over you
    W.wait(3)
    check(not W.through(0x700), 'a mate on another floor does not count as beside you')
    W.chars[0x700].z = -2
    W.wait(1.2)
    check(W.through(0x700), 'a mate on the step above does')
end

section('flags with the top bit set')
do
    local W = scene()
    W.chars[0x700].x, W.chars[0x700].flags = 1.0, 0x80000200
    W.wait(1.2)
    check(W.chars[0x700].flags == 0x80000240, 'the mark goes on without disturbing the other flags')
    W.chars[0x700].x = 9
    W.frame(0.05)
    check(W.chars[0x700].flags == 0x80000200, 'and comes off the same way')
end

section('a mark the game put there itself')
do
    local W = scene()
    W.chars[0x700].flags = 0x240              -- already marked, not by this add-on
    W.wait(2)
    check(W.through(0x700) and W.writes == 0, 'far away: left as the game has it')
    W.cmd('/squadpass off')
    W.wait(1)
    check(W.through(0x700) and W.writes == 0, 'even "off" does not take off a mark it did not put there')
end

section('the game takes the mark off again')
do
    local W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    check(W.through(0x700), 'it lets you through')
    W.chars[0x700].flags = 0x200              -- (as if an update from the server had reset the flags)
    check(not W.through(0x700), 'the mark is gone')
    W.frame(0.05)
    check(W.through(0x700), 'and is back on the next frame')
end

section('always, and off')
do
    local W = scene()
    check(W.cmd('/squadpass always'), '/squadpass is this add-on\'s command')
    W.frame(0.05)
    check(W.through(0x700), 'always: a mate 6 yalms away lets you through at once')
    check(not W.through(0x401) and not W.through(0x701) and not W.through(0x123), 'always: still only your squad mates')
    check(W.lastSaid():find('never hold you up', 1, true) ~= nil, 'it says so')
    W.cmd('/squadpass off')
    W.frame(0.05)
    check(not W.through(0x700), 'off: solid again')
    W.chars[0x700].x = 1.0
    W.wait(5)
    check(not W.through(0x700), 'off: solid however long you stand beside it')
    W.cmd('/squadpass on')
    W.wait(0.5)
    check(not W.through(0x700), 'on again: the second starts from now')
    W.wait(0.6)
    check(W.through(0x700), 'on again: then it lets you through')
end

section('a mate that is sent away, another area, unloading')
do
    local W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    check(W.through(0x700), 'it lets you through')
    W.party[2] = nil                          -- dismissed, but its character is still drawn for a moment
    W.frame(0.05)
    check(not W.through(0x700), 'sent away: solid again')

    W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    W.zone = 101                              -- you changed areas: the same numbers, other characters
    W.chars[0x700] = { id = 0x1065700, name = 'Somebody', x = 1, y = 0, z = 0, flags = 0x200 }
    W.party[2] = { index = 0x700, id = 0x1065700 }
    local writes = W.writes
    W.frame(0.05)
    check(not W.through(0x700) and W.writes == writes, 'a new area starts fresh')

    W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    W.zone = 101                              -- (even should the server give the newcomer the very same id)
    W.chars[0x700] = { id = 0x1064700, name = 'Gregor', x = 1, y = 0, z = 0, flags = 0x200 }
    W.frame(0.05)
    check(not W.through(0x700), 'in a new area a mate beside you starts its second again')
    W.wait(1.1)
    check(W.through(0x700), 'and then lets you through')

    W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    W.party[0] = nil                          -- back at the title screen
    W.frame(0.05)
    W.frame(0.05)
    check(true, 'no party at all is handled without an error')
    check(#W.said == 0, 'and without a word in the chat log')

    W = scene()
    W.chars[0x700].x = 1.0
    W.wait(1.2)
    check(W.through(0x700), 'it lets you through')
    W.handlers.unload()
    check(not W.through(0x700), 'unloading the add-on makes the mates solid again')
end

section('commands and the kept choice')
do
    local W = scene()
    check(not W.cmd('/other thing'), 'other commands are not taken')
    check(not W.cmd('/squadpassword'), 'nor one that only starts the same')
    W.cmd('/squadpass delay 9')
    check(W.lastSaid():find('after 5 seconds', 1, true) ~= nil, 'the delay stops at 5 seconds')
    W.cmd('/squadpass delay 0.5')
    check(W.settings() == 'mode=on\ndelay=0.5\n', 'the choice is written to settings.txt')
    W.chars[0x700].x = 1.0
    W.wait(0.4)
    check(not W.through(0x700), 'delay 0.5: not yet at 0.4 seconds')
    W.wait(0.2)
    check(W.through(0x700), 'delay 0.5: through at 0.6 seconds')
    local before = #W.said
    W.cmd('/squadpass delay soon')
    check(#W.said == before + 1 and W.lastSaid():find('0 to 5', 1, true) ~= nil and W.settings() == 'mode=on\ndelay=0.5\n',
        'a delay that is not a number changes nothing and says how')
    W.cmd('/squadpass banana')
    check(W.lastSaid():find('/squadpass always', 1, true) ~= nil, 'an unknown word lists the commands')
    W.cmd('/squadpass')
    check(W.said[#W.said - 1]:find('let you through after 0.5 seconds', 1, true) ~= nil, 'no word: what it is doing')
    check(W.lastSaid():find('Gregor 1.0 yalms: lets you through', 1, true) ~= nil, 'and each mate, how far, and its state')
    W.cmd('/squadpass delay 1')
    check(W.lastSaid():find('after 1 second beside', 1, true) ~= nil, 'one second is not "1 seconds"')

    W = scene({ settings = 'mode=always\ndelay=2.5\n' })
    W.frame(0.05)
    check(W.through(0x700), 'a kept "always" is used from the start')
    W.cmd('/squadpass on')
    check(W.lastSaid():find('after 2.5 seconds', 1, true) ~= nil, 'and so is the kept delay')

    W = scene({ settings = 'mode=sideways\r\ndelay=-3\r\nnonsense\n' })
    W.cmd('/squadpass on')
    check(W.lastSaid():find('after 0 seconds', 1, true) ~= nil, 'a damaged file: the mode falls back to "on", the delay stays in range')
end

section('when the game cannot be read')
do
    local W = scene()
    W.chars[0x700].x = 1.0
    W.broken = true                           -- (as if this Ashita had no such reader)
    W.wait(2)
    check(#W.said == 1 and W.said[1]:find('stay solid', 1, true) ~= nil, 'an error is said once, in plain words')
    check(not W.through(0x700) and W.writes == 0, 'and nothing is written')
    W.broken = false
    W.wait(1.2)
    check(W.through(0x700) and #W.said == 1, 'when the game can be read again it carries on, without another line')
end

os.clock = realClock
print = realPrint
io.write(string.format('\n%d passed, %d failed\n', passed, failed))
if failed > 0 then error('squadpass test failed') end
