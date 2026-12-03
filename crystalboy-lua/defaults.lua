--[[
* Crystalboy Lua -- XI Forever Offline.
* Default settings. MUST return a T{} table: the settings library calls
* :copy()/:merge() on it, which plain Lua tables don't have.
--]]

require('common');

return T{
    scale       = 2,      -- window magnification, 1..4
    show_window = false,  -- window opens on load (fail-safe default: closed)

    stick_deadzone = 0.5, -- left-stick deadzone, 0..1

    playtime = {},        -- per-ROM alias playtime seconds


    keybinds = {
        keyboard = {
            a      = 0x2C,
            b      = 0x2D, 
            select = 0x2A,
            start  = 0x1C,
            up     = 0xC8,
            down   = 0xD0,
            left   = 0xCB,
            right  = 0xCD,
        },

        gamepad = {
            a      = 12,
            b      = 13,
            select = 5,
            start  = 4,
            up     = 0,
            down   = 1,
            left   = 2,
            right  = 3,
        },
    },
};
