#!/bin/sh
# Pack gStone WoT Replay Player into an AppImage.
# Python and Qt come from the previous AppImage. The xcb libraries and
# the keyboard libraries are then replaced with the Ubuntu 22.04 builds
# in build/libs, which do not need glibc newer than 2.35. Fallback copies
# of libdbus, glib, fontconfig, libEGL, and libGLdispatch are packed too,
# and AppRun uses each one only when the computer is missing that soname.
# libxkbcommon and libxkbcommon-x11 are the same 22.04 version, 1.4.0-1.
# libGL, libX11, libxcb, and freetype stay on the system.
set -eu
ROOT=$(dirname "$(dirname "$(readlink -f "$0")")")
if [ -z "${RUNTIME:-}" ]; then
    RUNTIME="$ROOT/appimages/1.9.2/gStone-WoT-Replay-Player-1.9.2-x86_64.AppImage"
fi
if [ -z "${TOOL:-}" ]; then
    TOOL="$(dirname "$ROOT")/Sticky Notes/gstone-1.35-build/build/appimagetool-x86_64.AppImage"
fi
if [ ! -f "$RUNTIME" ] || [ ! -f "$TOOL" ]; then
    echo "Set RUNTIME to a Python/Qt AppImage and TOOL to appimagetool." >&2
    exit 1
fi

check_sha256() {
    file=$1
    want=$2
    got=$(sha256sum "$file" | awk '{print $1}')
    if [ "$got" != "$want" ]; then
        echo "SHA256 mismatch: $file" >&2
        echo "expected $want" >&2
        echo "got      $got" >&2
        exit 1
    fi
}

check_sha256 "$TOOL" e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03
check_sha256 "$ROOT/build/libs/libxcb-cursor.so.0.0.0" 729297e66519bdb0df3ac8d5a2950e2e09b1e8d0b9eeea33250fce57a27aafa3
check_sha256 "$ROOT/build/libs/libxcb-icccm.so.4.0.0" bba23d0d7e19f602113032e351035aa7968514fc85a9f30b152c363f153ccb6a
check_sha256 "$ROOT/build/libs/libxcb-image.so.0.0.0" 2ae417d723f9ad4e68951fa7890c8b50b2a386bee16c4ad5491da24addd67f13
check_sha256 "$ROOT/build/libs/libxcb-keysyms.so.1.0.0" 46afa09b0cce49e33792b8527bc714cf23832c67eb2e436c372fcf5ff708be1d
check_sha256 "$ROOT/build/libs/libxcb-render-util.so.0.0.0" 2a6dd5e6d3062be2874691c93392765f1d9ef224e2097fc22bc73906070de7bb
check_sha256 "$ROOT/build/libs/libxcb-xinerama.so.0.0.0" 7b2ce534d1c2b211691bc4b9318f307cb127662ab24d584afa8a0442f08af3a1
check_sha256 "$ROOT/build/libs/libxcb-util.so.1.0.0" d05e3f95b9fdc2264c28f3df6aa735c2942e39d6a7184e42bc092fd637ea6c80
check_sha256 "$ROOT/build/libs/libxcb-xkb.so.1.0.0" 05db2c686a9d76722d4e2a433286b266ee39286e0eef87782431a10d2e16c5a1
check_sha256 "$ROOT/build/libs/libxcb-render.so.0.0.0" 116b70d1eef6cbad17bec65091b19fce427dc009a6213cee796935fa6a9ce520
check_sha256 "$ROOT/build/libs/libxcb-shape.so.0.0.0" db29fddf057f86d4561cd54c843efd34ec17af3471ca2ab32e8f3031aa3aad33
check_sha256 "$ROOT/build/libs/libxkbcommon.so.0.0.0" 26773f54626af26f5f26f0279a9748ea2445c1adcfef50a7d572c9b54575bd86
check_sha256 "$ROOT/build/libs/libxkbcommon-x11.so.0.0.0" 18144e8476746721512f4a23a2670fa4b3c0683715db0ed16f12e6bad39cc298
check_sha256 "$ROOT/build/libs/libdbus-1.so.3.19.13" 89bf888b54d086905d9e829d784046d3a3444520156fe9d3e33a81821f76480c
check_sha256 "$ROOT/build/libs/libglib-2.0.so.0.7200.4" 4ae79290c905fb0f3642ba3dd624551b9418136f2dcdfbd190827d02907d4a51
check_sha256 "$ROOT/build/libs/libgthread-2.0.so.0.7200.4" 4a4a092d24f2dfd676990817319f3199f9146bb05c442d48fa9b11de54eed541
check_sha256 "$ROOT/build/libs/libpcre.so.3.13.3" baae995e98223eee1afe6c640f21bdbba91b9c170584ce766418b59810d98a93
check_sha256 "$ROOT/build/libs/libfontconfig.so.1.12.0" 7d688909aab1c566b60832045fef012ea118ff7ee189df87608fbff999d3bd0d
check_sha256 "$ROOT/build/libs/libEGL.so.1.1.0" 69816a7062d7d624144472f5ef71f5b23732b9003df7472662920602e62805db
check_sha256 "$ROOT/build/libs/libGLdispatch.so.0.0.0" a4f2642498fba54d2f39e90ca3daa94340cdd52198473185a5285608ae318cb6

