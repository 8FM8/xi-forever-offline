# VanaSync 0.5.0: Launcher Collection report for JØ (2026-11-29)

Your handoff "VanaSync — Launcher Collection Integration" (START_HERE, SYNC_SPEC, ACCEPTANCE_TESTS), built on 0.4.0.

## Where the launcher's songs come from
The launcher has no separate song list: its catalog is `assets\press` in the kit. It holds the .mp3/.wav opening themes,
`music.json` (title and maker of each song: "songs", with "by" for the rest) and the theme files (`8bit.json`,
`chronicle.json` ...), whose `"sound"` names the theme's song. VanaSync runs from the same kit (`<kit>\vanasync`), so it
reads that folder directly: one shared local source, no network, no polling of anything else. Only that folder is
read (no sub-folders, no links). `VANASYNC_LAUNCHER_DIR` can point elsewhere for tests.

## Inventory on the dev PC (real run, 2026-11-29)
12 audio files, 11 entries, 0 missing, 0 unusable.

| # | Launcher Collection entry | Artist (from music.json) | Launcher file(s) | Theme |
|---|---|---|---|---|
| 1 | Beyond the Veil (Launcher Version) | JØ | beyond_the_veil.mp3 | 8-Bit |
| 2 | Roots (Launcher Version) | JØ | chronicle_roots.mp3 | Chronicle |
| 3 | We Are Who We Choose (Launcher Version) | JØ | default.mp3 | the launcher's own (Classic) |
| 4 | No Signal, All Vibes (Launcher Version) | JØ | no_signal_all_vibes.mp3, no_signal_all_vibes__until-2026-12-02.mp3 (same recording) | Vaporwave |
| 5 | PlayOffline Viewer (Instrumental) (Launcher Version) | JO (jnull) | playoffline_viewer.mp3 | none |
| 6 | Plume de Chocobo (Les Ailes de l’Envol) (Launcher Version) | JØ and Nox | plume_de_chocobo.mp3 | Plume de Chocobo |
| 7 | TOMORROW.EXE (Launcher Version) | JØ and Nox | tomorrow_exe.mp3 | none |
| 8 | Eternal Vows (Launcher Version) | Hurami | vows_eternal_vows.mp3 | none |
| 9 | From This Day, Together (Launcher Version) | JØ | vows_from_this_day_together.mp3 | Vows of Vana'diel |
| 10 | Windurst Theme (Launcher Version) | (none) | windurst_theme.mp3 | none |
| 11 | Xifo Theme (Launcher Version) | JØ | xifo_theme__plays-1__until-2026-12-02.mp3 | limited-time opener |

- **Overlaps.** Plume de Chocobo (Les Ailes de l’Envol) is the very same recording as the Mount Theme (id a81fc81a…).
  The original keeps its id, title "(Mount Theme)", set G005 and its Mount Music default. The launcher entry is
  separate (its own id and copy). "Beyond the Veil" shares a name with the Party Battle Theme, but it is a different
  file, so both are kept and nothing is merged.
- **Titles that music.json does not give.** windurst_theme.mp3 (title "" and by "") and the xifo_theme opener
  (title "") get their file name as the title: "Windurst Theme", "Xifo Theme". Windurst Theme has no artist, because
  music.json names nobody for it. Fill those two in music.json and the collection follows on the next check.
- **Formats.** All are MP3, played as they are (no conversion). WAV is accepted too and played as WAV.

## How it works
- **Entries.** Set L001, "FFXI Forever Offline — Launcher Collection", group album: one album in Playlist mode, and
  one Radio choice that starts unticked. No zone, Mount Music, other Radio album or HUD control changes. Tracks have
  origin "launcher": they are not imports, so they cannot be edited or removed like imports.
- **Stable ids.** `sha256("xifo-launcher:" + source)[:32]`, where the source is the launcher file's name up to its
  first tag (`no_signal_all_vibes__until-…` → `no_signal_all_vibes`), never the title. Content hashes can never
  collide with this. The same recording under several names is one entry. Two different recordings under one name
  stay two: the undated one keeps the plain id, the other gets `name#file`.
- **Label.** "(Launcher Version)" is added once, and never again on a title that already ends with it. Every row
  also shows a compact **Launcher** label, with the theme it opens in a tooltip.
