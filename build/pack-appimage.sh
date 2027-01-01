#!/bin/sh
# Pack gStone WoT Replay Player into an AppImage.
# Python and Qt come from the previous AppImage. The six xcb libraries and
# the keyboard libraries are then replaced with the Ubuntu 22.04 builds in
# build/libs, which do not need glibc newer than 2.35.
# libxkbcommon and libxkbcommon-x11 are the same 22.04 version, 1.4.0-1.
set -eu
ROOT=$(dirname "$(dirname "$(readlink -f "$0")")")
if [ -z "${RUNTIME:-}" ]; then
    RUNTIME="$ROOT/appimages/1.9.1/gStone-WoT-Replay-Player-1.9.1-x86_64.AppImage"
fi
if [ -z "${TOOL:-}" ]; then
    TOOL="$(dirname "$ROOT")/Sticky Notes/gstone-1.35-build/build/appimagetool-x86_64.AppImage"
fi
if [ ! -f "$RUNTIME" ] || [ ! -f "$TOOL" ]; then
    echo "Set RUNTIME to a Python/Qt AppImage and TOOL to appimagetool." >&2
    exit 1
fi
WORK=$(mktemp -d "${TMPDIR:-/tmp}/gstone-wot-pack.XXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
APPDIR=$WORK/AppDir
OUT=$ROOT/appimages/1.9.2
NAME=gStone-WoT-Replay-Player-1.9.2-x86_64.AppImage
UPDATE="gh-releases-zsync|gstone-apps|gstone-wot-replay-player|latest|gStone-WoT-Replay-Player-*-x86_64.AppImage.zsync"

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
for name in \
    libxcb-cursor.so.0.0.0 \
    libxcb-icccm.so.4.0.0 \
    libxcb-image.so.0.0.0 \
    libxcb-keysyms.so.1.0.0 \
    libxcb-render-util.so.0.0.0 \
    libxcb-xinerama.so.0.0.0 \
    libxcb-xkb.so.1.0.0 \
    libxkbcommon.so.0.0.0 \
    libxkbcommon-x11.so.0.0.0
do
    cp "$ROOT/build/libs/$name" "$APPDIR/usr/lib/$name"
    chmod 755 "$APPDIR/usr/lib/$name"
    soname=$(readelf -d "$APPDIR/usr/lib/$name" | sed -n 's/.*Library soname: \[\([^]]*\)\].*/\1/p')
    if [ -z "$soname" ]; then
        echo "No soname in $name" >&2
        exit 1
    fi
    ln -sfn "$name" "$APPDIR/usr/lib/$soname"
done
chmod a+rX "$APPDIR/usr/lib/"*
cp "$ROOT/build/libs/NOTICE.txt" "$APPDIR/opt/app/licenses/xcb-NOTICE.txt"
cp "$ROOT/build/libs/copyright/"* "$APPDIR/opt/app/licenses/"
printf '%s\n' '2027.01.01' > "$APPDIR/opt/app/build_date.txt"

python3 - "$APPDIR/usr/lib" <<'PY'
import os
import re
import subprocess
import sys
from pathlib import Path

lib = Path(sys.argv[1])
glibc_re = re.compile(r"GLIBC_([0-9]+(?:\.[0-9]+)*)")
soname_re = re.compile(r"Library soname: \[([^\]]+)\]")
names = (
    "libxcb-cursor.so.0.0.0",
    "libxcb-icccm.so.4.0.0",
    "libxcb-image.so.0.0.0",
    "libxcb-keysyms.so.1.0.0",
    "libxcb-render-util.so.0.0.0",
    "libxcb-xinerama.so.0.0.0",
    "libxcb-xkb.so.1.0.0",
    "libxkbcommon.so.0.0.0",
    "libxkbcommon-x11.so.0.0.0",
)

def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))

for name in names:
    path = lib / name
    if not path.is_file():
        raise SystemExit(f"missing {name}")
    dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True)
    if "RELR" in dynamic:
        raise SystemExit(f"{name} uses RELR relocations")
    found = soname_re.search(dynamic)
    if not found:
        raise SystemExit(f"{name} has no soname")
    link = lib / found.group(1)
    if not link.is_symlink() or os.readlink(link) != name:
        raise SystemExit(f"soname link for {name} is {link}")
    symbols = subprocess.check_output(["objdump", "-T", str(path)], text=True)
    versions = glibc_re.findall(symbols)
    if not versions or version_key(max(versions, key=version_key)) > version_key("2.35"):
        raise SystemExit(f"{name} needs glibc newer than 2.35")
checks = {
    "libxcb-cursor.so.0.0.0": "xcb_cursor_load_cursor",
    "libxkbcommon.so.0.0.0": "xkb_context_new",
    "libxkbcommon-x11.so.0.0.0": "xkb_x11_keymap_new_from_device",
    "libxcb-xkb.so.1.0.0": "xcb_xkb_select_events",
}
for name, symbol in checks.items():
    symbols = subprocess.check_output(["objdump", "-T", str(lib / name)], text=True)
    if symbol not in symbols:
        raise SystemExit(f"{name} is missing {symbol}")
env = os.environ.copy()
env["LD_LIBRARY_PATH"] = str(lib)
ldd = subprocess.check_output(["ldd", str(lib / "libxkbcommon-x11.so.0")], text=True, env=env)
for soname in ("libxkbcommon.so.0 =>", "libxcb-xkb.so.1 =>"):
    line = next((row.strip() for row in ldd.splitlines() if soname in row), "")
    if str(lib) not in line:
        raise SystemExit(f"{soname} is not the bundled copy:\n{ldd}")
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
# Pack in the temporary folder so appimagetool can write the zsync beside the AppImage.
ARCH=x86_64 "$TOOL" -n -u "$UPDATE" "$APPDIR" "$WORK/$NAME"
mv "$WORK/$NAME" "$WORK/$NAME.zsync" "$OUT/"
(
    cd "$OUT"
    sha256sum "$NAME" "$NAME.zsync" > SHA256SUMS
)
echo "Packed $OUT/$NAME"
