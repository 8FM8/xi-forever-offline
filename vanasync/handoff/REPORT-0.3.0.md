# VanaSync 0.3.0: report for JØ (2026-11-29)

Your four packs of 28 November: Mount Music & Catalog, Playback Clarity, Priority Mount Theme, Final Chocobo Default.

## What changed for players
- **Mount Music.** In Game Sync, your chosen Mount Music plays while the character rides a chocobo or any other mount, and stops when they get off. Fishing still comes first; the Ventures window and Mog Houses come after. After zoning on a mount, the music carries on (it holds 8 seconds so the zone change doesn't cut it); a fight or a cutscene ends it at once. A Playlist or Radio that is playing keeps playing while riding, as you asked.
- **Mount Music selector** (Game Sync panel): the recommended theme, any other song in the library, or the game's own mount music. Kept on the player's PC. **Mount** is also a choice under Listen to, for manual play.
- **Two mount themes are bundled** (set G005 Mounts):
  - *Plume de Chocobo (Les Ailes de l'Envol) (Mount Theme)*: the default. Your authoritative file, checksum a81fc81a... matches. The "Ailes du vol" name is the same track with the same id, so there's no third version.
  - *Plume de Chocobo (Mount Theme)*: kept as the alternative.
  - The default is fixed by the track's id in the bundled manifest, so it doesn't depend on the order packages were read.
  - Anyone who already saved a Mount Music choice keeps it.
- **Melodies of Forever.** Every bundled gameplay song (battle, fishing, ventures, Mog Houses, mounts) now has the soundtrack *Melodies of Forever* and the credit **J-NULL & NOX**. Titles read "Title (where it plays)": *Just One More Cast (Fishing Theme)*, *Beyond the Next Hill (Venture Theme)*. Now Playing, the window title and the streaming text all show, for example, "VanaSync — Plume de Chocobo (Les Ailes de l'Envol) (Mount Theme) — J-NULL & NOX". Resonance of Vana'diel stays its own album.
- **Why this music plays.** A line under the credit, for example:
  - "Mount Music • Automatically selected"
  - "Playlist • My Favorites • Manual selection"
  - "Battle Music • Automatically selected"
  - "Game Sync • Waiting for the game" (game not connected)
  - "... • Paused"

  Clicking it, tapping it or pressing Enter on it opens the setting behind it.

## How riding is detected
The game add-on (0.3.0) reads the character's status every quarter second: 5 is riding a chocobo, 85 is any other mount. These are the same values the server's own mount script sets. Because it reads every time, riding is seen right away when the player connects or after a zone change.

## Tests
- Host (Python): 22 pass, including the new riding field and the new tracks.
- Player logic (Node): 28 pass. The 5 new ones cover: mount before the Ventures window and after fishing; the hold after zoning; a fight ending it; "the game's own" choice; a playlist not being interrupted; manual Mount; the reason line.
- Add-on (real Lua in a stand-in): 24 pass, including status 5 and 85 being riding and 84 and 86 not.
- **Not tried in the real game yet**, and the browser smoke test was not run this time.

## Not done yet (your future list)
Battle, City and Wilderness Radio stations, Hide from Radio with a Hidden Tracks screen, the Test Music preview, and backup and restore of preferences.

## The two suggestions you asked for
1. **Less effort: a "Reset to Melodies of Forever" button.**
   - Problem: after trying other songs in the slots, there's no quick way back.
   - Change: one button puts every gameplay slot (battles, fishing, ventures, Mog Houses, mount) back to the bundled songs. Playlists and imports stay as they are.
   - Benefit: experimenting with slots is risk-free.
2. **Clean file names for the bundled songs.**
   - Problem: the files still carry download names, like "Against the Odds (Solo Battle Theme) (1).mp3" and "Just One More Cast.mp3" (without "(Fishing Theme)").
   - Change: give the bundled files their catalog names. Track ids are made from the file's contents, so nothing that refers to them breaks.
   - Benefit: someone browsing the folder sees the same names as the player.
   - Not done without your OK.
