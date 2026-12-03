--[[
squadpass 1.0  (XI: Forever Offline, 2026-12-03)
Kiko: "Squad mates are completely solid and I can't push past them, which means I can get trapped if they stand
around me when I'm behind a monster."

What the game does: when you run into a character it holds you for half a second, then lets you through that one
character for as long as you overlap it. It only ever does this for the single nearest character, and the half second
starts over whenever the nearest one changes or contact breaks for a frame. One NPC in town is no trouble. A squad of
fighters shuffling around a monster starts the wait over and over, so you run in place: boxed in.

With this add-on the squad mates in your party (and alliance) stop holding you up once they have been right beside
you for a moment, all of them at the same time. Run at a mate from a distance and it still stops you briefly, as a
player would; step away and it is solid again.

  /squadpass             what it is doing now, mate by mate
  /squadpass on          as above (the default)
  /squadpass always      your squad mates never hold you up (as Ashita's casper add-on does with players)
  /squadpass off         as the game has them
  /squadpass delay N     seconds beside a mate before it lets you through (0 to 5; default 1)

How: every character carries a "does not hold you up" mark that the game's own cutscenes use (0x40 in its main
render flags; casper, by atom0s, sets the same mark on players). This add-on sets it on your party's squad mates and
takes it off again. Only squad mates in your party are touched: never monsters, NPCs or players. Nothing is sent to
the server. Your choice is kept in config/addons/squadpass/settings.txt.
]]

addon.name    = 'squadpass';
addon.author  = 'XI: Forever Offline';
addon.version = '1.0';
addon.desc    = 'Squad mates beside you no longer hold you up, so they cannot box you in.';
addon.link    = 'https://xiforever.com';

require('common');

local PASS        = 0x40;    -- in a character's main render flags: it does not hold you up (what casper sets on players)
local FIRST, LAST = 0x700, 0x8FF; -- the target numbers of characters the server makes on the fly, squad mates among
                                  -- them. Players are 0x400-0x6FF, so a party member up here is never a player.
local REACH       = 2.5;     -- yalms on the ground: "right beside" a mate (wider than where the game stops you)
local LET_GO      = 3.5;     -- yalms: past this a mate is solid again
local HEIGHT      = 4.0;     -- yalms up or down that still count as beside (not the floor above)
local MODES       = { on = true, always = true, off = true };

local S = { mode = 'on', delay = 1.0, mates = {}, zone = nil, warned = false };

local function mem() return AshitaCore:GetMemoryManager(); end

local function say(text)
    print('\31\200[squadpass]\31\130 ' .. text);
end

-----------------------------------------------------------------------
-- your choice: config/addons/squadpass/settings.txt
-----------------------------------------------------------------------
local function settings_path()
    return AshitaCore:GetInstallPath() .. '\\config\\addons\\squadpass\\settings.txt';
end

local function clamp_delay(value)
    value = tonumber(value);
    if value == nil or value ~= value then return nil; end
    return math.max(0, math.min(5, value));
end

local function load_settings()
    pcall(function()
        local handle = io.open(settings_path(), 'r');
        if handle == nil then return; end
        for line in handle:lines() do
            local k, v = line:match('^(%w+)=(.-)%s*$');
            if k == 'mode' and MODES[v] then S.mode = v; end
            if k == 'delay' and clamp_delay(v) ~= nil then S.delay = clamp_delay(v); end
        end
        handle:close();
    end);
end

local function save_settings()
    pcall(function()
        ashita.fs.create_directory(AshitaCore:GetInstallPath() .. '\\config\\addons\\squadpass');
        local handle = io.open(settings_path(), 'w');
        if handle == nil then return; end
        handle:write('mode=' .. S.mode .. '\n');
        handle:write('delay=' .. tostring(S.delay) .. '\n');
        handle:close();
    end);
end

-----------------------------------------------------------------------
-- the mark on one character
-----------------------------------------------------------------------
local function marked(ent, index)
    return bit.band(ent:GetRenderFlags0(index), PASS) ~= 0;
end

-- Sets or clears the mark, and writes only when it changes. The flags are kept as a plain positive number (adding or
-- taking away the one bit) so a character whose top flag is set is never written back as a negative number.
local function mark(ent, index, on)
    local flags = ent:GetRenderFlags0(index);
    local has = bit.band(flags, PASS) ~= 0;
    if on and not has then
        ent:SetRenderFlags0(index, flags + PASS);
        return true;
    elseif not on and has then
        ent:SetRenderFlags0(index, flags - PASS);
        return true;
    end
    return false;
end

-----------------------------------------------------------------------
-- who the squad mates are: the party members (and alliance members) that are not players and are here
-----------------------------------------------------------------------
local function party_mates(party, ent)
    local here = {};
    for slot = 1, 17 do
        if party:GetMemberIsActive(slot) == 1 then
            local index = party:GetMemberTargetIndex(slot);
            if index ~= nil and index >= FIRST and index <= LAST then
                local id = party:GetMemberServerId(slot);
                local there = ent:GetServerId(index);
                -- the character standing at that number has to be the party member (not one that took the number since)
                if there ~= nil and there ~= 0 and (id == nil or id == 0 or id == there) then
                    here[index] = there;
                end
            end
        end
    end
    return here;
end

