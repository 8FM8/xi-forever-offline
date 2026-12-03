# Crystalboy Lua — Scope

**Project:** XI Forever Offline  
**Version:** 0.9.1 (perfomance optimized, handoff-ready)  
**Date:** 2026-12-02

## Changelog
- **v0.9.1** — Performance campaign complete (jitlog-guided):
  - Runtime identified as **moonjit 2.2.0** (LuaJIT 2.1 fork), not upstream LuaJIT. `jit.v`/`jit.dump` unusable (no compatible `vmdef`, version assert); `jitlog.lua` (jit.attach + embedded abort-reason table) is the diagnostic tool.
  - Root cause of the FFXI fps impact was moonjit **mega-trace aborts**: the outer frame-driver loops (`run_until_vblank`/`run_until_hblank`) spawned frame-scale traces that always hit the unroll limit, starving inner-loop compilation. Fixed by `jit.off()` on both drivers at core init in `core_adapter.lua`. Steady-state `step` dropped **~9–12 ms → ~3 ms/frame**; FFXI now holds ~60 fps with the window open.
  - Supporting fixes: per-frame hot-path `pcall` boundaries removed (burst-level pcall only) in `core_adapter.lua`; OAM DMA batched via `graphics.oam_raw` with single refresh pass in `gameboy/dma.lua`.
  - Persistent LockRect texture path fixed: explicit `D3DXCreateTexture` (160x144, 1 level, no usage, A8R8G8B8, D3DPOOL_MANAGED) replaces the D3DX-from-TGA texture for locking; null-RECT retry added; cached vtable pointers invalidated on texture re-acquire. TGA recreate fallback retained as safety net.
  - Save-state restore hang fixed: vendored `gameboy/audio.lua` `save_state()` persisted only `next_sample_cycle`, so restored channel counters (still at reset values) made the first catch-up `generate_sample` loops iterate billions of ticks. `load_state()` now anchors all channel timing counters to the restored sample clock; `generate_pending_samples()` gained a 4096-iteration safety cap. Restore with audio is now instant.
  - Audio cost A/B after the JIT fix: **no measurable delta** (both ~3.1 ms/frame). Planned tone-generator arithmetic rewrite cancelled on the merits.
  - Fresh ROM cold boot measured: fixed real-time cost (GB boot/logo animation runs at real-time 59.7 fps); identical across ROM sizes. Accepted as expected behavior, not a defect.
  - Added `/cb audio` volume cycling in addon `audio.lua`: 75% (default) → 100% → muted → 25% → 50% → 75%, persisted via `cfg.audio_volume`; PCM scaled at enqueue, pass-through at 100%.
  - Cleanup pass applied: PERF profile, P2 VERIFY, jitlog hook, load-state/fresh-boot timing diags, M4 return diag, tex-desc diag removed. `jitoff` branch commented out (re-enable with jitlog.lua for future slowdowns).
- **v0.9.0** — ensured the emulator runs as smoothly as possible, fast save/load states, sane timing for audio/video and stable framerates without impacting performance on FFXI. 
  /cb close, /cb scale and /cb audio are the only remaining active commands. jitlog.lua was added for slowdown diagnostics that parses moonjit 2.2.0 error codes for easier fixing. 
  /cb jitoff exists and is commented out of code; reenable when diagnostics on slowdown is needed.
- **v0.7.1** — M5 pushed out of scope for the current handoff; open reward/watcher steps are listed under M5.
- **v0.7** — M4 marked COMPLETE:
  - `/cb close` saves the active ROM's full save state and SRAM, then gives player feedback.
  - `/cb open` automatically loads a matching saved state if one exists for the active packaged ROM.
  - If no matching saved state exists, the ROM starts from its normal boot state.
  - Persistent SRAM restore remains supported before first frame when present.
  - Opening Crystalboy without an inserted/active cartridge does not trigger save-state load or SRAM restore.
  - Playtime is persisted per character/server/ROM alias using the settings library.
  - `Adapter.serialize()` and `Adapter.deserialize(bytes)` are implemented for the M4 close/open path.
- **v0.6.1** — M4 automatic save-state activation policy locked:
  - `/cb close` saves the active ROM's full save state and SRAM, then gives player feedback.
  - `/cb open` automatically loads a matching saved state if one exists for the active packaged ROM.
  - If no matching saved state exists, the ROM starts from its normal boot state.
  - Opening Crystalboy without an inserted/active cartridge does not trigger save-state load or SRAM restore.
- **v0.5.10** — Real-core frame sync and audio correctness-first behavior verified:

