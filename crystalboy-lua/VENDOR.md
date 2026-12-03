# VENDOR.md — LuaGB Ground Truth for Crystalboy Lua

This document is the working reference for how Crystalboy Lua accesses the vendored LuaGB core during M3.

It exists so that future adapter work does not rely on assumed knowledge of LuaGB internals. Only `core_adapter.lua` should use this access surface. Vendored files under `gameboy/` remain unmodified unless a proven bug forces an unavoidable exception.

## Verification Levels

- **Source-verified:** behavior confirmed from the vendored LuaGB source provided so far.
- **Runtime-pending (Option B):** behavior must be confirmed with a temporary in-game diagnostic before we rely on it for frame stepping.
- **Adapter-only translation:** all conversion between Ashita/Crystalboy and LuaGB happens inside `core_adapter.lua`.

---

## 1. Core Construction and Reset

### Source-verified access pattern

```lua
local Gameboy = require('gameboy/init') -- expected module path; confirm in first adapter diagnostic
local gb = Gameboy.new()

gb.cartridge.load(data, #data)
gb:reset()
```

### Evidence

- `Gameboy.new()` constructs the core.
- `cartridge.load(file_data, size)` maps ROM data into the cartridge/memory system.
- `z80.reset()` sets the CPU entry point to `0x100`:

```lua
reg.pc = 0x100 --entrypoint for GB games
```

### Source-verified access pattern

In this vendored build, `Gameboy.new()` must be called with an overrides table:

```lua
local Gameboy = require('gameboy/init')
local gb = Gameboy.new({})
```

Calling Gameboy.new() with no argument fails in this build because the constructor indexes overrides:

```lua
if overrides[k] then
```

This was confirmed by runtime failure:

```
gameboy/init.lua:153: attempt to index local 'overrides' (a nil value)
```
The adapter must therefore pass an empty table when no module overrides are needed.



### M3 implication

The first real-core boot sequence should be:

1. Create the core.
2. Load packaged ROM bytes into the cartridge.
3. Reset the core so execution begins at `0x100`.
4. Step frames and read the framebuffer.

This reset-after-load order is required because the CPU entry point is established during reset.

---

## 2. Master Clock

### Source-verified behavior

The master clock is advanced by the z80 module, not directly by `timers.lua`.

From `z80/init.lua`:

```lua
local add_cycles_normal = function(cycles)
    timers.system_clock = timers.system_clock + cycles
end

local add_cycles_double = function(cycles)
    timers.system_clock = timers.system_clock + cycles / 2
end

z80.add_cycles = add_cycles_normal
```

### Evidence

- Normal speed adds full CPU cycles to `timers.system_clock`.
- Double speed adds half the cycle count, matching CGB double-speed behavior.
- The core uses `timers.system_clock` for graphics timing edges.

### Runtime-pending confirmation — Option B

Before we rely on vblank-based frame stepping, we must verify in this build that stepping the core actually advances:

```lua
gb.timers.system_clock
```

and eventually changes:

```lua
gb.io.ram[gb.io.ports.LY]
```

This is now the official M3 verification gate for frame pacing.

---

## 3. Frame Stepping and Vblank

### Source-verified facts

The LY port is:

```lua
io.ports.LY = 0x44
```

CPU writes to LY are masked out:

```lua
io.write_mask[io.ports.LY] = 0x00
```

Therefore `LY` is emulator-controlled and safe to read from the adapter.

The core’s vblank helper uses:

```lua
self.io.ram[self.io.ports.LY] == 144
```

as the vblank condition.

### M3 pacing decision

For first M3 success, use the simplest workable model:

```text
advance one core frame per d3d_present
```

Do not add fixed-rate accumulator timing until a real ROM boots and gameplay speed is observed to be wrong or unstable.

### Candidate stepping approaches

Preferred candidate, pending Option B verification:

```lua
gb:run_until_vblank()
```

Fallback candidate if `run_until_vblank()` proves unreliable:

```lua
local ly = gb.io.ram[gb.io.ports.LY]
-- bounded loop until LY reaches 144 or leaves/returns to vblank boundary
```

Any manual stepping loop must have a hard instruction/step limit and one-report diagnostics.

---

## 4. Input Access

### Source-verified access surface

The adapter writes into:

```lua
gb.input.keys
```

using numeric bit values:

```lua
gb.input.keys.right   = input_state.right   and 1   or 0
gb.input.keys.left    = input_state.left    and 2   or 0
gb.input.keys.up      = input_state.up      and 4   or 0
gb.input.keys.down    = input_state.down    and 8   or 0
gb.input.keys.a       = input_state.a       and 16  or 0
gb.input.keys.b       = input_state.b       and 32  or 0
gb.input.keys.select  = input_state.select  and 64  or 0
gb.input.keys.start   = input_state.start   and 128 or 0
```

### JOYP behavior

The joypad port is:

```lua
io.ports.JOYP = 0x00
```

with write mask:

```lua
io.write_mask[io.ports.JOYP] = 0x30
```

LuaGB updates the joypad register when the ROM writes to `JOYP`:

```lua
input.update()
```

### M3 implication

- The adapter translates our M2 `input_state` table into `gb.input.keys.*`.
- The adapter does **not** modify `input.lua`.
- The adapter should not manually call `gb.input.update()` unless later evidence proves it is necessary.
- Input translation happens only inside `core_adapter.lua`.

---

## 5. Framebuffer Access and Conversion

### Source-verified screen layout

The final visible screen is stored as:

```lua
gb.graphics.game_screen[y][x] = { r, g, b }
```

Visible bounds are:

```text
y = 0..143
x = 0..159
```

Evidence includes `clear_screen`, which allocates the visible screen as:

