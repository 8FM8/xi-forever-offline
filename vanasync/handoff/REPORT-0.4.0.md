# VanaSync 0.4.0: report for JØ (2026-11-29)

Your two packs of 30 November: Library Management, Adaptive Window & Music Box Skin; In-Game Integration Phase I.
Both are built on top of 0.3.0 in the existing player, host and add-on. Nothing was replaced and no setting is reset.

## What changed for players

### Personal library: remove and restore
- Every song you imported has a **More** menu in Music library > My imports with **Remove from VanaSync…**. A short
  confirmation says what it does: the song leaves your lists, Radio and playlists, and **your original MP3 is not
  deleted**. Bundled tracks have no such menu.
- It is a soft removal. The host marks the song's record (`removed`, `removedAt` in its meta.json); VanaSync's own copy,
  the credits and every reference stay. While removed the song is not offered anywhere: not in Add a track, the
  assignment menus, Mount Music, Radio, a playlist's queue or shuffle.
- **Removed tracks (n)** under My imports lists them, newest first, each with **Restore**. A restored song is back in
  its playlist places and in any zone or Mount Music choice that still points at it. A choice changed in the meantime
  stays as it is now.
- Importing the same file again restores the removed entry instead of making a second one. Identity comes from the
  file's content (the id is a hash of it), so two different songs with the same file name stay two songs.
- Relinking: VanaSync always keeps its own copy, so Restore never needs the original file or a permission. There is
  nothing to relink in this player; the help text says so.
- If the removed song was playing, the next song that may play takes over through the usual playback rules. A
  playlist shows the song greyed where it was, "(removed from library)". A zone or Mount Music choice shows "Removed
  from your library (choice kept)" and the normal fallback plays.
- Removing a song from one playlist (the playlist's own Remove) is unchanged and different from removing it from the
  library.

### The window follows the player
- More settings > Window and look > **Window follows the player** (on). The launcher's VanaSync window (an Edge/Chrome
  app window) changes its height to what the player shows: open and close sections, collapse, change the scale or the
  look. The width stays what it is.
- It is measured from the rendered player (skin, scale, padding included), kept inside the screen's usable area and
  the screen the window is on, and only changed when it really differs (no loop, no jitter, no re-centering). When the
  player is taller than the screen, the window stops at the screen's edge and the player scrolls inside it.
- A window you resize yourself keeps your size until the next section change. Dragging the header moves the window.
- In a normal browser tab a page may not resize its window. There the player scrolls, and the setting shows a short
  note saying so.

### Resonance Music Box (optional skin)
- More settings > Window and look > **Look**: Classic (the default, kept as the fallback) or Resonance Music Box.
- Walnut casing with a fine grain, brass trim and an engraved lid for the header, parchment for "now playing" (like the
  map in the lid of your picture), crystal-blue highlights and focus rings. Collapsed, the box is closed (only the lid
  and the parchment show); open, the deck slides out under it. The emblem holds a crystal with a brass cylinder and a
  winding key; the cylinder turns while VanaSync plays and stays still when the system asks for less motion.
- All CSS, no picture holds a control or a word, so text stays sharp at every scale and on every screen. The title
  stays VanaSync; "We Are Who We Choose" was used as reference only.
- The choice is kept across restarts. Long track names wrap inside the parchment.

### In-game icon (phase I)
- One icon, drawn with the game's ImGui by the vanasync add-on (0.4.0). Pictures (original, drawn for this; source
  script `dev/vanasync/make_hud_art.py`, transparent PNGs in `addons-src/vanasync/icons` and `badges`):
  - Game Sync: blue crystal. Radio: brass gramophone. Playlist: musical parchment. Music chosen by hand (Fishing,
    Venture, Mount under Listen to): wooden music box. Not started: dormant grey crystal. Unknown mode: a note.
  - Paused: the same picture, dimmed, with a pause mark. No connection, or the player window closed: a small amber
    warning, and the icon never shows an old track as live.
  - Game Sync, one badge at most, only from what the game itself reports: crossed swords (battle), rod (fishing),
    feather (mount), compass (Ventures window), a small house with a pom (Mog House). There is no verified wedding
    signal from the game yet, so the rings badge is not used.
- **Click**: show or hide the player window. Hiding minimises it, so the music goes on (the window also runs with
  background throttling off, so it keeps following the game while hidden). Showing brings it to the front. Never a
  second window.
- **Right-click**: Game Sync / Playlist / Radio / Fishing / Venture / Mount (the current one marked), Start music before
  music started, Play/Pause and Next in Playlist and Radio, Previous in Playlist (not offered in Game Sync, which the
  game drives), Volume (the volume of what is playing), Open the player, Hide this icon. Clicking outside closes it.
- **Shift + drag** moves it, **Shift + wheel** sizes it (50-200 %). An ordinary click never moves it. Strict lock (in
  the player) turns both off. It is kept inside the screen after a resolution change. Place and size are saved per
  character (`config\addons\vanasync\<Name>_<id>.txt`).
- **Hover**: mode, title, artist, album or set, what the game is doing, Paused / the game's own music / not connected.
- **Now Playing note** (off by default): on a real track change only, about 4 seconds (2-10), title and artist, no
  sound, no queue of old notes, not during a fight unless you allow it.