- **v0.5.10** — Real-core frame sync and audio correctness-first behavior verified:
  - `core_adapter.lua` now uses the vendored LuaGB method `gb:run_until_vblank()` instead of a hand-rolled vblank loop.
  - The vendored core’s `Gameboy:run_until_vblank()` steps until `LY == 144` and calls `self.audio.update()`.
  - Hidden dev boot remains available for local development but is now explicitly marked as a temporary `DEV_BUILD` block that must be removed before release packaging.
  - Audio initialization now attempts only the native LuaGB sample rate, `32768 Hz`, instead of falling back to higher rates.
  - Remaining Windows `waveOut`/`WAVEHDR` lifecycle concerns, audio callback attach hardening, and pacing-clock verification are deferred to **M8 — Post-v1 optimization pass**.
- **v0.5.9** — M3 wrap-up preparation:
  - Current packaged/inventory ROM path is accepted as the M3 closure path.
  - Additional packaged ROMs are out of scope for this wrap-up and will be added later using the existing manifest/cartridge syntax.
  - Current confirmed test ROM includes `Dragonland 1.gbc`; no `.gb` ROM is required for M3 closure at this stage.
  - One working ROM is tied to inventory item ID(s) through the current item-use/inventory path.
  - Version stamps were located in the entry point, core adapter, and audio module; the load line prints all three.
  - Remaining wrap-up work is cleanup/gating only:
    - gate or disable hidden dev boot for release behavior
    - fix core adapter audio flush constant usage
    - remove remaining temporary non-user-facing diagnostics
  - M3 should not be marked complete until those edits are applied and the addon reloads cleanly in-game.

- **v0.5.8** — M3 cartridge loading + M3A audio bridge:
  - Inventory/item-use path now drives packaged ROM selection and loading.
  - Hidden dev boot remains temporary and must not be treated as release behavior.
  - Audio module added for Windows `waveOut` PCM playback.
  - Core adapter converts LuaGB audio buffers to 16-bit stereo PCM before enqueueing.
  - Temporary diagnostics remain pending the v0.5.9 cleanup pass.

- **v0.5.5** — M3 input path verified:
  - Mapped keyboard and gamepad controls from `Input.poll()` now reach the vendored LuaGB core.
  - The running packaged ROM responds to mapped controls in-game.
  - Temporary M3 diagnostics/chat output remain for one cleanup pass; next session removes or gates non-user-facing diagnostics.

- **v0.5.4** — First visible real-core boot achieved:
  - Vendored LuaGB core initializes successfully from `core_adapter.lua`.
  - A packaged/visible test ROM loads and renders through the existing Crystalboy texture pipeline.
  - Frame stepping is currently driven by one core frame per `d3d_present`.
  - Core framebuffer conversion to 160x144x4 BGRA works in this build.
  - Temporary visible-ROM autoload remains in place for M3 validation and must be removed or gated before release behavior.
  - Per-frame diagnostics that violate one-report-per-context rules must be removed or made command-gated.

- **v0.5.1** — M3 execution plan formalized:
  - Vendored LuaGB API must be inspected before adapter edits.
  - First M3 pass uses one packaged test ROM.
  - Inventory-to-ROM mapping and Ashita inventory detection must be verified before gating is implemented.
  - Frame pacing starts as one core frame per `d3d_present`, with fixed-rate pacing added only if needed.
  - Core framebuffer output must be converted to the existing 160x144x4 BGRA pipeline inside `core_adapter.lua` only.
  - M2 input contract remains unchanged; translation to LuaGB key semantics happens inside the adapter.
  - Audio is optional for first M3 success.
  - `DEV_BUILD` provides dev-only ROM loading and must be disabled/stripped in release builds.

- **v0.5** — M2 marked COMPLETE with verified evidence:
  - Keyboard and gamepad input are captured while the Crystalboy window is open.
  - Mapped keyboard held/repeat state is suppressed from FFXI while active.
  - Gamepad button/state suppression remains in place while active.
  - When the window closes, input returns to FFXI.
  - A-pause behavior removed from the M2 test adapter because rapid A presses crashed the client in this build.
  - Editable/remappable controls are deferred beyond v1 into **M7 — Post-v1 polish**.

- **v0.4.1** — M2 input event shapes verified against the official AshitaXI/example repo:
  `key_data`, `key_state`, `xinput_button`, and `xinput_state` argument fields documented below.

- **v0.4** — M1 marked COMPLETE with verified evidence. M2 expanded into a full working draft. No changes to M3–M6 commitments.

