--[[
    VanaSync in-game icon (0.4.0, JØ's In-Game Integration phase I)

    One small icon that shows what VanaSync plays, drawn with the game's own ImGui (as the kit's other add-ons draw).
    The VanaSync player is the only authority: what this icon shows comes from the player's own report (through the
    host, in each reply to a snapshot), and what it asks for goes back as a request the player checks like a click.
    Nothing here plays audio, keeps a second copy of the settings or reads game memory beyond what the bridge reads.

      left click          show or hide the player window (playback goes on either way)
      right click         quick controls: Game Sync / Playlist / Radio / Fishing / Venture / Mount, play or pause,
                          previous / next where they mean something, volume, open the player, hide this icon
      Shift + drag        move it (an ordinary click never moves it)
      Shift + wheel       make it smaller or bigger (50 % to 200 %)
      hover               a short text: mode, track, artist, album, what the game is doing, paused or not connected

    The icon's look: Game Sync = blue crystal, Radio = brass gramophone, Playlist = musical parchment, music chosen by
    hand (Fishing, Venture, Mount) = wooden music box, not started = a dormant crystal, an unknown mode = a music note.
    Paused keeps the mode's picture, dimmed, with a pause mark. No connection: a small amber warning, and nothing old is
    shown as if it were live. In Game Sync one small badge may show what the game is doing (battle, fishing, mount,
    ventures, Mog House) when the game itself says so.

    Where it is and how big is kept per character (config\addons\vanasync\<Name>_<id>.txt); everything else is chosen
    in the player (More settings > In-game icon). /vanasync hud shows or hides it, /vanasync hud reset puts it back.
]]
local H = {}

local imgui
do
    local ok, mod = pcall(require, 'imgui')
    if ok then imgui = mod end
end
local ffi = require('ffi')
local d3d8
do
    local ok, mod = pcall(require, 'd3d8')
    if ok then d3d8 = mod end
end

local function has(name) return imgui ~= nil and type(imgui[name]) == 'function' end
local function G(name) return rawget(_G, name) end
local function xy(a, b)
    if type(a) == 'table' then return tonumber(a[1] or a.x) or 0, tonumber(a[2] or a.y) or 0 end
    return tonumber(a) or 0, tonumber(b) or 0
end

H.BASE = 40          -- logical size of the icon at 100 %
H.MIN, H.MAX = 0.5, 2.0
H.REPLY_FRESH = 1.5  -- seconds: a reply this old means the player host is gone
H.REPEAT = 6         -- a request rides on this many snapshots unless the host acknowledges it sooner

H.state = nil        -- the player's last report (hud), or nil
H.replyAt = -100
H.req = nil          -- { seq, name, left }
H.seq = math.random(1, 9999)
H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = 0 }
H.who = nil
H.toast = nil
H.lastTrack = nil
H.drag = nil
H.menuOpen = false
H.vol = { 0 }
H.say = function(text) print(('\30\81[VanaSync]\30\01 %s'):format(text)) end

