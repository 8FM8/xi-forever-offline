# VanaSync 0.6.0: report on J's five handoffs of 30 November 2026

Applied in J's order: (1) The NOX Has Concerns Update, (2) Crystal Resonance, (3) Battle Synchronization Fix,
(4) VSR: Straight Outta Vana'diel, (5) VSR launcher release. Held back on purpose (the user): the Heavenly Refrain weapon
requests, which J wants released with the Melodies of Forever soundtrack at 1.0.

**What was tested and how.** Automated tests on the user's PC and in Claude's workspace, and the player page itself run
in Chrome (headless, real MP3s, screenshots). **Nothing was checked inside the game**: no Ashita client can run where this
was built. Every in-game item below is marked "not checked in game".

## Before: what was already there (J's note was right)

- **Crossfade already existed**: an equal-power (cos/sin) crossfade in `audio.js`, 0–4 s, default 0.8 s, in More settings.
  It was kept and built on. No second control was added. Its default was not changed (J's suggested 1.5 s would be a
  silent default change; the label now says "0 = off").
- One playback engine (`Mixer`, two decks), one HUD instance, one settings store. 0.6.0 adds no second one of either.
- Looks: Classic (the original blue, default) and Resonance Music Box (0.4.0).
- Battle came from one signal: the character's status is 1 (engaged).

## 1 · The NOX Has Concerns Update