- **v0.3** — Full rebrand to Crystalboy Lua; commands `/crystalboy`, `/cb` (+ `/crystalboy_lua` accepted); folder `crystalboy_lua`; entry file `crystalboy_lua.lua`. ROM loading locked to packaged homebrew, dev-only override behind `DEV_BUILD`. Window magnification x1–x4. Fail-safe defaults (window starts closed). Watch rules ship per-ROM inside the package. LuaGB license confirmed 3-clause BSD (Copyright 2016 Nicholas Flynt / zeta0134) — redistribution permitted with notices retained.

- **v0.2 and earlier** — Initial feasibility (LuaGB core/frontend split, LuaJIT-on-Ashita viability), reward model, server-trust posture.

---

## 1. Product Definition

The Crystalboy is an in-fiction handheld game console, manufactured by Goblins, that exists inside FFXI as an interactive item. **Crystalboy Lua** is the Ashita v4 addon that emulates it, built on the LuaGB emulator core.

Hard constraints:

- Only packaged homebrew ROMs are loadable. Players cannot load arbitrary files. A dev-only override (`DEV_BUILD` compile-time flag) exists for development and is stripped from release builds.
- ROM access is gated by inventory items granted through the private server's own reward pipeline. The client is untrusted: the addon only *detects and reports*; reward grants are validated server-side.
- Everything required for v1 ships in M1–M6. No phased public rollout.
- Post-v1 polish, including editable/remappable controls, is tracked separately as **M7**.
- Public release. Licensing obligations (3-clause BSD notices for LuaGB; per-ROM homebrew licensing for packaged titles) are packaging-milestone items, tracked in M6.

---

## 2. Architecture


