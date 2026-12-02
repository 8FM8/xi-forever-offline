# VanaSync 0.7.0 report (1 December 2026)

For J's two handoffs: **Single Playback & In-Game Notifications** (1 Dec) and **Long-Session Stability & Automatic
Recovery** (2 Dec). Both were instructions only; no music or code came with them, and no catalog or soundtrack changed.
The fishing replacement/timer handoff they mention was not part of this delivery and was not touched.

## What was already there (kept unchanged)

- **In-game Now Playing note** (0.4.0): In-game icon > Now Playing note, off by default, 2-10 s (4 by default), artist
  on/off, "No note during a fight", same small window beside the icon that never takes focus or clicks, one note at a
  time. All of that is kept, including everyone's saved choices. Only the missing parts were added (below).
- **"Never two players"** for the launcher's own window (0.4.0): /vanasync open and the icon close our window before
  opening another. Kept.
- **Native music under one owner**: the add-on only fades the game's music while the host says VanaSync owns it, and
  gives it back two seconds after that stops being said. Kept; now only the page that plays can say it.
- **Album/playlist checkpoint** every second and the saved settings: what a reopened window resumes from. Kept.

## Root cause found for "it crashed during a long session"

The host's game-connection listener (server.py, `GameBridge.run`) ended for good on any socket error. On Windows a UDP
socket reports "connection reset" (WSAECONNRESET) on the next receive after a reply was sent to an add-on that had just
gone, which happens when the add-on reloads or the game restarts while the world keeps running. From then on: the
player shows "Not connected to the game", Game Sync stops, the add-on gives the game its music back, and only starting
the world again (the hub/launcher relaunch J describes) brought it back. Reproduced in a simulation against the 0.6.0
host (one injected reset: no reply ever again) and fixed: the listener carries on, and the launcher starts it again if it
ever stopped. This is the strongest candidate found; there was no log from J's session to confirm it was his case.

Also reviewed, no leak found: audio elements are released (`removeAttribute('src')` + `load()`) on every path, outgoing
and tail decks are capped, primed tracks at most two, the diagnostic journal at 300 events, timers cleared on pagehide,
the fishing/mount hold uses one timer that each reconcile replaces.

## Added

### One player at a time (server.py `Lease`, app.js)
- Every 0.7.0 page asks the host every second (`POST /api/claim`). The first one plays; any other stays silent and
  shows "Another VanaSync window is playing. **Play here**". The decision is the host's, under a lock, so simultaneous
  starts get one winner. Only one host can run (port 8765), so this covers the launcher's window, browser tabs and every
  installed copy of VanaSync on the PC.
