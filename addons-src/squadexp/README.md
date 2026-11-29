# squadexp add-on: handoff

Nov 28, 2026 · @Billy

## Summary

squadexp 1.06 is a standalone Ashita v4 add-on for XI: Forever Offline: a small on-screen box with each squad mate's name, main and support job (`WAR 34/NIN 17`) and an EXP bar toward the next level (`2,500/5,000`).

- **File:** `addons/squadexp/squadexp.lua`, one file, no dependencies. It reads XIUI's background pictures if XIUI is installed.
- **Status:** written without a Lua interpreter; it has never been syntax-checked or run. Version 1.01 fixed the one in-game error reported so far (`SetWindowFontScale` missing). Everything from 1.03 on is untested in game.
- **Origin:** first built inside servermenu 1.40 as the EXP box, then split out on request so servermenu can stay unchanged.

## Install and use

Put the file at `Ashita/addons/squadexp/squadexp.lua` and type `/addon load squadexp`; add that line to the startup script to load it every session. The box shows at every load once the character is in the world.

| Command | Effect |
| --- | --- |
| `/sqexp` | show or hide (`show`, `hide` also work) |
| `/sqexp refresh` | ask the server again now |
| `/sqexp scale <0.75-3>` | text size (default 0.75) |
| `/sqexp opacity <10-100>` | background picture opacity (default 100) |
| `/sqexp alpha <20-100>` | whole box, text and bars too (default 100) |
| `/sqexp theme <name>` | `xiui` (default), `window1`-`window8`, `plain`, `none` |
| `/sqexp reset` | first place and size |

Right-click the box for the same settings as sliders, a Background look list, Reset, Done and Hide box. Drag anywhere on the box to move it; drag a side or corner to change the width.

## How it works

The add-on gets its data by typing the same squad commands a player could, and reading the server's answer lines.

- **Mate list:** `/say !squad panel` every 30 s. Answer lines start `squadpanel:`; mate lines are `slot|name|main|level|sub|sublevel|role|mode|out[|mask]`, committed on `end`.
- **EXP:** `/say !squad sheet <slot>`, at most one every 6 s; a mate that is out is refreshed every 20 s, an away mate every 5 min (most overdue first). Answer lines start `squadsheet:`; it uses `slot|n`, `hdr|name|job|level|sub|sublevel|...` and `exp|job|level|cur|needed`. Sheets come for away mates too.
- **Chat spacing:** lines go out 2.2 s apart, also 2.2 s after any `/say` from another add-on or the player (the game drops lines sent too close), and never while the chat input is open.
- **Chat log:** `squadpanel:` and `squadsheet:` lines are always blocked; the `!squad` echo and the generic command-error line are blocked for 6 s after its own sends.
- **With servermenu:** both can run. squadexp reads answer lines even when servermenu has already blocked them, so servermenu's asks keep the box fresh too. squadexp does not use servermenu's addon-channel packet: its asks are always typed `/say` lines.
- **Character change:** the mate list and EXP readings are cleared when the logged-in character changes.

## UI

- **Rows:** name (gold when out, dimmed when away), job/sub (`(locked)` for a support job not unlocked, sheet values preferred over the list's), and a bar with `cur/needed` or `Max level`; hover for EXP left to the next level. Columns are measured each frame so bars line up.
- **Height:** automatic. Each frame measures the content height and pins the next frame's height with `SetNextWindowSizeConstraints`. The width is the player's and is saved.
- **Text size:** the font is pushed at the scaled size (`PushFont(GetFont(), size)`, ImGui 1.92); `SetWindowFontScale` is used only if that fails, because Ashita's ImGui lacks it.
- **XIUI background:** with theme `xiui` it reads the party list's `backgroundName` from `config/addons/xiui/profiles/<profile>.lua`, using the profile named in `config/addons/xiui/<name>_<id>/settings.lua` (`Default` otherwise; `Window1` if none found). It loads `<theme>-bg/-tl/-tr/-bl/-br.png` from `addons/XIUI/assets/backgrounds/` with `D3DXCreateTextureFromFileA` and draws them on the window draw list: background over the full window, 21 px corner pieces 1 px outside, arms stretched (corner share of the 491 px pictures = 21/491). Window1-8 get borders; Plain is the picture only. No XIUI code or pictures are copied (XIUI is GPL-3.0).
- **No title bar:** like XIUI; with a picture theme the ImGui background is transparent and the border size is 0. If drawing fails once, it falls back to the plain ImGui background for the session.
- **Settings file:** `config/addons/squadexp/settings.cfg` (key=value): visible, x, y, w, scale, opacity, alpha, theme (h is still written but no longer used).

## Version history

| Version | Change |
| --- | --- |
| 1.06 | XIUI window background (follows the party list theme), no title bar, `/sqexp theme`, Hide box button, background default 100% |
| 1.05 | Height follows the number of mates; width still by hand |
| 1.04 | Text size 75% by default |
| 1.03 | Right-click settings: Text size, Background, Text and bars sliders; `/sqexp alpha` |
| 1.02 | Box shown at every load |
| 1.01 | Text size by `PushFont`: fixed the `SetWindowFontScale` (nil) error |
| 1.0 | Split out of servermenu 1.40: names, job/sub, EXP bar `cur/needed`, resizable, place and size saved |

## Open items and risks

Nothing past 1.01 has run in game, so the first job is a load test with `/addon load squadexp` and a look at the box.

- [ ] Load without errors; check the chat log for `[squadexp]` lines.
- [ ] XIUI corners: line up with the background edges (a 1 px offset was copied from XIUI's layout); the theme matches XIUI's party list.
- [ ] Auto height: no clipped last row and no gap at the bottom, with the settings strip open and closed.
- [ ] Dragging the box from its background moves it; dragging a slider or bar does not.
- [ ] Right-click opens and closes the strip; Text size applies on release.
- [ ] EXP bars fill for away mates as well as called ones.
- [ ] With servermenu loaded: no doubled `!squad` lines, no dropped clicks in servermenu.

Known limits:

- **Typed asks:** every ask is a visible `/say` line (the echo is hidden). Using servermenu's addon-channel packet (id 0x1F0, only when the server answers `chan|1`) would remove that.
- **Old servers:** a sheet answer without a `slot|` line is matched to a mate by name.
- **XIUI paths:** XIUI is looked for only at `addons/XIUI` and `config/addons/xiui`; other locations fall back to the plain background.
- **Unused setting:** `h` is still saved but ignored since 1.05.
- **servermenu 1.40:** the in-menu EXP box version was delivered earlier but the user is keeping the original servermenu; drop 1.40 unless it is wanted.
