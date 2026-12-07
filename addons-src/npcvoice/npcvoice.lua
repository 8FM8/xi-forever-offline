--[[
npcvoice 1.0 (XI: Forever Offline)
Voices actual FINAL FANTASY XI game NPCs (quest givers, cutscenes, Gate Guards, Moogles,
story characters like Cid, Shantotto, Lion, Maat) using local Qwen3-TTS through npc_voice.py.

  /npcvoice on | off          enable or disable game NPC voicing
  /npcvoice mode all | named  voice all NPC boxes or only lines with an explicit Speaker : prefix
  /npcvoice coop on | off     visitor mode: route audio to your Tailcat VoiceReceiver instead of host speakers
  /npcvoice test              send a test line to http://127.0.0.1:54101/voice/speak
]]

addon.name    = 'npcvoice';
addon.author  = 'XI: Forever Offline';
addon.version = '1.0';
addon.desc    = 'Voices actual FFXI quest givers, cutscenes, and story NPCs via local Qwen3-TTS.';
addon.link    = '';

require('common');
local socket = require('socket');
local bit    = require('bit');

local HOST, PORT = '127.0.0.1', 54101;
local NPC_MODES = { [142] = true, [150] = true, [151] = true, [190] = true };
local RACE_NAMES = {
    [1] = 'Hume M', [2] = 'Hume F', [3] = 'Elvaan M', [4] = 'Elvaan F',
    [5] = 'Tarutaru M', [6] = 'Tarutaru F', [7] = 'Mithra', [8] = 'Galka',
};

local S = {
    enabled = true,
    mode = 'all',      -- 'all' or 'named'
    coop_visitor = false,
    lastKey = '',
    lastAt = 0,
};

local function say(msg)
    print('[npcvoice] ' .. tostring(msg));
end

local function jstr(s)
    s = tostring(s or '');
    s = s:gsub('\\', '\\\\'):gsub('"', '\\"'):gsub('\n', ' '):gsub('\r', ' '):gsub('[%c]', ' ');
    return '"' .. s .. '"';
end

local function cleanFFXIText(raw)
    if type(raw) ~= 'string' then return ''; end
    -- Strip FFXI 2-byte color/control sequences (0x1E/0x1F/0x7F + next byte) and auto-translate markers
    local s = raw:gsub('[\x1E\x1F\x7F].', ' ');
    s = s:gsub('[\xEF][\x27\x28]', '');
    s = s:gsub('[%z\1-\31\127-\255]', ' ');
    s = s:gsub('%s+', ' '):gsub('^%s+', ''):gsub('%s+$', '');
    return s;
end

local function isSystemNoise(text)
    local low = text:lower();
    if #low < 3 then return true; end
    local skip = {
        '^obtained', '^you receive', '^you obtain', '^you find', '^you have ',
        '^hp and mp', '^your hp', '^signet ', '^home point', '^unable to ',
        '^you cannot ', '^equipment ', '^gil:', '^select ', '^press ',
    };
    for _, pat in ipairs(skip) do
        if low:match(pat) then return true; end
    end
    return false;
end

local function getPlayerName()
    local ok, name = pcall(function()
        local mem = AshitaCore:GetMemoryManager();
        local idx = mem:GetParty():GetMemberTargetIndex(0);
        if idx and idx > 0 then
            return mem:GetEntity():GetName(idx);
        end
        return '';
    end);
    return (ok and type(name) == 'string') and name or '';
end

local function getTargetNpcInfo()
    local info = { name = '', race = '', face = nil, size = nil };
    pcall(function()
        local mem = AshitaCore:GetMemoryManager();
        local tgt = mem:GetTarget();
        local ent = mem:GetEntity();
        local idx = tgt and tgt:GetTargetIndex(0) or 0;
        if idx and idx > 0 and ent then
            local nm = ent:GetName(idx);
            if type(nm) == 'string' then info.name = nm; end
            if ent.GetRace then
                local r = ent:GetRace(idx);
                if RACE_NAMES[r] then info.race = RACE_NAMES[r]; end
            end
            if ent.GetLookFace then
                info.face = ent:GetLookFace(idx);
            end
            if ent.GetLookSize then
                info.size = ent:GetLookSize(idx);
            end
        end
    end);
    return info;