- Settings in the player: More settings > **In-game icon**: show the icon, activity badge, soft glow (off), hide during
  cutscenes (on), strict lock, reset position and size, Now Playing note, its seconds, show the artist, no note during a
  fight. In the game: `/vanasync hud` shows or hides it, `/vanasync hud reset`.

## How the icon talks to the player
Game -> add-on -> loopback UDP -> host -> player page, and back. The player page is the only authority.
- The page reports what plays to the host (`POST /api/hud`, same-origin with the custom header, like every other write;
  bounded fields, no file path ever).
- The host adds that report to its reply to each snapshot (`"hud"`). When no page has reported for 3 s the reply says
  `{"page": false}`, so the icon shows "not connected" rather than an old track.
- A request from the icon rides on the add-on's snapshots as `"req": [number, "name"]` until the host acknowledges it
  (`"ack"`), at most 6 snapshots. Only a fixed list is accepted (the six modes, playpause, next, prev, start, vol:0-100,
  toggle, open); anything else is ignored. Window requests go to the launcher, the rest to the page, which carries
  them out with the same code as its own buttons.

## Quality pass (what changed, why)
1. **Settings grouped.** Before: one long grid mixing volumes, window, shortcuts and position. After: More settings
   holds the sound settings; **Window and look**, **Keyboard shortcuts** and **In-game icon** fold away below. Less to
   scroll past, nothing removed.
2. **One Mount Music help button.** Before: two identical "?" buttons for Mount Music in the Game Sync panel. After:
   one.
3. **One path to show the window.** Before: `/vanasync open` closed the player window and opened a new one (the music
   restarted). After: the icon's click, its "Open the player" and `/vanasync open` all bring the window that is there to
   the front, and open one only when there is none.
4. Removed songs are listed in their own folded section, so My imports only shows songs that play.
Deferred: a keyboard shortcut for the icon (left unbound: the game owns most keys, and a safe default needs a check
on the real client); Escape to close the icon's menu (ImGui closes it on an outside click; Escape needs the client's
key state).

## Tests (cloud, Linux; labelled by kind)
- Host (Python): 31 pass (9 new): soft removal hides everywhere and keeps the record and the original file untouched;
  restore; still removed after a restart; re-import restores, no duplicate; same file name different song stays two;
  bundled cannot be removed; the report reaches the icon bounded and without paths; requests acknowledged once,
  unknown or out-of-range ones ignored; window requests go to the launcher; the report needs the local origin.
- Player logic (Node): 30 pass (2 new): removed songs leave queues and Radio but keep their playlist place; new settings
  arrive with safe defaults and older settings keep everything.
- Icon logic (LuaJIT, stand-ins, no ImGui): 20 checks pass: the JSON reader, requests until acknowledged, every
  picture and badge, paused, no-connection and closed-player states, the Now Playing note (first report silent, real
  change, quiet in a fight, switched off).
- Add-on and launcher (Python + LuaJIT stand-in Ashita): 29 pass (5 new): the open request rides until acknowledged;
  the report is read; music untouched; `/vanasync hud`; one show path; minimise / restore / bring forward with a
  stand-in Windows API.
- Browser (headless Chrome, simulator, Xvfb): 22 checks pass: import, remove with confirmation, gone from lists and
  Add a track, greyed in the playlist, still removed after a reload, restore, re-import restores, only imports have
  the menu, the Music Box look and its persistence, long names wrap, a popup window shrinks when collapsed and grows
  back, stops at the screen's edge and scrolls, no jitter. Screenshots: Music Box open and closed, the confirmation,
  settings, Classic.
- The existing Edge smoke test (`tests/browser-smoke.mjs`, run with Chrome here) passes its first two parts and then
  stops at the window-title check, **the same way on unchanged 0.3.0 code** in this environment, so it is not caused by
  this update.
- **Not tried in the real game or on Windows yet**: the ImGui icon itself (drawing, clicks, Shift gestures, the menu,
  the note), the Windows minimise / restore of the player window, the window following the player in the launcher's
  Edge app window, CPU and frame time with the icon on. Those need a check on the PC.

## Files
- Player: `app/app.js`, `app/core.js`, `app/index.html`, `app/style.css`, `server.py`, `package.json`, `CHANGELOG.md`.
- Tests: `tests/test_library_hud.py` (new), `tests/core.test.js`; kit `dev/launcher-tests/test_vanasync.py`.
- Add-on: `addons-src/vanasync/vanasync.lua` (0.4.0), `addons-src/vanasync/hud.lua` (new), `addons-src/vanasync/icons/`
  and `badges/` (new pictures).
- Launcher: `launcher_vanasync.py` (one show path, minimise / restore, background throttling off).
- Art source: `dev/vanasync/make_hud_art.py`.

## Install, migration, rollback
- Comes with the next XI: Forever Offline update: the launcher copies the add-on (with its pictures) into Ashita, and
  the player files with the kit. Settings are added with defaults; nothing is reset. A removed song is only a flag in
  its own meta.json.
- Rollback: the previous files are kept as `*.before-vanasync040`. A song removed under 0.4.0 shows again in 0.3.0
  (0.3.0 does not read the flag).