- **Managed copy.** Each song is copied into `%LOCALAPPDATA%\VanaSync\tracks\<id>\`. The copy is hash-verified and
  put in place in one step, and the old copy goes only after the new one is verified. Playback never depends on the
  launcher folder. The mapping (source → id, files, sha256, credits, themes, status, order) is
  `%LOCALAPPDATA%\VanaSync\launcher.json`, written atomically.
- **When it syncs.** At VanaSync start (in the background, so the window opens at once). While the player is open,
  a look at the launcher folder (a few file stats) at most every 5 s, riding on the player's catalog poll: a launcher
  update that drops a new song in plays within seconds, without a restart. On demand: Music library > L001 >
  **Check the launcher's songs**. The launcher has no event for "a theme was installed" to hook into; the folder
  check covers that case.
- **Failure handling.**
  - A damaged or unreadable file keeps the last good copy playing, and is listed in the album's status line.
  - A copy that fails (for example, Windows holds the old copy while it plays) is kept as it was and retried at the
    next look.
  - Any error during a check keeps the last collection.
  - A song that leaves the launcher is marked unavailable: it is not played and shows "no longer in the launcher" in
    lists, playlists and kept choices. Nothing is deleted, and it comes back when the file returns.
- **Search.** A search box above the Music library looks through titles, artists, albums and import file names.
  Every word must match.

## Acceptance tests (actual results)
Environment: cloud Linux (Python 3, Node, headless Chrome under Xvfb, stand-in launcher folder), and the dev PC's
Linux shell on the real kit (`C:\FFXISOLO`) for the Python/Node suites and the real inventory.

| Test | Result |
|---|---|
| Every launcher catalog entry vs the collection; counts and exceptions | **Pass** (real PC: 12 files → 11 entries, 0 unaccounted, 0 problems; the duplicate No Signal file merged) |
| Overlapping track unchanged; launcher copy own id, label, credits, playable | **Pass** (test + real PC: Plume original a81fc81a untouched; copy 553b6f35, "JØ and Nox", same bytes) |
| Launcher-only track appears once; repeated refresh/restart no copies/suffixes | **Pass** (3 forced refreshes + reload from disk; real PC repeat: 0 added, 11 kept) |
| New theme through the **real launcher update workflow** becomes available in game | **Not run.** Stand-in: a new file and music.json line dropped into the folder appear in the open player by themselves (browser check) |
| Update of an existing theme; distinct same-title variants | **Pass** (only its launcher copy changes; two recordings under one name stay two, the plain one keeps its id) |
| Missing / corrupt / unsupported audio, interrupted update, last catalog survives, recovery | **Pass** (corrupt file: last copy plays, reported, recovers; failed copy: retried; failed check: state unchanged) |
| Launcher removal does not remove originals or user files | **Pass** (marked unavailable, copy kept, original and imports untouched; back when the file returns) |
| Album playback, optional radio, mode switching, search, now-playing metadata | **Pass in the simulator** (album lists its 3 songs, Radio choice offered and unticked, mode unchanged by a new song, search finds 1 of 2). Audio output and now-playing text not checked by ear |
| No unexpected interruption or HUD clutter | **Pass** (mode stays as it was; HUD settings unchanged; no new icon or button) |
| Regression: zones/defaults, Solo/Party/Alliance, Chocobo, fishing, ventures, Mog Houses, alt battle tracks, imports/removal/restore, playlists, window sizing, skin, HUD | **Pass in tests**: Node 32/32, Python 47/47 (31 earlier + 16 new), 0.4.0 browser check 22/22, launcher add-on tests 29/29. **Not run in the real game** |
| Different handoff orders, repeated migration | **Pass for repeated migration** (restart reconciles to the same state). Order: this is additive on 0.4.0 (new set L001, new file launcher.json, settings unchanged except that L sets are accepted); the earlier handoffs were already in place |

**Not tried yet:** the real game, the Windows launcher's Edge window, and a real launcher update downloading a song.

## Quality of life
1. **One album, not eleven buttons.** Nothing is added to the HUD or the mode bar; the existing Playlist/Radio
   pickers carry it.
2. **Library search.** The library is long now (battle, zones, Mog Houses, albums); one box finds a song.
3. **Status line with a manual check** under the album: how many songs, how many left the launcher, which files
   could not be used (tooltip), and when it last checked.
4. Kept choices name the real reason: "No longer in the launcher (choice kept)" rather than "Missing file".

## Files
`vanasync/server.py`, `app/app.js`, `app/core.js`, `app/index.html`, `app/style.css`, `package.json` (0.5.0),
`CHANGELOG.md`, `tests/core.test.js`, `tests/test_launcher_collection.py` (new),
`tests/browser-launcher-check.py` (new; Linux/Chrome check script), `handoff/REPORT-0.5.0.md`.
Rollback: `*.before-vanasync050`. Without 0.5.0 the managed copies and launcher.json are ignored.

## For future launcher releases
Put the song in `assets\press`, give it a line in `music.json` (the launcher's own test already requires that), and
name it in the theme's `"sound"` if a theme opens with it. VanaSync picks it up by itself; no VanaSync handoff is
needed.
