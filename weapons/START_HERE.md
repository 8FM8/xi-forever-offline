# Stringcutter and Carbuncle’s Crescent

Two standalone weapons for Hurami’s Forever Offline server. Both are level 1, all jobs, and DMG 1. The Bronze Dagger and Ash Staff keep their original item records and appearances.

| Weapon | Item ID | Appearance ID | Skill | Delay | Equip |
| --- | ---: | ---: | --- | ---: | --- |
| Stringcutter | 23030 | 471 | Dagger | 183 | Main hand, or off hand with Dual Wield |
| Carbuncle’s Crescent | 23031 | 779 | Staff | 366 | Two-handed, main slot |

## Install on Windows

1. Extract the entire ZIP into one folder. Open `Weapon_Preview.jpg` to see both native model exports.
2. If you enabled the first prototype in XIPivot, disable the `Stringcutter_and_Crescent` overlay. A prototype copied directly onto the Bronze Dagger or Ash Staff DATs must be restored from your own originals first.
3. Close FFXI and stop the game server processes. Leave your server’s MariaDB service running.
4. Double-click `Install_Windows.cmd` from the extracted folder. It checks the client and the database, then installs the 21 model files, patches the item and file tables, and registers the two items as a persistent server SQL module. A successful run ends with the two GM commands.
5. Start the server, log in with a GM character, and enter each command separately. Leave two inventory spaces open.

```text
!additem 23030
!additem 23031
```

Look for **Stringcutter** and **Carbuncle’s Crescent** by name in Equipment. Try both in the main hand. To see the left-hand Stringcutter, use a character with Dual Wield and equip another one-handed weapon in the main slot. The ruby on the staff is fixed to its link.

## Paths and troubleshooting

The installer uses Python 3.9 or later and the server’s Python `mariadb` package. The default client is `C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI`. The default server is `C:\ffxi-local\server`. It reads the database connection from that server’s settings. Run it with an account that can write to both locations.

For a different installation, open a terminal in the extracted folder and use your actual directories in all four commands.

```powershell
python client_items.py check --game "D:\Games\FINAL FANTASY XI"
python server_items.py check --server "D:\ffxi-local\server"
python client_items.py install --game "D:\Games\FINAL FANTASY XI"
python server_items.py install --server "D:\ffxi-local\server"
```

If the database connection fails during the checks, start MariaDB and verify that the selected server normally connects to it. If setup says an item or model slot is occupied, keep the error message and the existing files. If setup is interrupted, rerun the same installer after resolving the error. It recognizes records and files it already installed.

The client also supports `python client_items.py uninstall`. This removes the client patch only. Unequip both weapons first. Other clients that connect to your server need the client patch to display these items. Each client needs its own matching data files.

## What was tested

The Windows installer’s Python components passed on an isolated client copy and MariaDB instance loaded from the local server’s item catalog. Both items have independent records. Installing twice preserved the same rows and files. Occupied item IDs, appearance IDs and client records triggered a refusal. Removing the client patch restored the tested files byte for byte.

The client’s race and equipment tables matched all 24 race, sex and hand combinations across the 21 model files. All 21 custom file-table entries were vacant before installation. Both English and Japanese item names and icons were decoded and checked.

The server’s gameplay test runner stopped during map-server startup while initializing ZeroMQ, before the character equip tests ran. Final confirmation requires logging in, obtaining each item and checking the drawn weapons in game.

## Included artwork

`Weapon_Preview.jpg` is a render of the exported DAT meshes. `Editable_models` contains the two textured GLBs and the painted atlas. The installer reads its native DAT and item payload from `payload`.