| Item | Done | Evidence |
|---|---|---|
| Crossfade with Off, equal-power | kept (existing) | `audio.test.js` (crossfade overlaps, releases, no invalid volume) |
| Cancel stale transitions on rapid zoning / mode changes | improved | an interrupted fade now finishes fading the earlier song (≤ 0.25 s) instead of stopping it dead; a cut (cutscene, Game music only) still cuts. `audio.test.js`: two new tests |
| Preload next track | new | `Mixer.prime()`: the battle theme in Game Sync (or with a list's battle switch), the next playlist / Radio song; at most two. `audio.test.js` |
| Never overlap native and replacement BGM unintentionally; restore native on shutdown / error | kept + add-on change | existing: the add-on fades the game's music only while the player says it owns it, and gives it back within 1.5 s of silence. New: the battle pre-mute (see 3) gives the music back after 2.5 s if VanaSync does not take over (add-on test) |
| Save zone position on combat entry; resume only if same zone visit, track, profile | new | `rememberZone()` / `plan()` in `app.js`; setting "Zone music picks up where it was after a fight" (on). Not checked in game |
| Gapless looping / MP3 padding | **deferred** | HTMLAudio's own `loop` is used, as before. Not claimed sample-accurate; MP3 encoder padding not compensated. Needs a Web Audio decoder path |
| Loudness levelling −16 LUFS, cached, non-destructive, toggle, safe fallback | new | `loudness.js`: BS.1770 K-weighting, 400 ms blocks, absolute and relative gates. Reference tone at −23 LUFS measures −23.00. The real VSR song measured −15.7 LUFS in Chrome. Gains are ≤ 1 (never louder, so levelling itself cannot clip), ramp over 1.5 s, cached per track id + file name; an unreadable track plays as it is. Off by default |
| Headroom / limiting | **partly** | levelling only lowers. A true limiter would need the audio routed through Web Audio (a change to the playback chain): deferred |
| Optional cutscene ducking | not added | cutscenes already switch to the game's music at once (existing); no reliable separate event to duck on |
| Profiles Classic / Forever / Hybrid / Community / Personal as source preferences | new | `profileTrack()` in `core.js`; Forever = exact 0.5.0 behaviour (test); explicit choices always win; Playlist/Radio/hand-picked untouched; never a random song; Hybrid stable per zone visit (test over 40 seeds). Community has no tracks yet (falls back to the game's own). Shown in the reason line and the icon's hover text, not as another icon. Reset sound settings |
| Crayon NOX skin, window | new | CSS + inline SVG: lined paper with margin, graphite border with a wobble filter (on the line only, text stays sharp), hand-lettered headings (Segoe Print), functional labels in the normal font; NOX doodle with sleepy / arms folded / confused states; crayon crystal in the mode colour. Screenshot checked |
| Crayon NOX HUD | new | `skins/nox`: crystal, headphones, checklist, button, sleepy NOX (not started), confused NOX (unknown / not connected badge), arms-folded NOX (paused badge); badges: wooden sword, rod, badly drawn chocobo, compass, moogle doodle. Checked at 64/48/32/24 px on light and dark (`dev/vanasync/skin-preview.png`) |
| Wedding badge | **not added** | VanaSync has no wedding signal from the game; a badge nothing can show would be dead art |
| Optional jokes | new | "NOX's remarks" (In-game icon), only with the NOX icon, always after the facts |
| Original reference as About art | not shipped | the reference picture stays J's reference |

Three more improvements (made): the fade fix above; the progress line; the Look dropdown removed (the squares replace it,
one control instead of two).

## 2 · Crystal Resonance

| Item | Done | Evidence |
|---|---|---|
| Registry + migration | new | `SKINS`, `skinOf()`, `skinVersion` in `core.js`. Fresh install and old blue → Music Box, once; explicit choices kept; rerun harmless (test + browser). The settings as they were are kept once as `vanasync.settings.v1.before-0.6.0` |
| Exactly three, then four, fixed swatches before the window controls | new | #94633E, #51C9FF, #DED2B9, #C7F83E; never follow the mode; hover names, accessible names, selected outline, keyboard focus; arrow keys move between them (browser check); a click never drags the window |
| Crystal Resonance skin, navy #0B1829 | new | screenshot |
| Faceted crystal V logo; brass, crystal, crayon (and VSR) variants | new | one inline SVG, coloured per look; its gem shows the mode |
| Mode palette and statuses | new | Sync #51C9FF, Radio #EAB64F, Playlist #B18AFF, Manual #55DBA1; paused / not started #A0A8B5; not connected #EE6868 with the last mode named. Status in words and symbols too (⏸ ○ ⚠), not colour alone. ~300 ms colour transitions; none with reduced motion |
| HUD follows the window; independent choice kept | new | In-game icon > Icon look (Same as the player by default) |
| Styled skin-aware tooltip | new | `hud.lua` `card()`: skin background, border and text; VANASYNC · MODE in the mode colour (darker on light cards for contrast), title, artist, context, click hint; 250 ms delay, fade-in, clamped to the screen, `NoInputs`, dismissed at once on leave / hide / cutscene; falls back to the plain tooltip on an older ImGui. Logic checked with a Lua test of every state. **Drawing not checked in game** |

Three more improvements (made): the look is restyled only when the state really changes (no restyle on every 250 ms
poll); the icon's view is cached until the player's report changes (no new tables every frame); the status badge names
the status.

## 3 · Battle Synchronization Fix (add-on 0.6.0)

What Ashita really gives (no invented API): each monster entity's status (1 = fighting), spawn flags (0x10 = monster),
HP % and claim id (`GetClaimStatus`, compared with party and alliance members' server ids, the same way the kit's
followme and autobox add-ons do); the character's own status (1 engaged, 2/3 dead); the zone-in packet; the login state.

- **battle** starts when the character is engaged AND a monster claimed by them or their party is fighting, whichever
  comes first (a party pull while engaged starts it at once). It stays on while any such monster fights, also after the
  character disengages, ends `exit` (1 s, `/vanasync battle exit <s>`) after the last one, and ends at once on death,
  zoning or logging out. A target swap changes nothing.
- A change is sent at once (not at the next 0.25 s snapshot); the monster list is scanned at most 10 times a second.
- **Pre-mute**: when the player says a fight would get VanaSync's battle music (`"battle": true` in its replies), the
  add-on quiets the game's music the moment the fight starts, so the game's battle intro does not play first; without
  VanaSync taking over within 2.5 s, the music comes back.
- The player primes the battle track, so it starts without a load.
- **Not verified**: whether the game's own battle music starts on aggro before the character draws. Off by default
  (`/vanasync battle aggro` turns it on). To be compared in game.
- Older add-ons: the player falls back to "engaged" exactly as before.

Evidence: `tests/test_vanasync060.py` `AddonBattleTest` runs the real `vanasync.lua` in a stand-in game (needs `lupa`;
skipped without it on the user's PC, passed in Claude's workspace): engaged without threat, own threat, target swap,
disengage during party combat, exit delay, party pull, someone else's claim, aggro before drawing, death, zoning,
pre-mute timeout, no pre-mute when not replacing. Event-to-audio latency in game: **not measured**.

## 4 · VSR: Straight Outta Vana'diel

| Item | Done |
|---|---|
| Fourth look, acid lime swatch fourth | yes (screenshot) |
| Crystal Beat logo: V crystal, headphones, record behind; record turns while playing, equalizer in Radio (decorative, not audio-reactive), broken signal when not connected, restrained orange ring in battle; static with reduced motion | yes |
| Graffiti sticker HUD icons, one primary, at most one badge | `skins/vsr` (preview checked) |
| Cosmetic labels (The Crates, On Air, Drop a Track, Sound Check; accessible names stay standard) | yes, off by default |
| Radio splash, sub-second, no sound | yes, off by default |
| No copied logos, characters or game assets; no external fonts | yes: system fonts (Impact / Segoe Print), drawn in code |

Not done: Favorites / Shuffle / Import labels have no counterpart control in VanaSync ("Fresh Picks", "Remix"); a sticker
"wedding" badge (no signal). A "spray" progress bar uses an SVG grain filter.

## 5 · VSR launcher release

- `assets\press\vsr_straight_outta_vanadiel.mp3`: J's `01 - Straight Outta Vanadiel.mp3`, byte for byte (sha256
  e3f3d094…, its own tags already "Straight Outta Vana'diel" / J-NULL × NOX / track 1). No Jeuno entry.
- VanaSync: album **A002 Straight Outta Vana'diel** (J-NULL × NOX, track 01; ten planned, 02–10 need only a line in
  `catalog.json`), its file read from the launcher's (`battle-pack.json` `"from": "launcher"`): the kit holds the song
  once. The Launcher Collection lists "Straight Outta Vana'diel (Launcher Version)" with the same credit. Never grouped
  with Melodies of Forever or Resonance of Vana'diel (test). Reapplying makes no duplicates (test).
