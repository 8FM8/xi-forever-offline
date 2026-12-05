# VanaSync 0.8.0: report on J's Growing Album Library and Radio handoff (revision 3)

Built 2026-12-04. Not tried in the game, the real launcher or a browser window yet; the tests below ran on a Linux copy.

## Done
- Radio shuffles on every launch. The bug: on a fresh start `Radio.sync()` filled an empty round one song at a time
  behind the first, so the round kept the pool's sorted order and every launch began with the same song. A fresh round
  is now shuffled (`app/core.js`). One play per song per round, no back-to-back repeat across rounds or sessions,
  pause/resume keeps the place, a new song joins the rest of the round, a hidden song leaves it at once.
- Catalog (`catalog.json`): A001 Resonance of Vana'diel (11), A002 Straight Outta Vana'diel (10), new A003 Chains of
  Creation, project DISSØNANCE (8). All J-NULL × NOX, titles and order locked. Titles with no audio are `planned`
  (Upcoming: listed, never queued). Faded Memories bundled as `battle-pack/DISSONANCE 01 - Faded Memories.mp3`
  (sha256 ce915057..., bytes unchanged), id ce91505732fbf4e4c694b5f4c819bf4a.
- Library: progress per album, Play available tracks, Shuffle available tracks (kept order), Upcoming rows, NEW badge.
- NEW timing: host `releases.json` (by stable id; first start seeds what is already here as existing, except songs the
  update itself brought; expired badges never come back on a clock rollback).
- Radio auto-inclusion: an album Radio was never offered is ticked once; unticking sticks.
- One-time notice in the player window (one surface), grouped for several songs, recorded on the host after it is shown;
  More settings switch. Pending songs wait for a visible playing window.
- Windurst credit: `assets/press/music.json` now "Windurst Theme" by Kaza (Hurami: "I think it was Kaza's work": to be
  confirmed with Kaza). CREDITS.md moved it out of JØ's list.

## Audit of the 29 titles
- Playable now: Straight Outta Vana'diel 01, Chocobo Drift 02, Faded Memories (CoC 01).
- Probable match, NOT merged: the launcher's Chronicle theme song "Roots" (`assets/press/chronicle_roots.mp3`, credited
  to JØ) has the title of Resonance of Vana'diel 03. Titles alone are not proof: J, is it the album take?
- Everything else: Upcoming (no audio on this PC).

## Tests run
- Node: 65 pass (10 new in `tests/albums.test.js`; the first fails on 0.7.1's core.js: the same first song every launch).
- Python: 52 pass (5 new release-record tests in `tests/test_server.py`; two pinned lists updated for A003).
- A live host on a temporary data folder: a fresh install shows no NEW and no notice; an existing install that receives
  Faded Memories shows it NEW with one notice.
- Not run: the browser smoke test (no Chrome on the test machine), the in-game HUD, Windows.

## Limits
- The notice lives in the player window only (the in-game icon keeps its own now-playing toasts).
- A crash between showing the notice and the host recording it can show it once more.
- The local clock is the only clock: a PC with a wrong date gets wrong NEW badges (never negative, never revived).