```lua
for y = 0, 143 do
    graphics.game_screen[y] = {}
    for x = 0, 159 do
        graphics.game_screen[y][x] = {255, 255, 255}
    end
end
```

and `plot_pixel`, which writes:

```lua
buffer[y][x][1] = r
buffer[y][x][2] = g
buffer[y][x][3] = b
```

### Conversion target

The existing Crystalboy render pipeline expects:

```text
width  = 160
height = 144
bytes per pixel = 4
pixel order = B, G, R, A
alpha = 0xFF
total size = 92160 bytes
```

### Required adapter conversion shape

Reference only — final code belongs in `core_adapter.lua`:

```lua
local src = gb.graphics.game_screen

if type(src) ~= 'table' then
    return nil, 'game_screen missing'
end

local rows = {}

for y = 0, 143 do
    local row = src[y]
    if type(row) ~= 'table' then
        return nil, ('missing game_screen row %d'):format(y)
    end

    local out_row = {}

    for x = 0, 159 do
        local px = row[x]
        if type(px) ~= 'table' then
            return nil, ('missing pixel y=%d x=%d'):format(y, x)
        end

        local r = tonumber(px[1]) or 0
        local g = tonumber(px[2]) or 0
        local b = tonumber(px[3]) or 0

        out_row[x + 1] = string.char(b, g, r, 0xFF)
    end

    rows[y + 1] = table.concat(out_row)
end

return table.concat(rows), 160, 144
```

### Defensive rule

The adapter must guard against missing `game_screen`, missing rows, and missing pixels. A malformed framebuffer should produce one named diagnostic report instead of crashing the client.

---

## 6. Audio

Audio is optional for first M3 success.

The core constructs an audio module during initialization, but M3 does not require audible output until silent video boot is stable.

M3 order:

1. Boot silently.
2. Verify video, input, pacing, and window behavior.
3. Investigate LuaGB audio separately after silent boot is stable.

---

## 7. Diagnostics Protocol

All M3 diagnostics follow the existing Crystalboy rules:

- One report per context per session.
- Every failing call names itself.
- Temporary/diagnostic edits are marked at start and end for easy deletion.
- Version stamps remain the stale-file ground truth.

### Planned M3 diagnostic contexts

```text
m3.core_init
m3.clock_step
m3.vblank
m3.framebuffer.row
m3.framebuffer.pixel
m3.input.translate
```

These contexts should be used only where they add real signal. Do not spam per-frame diagnostics after the first successful boot.

---

## 8. Option B Runtime Verification Plan

Option B is now the selected verification method for master-clock/vblank behavior.

### Goal

Confirm that stepping the core in this build advances both:

```lua
gb.timers.system_clock
gb.io.ram[gb.io.ports.LY]
```

### Temporary diagnostic shape

Reference only — final placement belongs in `core_adapter.lua` behind safe diagnostics:

```lua
-- TEMPORARY M3 OPTION-B CLOCK/VBLANK DIAGNOSTIC START
local ok, err = pcall(function()
    local clock_before = tonumber(gb.timers.system_clock) or 0
    local ly_before = gb.io.ram[gb.io.ports.LY]

    local steps = 0
    local saw_vblank = false

    for steps = 1, 500 do
        gb:step()

        if gb.io.ram[gb.io.ports.LY] == 144 then
            saw_vblank = true
            break
        end
    end

    local clock_after = tonumber(gb.timers.system_clock) or 0
    local ly_after = gb.io.ram[gb.io.ports.LY]

    print(
        ('[crystalboy] DIAG m3.clock_step: steps=%d clock_delta=%d ly_before=%s ly_after=%s saw_vblank=%s')
            :format(
                steps,
                clock_after - clock_before,
                tostring(ly_before),
                tostring(ly_after),
                tostring(saw_vblank)
            )
    )
end)

if not ok then
    print('[crystalboy] DIAG m3.clock_step: ' .. tostring(err))
end
-- TEMPORARY M3 OPTION-B CLOCK/VBLANK DIAGNOSTIC END
```

### Pass criteria

Option B passes when:

1. The diagnostic does not crash the client.
2. `clock_delta` is greater than zero.
3. LY changes or reaches `144` within the bounded step window.
4. The framebuffer remains readable as a 160x144x4 buffer.
5. No unhandled Lua error occurs during stepping.

### Fail behavior

If Option B fails:

- Stop before ROM-gating work.
- Inspect the z80 opcode dispatch path where `add_cycles` is called.
- Inspect graphics edge/LY update behavior.
- Do not proceed to inventory gating until frame stepping is verified.

---

## 9. Items Still Required Before the First ROM-Gated Edit

The following are still required before implementing inventory-gated ROM loading:

1. First packaged test ROM filename under `roms/`.
2. Whether the first test ROM is GB or GBC.
3. Licensing status acceptable for this project stage.
4. Inventory item ID(s) that unlock the test ROM.
5. Verified Ashita inventory detection event/API.
6. `DEV_BUILD` enable/stripping mechanism.
7. Runtime discovery of `<addon_dir>` so ROM paths are not hardcoded.

These do not block the Option B clock/vblank diagnostic, but they do block the final M3 ROM-gating implementation.

## 10. First Visible-Core Boot Lessons Learned

Verified in this build during first visible ROM boot:

- `Gameboy.new({})` is required; bare `Gameboy.new()` fails.
- The adapter can safely own the full LuaGB lifecycle inside `core_adapter.lua`.
- The visible framebuffer conversion path works with the existing 160x144x4 BGRA pipeline.
- One core frame per `d3d_present` is currently sufficient for first visual validation.
- Temporary autoload and diagnostic paths are acceptable only while M3 validation is incomplete.
- Before release behavior, temporary visible-ROM autoload must be removed or placed behind a dev-only gate.

