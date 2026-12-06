# VanaSync 0.9.0: Battle Theme Organization + Resonance Album Release, 2026-12-05

For J. Built after the 0.8.1 recovery (see REPORT-0.8.1.md). Automated and headless-browser checks only; audible and
in-game checks are for Hurami (marked NOT TESTED).

## Battle themes
- Defaults verified on this install (unchanged ids): Solo Against the Odds 78d5829e, Party Beyond the Veil 371d6059,
  Alliance The March of Many 2b914a51. No earlier alternatives existed (The Second/Third Experiment are not in this
  build), so Battle Themes 2 = **Alternative 01**.
- Imported (sha checked against track-mapping.json): One Blade Drawn 27adee81 (battle-solo-alt), Crossing Blades
  b6e9cf99 (battle-party-alt), All Banners Rise 06f2995e (battle-alliance-alt). Files `battle-pack/<Mode> - Alternative
  01 - <Song>.mp3`. Bundled as extras: no slot, no choice changed.
- Labels (live menu): "Solo — Default — Against the Odds — J-NULL & NOX", "Solo — Alternative 01 — One Blade Drawn —
  J-NULL × NOX", ... Artist strings kept as they were for the old tracks (& vs ×): tell us if you want them matched.
- Not done: NEW badges / release notice for gameplay tracks (that system covers listening albums only); the battle
  trigger code is untouched.

## Resonance of Vana'diel
- Main 01-06 + bonus 12 released (all 7 decode in Chrome, 204-276 s); 07-11 Upcoming. Live library: "6 of 11 main
  tracks available + 1 bonus track", Upcoming rows, then "Bonus · XP FARMING (Limit Break)". Your proposed ids are kept
  as `aliases` in catalog.json; stable ids are the audio sha256 (as for every bundled track).
- Radio: joins by itself for players who never unticked it (seen live: Radio played The Weight of a Crown).
- Launcher vs album: one match, **Roots** (launcher "Roots (Launcher Version)", source chronicle_roots, different
  recording from album 03). In the player it is now hidden and never played; a playlist holding it was moved to the
  album Roots (checked live). The launcher's file and Chronicle theme are untouched. No ambiguous matches; no
  instrumental affected; Wonder is NOT treated as the Windurst theme.

## Tests
Node 73/73, Python 76/76 (8 skipped as before). Live headless Chrome: no page errors, Listen-to buttons, Radio audio
moving, battle menus, library order, album view, Roots replacement. NOT TESTED: audible playback, in-game battle
switching with an alternative picked, 60-minute soak.

## Rollback
Copy each `*.before-vanasync090` file back (catalog.json, battle-pack.json, server.py, app/app.js, app/core.js,
package.json, CHANGELOG.md, tests) and delete the 10 new MP3s in battle-pack.
