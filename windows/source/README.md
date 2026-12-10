# gStone WoT Replay Player

Version 2.0.2. Windows. Text starts at the desktop's font size. A− and A+ change the whole window together.

One window lists `.wotreplay` files, newest first. Enter or a double-click plays the selected replay. Delete asks first (No is the default), then moves that file to the Recycle Bin. The file can be restored. It is never removed permanently by this program.

Play runs `WorldOfTanks.exe` with the replay path, from the game folder. A Steam install starts Steam first when Steam is not already open. If World of Tanks is already running, the app says so and leaves it alone.

The program looks for a `Games` folder on every ready drive and takes each folder whose name starts with `World_of_Tanks`, such as `World_of_Tanks`, `World_of_Tanks_EU`, `World_of_Tanks_NA`, and `World_of_Tanks_ASIA`. The same pattern is what a Lutris or Wine install shows as `C:\Games\World_of_Tanks_NA`. It also looks for Steam, including the libraries in `libraryfolders.vdf` and the eu, na, and asia region folders. If more than one install is found, you choose. It does not look for a Lesta or RU install. It leaves `.wotreplay` files with the game and does not take over that file type.

Settings are stored in the usual AppData folder, under `gstone-wot-replay-player`.

The shortcuts are offered by the installer. The program itself does not ask about them on first run. Settings can still add or remove a Start menu shortcut.

## What to expect

Windows may say "Windows protected your PC" the first time the setup program opens. Click **More info**, then **Run anyway**.

## Uninstall

Open Settings, then Apps, then Installed apps. Choose gStone WoT Replay Player, then Uninstall.

Uninstall removes the program and its shortcuts. It asks "Also remove your settings?" No is the default, so your settings stay. Uninstall does not remove replays or the game.

It is free software under the GNU GPL v3. Not associated with or endorsed by Wargaming. World of Tanks is a trademark of Wargaming.

Support gStone: https://ko-fi.com/fletchgstoneapps

## Run from source

```bat
py -3 wot_replay_player.py
```

## Self-test

```bat
py -3 wot_replay_player.py --self-test
```

The self-test does not launch the game. It moves one temporary copy with a stand-in for the Recycle Bin.

## Building the installer

On Windows, install Inno Setup 6, then from the project folder:

```bat
build\build-windows.bat
```

That writes `dist\gStone-WoT-Replay-Player-2.0.2-Setup.exe`. It does not need administrator rights to run.

## Licence

GNU GPL v3. See `../LICENSE`.

Noto Sans is under the SIL Open Font License 1.1. See `fonts/OFL.txt`.
