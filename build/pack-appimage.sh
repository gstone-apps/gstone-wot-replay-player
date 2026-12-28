#!/bin/sh
# Pack gStone WoT Replay Player into an AppImage.
# Python and Qt come from the gStone Sticky Notes AppImage. The notes program
# is not copied in. The six xcb libraries are then replaced with the Ubuntu
# 22.04 builds in build/libs, which do not need glibc newer than 2.35.
set -eu
ROOT=$(dirname "$(dirname "$(readlink -f "$0")")")
if [ -z "${RUNTIME:-}" ]; then
    RUNTIME="$(dirname "$ROOT")/gstone-batch9/appimages/1.34.4/gStone-1.34.4-x86_64.AppImage"
fi
if [ -z "${TOOL:-}" ]; then
    TOOL="$(dirname "$ROOT")/gstone-batch9/build/appimagetool-x86_64.AppImage"
fi
if [ ! -f "$RUNTIME" ] || [ ! -f "$TOOL" ]; then
    echo "Set RUNTIME to the gStone Sticky Notes AppImage and TOOL to appimagetool." >&2
    exit 1
fi
WORK=$(mktemp -d "${TMPDIR:-/tmp}/gstone-wot-pack.XXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
APPDIR=$WORK/AppDir
OUT=$ROOT/appimages/1.9.1
NAME=gStone-WoT-Replay-Player-1.9.1-x86_64.AppImage

mkdir -p "$OUT"
cd "$WORK"
"$RUNTIME" --appimage-extract >/dev/null
mv squashfs-root "$APPDIR"

rm -rf "$APPDIR/opt/app"
mkdir -p "$APPDIR/opt/app/fonts" "$APPDIR/opt/app/licenses"
cp "$ROOT/source/wot_replay_player.py" "$APPDIR/opt/app/wot_replay_player.py"
cp "$ROOT/source/gstone.svg" "$APPDIR/opt/app/gstone.svg"
cp "$ROOT/source/fonts/"*.ttf "$APPDIR/opt/app/fonts/"
cp "$ROOT/source/fonts/OFL.txt" "$APPDIR/opt/app/fonts/OFL.txt"
cp "$ROOT/LICENSE" "$APPDIR/opt/app/LICENSE"
cp "$ROOT/README.md" "$APPDIR/opt/app/README.md"
cp "$ROOT/source/gstone-wot-replay-player.desktop" "$APPDIR/opt/app/gstone-wot-replay-player.desktop"
cp "$ROOT/source/install.sh" "$APPDIR/opt/app/install.sh"
cp "$ROOT/build/libs/"*.so.* "$APPDIR/usr/lib/"
cp "$ROOT/build/libs/NOTICE.txt" "$APPDIR/opt/app/licenses/xcb-NOTICE.txt"
cp "$ROOT/build/libs/copyright/"* "$APPDIR/opt/app/licenses/"
printf '%s\n' '2026.12.03' > "$APPDIR/opt/app/build_date.txt"

python3 - "$APPDIR/usr/lib" <<'PY'
import re
import sys
from pathlib import Path

lib = Path(sys.argv[1])
glibc_re = re.compile(r"GLIBC_([0-9]+(?:\.[0-9]+)*)")
names = (
    "libxcb-cursor.so.0.0.0",
    "libxcb-icccm.so.4.0.0",
    "libxcb-image.so.0.0.0",
    "libxcb-keysyms.so.1.0.0",
    "libxcb-render-util.so.0.0.0",
    "libxcb-xinerama.so.0.0.0",
)
import subprocess

def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))

for name in names:
    path = lib / name
    if not path.is_file():
        raise SystemExit(f"missing {name}")
    dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True)
    if "RELR" in dynamic:
        raise SystemExit(f"{name} uses RELR relocations")
    symbols = subprocess.check_output(["objdump", "-T", str(path)], text=True)
    versions = glibc_re.findall(symbols)
    if not versions or version_key(max(versions, key=version_key)) > version_key("2.35"):
        raise SystemExit(f"{name} needs glibc newer than 2.35")
if "xcb_cursor_load_cursor" not in subprocess.check_output(
    ["objdump", "-T", str(lib / "libxcb-cursor.so.0.0.0")], text=True
):
    raise SystemExit("libxcb-cursor is missing xcb_cursor_load_cursor")
PY

cp "$ROOT/source/gstone.svg" "$APPDIR/gstone-wot-replay-player.svg"
rsvg-convert -w 256 -h 256 "$ROOT/source/gstone.svg" -o "$APPDIR/gstone-wot-replay-player.png"
rm -f "$APPDIR/gstone.svg" "$APPDIR/gstone.png" "$APPDIR/gstone.desktop"
rm -f "$APPDIR/usr/share/applications/gstone.desktop"
rm -f "$APPDIR/usr/share/metainfo/gstone.appdata.xml"
rm -f "$APPDIR/usr/share/icons/hicolor/scalable/apps/gstone.svg"
rm -f "$APPDIR/usr/share/icons/hicolor/256x256/apps/gstone.png"

mkdir -p "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
    "$APPDIR/usr/share/metainfo"
cp "$APPDIR/gstone-wot-replay-player.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/gstone-wot-replay-player.svg"
cp "$APPDIR/gstone-wot-replay-player.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/gstone-wot-replay-player.png"
cp "$ROOT/build/gstone-wot-replay-player.desktop" "$APPDIR/gstone-wot-replay-player.desktop"
cp "$ROOT/build/gstone-wot-replay-player.desktop" "$APPDIR/usr/share/applications/gstone-wot-replay-player.desktop"
cp "$ROOT/build/gstone-wot-replay-player.appdata.xml" "$APPDIR/usr/share/metainfo/gstone-wot-replay-player.appdata.xml"
cp "$ROOT/build/AppRun" "$APPDIR/AppRun"
chmod 755 "$APPDIR/AppRun" "$APPDIR/opt/app/wot_replay_player.py"

chmod -R a+rX "$APPDIR"
cd "$OUT"
ARCH=x86_64 "$TOOL" -n "$APPDIR" "$NAME"
sha256sum "$NAME" > SHA256SUMS
echo "Packed $OUT/$NAME"
