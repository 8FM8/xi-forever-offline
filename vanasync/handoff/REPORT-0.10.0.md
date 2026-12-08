# VanaSync 0.10.0: Resonance 07-08, Alternate Battle Theme Selection, Player Layout & Usability, 2026-12-06

For J. Three handoffs, built on 0.9.0. Automated and headless-browser checks only (Chrome, Linux); audible and in-game
checks are for Hurami (marked NOT TESTED).

## 1. Resonance of Vana'diel (Updated Songs 7 and 8)
- Hash check: folders 1-6 and "Bonus Track" in the zip are byte-identical to the shipped files, so they were kept as they
  are (no re-import, no duplicates, ids unchanged).
- Imported: 07 No Wrong Notes (896acc94..., 9,662,027 bytes, 4:01) from the album zip; 08 Somewhere to Belong
  (e0d96a35..., 5,417,219 bytes, 3:51) from Resonance_Track_08_Quality_Update.zip, as asked. The album zip's own 08
  (6,354,529 bytes) was not used. Files: `battle-pack/Resonance 07 - No Wrong Notes.mp3`, `Resonance 08 - Somewhere to
  Belong.mp3`; ids = first 32 hex of the sha256, as for every bundled track; your ids kept as aliases
  (resonance-of-vanadiel-07/08).
- Album now: 01-08 released, 09-11 Upcoming, bonus 12 last. "8 of 11 main tracks available + 1 bonus track".
- Live: both decode and play in Chrome (position moving, no errors). Upgrade from 0.9.0 simulated: only 07 and 08
  get NEW badges, one notice "2 new songs available — Resonance of Vana'diel".
- Artwork (Folder.jpg / AlbumArtSmall.jpg in folder 8): VanaSync has no album-cover display yet, so it is not used.
  Tell us if you want covers in the player; that would be a new feature.

## 2. Alternate battle theme selection
- The Battle music menu (Game Sync) now offers: **VanaSync Battle Themes**, **VanaSync Battle Themes (Alt)**, The
  game's own, None.
- Mapping (no gaps, nothing unclear): Solo → One Blade Drawn, Party → Crossing Blades, Alliance → All Banners Rise
  (each mode's Alternative 01). Main set unchanged: Against the Odds, Beyond the Veil, The March of Many, or whatever
  the player assigned in Track assignments.
- Saved as its own setting (battleSet "main"/"alt"); every existing player starts on "main", so nobody's music changes.
  Kept across a reload (checked live).
- Battle Sync: simulated fights at 1, 3 and 12 members played the chosen set's theme each time, then stopped after the
  fight (grace timer) as before. Triggers, slot keys, transitions, crossfade, stop timers and the game's-own fallback
  are untouched; only which track id a size plays changes. Also used for preloading and for telling the add-on to quiet
  the game's battle music.
- If an install ever lacks an Alt theme for a size, a line under the menu names that size and it plays its own theme
  (never a silent substitute). The sound profile (Classic / Hybrid / ...) does not skip Alt: picking it is a choice.

## 3. Layout & usability
Inspected: all six Listen-to modes, the four skins, 460 px and 820 px windows, every section open, and the two-window
("another window is playing") state. Found and changed:
- Narrow window: the six Listen-to choices wrapped 5 + 1 (a lone "Mount"). Now two even rows of three; wide windows
  keep one row.
- With sections open the page scrolled sideways (532 px in a 460 px window): Mog House menus and "Use All Mog Houses
  everywhere" ran past the panel. Now inside.
- Tick boxes took a button's 33 px height, so option lists had big gaps. Now box-sized (about 380 px less page with
  everything open).
- Album rows: progress, Play and Shuffle wrapped unevenly. Progress on its own line, the two buttons together under it.
- "Another VanaSync window is playing" was said twice; now the status line says what to do and the box says why.
- A release notice sat against "Listen to"; now spaced.
- Footer said "VanaSync · 0.6.0"; now the real version (a test keeps it matched to package.json).
Kept on purpose: "Mount Music" (your feature's name), the numbered set labels (A001 ·, G001 ·), section order and
every control. Nothing was removed or moved between sections.
Screenshots (before/after the layout pass): sent to Hurami with this report.

## Tests
Node 80/80 (new: tests/music0100.test.js, 7 tests; music090's album test updated for 01-08), Python 76/76
(test_server lists the two new files). Live headless Chrome: no page errors in any check. NOT TESTED: audible
playback, in-game battle switching with Alt picked, the launcher's VanaSync window and the in-game icon after the
layout pass.

## Rollback
Copy each `*.before-vanasync0100` file back (catalog.json, battle-pack.json, app/app.js, app/core.js, app/index.html,
app/style.css, package.json, CHANGELOG.md, tests/test_server.py, tests/music090.test.js), delete
tests/music0100.test.js and the two new MP3s.
