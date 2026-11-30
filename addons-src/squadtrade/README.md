# squadtrade 1.4 (Ashita v4 addon)

A window for giving gear from **any of your bags** (inventory, Mog Safe 1 and 2, storage, locker, satchel, sack, case, wardrobes 1-8) to your squad, and putting it on a mate. Worn pieces can be given too.

## Install
Put `squadtrade.lua` in `Ashita/addons/squadtrade/` and run `/addon load squadtrade`. To have it every session, add that line to your Ashita startup script. It runs fine next to servermenu and does not need `xifo_ui.lua`.

## Use
- `/sqtrade` (or `/squadtrade`) opens or closes the window. `/sqtrade refresh` asks the server for your mates again.
- **Equip on**: choose a mate, or "Just give it to the squad".
- Each row shows the piece's icon, level, slot, where it is, and "worn" when you have it on. The bag filter picks one bag or everywhere. Its buttons:
  - **Give** runs `!squad give <id>`. Given gear belongs to the whole squad, so every mate can wear it.
  - **Equip** gives the piece, then runs `!squad equip <mate> <id>`. The button is greyed out when that mate's job or level can't use the piece, and the tooltip says why.
- Tick several rows and use **Give ticked** or **Give + equip ticked**. The window sends them one at a time.
- Pieces the squad already has are marked **Given** and cannot be ticked or given again. **Equip** still works on them: it only puts the piece on the mate.
- **Only what <mate> can wear** and **Hide given** narrow the list. "Given" means given through this window, or the server said "already has".
- **Apply now** runs `!squad reapply <slot>`, so new gear shows without calling the mate again. It appears only when the server offers `reapply1`.
- **Quiet chat** keeps the server's answers out of the chat log and shows them at the bottom of the window instead.

## Spells
Press **Spells** at the top. Choose a mate under **For**, or leave it on "All mates".
- The list shows spells of level 18 or above that the mate's main job (or sub job, at its level) can have now and the squad hasn't learned yet. Spells below 18 come by themselves, so they're not listed.
- Each spell shows **Learned**, **scroll in <bag>** with a **Give scroll** button, or **missing: no scroll**. **Give all scrolls you have** gives every scroll you hold for a missing spell. A learned spell belongs to the whole squad.
- Blue magic is listed as "from monsters". It's learned when a squad Blue Mage is out with you and the party defeats a monster that uses it, so there are no scrolls. Summoning isn't listed, because avatars come from your own pacts.
- For a mate that's **out**, the window reads the spells the mate really knows from its sheet, the same list as servermenu's Profile. A spell learned since it was called shows "Learned: call again". For a mate that's away, what the squad has learned comes from `!squad spells`. `/sqtrade spells` prints what the window read from it, if the list looks wrong. When the launcher option "Squad mates learn spells from scrolls" is off, mates know every spell anyway, and the view says nothing is missing.
- Which jobs learn what, and at what level, comes from the game's own spell list. Scrolls are found by name in all your bags.

## Server notes
- It only sends commands you could type yourself: `!squad give`, `equip`, `panel`, `spells` and `reapply`. When the server announces `chan|1`, they go out as the addon channel packet (0x1F0).
- Nothing is moved between bags first: the server takes the piece from wherever it is.
- It reads the `squadpanel:` lines without blocking them before servermenu sees them.
- Settings and the given list are saved in `config/addons/squadtrade/<character>.cfg`.
