# Crystalboy Lua

A Game Boy / Game Boy Color emulator that lives inside Final Fantasy XI, as an [Ashita v4](https://docs.ashitaxi.com) addon. Part of the **XI Forever Offline** project.

Lore: the Crystalboy is Vana'diel's own handheld, crafted by Goblin engineers — Gobbies build everything worth building, including your childhood.

**Status: v0.9.1** See `SCOPE.md` for the full plan.

## What it does (planned, v1)

- Plays the **homebrew ROMs packaged with this addon** in an in-game ImGui window at x1–x4 magnification, powered by [LuaGB](https://github.com/zeta0134/LuaGB) (BSD-3).
- Cartridge system: each packaged ROM is tied to an inventory item — its placeholder in your inventory. No cartridge item, no game. This keeps the reward loop honest: games and rewards are curated together by the XI Forever Offline team, and non-packaged ROMs cannot load.
- Fully rebindable keyboard controls (with a play-mode toggle so keys don't leak into chat) and gamepad support via Ashita's native XInput events.
- Per-game save states and battery saves, keyed by the cartridge header — not the filename.
- A playtime tracker per game, persisted across sessions.
- A memory watcher: packaged ROMs ship with watch rules against the emulated Game Boy's RAM (score counters, clear flags...). When a condition fires, Crystalboy Lua reports an achievement to the XI Forever Offline server module, which validates and grants the reward.

## Important: coexistence with the legacy Crystalboy addon

An existing Ashita addon named **Crystalboy** (libretro core) already uses the same commands (`/cb`). **Unload it before loading this addon:**

```
/addon unload crystalboy
/addon load crystalboy_lua
```

## Commands

| Command | Description |
|---|---|
| `/cb keys` | Change the keyboard keys and gamepad buttons (Esc cancels; a key already in use is swapped) |
| `/cb scale <1-4>` | Set magnification |
| `/cb close` | Unloads the current cartridge and saves state  |
| `/cb audio` | cycles between volume muted, 25%, 50%, 75% and 100%. Starts at 75% |

## Requirements

- Windows, FFXI client, Ashita v4 with the Addons plugin.
- An XI Forever Offline server running the companion reward module (rewards are server-granted; the addon only reports).
- Nothing else — ROMs are included, custom-built for this project.

## Install

1. Copy the `crystalboy_lua/` folder into your `Ashita4/addons/` directory.
2. Unload the legacy Crystalboy addon if it is loaded (see above).
3. In-game: `/addon load crystalboy_lua`, then `/crystalboy` (or `/cb`) to open the window.
4. Acquire the cartridge item for a game in-game, and it becomes playable.

## Legal

Crystalboy Lua contains no commercial ROM, BIOS, or other third-party copyrighted game data. All packaged ROMs are original homebrew created for XI Forever Offline and redistributed under the project's own terms.

The emulator core is [LuaGB](https://github.com/zeta0134/LuaGB) by Nicholas Flynt (zeta0134), used under the 3-clause BSD license. Its full copyright notice and disclaimer ship with every distribution of Crystalboy Lua, per the license terms. LuaGB's license does not permit using the author's name to promote derived works.