WORK=$(mktemp -d "${TMPDIR:-/tmp}/gstone-wot-pack.XXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
APPDIR=$WORK/AppDir
OUT=$ROOT/appimages/1.9.3
NAME=gStone-WoT-Replay-Player-1.9.3-x86_64.AppImage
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
    libxcb-util.so.1.0.0 \
    libxcb-xkb.so.1.0.0 \
    libxcb-render.so.0.0.0 \
    libxcb-shape.so.0.0.0 \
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
# These stay behind the host copies so a newer desktop keeps its own glib,
# fontconfig, EGL, GLdispatch, and dbus. A clean Ubuntu 22.04 with only xvfb
# still finds them when they are missing.
mkdir -p "$APPDIR/usr/lib/fallback"
for name in \
    libglib-2.0.so.0.7200.4 \
    libgthread-2.0.so.0.7200.4 \
    libpcre.so.3.13.3 \
    libfontconfig.so.1.12.0 \
    libEGL.so.1.1.0 \
    libGLdispatch.so.0.0.0 \
    libdbus-1.so.3.19.13
do
    cp "$ROOT/build/libs/$name" "$APPDIR/usr/lib/fallback/$name"
    chmod 755 "$APPDIR/usr/lib/fallback/$name"
    soname=$(readelf -d "$APPDIR/usr/lib/fallback/$name" | sed -n 's/.*Library soname: \[\([^]]*\)\].*/\1/p')
    if [ -z "$soname" ]; then
        echo "No soname in $name" >&2
        exit 1
    fi
    ln -sfn "$name" "$APPDIR/usr/lib/fallback/$soname"
done
chmod a+rX "$APPDIR/usr/lib/"* "$APPDIR/usr/lib/fallback/"*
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
fallback = lib / "fallback"
glibc_re = re.compile(r"GLIBC_([0-9]+(?:\.[0-9]+)*)")
soname_re = re.compile(r"Library soname: \[([^\]]+)\]")
names = (
    "libxcb-cursor.so.0.0.0",
    "libxcb-icccm.so.4.0.0",
    "libxcb-image.so.0.0.0",
    "libxcb-keysyms.so.1.0.0",
    "libxcb-render-util.so.0.0.0",
    "libxcb-xinerama.so.0.0.0",
    "libxcb-util.so.1.0.0",
    "libxcb-xkb.so.1.0.0",
    "libxcb-render.so.0.0.0",
    "libxcb-shape.so.0.0.0",
    "libxkbcommon.so.0.0.0",
    "libxkbcommon-x11.so.0.0.0",
)
fallback_names = (
    "libglib-2.0.so.0.7200.4",
    "libgthread-2.0.so.0.7200.4",
    "libpcre.so.3.13.3",
    "libfontconfig.so.1.12.0",
    "libEGL.so.1.1.0",
    "libGLdispatch.so.0.0.0",
    "libdbus-1.so.3.19.13",
)
host = (
    "libGL.so.1",
    "libX11.so.6",
    "libxcb.so.1",
    "libfreetype.so.6",
)

def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))