- Launcher: three themes, `vsr_original.json`, `vsr_after_dark.json`, `vsr_underground.json` (colours, tinted buttons,
  the song as their opening theme). **Only offered while the vanasync add-on is on** (the user): `"needs_addon"` in the
  theme file and one check in `launcher_theme.looks()`; a PC that had picked one wears the standard look again once
  VanaSync is off. Never "standard", so nobody's pick changes.
- **VSR Remix** (`vsr_remix.json`, the user, later the same day): a fourth VSR theme made from the three, offered to
  **everyone** (no `needs_addon`): VSR Original's colours with violet in the button tint, five banners taking turns
  between the three grades, and the "Also in VanaSync" line with the Addons button. Not standard.
- **Chocobo Drift** (J, 12:53 PM: "under the Straight Outta Vana'diel album as track 2"): A002 track 02, bundled in
  `battle-pack\VSR 02 - Chocobo Drift.mp3` (byte for byte). His "VSR 02 Chocobo Drift" cover now joins the banners
  (`vsr_06_chocobo_drift__theme-*`, `vsr_00_chocobo_drift__theme-vsr_remix` first in VSR Remix).
- **Chocobo Drift (Instrumental Remix)**, J-NULL × NOX's own remix (sent 30 Nov, it replaced an earlier version): VSR
  Remix's song (`assets\press\vsr_chocobo_drift_instrumental_remix.mp3`, byte for byte), credited in `music.json`; the Launcher
  Collection lists it as "(Launcher Version)". Not part of J's album. Host checked end to end: A002 = 01 Straight Outta
  Vana'diel, 02 Chocobo Drift; L001 = both launcher songs with their themes.
- Banners (15): J's own artwork, framed whole (nothing cut) and graded per theme by `art-src\scripts\vsr_banners.py`:
  the approved key art, the VSR crowd at the Auction House, the four race panels, the Tarutaru / chocobo / moogle panels,
  the nation monster cards. His "VSR 02 Chocobo Drift" cover is left out until that song exists (no placeholder tracks).
  The provisional square art was not used.
- VanaSync link: a line under the song on OPTIONS > Theme ("Also in VanaSync …") with an **Addons** button that opens
  the existing Addons page (`app.go("Addons")`).
- Launcher and game audio: the launcher's theme song stops when the game starts (existing behaviour).
- Looping by ear: **not checked**.

## Tests run

- `node --test tests/*.test.js`: 45 pass (13 new).
- `python -m unittest discover -s tests`: 54 pass, 1 skipped on the user's PC (the add-on test, needs `lupa`); the new
  file's 7 all pass in Claude's workspace (with `lupa`).
- `dev/launcher-tests/test_vsr_themes.py`: 4 pass. `dev/launcher-tests/test_vanasync.py`: 29 run, OK (20 skipped as
  before, Windows-only).
- `dev/launcher-tests/test_limited_look.py` (starts the real launcher under a virtual screen): **not run**: it needs
  Python 3.12+ and a screen.
- Chrome: four looks rendered, settings and VSR labels; migration from a 0.5.0 install on Classic; rerun harmless; looks
  switched mid-song with no error and the song going on; loudness measured on a real MP3; no console errors.
- CPU / memory in game: **not measured**. In the page, the look restyles only on a state change; loudness measuring runs
  once per track in the background, only when chosen (about 14 ms per 10 s of audio).

## Known limitations

- Nothing here was seen in the game: the icon art, the hover card, battle timing, the pre-mute and resume.
- Hybrid's choices are fixed per zone visit and per session (a restart may pick differently).
- No telemetry and no network use was added: the page still talks only to its own host.

## Rollback

Every changed file has a `.before-vanasync060` copy (the launcher's theme file: `launcher_theme.py.before-vsr`); put
them back and delete the new files (`app/loudness.js`, `addons-src/vanasync/skins/`, `assets/press/vsr_*`,
`tests/test_vanasync060.py`, `tests/addon_harness.lua`, `dev/launcher-tests/test_vsr_themes.py`,
`dev/vanasync/make_skin_art.py`, `art-src/scripts/vsr_banners.py`). Player settings: 0.5.0 reads 0.6.0's settings as
they are (it ignores what it does not know; a VSR, Crystal or NOX look shows as Classic there); the pre-0.6.0 copy is in
the browser storage as `vanasync.settings.v1.before-0.6.0`.
