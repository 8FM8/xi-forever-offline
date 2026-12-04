# squadexp 1.08

A small on-screen box for XI: Forever Offline (Ashita v4) that shows every squad mate's name, main and support job (`WAR 34/NIN 17`) and an EXP bar toward the next level (`2,500/5,000`).

## Install

1. Copy the `addons/squadexp` folder from this zip into your Ashita folder, so the file ends up at `Ashita/addons/squadexp/squadexp.lua`.
2. In game, type `/addon load squadexp`.
3. To load it every session, add `/addon load squadexp` to your Ashita startup script.

The box appears once your character is in the world. It needs nothing else; if XIUI is installed, the box uses the same background as XIUI's party list.

## Using the box

- **Move it:** drag anywhere on the box. You can drag it partly off the screen; a few pixels always stay on screen so you can grab it again.
- **Change its width:** drag a side or a corner. The height follows the number of squad mates by itself.
- **Settings:** right-click the box. You get sliders for Text size, Background and Text and bars, a Background look list, and Reset, Done and Hide box buttons. Right-click again to close them.
- **Reading a row:** the name is gold when the mate is called out and dimmed when away. The bar shows `current/needed` EXP, or `Max level`. Hover the bar to see how much EXP is left to the next level. A support job not yet unlocked shows `(locked)`.

Your place, width and settings are saved and come back next time.

## Commands

| Command | What it does |
| --- | --- |
| `/sqexp` | Show or hide the box (`/sqexp show`, `/sqexp hide` also work) |
| `/sqexp refresh` | Ask the server for fresh data now |
| `/sqexp scale <0.75-3>` | Text size (default 0.75) |
| `/sqexp opacity <10-100>` | How solid the background is (default 100) |
| `/sqexp alpha <20-100>` | How solid the whole box is, text and bars too (default 100) |
| `/sqexp theme <name>` | Background look: `xiui` (default, same as XIUI's party list), `window1`-`window8`, `plain`, `none` |
| `/sqexp reset` | Put the box back in its first place and size |
| `/sqexp help` | List the commands in the chat log |

## Good to know

- The box gets its data by sending `/say !squad panel` and `/say !squad sheet <slot>` for you, spaced a few seconds apart. The server's answers and the echo of these lines are hidden from the chat log.
- It works alongside servermenu; with both loaded, the box also uses the answers servermenu asks for.
- If you lose the box, type `/sqexp reset`.
- Settings are stored in `Ashita/config/addons/squadexp/settings.cfg`.
