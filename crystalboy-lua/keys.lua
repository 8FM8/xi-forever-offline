--[[
* Crystalboy Lua -- the controls window (XI: Forever Offline, 2026-12-02; Sunie's SCOPE.md M7).
*
* /cb keys opens it. Every Game Boy button has a keyboard key and a gamepad button; "Set" waits for the next key or
* button you press (Esc cancels). A key or button another Game Boy button already uses is swapped over, so two
* buttons never share one. "Defaults" puts everything back. Changes are saved at once (per character, like the rest
* of the Crystal Boy's settings).
--]]

require('common');
local imgui = require('imgui');

local Keys = {};

local ORDER = { 'up', 'down', 'left', 'right', 'a', 'b', 'select', 'start' };
local LABEL = { up = 'Up', down = 'Down', left = 'Left', right = 'Right', a = 'A', b = 'B', select = 'Select', start = 'Start' };

-- Keyboard scan codes (DirectInput, as the game reports them) -> names.
local DIK = {
    [0x01] = 'Esc', [0x02] = '1', [0x03] = '2', [0x04] = '3', [0x05] = '4', [0x06] = '5', [0x07] = '6', [0x08] = '7',
    [0x09] = '8', [0x0A] = '9', [0x0B] = '0', [0x0C] = '-', [0x0D] = '=', [0x0E] = 'Backspace', [0x0F] = 'Tab',
    [0x10] = 'Q', [0x11] = 'W', [0x12] = 'E', [0x13] = 'R', [0x14] = 'T', [0x15] = 'Y', [0x16] = 'U', [0x17] = 'I',
    [0x18] = 'O', [0x19] = 'P', [0x1A] = '[', [0x1B] = ']', [0x1C] = 'Enter', [0x1D] = 'Left Ctrl', [0x1E] = 'A',
    [0x1F] = 'S', [0x20] = 'D', [0x21] = 'F', [0x22] = 'G', [0x23] = 'H', [0x24] = 'J', [0x25] = 'K', [0x26] = 'L',
    [0x27] = ';', [0x28] = "'", [0x29] = '`', [0x2A] = 'Left Shift', [0x2B] = '\\', [0x2C] = 'Z', [0x2D] = 'X',
    [0x2E] = 'C', [0x2F] = 'V', [0x30] = 'B', [0x31] = 'N', [0x32] = 'M', [0x33] = ',', [0x34] = '.', [0x35] = '/',
    [0x36] = 'Right Shift', [0x37] = 'Num *', [0x38] = 'Left Alt', [0x39] = 'Space', [0x3A] = 'Caps Lock',
    [0x3B] = 'F1', [0x3C] = 'F2', [0x3D] = 'F3', [0x3E] = 'F4', [0x3F] = 'F5', [0x40] = 'F6', [0x41] = 'F7',
    [0x42] = 'F8', [0x43] = 'F9', [0x44] = 'F10', [0x47] = 'Num 7', [0x48] = 'Num 8', [0x49] = 'Num 9',
    [0x4A] = 'Num -', [0x4B] = 'Num 4', [0x4C] = 'Num 5', [0x4D] = 'Num 6', [0x4E] = 'Num +', [0x4F] = 'Num 1',
    [0x50] = 'Num 2', [0x51] = 'Num 3', [0x52] = 'Num 0', [0x53] = 'Num .', [0x57] = 'F11', [0x58] = 'F12',
    [0x9C] = 'Num Enter', [0x9D] = 'Right Ctrl', [0xB5] = 'Num /', [0xB8] = 'Right Alt', [0xC7] = 'Home',
    [0xC8] = 'Up', [0xC9] = 'Page Up', [0xCB] = 'Left', [0xCD] = 'Right', [0xCF] = 'End', [0xD0] = 'Down',
    [0xD1] = 'Page Down', [0xD2] = 'Insert', [0xD3] = 'Delete',
};

-- Gamepad button ids as the game reports them (input.lua: OBSERVED_XBTN) -> names.
local PAD = {
    [0] = 'D-pad Up', [1] = 'D-pad Down', [2] = 'D-pad Left', [3] = 'D-pad Right', [4] = 'Start', [5] = 'Back',
    [6] = 'Left Stick', [7] = 'Right Stick', [8] = 'LB', [9] = 'RB', [12] = 'A', [13] = 'B', [14] = 'X', [15] = 'Y',
};

local ESC = 0x01;

local S = { open = { false }, waiting = nil, note = '' };   -- waiting = { kind = 'keyboard'|'gamepad', control = 'a' }

local function key_name(code)
    code = tonumber(code);
    if code == nil then return '(none)'; end
    return DIK[code] or ('Key %d'):format(code);
end

local function pad_name(id)
    id = tonumber(id);
    if id == nil then return '(none)'; end
    return PAD[id] or ('Button %d'):format(id);
end

--- Open the window (from /cb keys).
function Keys.open()
    S.open[1] = true;
    S.waiting = nil;
    S.note = '';
end

function Keys.is_open()
    return S.open[1] == true;
end

function Keys.waiting()
    return S.waiting ~= nil;
end

--- Give a control a new code; whatever control had that code takes this one's old code.
local function assign(binds, kind, control, code)
    local set = binds[kind];
    local old = set[control];
    for _, other in ipairs(ORDER) do
        if other ~= control and tonumber(set[other]) == code then
            set[other] = old;
            S.note = ('%s swapped with %s.'):format(LABEL[control], LABEL[other]);
        end
    end
    set[control] = code;
end

--- input.lua passes every key / gamepad press here while a "Set" is waiting. Returns true when it used the press.
--- ctx = { binds = cfg.keybinds, apply = function() end (rebuild input + save) }
function Keys.press(kind, code, ctx)
    if S.waiting == nil then return false; end
    code = tonumber(code);
    if code == nil then return false; end
    if kind == 'keyboard' and code == ESC then
        S.waiting = nil;
        S.note = 'Cancelled.';
        return true;
    end
    if kind ~= S.waiting.kind then return false; end
    assign(ctx.binds, kind, S.waiting.control, code);
    if S.note == '' or S.note == 'Cancelled.' then
        S.note = ('%s is now %s.'):format(LABEL[S.waiting.control],
            kind == 'keyboard' and key_name(code) or pad_name(code));
    end
    S.waiting = nil;
    pcall(ctx.apply);
    return true;
end

--- Draw the window (every frame; nothing when it is closed).
--- ctx = { binds = cfg.keybinds, defaults = defaults.keybinds, apply = function() end }
function Keys.draw(ctx)
    if not S.open[1] then return; end
    if imgui.Begin('Crystal Boy controls###CBKeys', S.open, ImGuiWindowFlags_AlwaysAutoResize or 64) then
        imgui.Text('Button');
        imgui.SameLine(90); imgui.Text('Keyboard');
        imgui.SameLine(250); imgui.Text('Gamepad');
        imgui.Separator();
        for _, control in ipairs(ORDER) do
            imgui.Text(LABEL[control]);
            for i, kind in ipairs({ 'keyboard', 'gamepad' }) do
                local set = ctx.binds[kind] or {};
                local waiting = S.waiting and S.waiting.control == control and S.waiting.kind == kind;
                imgui.SameLine(i == 1 and 90 or 250);
                local label = waiting and 'press...' or (kind == 'keyboard' and key_name(set[control]) or pad_name(set[control]));
                if imgui.Button(('%s###%s_%s'):format(label, kind, control), { 140, 0 }) then
                    S.waiting = { kind = kind, control = control };
                    S.note = '';
                end
            end
        end
        imgui.Separator();
        if S.waiting then
            imgui.TextColored({ 1.0, 0.85, 0.4, 1.0 }, ('Press a %s for %s (Esc cancels).'):format(
                S.waiting.kind == 'keyboard' and 'key' or 'gamepad button', LABEL[S.waiting.control]));
        elseif S.note ~= '' then
            imgui.Text(S.note);
        else
            imgui.Text('Click a key or button to change it.');
        end
        if imgui.Button('Defaults') then
            for _, kind in ipairs({ 'keyboard', 'gamepad' }) do
                ctx.binds[kind] = ctx.binds[kind] or T{};
                for _, control in ipairs(ORDER) do
                    ctx.binds[kind][control] = ctx.defaults[kind][control];
                end
            end
            S.waiting = nil;
            S.note = 'Back to the default controls.';
            pcall(ctx.apply);
        end
        imgui.SameLine();
        if imgui.Button('Close') then
            S.open[1] = false;
        end
        imgui.Text('Left stick also works as the D-pad.');
    end
    imgui.End();
    if not S.open[1] then S.waiting = nil; end
end

return Keys;