Ashita4/addons/crystalboy_lua/
├── crystalboy_lua.lua   -- entry point (must match folder name)
├── core_adapter.lua     -- ONLY file allowed to touch LuaGB internals
├── defaults.lua         -- T{} settings defaults (NOT "settings.lua":
│                        --   would shadow Ashita's settings library)
├── input.lua            -- M2 keyboard + gamepad mapper
├── roms/                -- packaged homebrew cartridges (M3)
├── watches/             -- per-ROM watch rule files (M5)
├── server/              -- server-side counterpart notes/module (M5)
└── gameboy/             -- vendored LuaGB core, verbatim  
    ├── audio.lua
    ├── cartridge.lua    -- loads the cartridge and maps it to mbc0, mbc1, mbc2, mbc3, mbc4, mbc5
    ├── dma.lua
    ├── init.lua         -- main path into LuaGB core
    ├── input.lua
    ├── interrupts.lua
    ├── io.lua
    ├── memory.lua
    ├── opcode_names.lua
    ├── rom_header.lua
    ├── timers.lua
    ├── graphics/
    |   ├── init.lua     -- main entry point for graphics constructor
    |   ├── cache.lua
    |   ├── palette.lua
    |   └── registers.lua
    ├── mbc/
    └── z80/
    
Rules learned the hard way (keep obeying them):

No code edits based on assumed knowledge — unless there is unambiguous evidence, prompt for additional information.
Edits must be presented with the location to place the code, either through line numbers or the current code to replace.
Mark temporary/diagnostic edits with comments at the start and the end for easy deletion later.
at most 3 topics/edits to tackle per run.
don't write probing/diag tools for vendored information we can extract from code.
Low prose/verbosity to save tokens.
Requires resolve from the addon root only — no subfolder requires.
All files flat in the root unless vendored.
Vendored luaGB uses bit32
Version stamp printed at load; chat-log load line is the stale-file ground truth.
One-report-per-context diagnostics; every failing call names itself.
Rom path is <addon_dir>/roms/<packaged_rom>. <addon_dir> is found at runtime, never hardcoded.
Vendored save_state/load_state are not symmetric — audit field coverage both directions before trusting restore (audio hang was exactly this).
Prove the active code path with a one-shot verify diag before crediting an edit with a result (P2 batching was live, but the lesson generalizes).
Fresh ROM boot cost is real-time by design (boot logo at 59.7 fps); don't chase it — save states skipping it is the feature.

## 3. Verified Platform Facts (Ashita v4)

Proven on this build during M1/M2 — do not re-derive:

- Runtime is **moonjit 2.2.0** (a LuaJIT 2.1 fork) — `jit.version` is the ground truth, not the docs. Upstream LuaJIT tooling (jit.v, jit.dump, foreign vmdef.lua) fails here: vmdef carries a hard version assert against its exact build. `jit.attach`/`jit.util` work; `jitlog.lua` embeds the abort-reason decode table.
- Moonjit performance failure mode: **outer driver loops spawn frame-scale traces that abort at the unroll limit every frame**, starving inner-loop compilation (10–30× interpreted penalty). Remedy: `jit.off()` the outer drivers (`gb.run_until_vblank`, `gb.run_until_hblank`) at core init; let inner hot loops trace on their own. Judge from jitlog abort clusters, never from code reading alone.
- Per-call `pcall` boundaries on hot paths abort trace compilation; wrap whole bursts, not per-frame/per-sample calls.
- Event registration: ashita.events.register(name, alias, fn).
- Command event: command, args table e; tokenize e.command manually with gmatch('%S+'); set e.blocked = true to consume.
- Rendering hook: d3d_present.
- Textures: require('d3d8') → d3d.get_device() → ffi.C.D3DXCreateTextureFromFileInMemory(dev, blob, #blob, out) checked against ffi.C.S_OK → d3d.gc_safe_release(ffi.cast('IDirect3DTexture8*', ptr)) → tonumber(ffi.cast('uint32_t', ptr)) → imgui.Image(id, {w,h}, {0,0}, {1,1}, {1,1,1,1}). Raw BGRA buffers are passed as minimal uncompressed 32-bit TGA blobs (18-byte header, descriptor 0x20). CONFIRMED WORKING.
- There is no Ashita-side "create texture from pixels" helper.
- Settings: require('settings'); settings.load(defaults, alias) returns a TRACKED table — mutate in place, never overwrite; settings.save([alias]) persists; settings.register(settingsAlias, eventAlias, callback) for character-switch reloads. Defaults must be a T{} table. Storage: config/<addon>/<defaults|Char_serverid>/<alias>.lua.
- FFXI is Direct3D 8.

### Input events (verified against official AshitaXI/example repo)

- **`key_data`** (DirectInput GetDeviceData — initial presses): `e.key` 
  (RO, DirectInput/DIK key id), `e.down` (RO bool), `e.blocked` (RW),
  `e.injected` (RO). Fires per key state change — ideal for maintaining 
  a key-held table without FFI.
- **`key_state`** (DirectInput GetDeviceState — held/repeating):
  `e.data` (RO array of key data), `e.data_raw` (RW raw pointer),
  `e.size` (RO). Key codes are DIK codes; reading requires an ffi cast.
  Per upstream note: the game uses GetDeviceData for the initial press and
  GetDeviceState for repeats; blocking here blocks repeats only.
- **`key`** (WNDPROC — chat/text entry): `e.wparam`, `e.lparam`,
  `e.blocked`. Text-entry path only; irrelevant for gamepad-style play.
- **`xinput_button`** (XInput, per-button transition): `e.button` (RW id),
  `e.state` (RW state value), `e.blocked` (RW), `e.injected` (RO).
- **`xinput_state`** (XInput, full state each poll): `e.size` (RO, always
  `sizeof(XINPUT_STATE)`), `e.user` (RO controller index), `e.state` (RO
  XINPUT_STATE struct), `e.state_modified` (RW XINPUT_STATE struct).
  Read held buttons/sticks from `e.state.Gamepad` (`wButtons` bitmask,
  `sThumbLX/LY`, etc.) — standard XINPUT_STATE layout via ffi.

### Input events (verified against official AshitaXI/example repo)
- `key_data` (DirectInput GetDeviceData — initial presses): `e.key` (RO, DirectInput/DIK key id), 
  `e.down` (RO bool), `e.blocked` (RW), `e.injected` (RO). Fires per key state change — ideal for 
  maintaining a key-held table without FFI.
- `key_state` (DirectInput GetDeviceState — held/repeating): `e.data` (RO array of key data), 
  `e.data_raw` (RW raw pointer), `e.size` (RO). Key codes are DIK codes; reading requires an ffi cast.
  Per upstream note: the game uses GetDeviceData for the initial press and
  GetDeviceState for repeats; blocking here blocks repeats only.
- `key` (WNDPROC — chat/text entry): `e.wparam`, `e.lparam`,
  `e.blocked`. Text-entry path only; irrelevant for gamepad-style play.
- `xinput_button` (XInput, per-button transition): `e.button` (RW id),
  `e.state` (RW state value), `e.blocked` (RW), `e.injected` (RO).
- `xinput_state` (XInput, full state each poll): `e.size` (RO, always
  `sizeof(XINPUT_STATE)`), `e.user` (RO controller index), `e.state` 
  (RO XINPUT_STATE struct), `e.state_modified` (RW XINPUT_STATE struct). Read held buttons/sticks from `e.state.Gamepad`
  (`wButtons` bitmask, `sThumbLX/LY`, etc.) — standard XINPUT_STATE layout via ffi.

## 4. Milestones

### M1 — Render pipeline spike: ✅ COMPLETE (2026-11-24)

Scorecard, all verified in-game:

| Item | Status | Evidence |
|---|---|---|
| LuaJIT executes vendored core code | ✅ | `luaJIT=true` at load (`go/no-go gate`) |
| Frame pacing | ✅ | Frame counter advances every present |
| Scaling x1–x4 | ✅ | Verified at x2 and x4 |
| Texture pipeline | ✅ | `pipe: texture`; color bars render via D3DX-from-memory + TGA wrap, first real attempt |
| Tile fallback | ✅ | Built and hardened (buffer length check); retained as safety net |
| Commands | ✅ | `/cb`, `/cb toggle`, `/cb scale N` |
| Settings persistence | ✅ | Scale survives unload/reload, per-character file written |

Carried-forward knowns (non-blocking): imgui.Begin close-checkbox does not
write back to a plain boolean (cosmetic; fix with the M2 UI chrome);
tile-fallback `rr`-nil mystery moot — texture path worked and the fallback
now refuses to sample a wrong-length buffer with a numeric DIAG.

### M2 — Input mapper: ✅ COMPLETE (2026-11-24)

**Goal:** replace the nil `input_state` stub with a real mapper producing
the exact interface the LuaGB core will consume.

**Interface contract** (consumed by `core_adapter.advance_frame`):

```lua
input_state = {
    right = false, left = false, up = false, down = false,
    a = false, b = false, select = false, start = false,
}

Same shape the real GB joypad register expects; the adapter translates to
the LuaGB core's key semantics in M3 without touching callers.

Scorecard:

|Item|	Status	|Evidence / Notes|
|---|---|---|
|Input.poll() returns exact contract table|	✅	|Consumed by Adapter.advance_frame(input_state) every present|
|Keyboard mapping works	|✅	|Mapped keys produce Crystalboy input while window is open|
|Gamepad mapping works|	✅	|Mapped buttons/stick produce Crystalboy input while window is open|
|Keyboard suppression from FFXI while active	|✅	|Raw key_state mapped-key clearing verified; FFXI no longer responds to held mapped keys|
|Gamepad suppression from FFXI while active	|✅	|xinput_button.e.blocked + continuous state_modified zeroing verified|
|Input returns to FFXI when window closed	|✅	|Active gating clears Crystalboy capture/suppression on close|
|A-pause test behavior removed	|✅	|Rapid A presses crashed the client; A remains in contract but is not used by the M2 test pattern|

Carried-forward knowns (non-blocking):

- Editable/remappable controls are deferred to M7.
- v1 ships with default/known-good binds only.
- The M2 test adapter no longer uses A as a pause control; this does not affect the real core contract in M3.

**Deliverables completed:**

- input.lua (addon root): registers keyboard and gamepad events, exposes Input.poll() returning the input_state table.
- Entry point passes Input.poll() to Adapter.advance_frame each d3d_present.
- Active gating tied to window visibility.
- Mapped input blocked/suppressed from FFXI while Crystalboy is active.

**Non-goals for v1:**

- In-game remap UI.
- User-editable keybind persistence as a v1 feature.
- Analog control beyond deadzoned D-pad mapping.
- Hot-plug detection polish.

### M3 — Real core + cartridge loading: ✅ COMPLETE (2026-12-02)

**Goal:** replace the M1/M2 test-pattern adapter internals with the vendored LuaGB core while preserving the existing addon contract. The first success target is a packaged gb homebrew ROM and a packaged gbc homebre ROM that boot and play inside the Crystalboy window.

## Pre-work gate

Before editing `core_adapter.lua` for real-core behavior, confirm:

- Vendored LuaGB source is present under `gameboy/`
- The core API has been inspected from source, not assumed.
- At least one packaged test ROM has been selected.
- The first test ROM’s licensing status is acceptable for the project stage.
- The inventory item ID(s) that unlock the test ROM are known.
- The Ashita event/API used to detect those inventory items has been verified.
- The LuaGB framebuffer format and required conversion path are understood.
- The LuaGB input representation is understood.

Current gate status:

- Vendored source present: confirmed from prior M3 work.
- Core API inspected: confirmed for init, ROM load, reset, frame step, input, framebuffer, and audio callback.
- Packaged test ROM selected: `Dragonland 1.gbc`.
- Licensing acceptable for current project stage: accepted for M3 wrap-up; final packaging licensing remains an M6 gate.
- Inventory item ID(s) known: one working ROM is tied to inventory item ID(s).
- Ashita inventory/item-use path verified: current build uses packet `0x37` plus `AshitaCore:GetMemoryManager():GetInventory()` and works for the current ROM.
- Framebuffer format understood: 160x144 RGB from LuaGB converted to 160x144x4 BGRA in adapter.
- Input representation understood: M2 table translated to LuaGB key fields inside adapter only.

## Contract preserved from M1/M2

The rest of the addon continues to rely on this unchanged interface:

```lua
Adapter.init()
Adapter.load_rom(data)
Adapter.advance_frame(input_state)
Adapter.get_framebuffer()
```

- Adapter.get_framebuffer() continues to return byte data compatible with the existing render pipeline:
    - width 160
    - height 144
    - 4 bytes per pixel
    - BGRA order for the current TGA/D3DX path
    
Only core_adapter.lua may translate between this contract and LuaGB internals.

### M3 verified so far

- `Gameboy.new({})` is required in this vendored LuaGB build.
- The adapter can load ROM bytes into the core and reset it successfully.
- The visible framebuffer is readable as:
  - `gb.graphics.game_screen[y][x] = { r, g, b }`
  - `y = 0..143`
  - `x = 0..159`
- Conversion to the existing Crystalboy pipeline works:
  - width = 160
  - height = 144
  - bytes per pixel = 4
  - order = B, G, R, A
  - alpha = `0xFF`
  - One core frame per `d3d_present` is currently producing visible animation.
  - Mapped keyboard and gamepad input from `Input.poll()` now reaches the core and controls the running ROM in-game.
- Frame stepping now uses the vendored LuaGB method:
  - `gb:run_until_vblank()`
  - This method steps until `LY == 144` and calls `self.audio.update()`.
  - The adapter no longer maintains its own manual vblank-wait loop.
- Audio behavior is currently correctness-first:
  - The adapter attempts only the native LuaGB sample rate, `32768 Hz`.
  - It does not fall back to higher sample rates because that would play the same PCM at the wrong speed/pitch unless a resampler is added later.
  - Audio remains optional; if the Windows audio device does not support the required format, audio initialization fails and gameplay continues without audio.
- Hidden dev boot remains in place for local development:
  - It is disabled by default.
  - It is explicitly marked as a temporary `DEV_BUILD` block.
  - All hidden dev-boot branches must be removed before release packaging.


## Execution order
1. Inspect vendored LuaGB source and identify the minimal boot API. — done
2. Replace Adapter.init() with real core initialization behind safe diagnostics. — done
3. Add a temporary dev-only ROM load path for one packaged test ROM. — done, now needs gating/cleanup
4. Convert core framebuffer output to the existing 160x144x4 BGRA format inside the adapter. — done
5. Translate the M2 input_state table into LuaGB key semantics inside the adapter only. — done
6. Verify boot, animation, and basic controls in-game. — done for current path
7. Add inventory-gated ROM loading after direct/dev loading works. — implemented for current working ROM(s); expansion deferred
8. Confirm M2 input capture/suppression still behaves correctly while playing. — confirmed by user for current build

Wrap-up order:

9. Gate/disable hidden dev boot so normal release behavior uses only the inventory-gated packaged path. — done (v0.9.0: dev-mode blocks and branches removed)
10. Fix core adapter audio flush constant usage. — done (flush uses `AUDIO_BLOCK_BYTES`)
11. Remove or gate remaining temporary non-user-facing diagnostics. — done (v0.9.1 cleanup pass; one-report-per-context diags retained for real failures)
12. Reload addon and confirm version stamps, ROM boot, input control, FFXI suppression, and close behavior in-game. — done (2026-12-02 session: reload clean, boot/restore/input/suppression/close all exercised)

## Frame pacing

Current verified model:

- Advance one core frame per `d3d_present`.
- Each adapter frame step calls the vendored LuaGB method `gb:run_until_vblank()`.
- The vendored method handles vblank synchronization and audio update for that frame.

If gameplay speed is wrong or unstable after this baseline, add a fixed-rate accumulator targeting Game Boy timing, with large-delta clamping to avoid catch-up spirals after lag spikes.

Do not over-engineer pacing before the first real ROM boots and responds to input.

Remaining pacing-clock verification is deferred to **M8 — Post-v1 optimization pass**.


Current status:

- The current build uses a fixed-rate accumulator in `Adapter.advance_realtime()`.
- Target is GB dot-clock timing with frame-count clamping to avoid catch-up spirals.
- No further pacing work is required for M3 wrap-up unless in-game speed is still wrong or unstable after cleanup.

## ROM loading rules

- Only packaged homebrew ROMs are loadable in release behavior.
- Inventory item presence maps to a packaged ROM identity.
- The client detects and reports; reward validation remains server-side.
- A dev-only override exists behind DEV_BUILD for development.
- Release builds must disable or strip the dev-only loading path.
- All available graphical layers in the gb and gbc roms must be rendered correctly. Not just sprites.

Current packaged ROM status:

- The adapter manifest maps aliases to files under `<addon_dir>/roms/`.
- Current confirmed test file includes `Dragonland 1.gbc`.
- No `.gb` ROM is required for M3 closure at this stage.
- Additional ROMs are out of scope for the current wrap-up and should be added later by extending the existing manifest/cartridge mapping syntax.

## Audio

Audio is optional for v1.

Current verified direction:

1. Silent boot remains acceptable if audio initialization fails.
2. Video, input, pacing, and window behavior take priority over audio.
3. The adapter currently uses a correctness-first audio policy:
   - Attempt only the native LuaGB sample rate, `32768 Hz`.
   - Do not fall back to higher sample rates without resampling.
4. Remaining Windows `waveOut`/`WAVEHDR` lifecycle concerns are deferred to **M8 — Post-v1 optimization pass**.

The vendored LuaGB audio path is responsible for generating PCM samples. The addon-side `audio.lua` only handles Windows playback of those samples and must not alter the core’s sample-rate semantics unless a proper resampler is added later.

Current status:

- An `audio.lua` waveOut bridge exists.
- Core adapter converts LuaGB mixed samples to 16-bit stereo PCM.
- Audio remains non-blocking for M3 closure.
- Temporary audio diagnostics should be removed or gated during wrap-up.
- If audio fails, video/input/pacing/window behavior still determine M3 success.

## Stubs that remain deferred

These may remain stubs during M3:

```lua
Adapter.read_memory(addr, bank, size)   -- M5
```
M3 should not expand into save states or memory watching.

## Success criteria

M3 is complete when:

* No arbitrary file loading exists in release behavior.

Additional v0.5.9 wrap-up criteria:

* Hidden dev boot is disabled by default or otherwise unavailable in release behavior.
* Normal item-use/inventory path boots the packaged ROM without dev mode.
* Core adapter audio flush uses the correct `AUDIO_BLOCK_BYTES` constant.
* Temporary non-user-facing diagnostics are removed or gated.
* One-report-per-context error diagnostics remain for real failures.
* Addon reloads cleanly and the load line prints entry, core adapter, and audio version stamps.

## Non-goals for M3

* Save states.
* Playtime tracking.
* Memory watchers/rewards.
* Required audio output.
* In-game remap UI.
* Arbitrary user-supplied ROM loading.
* Adding additional packaged ROMs during the current wrap-up pass.
* Audio polish beyond removing temporary diagnostics and fixing the flush constant.

### M4 — Save states + playtime: ✅ COMPLETE (2026-11-30)

M4 adds per-game full save states, persistent SRAM, and per-game playtime tracking.

Adapter contract remains:

```lua
Adapter.serialize()
Adapter.deserialize(bytes)
```

## Activation policy:

- Full save state is automatic on /cb close when an active packaged ROM is present.
- Save bytes are written for the current character/server/ROM alias.
- Player receives one feedback message/report that the state was saved or failed.
- SRAM is also saved on /cb close for the active ROM alias.
- On /cb open, if a packaged ROM becomes active and a matching full save state exists, load it automatically.
- If no matching full save state exists, the ROM starts from its normal boot state.
- Persistent SRAM for that ROM alias may still be restored before first frame if present.
- Opening Crystalboy without an inserted/active cartridge does not invoke save-state load or SRAM restore.
- Save states are keyed by character/server/ROM alias and must match the active ROM identity before loading.
- Playtime is persisted per character/server/ROM alias using the settings library.

## M4 completion status:

- Full save-state serialization/deserialization is implemented for the active packaged ROM path.
- `/cb close` performs automatic full save-state + SRAM persistence with player feedback.
- `/cb open` automatically loads a matching saved state when present; otherwise normal boot occurs.
- No-cartridge open does not trigger save-state load or SRAM restore.
- Playtime persistence is implemented per character/server/ROM alias.
- M5 may now begin.

## M4 non-goals:
- Manual /cb save / /cb load commands are not required for baseline M4.
- Multi-slot save states are deferred unless later scope adds them.
- Save-state rewards or server validation remain M5.

### M5 — Memory watchers + rewards: OUT OF SCOPE for current handoff

M5 is deferred to the original Crystal Boy project owner. This addon will not implement reward granting, server reward transport, or memory-watcher reward rules in the current build.

Open steps:

- Confirm the server reward channel with the original project owner:
  - private-server packet ID, or
  - intercepted chat command.
- Define the server-validated reward payload and anti-abuse policy:
  - single vs repeatable rewards
  - cooldowns/caps for high-profile rewards
  - client reports only; server grants.
- Playtime reward track:
  - keep per-ROM playtime keyed by active ROM alias internally
  - report using ROM internal title where required, e.g. `DRAGONLAND 1`
  - aggregate combined playtime across ROMs for global thresholds such as 8h/10h
  - flush periodically while active, not only on close/unload.
- Reward claim state:
  - per character/server storage
  - claimed/delivered flags
  - last reported value/timestamp for repeatable or value-based rewards.
- Memory watcher framework:
  - adapt the known `rewards.lua` rule engine into this addon root without `require('cb.util')`
  - support `save`/SRAM first using existing adapter SRAM access
  - add work-RAM reading only after inspecting vendored LuaGB memory internals
  - define per-ROM watch rules and optional snapshot/diff tooling.
- Dragonland baseline:
  - target ROM title `DRAGONLAND 1`
  - start with playtime-only detection if reward work is resumed
  - highscore/finish flag addresses remain unknown and are not part of this handoff.

M5 does not block the current M4-complete build. Reward features are excluded from this handoff.

### M6 — Packaging

Public-ready distribution: LuaGB 3-clause BSD notices retained; per-ROM
homebrew licensing confirmed for every packaged title (open question
carried from v0.3); install/dedupe against the legacy libretro "Crystalboy"
addon (command collision — ours must be unloaded first); version-stamp
protocol documented for users.

### M7 — Post-v1 polish: editable controls and remapping

**Goal:** add user-editable control configuration after v1 is stable.

This milestone intentionally moves out of v1 so that M2 can close with a known-good, stable input path.

Planned scope:

- User-editable keyboard binds.
- User-editable gamepad binds.
- Stick deadzone adjustment.
- Safe persistence of edited controls through the settings library.
- In-game remap UI or command-driven remap flow by opening the Crystal Boy item without a cartridge loaded
- Conflict detection for duplicate bindings.
- Reset-to-defaults behavior.
- Clear documentation for how to edit/reset controls post-v1.

Non-goals:

- Not required for v1 public release.
- Does not block M3–M6.
- Should not reintroduce unstable settings-save behavior without a clean persistence path.

### M8 — Post-v1 optimization pass

**Goal:** improve audio, pacing, diagnostics hygiene, and Windows integration details after v1 behavior is stable.

This milestone intentionally contains non-blocking concerns that were deferred while completing M3–M6. It should not change the core v1 contract unless a defect is found.

Planned scope:

- Confirm Windows `waveOut` / `WAVEHDR` lifecycle behavior for repeated playback headers.
  - Determine whether completed prepared headers can be rewritten directly or must be unprepared/reprepared.
  - If needed, add safe header recycling logic in addon-side `audio.lua`.
- Harden audio callback attachment based on the vendored LuaGB audio contract.
  - Confirm how LuaGB exposes buffer-full callbacks or equivalent sample-consumption hooks.
  - Make adapter attach logic return accurate success/failure state.
- Verify pacing clock behavior.
  — Determine whether `os.clock()` is acceptable for frame pacing in this Ashita/LuaJIT environment.
  — If not, replace it with a more appropriate timing source or fixed-rate accumulator.
  — resolved: os.clock() acceptable with the MAX_FRAMES_PER_PRESENT=2 clamp; QPC replacement evaluated and not needed.
- Remove or gate remaining temporary M3 diagnostics/chat output. (done)
- Evaluate optional audio improvements only after the correctness-first baseline is stable:
  - Resampling if broader Windows sample-rate support is desired.
  - Lower-latency buffering if current latency is unacceptable.
  - Audio device selection or fallback behavior, if needed.
  — done: /cb audio volume cycling shipped in v0.9.1. waveOut header-recycling question remains open.
- Playtime per game is shown to player on cart load and /cb close, so that player is aware of total playtime.

Non-goals:

- Not required for v1 public release.
- Does not block M3–M6 completion.
- Does not introduce arbitrary ROM loading.
- Does not change the core adapter contract unless a defect requires it.
- Does not include editable/remappable controls; that remains **M7**.


## 5. Open Questions

- Homebrew ROM licensing terms permitting package inclusion (M6 gate).
- Which Ashita event/API reliably exposes inventory item presence for M3 gating. — Current build has a working packet/inventory path for the current ROM; broader multi-ROM expansion remains future work.
- Exact LuaGB core API surface required for init, ROM load, frame step, input, and framebuffer output. — Resolved for current M3 implementation.
- Whether first M3 pass can use one-frame-per-present pacing or needs fixed-rate timing immediately. — Current build uses fixed-rate accumulator; no further pacing work unless in-game speed is wrong after cleanup.
- Whether any additional post-v1 control-editing UX is desired before or after public release (M7 planning item).