local function forget(ent, index, state)
    if state.ours and ent:GetServerId(index) == state.id then
        mark(ent, index, false);
    end
    S.mates[index] = nil;
end

local function ground_distance(ent, me, index)
    local dx = ent:GetLocalPositionX(index) - ent:GetLocalPositionX(me);
    local dy = ent:GetLocalPositionY(index) - ent:GetLocalPositionY(me);
    local up = math.abs(ent:GetLocalPositionZ(index) - ent:GetLocalPositionZ(me));   -- (Ashita's Z is the height)
    return math.sqrt(dx * dx + dy * dy), up;
end

-- Beside you for S.delay seconds, a mate lets you through; once you step away it holds you up again.
local function lets_through(state, far, up, now)
    if far <= REACH and up <= HEIGHT then
        state.since = state.since or now;
        if now - state.since >= S.delay then
            state.through = true;
        end
    elseif far > LET_GO or up > HEIGHT then
        state.since, state.through = nil, false;
    end
    return state.through == true;
end

local function tick(now)
    local manager = mem();
    local party, ent = manager:GetParty(), manager:GetEntity();
    local me = party:GetMemberIsActive(0) == 1 and party:GetMemberTargetIndex(0) or 0;
    if me == nil or me == 0 then            -- not in the world (the title screen, changing areas)
        S.mates = {};
        return;
    end
    local zone = party:GetMemberZone(0);
    if zone ~= S.zone then                  -- another area: other characters wear those numbers now
        S.zone, S.mates = zone, {};
    end

    local here = party_mates(party, ent);
    for index, state in pairs(S.mates) do   -- a mate that was sent away (or whose number went to someone else)
        if here[index] ~= state.id then
            forget(ent, index, state);
        end
    end

    for index, id in pairs(here) do
        local state = S.mates[index];
        if state == nil then
            state = { id = id };
            S.mates[index] = state;
        end
        local through;
        if S.mode == 'always' then
            through = true;
        elseif S.mode == 'off' then
            through, state.since, state.through = false, nil, false;
        else
            local far, up = ground_distance(ent, me, index);
            through = lets_through(state, far, up, now);
        end
        if through then
            -- every frame: should the game take the mark off again by itself, it is back on the next frame
            if not marked(ent, index) then
                mark(ent, index, true);
                state.ours = true;
            end
        elseif state.ours then              -- only a mark this add-on put there is ever taken off
            mark(ent, index, false);
            state.ours = false;
        end
    end
end

local function release_all()
    pcall(function()
        local ent = mem():GetEntity();
        for index, state in pairs(S.mates) do
            forget(ent, index, state);
        end
    end);
    S.mates = {};
end

-----------------------------------------------------------------------
-- events
-----------------------------------------------------------------------
ashita.events.register('load', 'squadpass_load', function()
    load_settings();
end);

ashita.events.register('unload', 'squadpass_unload', function()
    release_all();                          -- the mates are solid again when the add-on goes
end);

ashita.events.register('d3d_present', 'squadpass_present', function()
    local ok, problem = pcall(tick, os.clock());
    if not ok and not S.warned then
        S.warned = true;
        say('Could not look after your squad mates here (' .. tostring(problem) .. '). They stay solid.');
    end
end);

local function describe_mode()
    if S.mode == 'always' then
        return 'Your squad mates never hold you up.';
    elseif S.mode == 'off' then
        return 'Your squad mates hold you up as the game has them.';
    end
    return string.format('Your squad mates let you through after %s second%s beside you.',
        tostring(S.delay), S.delay == 1 and '' or 's');
end

local function status()
    say(describe_mode() .. '  (/squadpass on | always | off | delay N)');
    local ok = pcall(function()
        local manager = mem();
        local party, ent = manager:GetParty(), manager:GetEntity();
        local me = party:GetMemberIsActive(0) == 1 and party:GetMemberTargetIndex(0) or 0;
        if me == nil or me == 0 then return; end
        local lines = {};
        for index in pairs(party_mates(party, ent)) do
            local far = ground_distance(ent, me, index);
            lines[#lines + 1] = string.format('%s %.1f yalms: %s', tostring(ent:GetName(index) or '?'), far,
                marked(ent, index) and 'lets you through' or 'solid');
        end
        table.sort(lines);
        say(#lines > 0 and table.concat(lines, ', ') or 'No squad mates with you right now.');
    end);
    if not ok then say('(Could not read your party just now.)'); end
end

ashita.events.register('command', 'squadpass_command', function(e)
    local args = e.command:args();
    if #args == 0 or args[1]:lower() ~= '/squadpass' then return; end
    e.blocked = true;
    local what = (args[2] or ''):lower();
    if what == 'on' or what == 'push' or what == 'players' then
        S.mode = 'on';
    elseif what == 'always' or what == 'ghost' then
        S.mode = 'always';
    elseif what == 'off' or what == 'solid' then
        S.mode = 'off';
    elseif what == 'delay' then
        local value = clamp_delay(args[3]);
        if value == nil then
            say('/squadpass delay N   - seconds beside a mate before it lets you through (0 to 5). Now: ' .. tostring(S.delay));
            return;
        end
        S.delay = value;
    elseif what ~= '' then
        say('/squadpass   |   /squadpass on   |   /squadpass always   |   /squadpass off   |   /squadpass delay N');
        return;
    else
        status();
        return;
    end
    save_settings();
    say(describe_mode());
end);