- **Play here** moves it at once, but the new page waits 1.5 s (longer than the old page's next check) so the old one is
  quiet first; the game's music comes back for that moment instead of two players fighting over it.
- A page that closes says goodbye (`POST /api/bye`, keepalive) and lets go at once. One that crashed or froze lets go
  after 30 s: longer than the launcher waits before closing a frozen window (25 s), because a frozen page can still be
  sounding.
- Only the page that plays may: fade the game's music (`/api/owner`), get the in-game icon's requests (`/api/game?page=`),
  report to the icon (`/api/hud`) and write the Now Playing file. A page without an id (0.6.0 and older) is only heard
  while nobody holds it.

### In-game note (hud.lua, app.js)
- Shows after a zone-in and when the track or what plays changes, not only on a new track.
- The mode is what really plays (`play` in the player's report, from the track that plays): Zone, Battle, Mount, Fishing,
  Venture, Radio or Playlist. An unbroken playlist while riding or fighting stays Playlist and makes no new note.
- Waits until nothing has changed for 1.2 s (and until you are in the new area), so zoning into a new song is one note
  with the settled state; a later change replaces it. Nothing while paused, stopped or loading; no note for unchanged
  polling.

### Recovery (launcher_vanasync.py; app.js setting; add-on 0.7.0 chat line)
- The launcher, outside the player, checks every few seconds: our window's process ended without a goodbye, the page
  stopped asking for 25 s while the process runs, or a new window's page never loaded within 45 s.
- Then: our window (only ours) is closed and waited for, the host lets go of the music, the game's music comes back, and
  the window opens again after 2, 10, then 30 s. A fourth stop within five minutes: no more tries, the game's music stays,
  and the game's chat log says so once with the way back (the icon or `/vanasync open`, which also start the watch over).
- A window closed on purpose (its goodbye arrived and nothing asked since) is never opened again. A reload is not a close.
- A gap of over 20 s between two checks (the PC slept) gives the page time again before it could count as frozen.
- When a reopened window's page first asks, the chat log says once that it was opened again (rate-limited by number).
- What comes back: everything saved in the player (mode, playlist and place in it, paused or playing, volumes, settings).
  Game Sync asks the game afresh: no old fight, fishing hold or mount theme is resumed. Nothing is imported again.
- Setting: In-game icon > **Open the player again by itself if it stops unexpectedly** (on; saved; with a ? help).
- The host's own listener and the host thread are checked too (started again; the host at most three times per world).

## Tests

- python: `tests/test_vanasync070.py` (10: lease, simultaneous claims, take, stale, gating of owner/hud/icon/Now Playing,
  goodbye vs reload, recovery line, listener surviving injected resets, listener restart),
  `tests/test_vanasync070_hud.py` (7: the note on the real hud.lua in LuaJIT, the chat line on the real vanasync.lua),
  `dev/launcher-tests/test_vanasync070_watch.py` (10: crash, closed on purpose, frozen, never loaded, retry limit and
  backoff, old tries forgotten, switch off, sleep, reload, opening again by hand frees the music). Older suites: test_server 14, test_bridge 8,
  test_library_hud 9, test_vanasync060 7, test_launcher_collection 16 all pass. node: 46 pass (1 new).
  `dev/launcher-tests/test_vanasync.py`: 2 failures that were already there with 0.6.0 (its add-on expectations predate
  0.6.0's battle rules), none new.
- Real Chrome (Linux, headless) against the real host, three pages of one profile: the second page stays silent; Play
  here moved the music with no moment where both played (sampled every 50 ms for 4 s); closing that page let the first
  take the music back at once; a crashed page (CDP Page.crash) was taken over by a waiting page after 34.5 s. No page
  errors.
- Soak (a short one, not the eight hours asked for): 20 minutes in real Chrome (Linux, headless), a playlist of three
  4-second tracks on repeat with Next every 4.5 s and pause/resume every 10.5 s: 531 track changes seen, no page errors.
  After a forced garbage collection each minute: JS heap 2.27 MB at 1 minute, 2.50 at 10, 2.65 at 18 and 19 (levelling
  off; the diagnostic journal fills to its 300-event cap in the first minutes), DOM nodes 3177-3192, event listeners
  176-182, one document throughout. No sustained growth seen; an eight-hour run on Windows is still to do.
- **Not done**: anything in the real game or on Windows (Edge's window, the add-on in Ashita, WSAECONNRESET itself, sleep
  and wake), and no eight-hour soak. Those need a Windows PC with the game.

## Install / roll back

Install: the files below replace their 0.6.0 versions (the launcher update ships them; the add-on is
`addons-src/vanasync`). Roll back: every changed file has a `.before-vanasync070` copy beside it; put those back.
Files: `vanasync/server.py`, `vanasync/app/app.js`, `core.js`, `index.html`, `style.css`, `vanasync/package.json`,
`addons-src/vanasync/vanasync.lua`, `hud.lua`, `launcher_vanasync.py`; docs `CHANGELOG.md`, `KNOWN_ISSUES.md`.

## For players (short)

If the VanaSync window ever stops by itself, the launcher opens it again within a few seconds and your music carries on;
the game's chat log says so. If it keeps stopping, it gives up after three tries, the game's own music plays, and the
VanaSync icon or `/vanasync open` start it again. Closing the window yourself never brings it back. You can switch this
off in the player: More settings > In-game icon > "Open the player again by itself". Only one VanaSync window plays at a
time: another one shows "Play here" to move the music to it.
