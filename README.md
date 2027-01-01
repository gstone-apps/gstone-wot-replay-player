# gStone WoT Replay Player

<img src="docs/gstone.svg" alt="gStone logo" width="96">

World of Tanks Replay Viewer/Player.\
For Linux and Windows

More gStone apps: https://gstone-apps.github.io/

**Windows:** download [gStone-WoT-Replay-Player-2.0.2-Setup.exe](https://github.com/gstone-apps/gstone-wot-replay-player/releases/tag/v2.0.2) (version 2.0.2). The Windows source is in the [windows](windows/) folder.

![gStone WoT Replay Player](docs/montage.png)

## What it does

- Lists all replays in your replays folder
- Enter or double-click plays any replay
- Works with Steam/Proton and Lutris/Wine
- Browse finds your game and sets up Proton/Wine for you
- Can search your drives for replay folders
- Search box to find a replay fast
- Replays can be deleted (they go to the Trash)
- Text resizing with A− and A+
- Can add itself to your app menu

## Getting started

1. **Click Browse and pick your replays folder.** This is the quickest and easiest way.
2. The first run asks "Add gStone WoT Replay Player to your app menu?" Say Yes or No.
3. Double-click a replay to play it.

Settings has Add to menu and Remove from menu if you change your mind.

## Download and run the AppImage

1. Download the AppImage and move it to wherever you want it to run from.
2. Right-click it, open the Permissions tab and tick the execute option.
3. Double-click the AppImage to run it.

Or open a terminal in that folder and use:

```sh
chmod +x gStone-WoT-Replay-Player-1.9.3-x86_64.AppImage
```

## Performance note

The first time a replay loads and plays, it may seem very slow, especially with Wine. This seems to be a caching issue that we have no control over, and it improves as the game plays.

## Compatibility

- Runs on Ubuntu 22.04, Linux Mint 21, Debian 12, and newer releases of those families
- It needs glibc 2.35 and a libstdc++ that provides GLIBCXX 3.4.29. These are already included in the releases named above
- The game starts through Steam Proton, or through Wine when that is chosen in Settings
- If World of Tanks is already running, the program says so and leaves it alone

If the AppImage will not open, install these and try again:

```sh
sudo apt install fuse3 libegl1
```

## Run from source

Needs Python 3 and PySide6:

```sh
python3 source/wot_replay_player.py
```

`source/install.sh` copies the program for this user and adds the menu entry. It does not register `.wotreplay` files with the file manager.

## Support

If you feel this application has merit, please support us. It would be greatly appreciated.

[Support gStone on Ko-fi](https://ko-fi.com/fletchgstoneapps)

## Licence

- Free software under the GNU GPL v3. See LICENSE
- Noto Sans is under the SIL Open Font License 1.1. See source/fonts/OFL.txt
- The AppImage includes the xcb libraries, the keyboard libraries, libdbus, glib, libpcre, fontconfig, libEGL, and libGLdispatch built for Ubuntu 22.04. Their copyright notices are in build/libs/copyright/
- Not associated with or endorsed by Wargaming. World of Tanks is a trademark of Wargaming
- Made by Fletch. © Wayne Fletcher

**How these apps are built:** I design and test every app myself, with Cursor and Grok Bot helping write and review the code. Every release is checked by two separate systems, tested on clean machines before it goes up, and the full source code is open on GitHub for anyone to inspect.
