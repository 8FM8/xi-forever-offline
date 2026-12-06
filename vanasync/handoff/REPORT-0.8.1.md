# VanaSync 0.8.1: Post-Patch Recovery (analysis + diagnostics), 2026-12-05

For J (J-NULL). Answers "VanaSync-Post-Patch-Recovery-Handoff". Status: **recovery complete in automated checks; live
game sync and audible output still need Hurami's confirmation (see "Not tested").**

## Analysis
- **Symptoms reproduced:** opened through the launcher's address (`/?live=1`) in headless Chrome, 0.8.0 as shipped
  throws at start-up: `TypeError: Cannot read properties of undefined (reading 'radioKnown')` at
  `offerNewAlbums (core.js)` <- `loadLibrary (app.js)` <- module start-up. No Listen-to button responds, no audio
  element is ever created. Same on a fresh install and on an upgrade from 0.7.1 data.
- **Cause (confirmed):** app.js calls `await loadLibrary()` before it reads the saved settings into `prefs`. 0.8.0 added
  `offerNewAlbums(prefs, library)` inside `loadLibrary()`, which reads `prefs.radioKnown` while `prefs` is undefined.
  The throw ends the ES module's top-level code, so nothing after it runs: no handlers, no game-bridge polling, no
  playback. One fault explains all three symptoms.
- **Second fault behind it:** `releaseNoticeSoon()` (also called from `loadLibrary()`) used `let releaseTimer`, declared
  further down the file: `ReferenceError: Cannot access 'releaseTimer' before initialization`.
- **Why it slipped through:** the 65 unit tests call the album functions directly with full settings; the browser
  check was not run for 0.8.0 (no Chrome in that session).
- Not involved: host (`server.py` serves `/api/library`, catalog, releases.json correctly), catalog/migration (29
  tracks, existing data intact), single-window lease, the add-on and bridge.

## Fix (smallest change)
- `app/core.js` `offerNewAlbums`: returns false when the settings are not there yet (never throws).
- `app/app.js`: the call inside `loadLibrary()` is skipped while `prefs` is empty; the offer is made once, right
  after the settings are read, inside try/catch (an album-offer failure is logged, never stops the player);
  `let releaseTimer` moved up beside the other start-up state. VERSION 0.8.1.
- New `tests/startup.test.js` (3 tests; all 3 fail on 0.8.0).
- Backups: `app/app.js.before-postpatch`, `app/core.js.before-postpatch`, `package.json.before-postpatch`,
  `CHANGELOG.md.before-postpatch`. Rollback = copy those back. No data or settings were changed or migrated.

## Diagnostics
| # | Test | Result | Evidence |
|---|---|---|---|
| 1 | Cold start through the launcher URL, start-up errors | PASS (automated) | 0 page errors, fresh + upgrade (0.8.0: 1 TypeError) |
| 2 | Playback starts, position moves, pause stops | PASS (automated, not audible) | Radio: 1 Audio, volume 0.8, currentTime 2.4 s and rising; Pause -> paused |
| 3 | Mode switching Radio / Playlist / Game Sync / Radio | PASS (automated) | each button aria-checked=true; 1 stream at a time |
| 4 | Radio shuffled on fresh start, empty pool | PASS (unit, 0.8.0 tests still pass) | Node 68/68 |
| 5 | Live game sync (zone, engage) | NOT TESTED | needs the game: Hurami |
| 6 | Bridge loss/reconnect | NOT TESTED | needs the game |
| 7 | Restart persistence (radioKnown, radio choices) | PASS (automated) | upgrade case keeps A001 and adds A002/A003 |
| 8 | 60-minute listening soak | NOT TESTED | |
| 9 | J's original sequence in the normal launch, audible | NOT TESTED | Hurami after the update |

The old `tests/browser-smoke.mjs` stops at a later step ("title Simulator Reference") on 0.8.1 **and on 0.7.1 alike**,
so that part of the smoke test is out of date, not a regression.
