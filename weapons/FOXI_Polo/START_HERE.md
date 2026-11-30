# FOXI Polo (item 25723)

A level 1, all-jobs body piece: a warm-white polo with plum piping, three ivory buttons and a purple chocobo embroidered
above FOXI on the left chest. Made in the ChatGPT chat "Resume weapon making" (FOXI_Polo.zip), brought into the kit
2026-11-30.

| | |
|---|---|
| Item | 25723, body, level 1, all jobs, Ex (not Rare) |
| Look | body model 500, built from the Mithkabob Shirt's seven race models (ROM/363/51-57) into ROM/508/35-41 |
| Stats | the Worker Tunica's: DEF:12, Harvesting, logging and mining results +1 |
| How to get it | Ventures spoils; every squad has it; characters made before 2026-12-01 get one once at log in |

- Game files: the launcher's PLAY runs `client_items.py` (launcher_client.py, "Forever weapons" step) on the configured
  client. Every source file and table entry is checked first; nothing is written when one is taken.
- The item records in `payload/items/*.item` were rebuilt on 2026-11-30 from the package's: the description shows the
  real stats and the flags match the server (0x7840, no Rare). `manifest.json` holds their new hashes.
- Server: `modules/custom/sql/foxi_polo.sql` (listed in modules/init.txt). GM: `!additem 25723`.
- Artwork (crest, front panel): `art-src/polo/`.