-------------------------------------------------------------------------------- a small JSON reader
-- (replies are the host's own JSON: objects, strings, numbers, true/false/null; anything else gives nil)
local function decode(text)
    local pos = 1
    local function ws() pos = text:find('[^ \t\r\n]', pos) or #text + 1 end
    local value
    local function str()
        local out, i = {}, pos + 1
        while true do
            local c = text:sub(i, i)
            if c == '' then error('end') end
            if c == '"' then pos = i + 1; return table.concat(out) end
            if c == '\\' then
                local e = text:sub(i + 1, i + 1)
                if e == 'u' then
                    local code = tonumber(text:sub(i + 2, i + 5), 16) or 63
                    if code >= 0xD800 and code <= 0xDBFF and text:sub(i + 6, i + 7) == '\\u' then
                        local low = tonumber(text:sub(i + 8, i + 11), 16) or 0xDC00
                        code = 0x10000 + (code - 0xD800) * 0x400 + (low - 0xDC00)
                        i = i + 6
                    end
                    if code < 0x80 then out[#out + 1] = string.char(code)
                    elseif code < 0x800 then out[#out + 1] = string.char(0xC0 + math.floor(code / 64), 0x80 + code % 64)
                    elseif code < 0x10000 then
                        out[#out + 1] = string.char(0xE0 + math.floor(code / 4096), 0x80 + math.floor(code / 64) % 64, 0x80 + code % 64)
                    else
                        out[#out + 1] = string.char(0xF0 + math.floor(code / 262144), 0x80 + math.floor(code / 4096) % 64,
                            0x80 + math.floor(code / 64) % 64, 0x80 + code % 64)
                    end
                    i = i + 6
                else
                    out[#out + 1] = ({ n = '\n', t = '\t', r = '\r', b = '\b', f = '\f' })[e] or e
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
    end
    function value()
        ws()
        local c = text:sub(pos, pos)
        if c == '{' then
            local t = {}
            pos = pos + 1
            ws()
            if text:sub(pos, pos) == '}' then pos = pos + 1; return t end
            while true do
                ws()
                if text:sub(pos, pos) ~= '"' then error('key') end
                local k = str()
                ws()
                if text:sub(pos, pos) ~= ':' then error(':') end
                pos = pos + 1
                t[k] = value()
                ws()
                local d = text:sub(pos, pos)
                pos = pos + 1
                if d == '}' then return t end
                if d ~= ',' then error(',') end
            end
        elseif c == '[' then
            local t = {}
            pos = pos + 1
            ws()
            if text:sub(pos, pos) == ']' then pos = pos + 1; return t end
            while true do
                t[#t + 1] = value()
                ws()
                local d = text:sub(pos, pos)
                pos = pos + 1
                if d == ']' then return t end
                if d ~= ',' then error(',') end
            end
        elseif c == '"' then
            return str()
        elseif text:sub(pos, pos + 3) == 'true' then pos = pos + 4; return true
        elseif text:sub(pos, pos + 4) == 'false' then pos = pos + 5; return false
        elseif text:sub(pos, pos + 3) == 'null' then pos = pos + 4; return nil
        end
        local num = text:match('^-?%d+%.?%d*[eE]?[-+]?%d*', pos)
        if not num or num == '' then error('value') end
        pos = pos + #num
        return tonumber(num)
    end
    local ok, result = pcall(value)
    if ok then return result end
    return nil
end
H.decode = decode

-------------------------------------------------------------------------------- talking to the host
-- a request for the player: sent with the next snapshots until the host says it has it
function H.request(name)
    H.seq = (H.seq % 999999) + 1
    H.req = { H.seq, name, H.REPEAT }
end

-- what a snapshot carries for the icon (a string to put before the closing brace)
function H.snapshotExtra()
    local r = H.req
    if not r then return '' end
    r[3] = r[3] - 1
    if r[3] < 0 then H.req = nil; return '' end
    return (',"req":[%d,"%s"]'):format(r[1], r[2])
end

-- every reply from the host: {"own":..., "ack":n, "hud":{...}}
function H.onReply(data, now)
    H.replyAt = now
    if not data:find('"hud"', 1, true) and not data:find('"ack"', 1, true) then return end
    local t = decode(data)
    if type(t) ~= 'table' then return end
    if H.req and t.ack == H.req[1] then H.req = nil end
    if type(t.hud) == 'table' then H.state = t.hud end
end

-------------------------------------------------------------------------------- where the icon is (per character)
local function configDir()
    local ok, base = pcall(function() return AshitaCore:GetInstallPath() end)
    if not ok or type(base) ~= 'string' or base == '' then return nil end
    if not base:match('[\\/]$') then base = base .. '\\' end
    return base .. 'config\\addons\\vanasync\\'
end

local function identity()
    local ok, who = pcall(function()
        local party = AshitaCore:GetMemoryManager():GetParty()
        local name = tostring(party:GetMemberName(0) or ''):gsub('%z', ''):match('^%s*(.-)%s*$') or ''
        local id = tonumber(party:GetMemberServerId(0)) or 0
        if name == '' or id <= 0 then return nil end
        return name:gsub('[^%w_]', '_') .. '_' .. string.format('%d', id)
    end)
    return ok and who or nil
end

local function settingsFile(who)
    local dir = configDir()
    if not dir then return nil end
    return dir .. (who or 'all') .. '.txt'
end

function H.load(who)
    H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = 0 }
    local path = settingsFile(who)
    local f = path and io.open(path, 'r')
    if not f then
        local all = settingsFile(nil)
        f = all and io.open(all, 'r')       -- a character without its own place starts where the last one was
    end
    if not f then return end
    for line in f:lines() do
        local k, v = line:match('^%s*(%w+)%s*=%s*(.-)%s*$')
        if k == 'x' or k == 'y' then H.cfg[k] = tonumber(v)
        elseif k == 'scale' then H.cfg.scale = math.max(H.MIN, math.min(H.MAX, tonumber(v) or 1))
        elseif k == 'hidden' then H.cfg.hidden = v == 'yes'
        elseif k == 'reset' then H.cfg.reset = tonumber(v) or 0 end
    end
    f:close()
end

function H.save()
    local dir = configDir()
    if not dir then return end
    if ashita and ashita.fs and ashita.fs.create_directory then pcall(ashita.fs.create_directory, dir) end
    local text = ('scale = %.2f\nhidden = %s\nreset = %d\n'):format(H.cfg.scale, H.cfg.hidden and 'yes' or 'no', H.cfg.reset or 0)
    if H.cfg.x then text = text .. ('x = %d\ny = %d\n'):format(math.floor(H.cfg.x), math.floor(H.cfg.y or 0)) end
    for _, who in ipairs({ H.who, nil }) do
        local path = settingsFile(who)
        local f = path and io.open(path, 'w')
        if f then f:write(text); f:close() end
        if who == nil then break end
    end
end

-------------------------------------------------------------------------------- pictures
local TEX = {}
local function texture(name)
    local t = TEX[name]
    if t ~= nil then return t.ptr and t or nil end
    TEX[name] = {}
    if not d3d8 or not addon or not addon.path then return nil end
    local ok, made = pcall(function()
        local base = addon.path
        if not base:match('[\\/]$') then base = base .. '\\' end   -- (Ashita gives the folder without the last \)
        local f = io.open(base .. name, 'rb')
        if not f then return nil end
        local data = f:read('*a')
        f:close()
        local dev = (type(d3d8.get_device) == 'function' and d3d8.get_device()) or AshitaCore:GetDirect3DDevice()
        if not dev or not data or #data == 0 then return nil end
        local raw = ffi.new('IDirect3DTexture8*[1]')
        local result = ffi.C.D3DXCreateTextureFromFileInMemoryEx(ffi.cast('IDirect3DDevice8*', dev), data, #data,
            0xFFFFFFFF, 0xFFFFFFFF, 1, 0, ffi.C.D3DFMT_A8R8G8B8, ffi.C.D3DPOOL_MANAGED,
            ffi.C.D3DX_DEFAULT, ffi.C.D3DX_DEFAULT, 0, nil, nil, raw)
        if result ~= 0 or raw[0] == nil then return nil end
        local image = d3d8.gc_safe_release(ffi.cast('IDirect3DTexture8*', raw[0]))
        return { image = image, ptr = tonumber(ffi.cast('uint32_t', image)) }
    end)
    if ok and made then TEX[name] = made; return made end
    return nil
end
H.texture = texture

function H.release() TEX = {} end

local function color(r, g, b, a)
    local function byte(v) return math.floor(math.max(0, math.min(1, v)) * 255 + 0.5) end
    if has('GetColorU32') then
        local ok, v = pcall(imgui.GetColorU32, { r, g, b, a })
        if ok and type(v) == 'number' then return v end
    end
    return byte(r) + byte(g) * 256 + byte(b) * 65536 + byte(a) * 16777216
end

-------------------------------------------------------------------------------- what to show
H.ICONS = { sync = 'icons\\sync.png', radio = 'icons\\radio.png', playlist = 'icons\\playlist.png', manual = 'icons\\manual.png' }
H.BADGES = { battle = 'badges\\battle.png', fishing = 'badges\\fishing.png', mount = 'badges\\mount.png',
             venture = 'badges\\venture.png', mog = 'badges\\mog.png' }
local CONTEXT_TEXT = { battle = 'In battle', fishing = 'Fishing', mount = 'Riding', venture = 'Ventures window open', mog = 'In a Mog House' }

-- the picture, the overlays and the text for this moment; `connected`: replies are arriving
function H.view(now)
    local s = H.state
    local connected = now - H.replyAt < H.REPLY_FRESH
    if not connected or s == nil or s.page == false then
        return { icon = 'icons\\unknown.png', dim = true, warn = true,
                 lines = { 'VanaSync', connected and 'The player window is closed. Click to open it.' or 'Not connected to the VanaSync player.' } }
    end
    local v = { lines = {} }
    if not s.started then
        v.icon = 'icons\\dormant.png'
        v.lines = { 'VanaSync · ' .. (s.label ~= '' and s.label or 'not started'), 'Music not started. Click to open the player.' }
        return v
    end
    v.icon = H.ICONS[s.mode] or 'icons\\unknown.png'
    v.paused = s.paused == true
    v.dim = v.paused
    v.glow = s.set and s.set.glow and s.playing
    if s.mode == 'sync' and s.set and s.set.badge and H.BADGES[s.context] then v.badge = H.BADGES[s.context] end
    v.lines[1] = 'VanaSync · ' .. (s.label ~= '' and s.label or (s.mode or 'music'))
    if s.title ~= '' then v.lines[#v.lines + 1] = s.title end
    if s.artist ~= '' and (not s.set or s.set.artist) then v.lines[#v.lines + 1] = 'by ' .. s.artist end
    if s.source ~= '' then v.lines[#v.lines + 1] = s.source end
    if s.mode == 'sync' and CONTEXT_TEXT[s.context] then v.lines[#v.lines + 1] = CONTEXT_TEXT[s.context] end
    if v.paused then v.lines[#v.lines + 1] = 'Paused'
    elseif not s.playing then v.lines[#v.lines + 1] = 'The game\'s own music is playing' end
    return v
end

-- a Now Playing note when the track really changed; never a queue of old ones
function H.noteTrack(now)
    local s = H.state
    if not s or s.page == false or now - H.replyAt >= H.REPLY_FRESH then return end
    if s.track == H.lastTrack then return end
    local first = H.lastTrack == nil
    H.lastTrack = s.track
    if first or not s.playing or s.title == '' or not (s.set and s.set.toast) then return end
    if s.set.quietInCombat and s.combat then return end
    local text = s.title
    if s.artist ~= '' and s.set.artist then text = text .. ' — ' .. s.artist end
    H.toast = { text = text, mode = s.label or '', untilAt = now + (tonumber(s.set.toastSeconds) or 4) }
end

-------------------------------------------------------------------------------- drawing
local function flagsOf(names)
    local f = 0
    for _, n in ipairs(names) do f = f + (G(n) or 0) end
    return f
end

local function tooltip(lines)
    if not (has('BeginTooltip') and has('EndTooltip') and has('TextUnformatted')) then return end
    if imgui.BeginTooltip() ~= false then
        for _, line in ipairs(lines) do pcall(imgui.TextUnformatted, line) end   -- never formatted: a '%' is just a '%'
        imgui.EndTooltip()
    end
end

local function displaySize()
    local ok, w, h = pcall(function()
        local io = imgui.GetIO()
        return xy(io.DisplaySize)
    end)
    if ok and w and w > 0 then return w, h end
    return 1920, 1080
end

local function clampPlace(x, y, size)
    local w, h = displaySize()
    return math.max(0, math.min(w - size, x)), math.max(0, math.min(h - size, y))
end

local function menu(s)
    if not (has('BeginPopup') and has('MenuItem')) then return end
    if not imgui.BeginPopup('##vanasync_hud_menu') then H.menuOpen = false; return end
    H.menuOpen = true
    local mode = s and s.mode or ''
    local listen = s and s.label or ''
    local started = s and s.started
    for _, item in ipairs({ { 'Game Sync', 'listen:game' }, { 'Playlist', 'listen:playlist' }, { 'Radio', 'listen:radio' },
                            { 'Fishing', 'listen:fishing' }, { 'Venture', 'listen:venture' }, { 'Mount', 'listen:mount' } }) do
        local now = listen == item[1]
        if imgui.MenuItem(item[1] .. (now and '   (now)' or '')) and not now then H.request(item[2]) end
    end
    if has('Separator') then imgui.Separator() end
    if not started then
        if imgui.MenuItem('Start music') then H.request('start') end
    elseif mode == 'playlist' or mode == 'radio' then
        if imgui.MenuItem(s.paused and 'Play' or 'Pause') then H.request('playpause') end
        if mode == 'playlist' and imgui.MenuItem('Previous') then H.request('prev') end
        if imgui.MenuItem('Next') then H.request('next') end
    end
    if s and s.page ~= false and has('SliderInt') then
        if not H.volEditing then H.vol[1] = tonumber(s.volume) or 0 end
        local changed = imgui.SliderInt('Volume##vanasync_vol', H.vol, 0, 100, '%d')
        H.volEditing = has('IsItemActive') and imgui.IsItemActive() or false
        if (has('IsItemDeactivatedAfterEdit') and imgui.IsItemDeactivatedAfterEdit()) or (changed and not has('IsItemDeactivatedAfterEdit')) then
            H.request('vol:' .. tostring(math.floor(H.vol[1])))
        end
    end
    if has('Separator') then imgui.Separator() end
    if imgui.MenuItem('Open the player') then H.request('open') end
    if imgui.MenuItem('Hide this icon  (/vanasync hud brings it back)') then
        H.cfg.hidden = true
        H.save()
        H.say('Icon hidden. /vanasync hud, or More settings > In-game icon in the player, brings it back.')
    end
    imgui.EndPopup()
end

local function drawToast(now, x, y, size)
    local t = H.toast
    if not t or now >= t.untilAt then H.toast = nil; return end
    local alpha = math.min(1, (t.untilAt - now) / 0.5)
    local w = displaySize()
    local left = x + size + 8 > w - 260 and x - 268 or x + size + 8
    imgui.SetNextWindowPos({ left, y }, G('ImGuiCond_Always') or 1)
    if has('SetNextWindowBgAlpha') then imgui.SetNextWindowBgAlpha(0.85 * alpha) end
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoInputs', 'ImGuiWindowFlags_NoNav' })
    if imgui.Begin('##vanasync_toast', { true }, flags) then
        pcall(imgui.TextUnformatted, 'Now playing' .. (t.mode ~= '' and (' · ' .. t.mode) or ''))
        pcall(imgui.TextUnformatted, t.text)
    end
    imgui.End()
end

-- each frame. `status`: the character's status (4 = cutscene); `inWorld`: logged in and not between zones
function H.draw(now, status, inWorld)
    if imgui == nil then return end
    local who = identity()
    if who ~= H.who and who ~= nil then
        H.who = who
        H.load(who)
    end
    local s = H.state
    local set = s and s.set or {}
    -- the player's "Reset icon position and size" (a counter that went up)
    if s and s.page ~= false and set.reset and set.reset ~= (H.cfg.reset or 0) then
        H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = set.reset }
        H.save()
    end
    H.noteTrack(now)
    if not inWorld or H.cfg.hidden then return end
    if s and s.page ~= false and set.show == false then return end
    if status == 4 and (set.hideInCutscene ~= false) then return end

    local size = math.floor(H.BASE * H.cfg.scale + 0.5)
    local w, h = displaySize()
    if H.cfg.x == nil then H.cfg.x, H.cfg.y = w - size - 24, math.floor(h * 0.35) end
    H.cfg.x, H.cfg.y = clampPlace(H.cfg.x, H.cfg.y, size)        -- (again after a resolution or UI scale change)

    local view = H.view(now)
    imgui.SetNextWindowPos({ H.cfg.x, H.cfg.y }, G('ImGuiCond_Always') or 1)
    if has('SetNextWindowBgAlpha') then imgui.SetNextWindowBgAlpha(0) end
    local pushedVars = 0
    if has('PushStyleVar') then
        for _, v in ipairs({ { 'ImGuiStyleVar_WindowPadding', { 0, 0 } }, { 'ImGuiStyleVar_WindowBorderSize', 0 },
                             { 'ImGuiStyleVar_WindowMinSize', { 1, 1 } } }) do
            if G(v[1]) and pcall(imgui.PushStyleVar, G(v[1]), v[2]) then pushedVars = pushedVars + 1 end
        end
    end
    local flags = flagsOf({ 'ImGuiWindowFlags_NoTitleBar', 'ImGuiWindowFlags_NoResize', 'ImGuiWindowFlags_NoScrollbar',
        'ImGuiWindowFlags_NoCollapse', 'ImGuiWindowFlags_AlwaysAutoResize', 'ImGuiWindowFlags_NoSavedSettings',
        'ImGuiWindowFlags_NoMove', 'ImGuiWindowFlags_NoFocusOnAppearing', 'ImGuiWindowFlags_NoNav',
        'ImGuiWindowFlags_NoScrollWithMouse' })
    local shown = imgui.Begin('##vanasync_hud', { true }, flags)
    local ok, err = pcall(function()
        if not shown then return end
        local x0, y0 = xy(imgui.GetCursorScreenPos())
        local clicked = imgui.InvisibleButton('##vanasync_icon', { size, size }) == true
        local hovered = has('IsItemHovered') and imgui.IsItemHovered()
        local active = has('IsItemActive') and imgui.IsItemActive()
        local io = imgui.GetIO()
        local shift = io and io.KeyShift == true
        local editable = not set.strictLock

        -- Shift + wheel: the size
        if hovered and shift and editable and io and (tonumber(io.MouseWheel) or 0) ~= 0 then
            H.cfg.scale = math.max(H.MIN, math.min(H.MAX, H.cfg.scale + ((io.MouseWheel > 0) and 0.1 or -0.1)))
            H.savedAt = now
        end
        -- Shift + drag: the place (an ordinary click never moves it)
        if active and editable and has('IsMouseDragging') and has('GetMouseDragDelta') and imgui.IsMouseDragging(0, 2) then
            if H.drag == nil and shift then H.drag = { H.cfg.x, H.cfg.y } end
            if H.drag then
                local dx, dy = xy(imgui.GetMouseDragDelta(0))
                H.cfg.x, H.cfg.y = clampPlace(H.drag[1] + dx, H.drag[2] + dy, size)
                H.moved = true
            end
        end
        -- a click (press and release on the icon) shows or hides the player; a Shift gesture or a drag never does
        if clicked and not shift and not H.moved and not H.drag then H.request('toggle') end
        if has('IsMouseReleased') and imgui.IsMouseReleased(0) then
            if H.drag then
                H.drag = nil
                H.save()
            end
            H.moved = false
        end
        if hovered and has('IsMouseClicked') and imgui.IsMouseClicked(1) and has('OpenPopup') then
            imgui.OpenPopup('##vanasync_hud_menu')
        end

        -- the picture
        local list = has('GetWindowDrawList') and imgui.GetWindowDrawList() or nil
        if list then
            local white = color(1, 1, 1, view.dim and 0.55 or 1)
            if view.glow then
                local g = texture('icons\\glow.png')
                if g then list:AddImage(g.ptr, { x0 - size * 0.2, y0 - size * 0.2 }, { x0 + size * 1.2, y0 + size * 1.2 },
                    { 0, 0 }, { 1, 1 }, color(1, 1, 1, 0.5 + 0.2 * math.sin(now * 2))) end
            end
            local t = texture(view.icon)
            if t then list:AddImage(t.ptr, { x0, y0 }, { x0 + size, y0 + size }, { 0, 0 }, { 1, 1 }, white) end
            local small = math.floor(size * 0.46)
            if view.badge then
                local b = texture(view.badge)
                if b then list:AddImage(b.ptr, { x0 + size - small, y0 + size - small }, { x0 + size, y0 + size }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
            if view.paused then
                local b = texture('badges\\pause.png')
                if b then list:AddImage(b.ptr, { x0, y0 + size - small }, { x0 + small, y0 + size }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
            if view.warn then
                local b = texture('badges\\warning.png')
                if b then list:AddImage(b.ptr, { x0 + size - small, y0 }, { x0 + size, y0 + small }, { 0, 0 }, { 1, 1 }, color(1, 1, 1, 1)) end
            end
        end
        if hovered and not H.menuOpen and not H.drag then
            local lines = {}
            for _, l in ipairs(view.lines) do lines[#lines + 1] = l end
            lines[#lines + 1] = 'Click: show / hide the player.  Right-click: controls.'
            if editable then lines[#lines + 1] = 'Shift + drag: move.  Shift + wheel: size.' end
            tooltip(lines)
        end
        menu(s and s.page ~= false and (now - H.replyAt < H.REPLY_FRESH) and s or nil)
    end)
    imgui.End()
    if pushedVars > 0 and has('PopStyleVar') then pcall(imgui.PopStyleVar, pushedVars) end
    if H.savedAt and now - H.savedAt > 1 then H.savedAt = nil; H.save() end
    if not ok and H.lastError ~= tostring(err) then
        H.lastError = tostring(err)
        H.say('the icon ran into a problem: ' .. tostring(err))
    end
    pcall(drawToast, now, H.cfg.x, H.cfg.y, size)
end

-- /vanasync hud [reset]
function H.command(arg)
    if arg == 'reset' then
        H.cfg = { x = nil, y = nil, scale = 1, hidden = false, reset = H.cfg.reset }
        H.save()
        H.say('Icon back in its first place and size.')
    else
        H.cfg.hidden = not H.cfg.hidden
        H.save()
        H.say(H.cfg.hidden and 'Icon hidden. /vanasync hud shows it again.' or 'Icon shown.')
    end
end

return H
