# Ferrywake

A Selbina deckhand lashed a brass reel to a length of honey-colored bamboo. The little silver minnow has a blue-green back so it flashes when the rod turns.

| Item ID | Type | Equip | Jobs | Level | DMG | Delay | Appearance ID |
| ---: | --- | --- | --- | ---: | ---: | ---: | ---: |
| 23032 | Polearm | Main hand, two-handed | All | 1 | 1 | 396 | 780 |

Ferrywake uses the polearm stance. Keep your usual fishing rod and bait in the ranged and ammo slots for fishing. The line, float and lure are fixed parts of the cosmetic model.

## Install on Forever Offline for Windows

1. Extract the entire archive to its own folder. Open `Ferrywake_Preview.jpg` for a render from the native model.
2. Close FFXI and stop the game servers. Leave MariaDB running.
3. Run `Install_Ferrywake.cmd` from the extracted folder. It checks your client and database for occupied slots before installing. You can use this pack on its own or alongside Stringcutter and Carbuncle’s Crescent.
4. Restart the server and client. On a GM character with a free inventory slot, enter `!additem 23032`. Equip **Ferrywake** in Main. Draw it and turn the camera to inspect the reel, line and lure.

The defaults are `C:\ffxi-local\server` and `C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI`. Use Python 3.9 or later, with the server’s Python `mariadb` package installed. The installer needs write access to the client and server folders. Existing database connection settings come from the selected server.

For different paths, open a terminal in the extracted folder and substitute your folders in these four commands.

```powershell
python client_items.py check --game "D:\Games\FINAL FANTASY XI"
python server_items.py check --server "D:\ffxi-local\server"
python client_items.py install --game "D:\Games\FINAL FANTASY XI"
python server_items.py install --server "D:\ffxi-local\server"
```

An occupied slot error identifies a conflict. Keep that error and your existing files. After resolving an interruption, rerun the installer. To remove the client appearance, unequip Ferrywake, close the game, and run `python client_items.py uninstall` with the same game path. The server item persists.

## Artwork

`Artwork/Ferrywake.glb` is an editable textured model. `Artwork/Ferrywake_Atlas.png` is its painted texture. The seven native main-hand DATs cover the playable races and sexes, with a shared Tarutaru model.

## Verification

Both installation orders were tested on a client copy using Ferrywake and the original two-weapon pack. Each could be removed while the other retained its item records and model files. The English and Japanese records, icon pixels, slot mappings for all eight character variants, equipment data and occupied-slot checks passed. An isolated MariaDB instance using the local server’s item catalog accepted the item and registered its persistent module alongside the original pack.

In-game grip, draw animation and the appearance during movement still need a visual playtest.