for name in host:
    if (lib / name).exists() or (fallback / name).exists():
        raise SystemExit(f"host library was bundled: {name}")
if (lib / "libdbus-1.so.3").exists() or (lib / "libdbus-1.so.3.19.13").exists():
    raise SystemExit("libdbus must stay in fallback so the host copy can win")

def check_lib(folder: Path, name: str) -> None:
    path = folder / name
    if not path.is_file():
        raise SystemExit(f"missing {name}")
    dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True)
    if "RELR" in dynamic:
        raise SystemExit(f"{name} uses RELR relocations")
    found = soname_re.search(dynamic)
    if not found:
        raise SystemExit(f"{name} has no soname")
    link = folder / found.group(1)
    if not link.is_symlink() or os.readlink(link) != name:
        raise SystemExit(f"soname link for {name} is {link}")
    symbols = subprocess.check_output(["objdump", "-T", str(path)], text=True)
    versions = glibc_re.findall(symbols)
    if not versions or version_key(max(versions, key=version_key)) > version_key("2.35"):
        raise SystemExit(f"{name} needs glibc newer than 2.35")

for name in names:
    check_lib(lib, name)
for name in fallback_names:
    check_lib(fallback, name)
checks = {
    lib: {
        "libxcb-cursor.so.0.0.0": "xcb_cursor_load_cursor",
        "libxkbcommon.so.0.0.0": "xkb_context_new",
        "libxkbcommon-x11.so.0.0.0": "xkb_x11_keymap_new_from_device",
        "libxcb-xkb.so.1.0.0": "xcb_xkb_select_events",
        "libxcb-util.so.1.0.0": "xcb_aux_sync",
        "libxcb-render.so.0.0.0": "xcb_render_query_pict_formats",
        "libxcb-shape.so.0.0.0": "xcb_shape_query_version",
    },
    fallback: {
        "libglib-2.0.so.0.7200.4": "g_malloc",
        "libpcre.so.3.13.3": "pcre_compile",
        "libfontconfig.so.1.12.0": "FcInit",
        "libEGL.so.1.1.0": "eglGetDisplay",
        "libGLdispatch.so.0.0.0": "__glDispatchInit",
        "libdbus-1.so.3.19.13": "dbus_bus_get",
    },
}
for folder, items in checks.items():
    for name, symbol in items.items():
        symbols = subprocess.check_output(["objdump", "-T", str(folder / name)], text=True)
        if symbol not in symbols:
            raise SystemExit(f"{name} is missing {symbol}")
env = os.environ.copy()
env["LD_LIBRARY_PATH"] = str(lib)
ldd = subprocess.check_output(["ldd", str(lib / "libxkbcommon-x11.so.0")], text=True, env=env)
for soname in ("libxkbcommon.so.0 =>", "libxcb-xkb.so.1 =>"):
    line = next((row.strip() for row in ldd.splitlines() if soname in row), "")
    if str(lib) not in line:
        raise SystemExit(f"{soname} is not the bundled copy:\n{ldd}")
core = next((row for row in ldd.splitlines() if "libxcb.so.1 =>" in row), "")
if str(lib) in core:
    raise SystemExit(f"libxcb was bundled:\n{ldd}")
image_ldd = subprocess.check_output(["ldd", str(lib / "libxcb-image.so.0")], text=True, env=env)
for soname in ("libxcb-util.so.1 =>",):
    line = next((row.strip() for row in image_ldd.splitlines() if soname in row), "")
    if str(lib) not in line:
        raise SystemExit(f"{soname} is not the bundled copy:\n{image_ldd}")
render_ldd = subprocess.check_output(["ldd", str(lib / "libxcb-render-util.so.0")], text=True, env=env)
for soname in ("libxcb-render.so.0 =>",):
    line = next((row.strip() for row in render_ldd.splitlines() if soname in row), "")
    if str(lib) not in line:
        raise SystemExit(f"{soname} is not the bundled copy:\n{render_ldd}")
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