end

local function postVoice(speaker, text, npcInfo)
    local player = getPlayerName();
    local parts = {
        '"speaker":' .. jstr(speaker),
        '"text":' .. jstr(text),
        '"player":' .. jstr(player),
        '"local_play":' .. (S.coop_visitor and 'false' or 'true'),
    };
    if npcInfo and npcInfo.race and npcInfo.race ~= '' then
        parts[#parts + 1] = '"race":' .. jstr(npcInfo.race);
    end
    if npcInfo and type(npcInfo.face) == 'number' then
        parts[#parts + 1] = '"face":' .. tostring(npcInfo.face);
    end
    if npcInfo and type(npcInfo.size) == 'number' then
        parts[#parts + 1] = '"size":' .. tostring(npcInfo.size);
    end
    local body = '{' .. table.concat(parts, ',') .. '}';
    local req = table.concat({
        'POST /voice/speak HTTP/1.1',
        'Host: ' .. HOST .. ':' .. tostring(PORT),
        'Content-Type: application/json',
        'Content-Length: ' .. tostring(#body),
        'Connection: close',
        '',
        body,
    }, '\r\n');

    pcall(function()
        local tcp = socket.tcp();
        tcp:settimeout(0.05);
        if tcp:connect(HOST, PORT) then
            tcp:send(req);
        end
        tcp:close();
    end);
end

ashita.events.register('text_in', 'npcvoice_text_in', function(e)
    if not S.enabled or e.blocked then return; end
    local mode = bit.band(e.mode or 0, 0xFF);
    if not NPC_MODES[mode] then return; end

    local cleaned = cleanFFXIText(e.message_modified or e.message or '');
    if cleaned == '' or isSystemNoise(cleaned) then return; end

    local speaker, dialog = cleaned:match('^([A-Za-z0-9\'%-%s%.]+)%s*:%s*(.+)$');
    local npcInfo = getTargetNpcInfo();
    if not speaker then
        if S.mode == 'named' then return; end
        speaker = (npcInfo.name ~= '' and npcInfo.name) or 'NPC';
        dialog = cleaned;
    else
        speaker = speaker:gsub('^%s+', ''):gsub('%s+$', '');
        dialog = dialog:gsub('^%s+', ''):gsub('%s+$', '');
    end
    if dialog == '' or isSystemNoise(dialog) then return; end

    local key = speaker .. '|' .. dialog;
    local now = os.clock();
    if key == S.lastKey and (now - S.lastAt) < 2.5 then return; end
    S.lastKey, S.lastAt = key, now;

    postVoice(speaker, dialog, npcInfo);
end);

ashita.events.register('command', 'npcvoice_command', function(e)
    local args = e.command:args();
    if #args == 0 or args[1]:lower() ~= '/npcvoice' then return; end
    e.blocked = true;
    local sub = (args[2] or ''):lower();
    if sub == 'on' then
        S.enabled = true;
        say('Enabled.');
    elseif sub == 'off' then
        S.enabled = false;
        say('Disabled.');
    elseif sub == 'mode' and (args[3] == 'all' or args[3] == 'named') then
        S.mode = args[3];
        say('Mode set to: ' .. S.mode);
    elseif sub == 'coop' and (args[3] == 'on' or args[3] == 'off') then
        S.coop_visitor = (args[3] == 'on');
        say('Co-op visitor routing: ' .. (S.coop_visitor and 'on' or 'off'));
    elseif sub == 'test' then
        postVoice('Cid', 'Welcome to Vana\'diel, adventurer! Your voice relay is working.', { race = 'Hume M' });
        say('Sent test line for Cid to ' .. HOST .. ':' .. tostring(PORT));
    else
        say('Usage: /npcvoice on|off | mode all|named | coop on|off | test');
    end
end);
