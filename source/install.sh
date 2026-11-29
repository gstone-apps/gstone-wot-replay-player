#!/bin/sh
# Per-user install. No root, and no .wotreplay file association.
set -eu
HERE=$(dirname "$(readlink -f "$0")")
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
TARGET="$DATA/gstone-wot-replay-player"
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor/scalable/apps"
mkdir -p "$TARGET/fonts" "$APPS" "$ICONS"
cp "$HERE/wot_replay_player.py" "$TARGET/wot_replay_player.py"
cp "$HERE/gstone.svg" "$TARGET/gstone.svg"
cp "$HERE/fonts/"*.ttf "$TARGET/fonts/"
cp "$HERE/fonts/OFL.txt" "$TARGET/fonts/OFL.txt"
cp "$HERE/gstone.svg" "$ICONS/gstone-wot-replay-player.svg"
PYTHON=$(command -v python3)
cat > "$APPS/gstone-wot-replay-player.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=gStone WoT Replay Player
Comment=Play World of Tanks replays
Exec=env PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM="xcb;wayland" "$PYTHON" "$TARGET/wot_replay_player.py"
Icon=gstone-wot-replay-player
Terminal=false
Categories=Game;
StartupNotify=true
StartupWMClass=gstone-wot-replay-player
X-AppImage-Version=1.6
EOF
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi
echo "Installed for this user: $APPS/gstone-wot-replay-player.desktop"
