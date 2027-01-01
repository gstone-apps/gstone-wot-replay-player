#!/usr/bin/env python3
# gStone WoT Replay Player
# Copyright (C) 2026 Wayne Fletcher
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""List World of Tanks replays and play one. Linux only. No network calls."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontInfo, QFontMetrics, QIcon, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QProxyStyle,
    QRadioButton,
    QStatusBar,
    QStyledItemDelegate,
    QStyle,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

APP_VERSION = "1.9.3"
APP_ID = "gstone-wot-replay-player"
APP_TITLE = "gStone WoT Replay Player"
MENU_QUESTION = "Add gStone WoT Replay Player to your app menu?"
MENU_DIALOG_TITLE = "Add to the app menu"
MENU_ADD = "Add to menu"
MENU_REMOVE = "Remove from menu"
APP_ID_STEAM = "1407200"
SUPPORT_URL = "https://ko-fi.com/fletchgstoneapps"
FONT_MIN = 6
FONT_MAX = 28
DASH = "—"
PAPER = "#F7F6F2"
NOTE_BG = "#ECEAE4"
FG = "#1C1915"
MUTED = "#5C5848"
ACCENT = "#D6E9E6"
ACCENT_DARK = "#A9CFCA"
ON_ACCENT = "#1C1915"
GLOW = "#5FA8A0"

ABOUT_CREDIT = "Built by Wayne Fletcher (gStone)."
ABOUT_COPYRIGHT = "Copyright (c) 2026 Wayne Fletcher"
ABOUT_LICENCE = "Free and open source under the GNU GPL v3 or later."
ABOUT_USES = (
    "Uses Qt for Python (LGPL). Text follows the desktop font. "
    "Noto Sans is included (SIL Open Font Licence)."
)
ABOUT_DISCLAIMER = (
    "Not associated with or endorsed by Wargaming. "
    "World of Tanks is a trademark of Wargaming."
)

HELP_INTRO = (
    "These keys belong to World of Tanks. This app does not control playback."
)
HELP_SOURCE = "Replay keys from the Wargaming game manual (2013)."
HELP_NOTE = (
    "If you have changed these keys in World of Tanks' Controls settings, "
    "use your own keys instead."
)
STARTING_TEXT = (
    "Starting World of Tanks... this can take a minute or two "
    "(first Wine run takes longer)"
)
LAUNCH_WAIT_SECONDS = 180
WINE_PREFIX_HINT = "Wine prefix: the folder that holds drive_c (usually ~/.wine)"
WINE_RUNNER_HINT = "Wine runner: the wine program, usually just 'wine'"
HELP_KEYS = (
    ("Right arrow", "Fast forward 20 seconds"),
    ("Left arrow", "Rewind 20 seconds"),
    ("Up arrow", "Increase replay speed"),
    ("Down arrow", "Decrease replay speed"),
    ("Home", "Jump to the beginning"),
    ("End", "Jump to the end"),
    ("Shift", "Double the rewind or fast-forward step"),
    ("Space", "Pause or continue"),
    ("Left mouse button", "Switch between free camera and fixed camera"),
    ("Esc", "Back to the game menu"),
)

XCB_SONAMES = (
    "libxcb-cursor.so.0",
    "libxcb-icccm.so.4",
    "libxcb-image.so.0",
    "libxcb-keysyms.so.1",
    "libxcb-render-util.so.0",
    "libxcb-xinerama.so.0",
)


def host_process_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for host programs such as gio, Steam, and Wine."""
    env = dict(os.environ if base is None else base)
    appdir = env.get("APPDIR") or os.environ.get("APPDIR")
    if not appdir:
        return env
    lib = str(Path(appdir) / "usr" / "lib")
    fallback = str(Path(appdir) / "usr" / "lib" / "fallback")
    run_fallback = (
        env.get("GSTONE_WOT_FALLBACK_DIR")
        or os.environ.get("GSTONE_WOT_FALLBACK_DIR")
        or ""
    )
    skip = {lib, fallback}
    if run_fallback:
        skip.add(run_fallback)
    parts = [
        part
        for part in env.get("LD_LIBRARY_PATH", "").split(":")
        if part and part not in skip
    ]
    if parts:
        env["LD_LIBRARY_PATH"] = ":".join(parts)
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env

REGION_ORDER = {"eu": 0, "na": 1, "asia": 2, "ru": 3, "cn": 4}
WALK_PRUNE = {
    ".cache",
    ".git",
    ".npm",
    ".cargo",
    ".rustup",
    "__pycache__",
    "compatdata",
    "depotcache",
    "downloading",
    "lost+found",
    "node_modules",
    "shadercache",
    "site-packages",
    "snap",
}
SEARCH_PRUNE = WALK_PRUNE | {
    ".config",
    ".mozilla",
    ".snapshots",
    ".thunderbird",
    ".Trash",
    ".Trash-1000",
    "SteamLinuxRuntime_sniper",
    "SteamLinuxRuntime_soldier",
    "Trash",
    "dev",
    "proc",
    "sys",
    "timeshift",
}
DISK_FS = {
    "btrfs",
    "exfat",
    "ext2",
    "ext3",
    "ext4",
    "f2fs",
    "fuseblk",
    "ntfs",
    "ntfs3",
    "udf",
    "vfat",
    "xfs",
}
_NAME = re.compile(r"^(?P<date>\d{8})_(?P<time>\d{4})_(?P<nation>[A-Za-z0-9]+)-(?P<body>.+)$")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_VDF_PATH = re.compile(r'"path"\s+"((?:\\.|[^"\\])*)"')


@dataclass
class Replay:
    path: Path
    when: datetime | None
    when_text: str
    map_name: str
    tank: str
    filename: str
    mtime: float

    @property
    def haystack(self) -> str:
        return " ".join((self.when_text, self.map_name, self.tank, self.filename)).casefold()

    def sort_stamp(self) -> float:
        if self.when is not None:
            return self.when.timestamp()
        return self.mtime


@dataclass(frozen=True)
class Install:
    game_dir: Path
    replays_dir: Path
    kind: str
    steam_root: Path | None
    wine_prefix: Path | None


@dataclass
class LaunchPlan:
    cmd: list[str]
    cwd: str
    env: dict[str, str]
    error: str
    needs_steam: bool
    steam_cmd: list[str]


def source_dir() -> Path:
    return Path(__file__).resolve().parent


def prefer_x11_platform() -> None:
    """Leave an offscreen self-test alone. Otherwise ask for XWayland, then Wayland."""
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")


# The desktop font, copied before this program changes QApplication.font().
_SYSTEM_FONT: QFont | None = None


def remember_system_font(font: QFont) -> None:
    global _SYSTEM_FONT
    _SYSTEM_FONT = QFont(font)


def font_point_size(font: QFont) -> int:
    """Point size of a font. Pixel-sized desktop fonts are converted at the screen dpi."""
    size = font.pointSizeF()
    if size > 0:
        return int(round(size))
    pixels = font.pixelSize()
    if pixels > 0:
        dpi = 96.0
        screen = QApplication.primaryScreen()
        if screen is not None and screen.logicalDotsPerInch() > 0:
            dpi = float(screen.logicalDotsPerInch())
        return int(round(pixels * 72.0 / dpi))
    return 0


def system_point_size() -> int:
    font = _SYSTEM_FONT if _SYSTEM_FONT is not None else QFont()
    size = font_point_size(font)
    if size <= 0:
        size = 10
    return max(FONT_MIN, min(FONT_MAX, size))


def clamp_font(value: object) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return system_point_size()
    return max(FONT_MIN, min(FONT_MAX, number))


def app_font(point_size: int) -> QFont:
    """Desktop font family at one size, used for every label, list, and button."""
    font = QFont(_SYSTEM_FONT) if _SYSTEM_FONT is not None else QFont()
    font.setBold(False)
    font.setItalic(False)
    font.setWeight(QFont.Weight.Normal)
    font.setPointSize(clamp_font(point_size))
    return font


def active_point_size() -> int:
    app = QApplication.instance()
    if isinstance(app, QApplication):
        size = font_point_size(app.font())
        if size > 0:
            return clamp_font(size)
    return system_point_size()


def load_fonts() -> bool:
    fonts = source_dir() / "fonts"
    loaded = False
    if fonts.is_dir():
        for path in sorted(fonts.glob("*.ttf")):
            if QFontDatabase.addApplicationFont(str(path)) >= 0:
                loaded = True
    return loaded


def icon_path() -> Path:
    return source_dir() / "gstone.svg"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    root = Path(base) if base else Path.home() / ".config"
    return root / APP_ID


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME", "").strip()
    root = Path(base) if base else Path.home() / ".cache"
    folder = root / APP_ID
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def parse_replay_name(filename: str) -> tuple[datetime, str, str] | None:
    """Return when, tank, map from YYYYMMDD_HHMM_<nation>-<tank>_<mapid>_<mapname>."""
    stem = filename
    if stem.casefold().endswith(".wotreplay"):
        stem = stem[: -len(".wotreplay")]
    match = _NAME.match(stem)
    if match is None:
        return None
    try:
        when = datetime.strptime(match.group("date") + match.group("time"), "%Y%m%d%H%M")
    except ValueError:
        return None
    parts = match.group("body").split("_")
    map_at = None
    for index, part in enumerate(parts[:-1]):
        if part.isdigit() and index >= 1:
            map_at = index
    if map_at is None:
        return None
    tank = "_".join(parts[:map_at])
    map_name = "_".join(parts[map_at + 1 :]).replace("_", " ")
    if not tank or not map_name:
        return None
    return when, tank, map_name


def load_replays(folder: Path) -> list[Replay]:
    if not folder.is_dir():
        return []
    found: list[Replay] = []
    try:
        names = list(folder.iterdir())
    except OSError:
        return []
    for path in names:
        if not path.is_file() or path.suffix.casefold() != ".wotreplay":
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        parsed = parse_replay_name(path.name)
        if parsed is None:
            when = None
            tank = DASH
            map_name = DASH
            when_text = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        else:
            when, tank, map_name = parsed
            when_text = when.strftime("%Y-%m-%d %H:%M")
        found.append(
            Replay(
                path=path,
                when=when,
                when_text=when_text,
                map_name=map_name,
                tank=tank,
                filename=path.name,
                mtime=mtime,
            )
        )
    found.sort(key=lambda replay: replay.sort_stamp(), reverse=True)
    return found


def filter_replays(replays: list[Replay], text: str) -> list[Replay]:
    needle = text.casefold().strip()
    if not needle:
        return list(replays)
    return [replay for replay in replays if needle in replay.haystack]


def vdf_paths(text: str) -> list[str]:
    return [match.group(1).replace("\\\\", "\\") for match in _VDF_PATH.finditer(text)]


def steam_root_candidates(home: Path) -> list[Path]:
    return [
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".steam/root",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / ".var/app/com.valvesoftware.Steam/data/Steam",
    ]


def _under(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
    except ValueError:
        return False
    return child != parent


def library_paths(steam_root: Path) -> list[Path]:
    paths = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    if not vdf.is_file():
        return paths
    try:
        text = vdf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return paths
    for raw in vdf_paths(text):
        path = Path(raw)
        if path not in paths:
            paths.append(path)
    return paths


def installs_from_wot_tree(tree: Path, steam_root: Path | None) -> list[Install]:
    if not tree.is_dir():
        return []
    dirs: list[Path] = []
    if (tree / "WorldOfTanks.exe").is_file():
        dirs.append(tree)
    try:
        children = list(tree.iterdir())
    except OSError:
        children = []
    for child in children:
        if child.is_dir() and (child / "WorldOfTanks.exe").is_file():
            dirs.append(child)
    found = [make_install(game, "steam", steam_root, None) for game in dirs]
    found.sort(key=lambda inst: (REGION_ORDER.get(inst.game_dir.name.casefold(), 50), inst.game_dir.name.casefold()))
    return found


def make_install(
    game_dir: Path,
    kind: str,
    steam_root: Path | None,
    wine_prefix: Path | None,
) -> Install:
    return Install(
        game_dir=game_dir,
        replays_dir=game_dir / "replays",
        kind=kind,
        steam_root=steam_root,
        wine_prefix=wine_prefix,
    )


def find_exe_dirs(root: Path, max_depth: int) -> list[Path]:
    if not root.is_dir():
        return []
    try:
        root_resolved = root.resolve()
    except OSError:
        return []
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=lambda _err: None):
        try:
            depth = len(Path(dirpath).resolve().relative_to(root_resolved).parts)
        except (OSError, ValueError):
            dirnames[:] = []
            continue
        if depth >= max_depth:
            dirnames[:] = []
        else:
            dirnames[:] = [name for name in dirnames if name not in WALK_PRUNE]
        if "WorldOfTanks.exe" in filenames:
            found.append(Path(dirpath))
    return found


def prefixes_under(home: Path) -> list[Path]:
    found: list[Path] = []

    def add(path: Path) -> None:
        if not (path / "drive_c").is_dir():
            return
        try:
            resolved = path.resolve()
        except OSError:
            return
        if resolved not in found:
            found.append(resolved)

    games = home / "Games"
    if games.is_dir():
        try:
            children = list(games.iterdir())
        except OSError:
            children = []
        for child in children:
            if child.is_dir():
                add(child)
    try:
        for child in home.iterdir():
            if child.is_dir() and child.name.startswith(".wine"):
                add(child)
    except OSError:
        pass
    lutris = home / ".local/share/lutris"
    if lutris.is_dir():
        try:
            lutris_resolved = lutris.resolve()
        except OSError:
            lutris_resolved = lutris
        for dirpath, dirnames, _names in os.walk(lutris, followlinks=False, onerror=lambda _err: None):
            try:
                depth = len(Path(dirpath).resolve().relative_to(lutris_resolved).parts)
            except (OSError, ValueError):
                dirnames[:] = []
                continue
            if depth > 3:
                dirnames[:] = []
                continue
            if "drive_c" in dirnames:
                add(Path(dirpath))
    return found


def discover_installs(home: Path, extra_trees: list[Path] | None = None) -> list[Install]:
    found: list[Install] = []
    seen: set[Path] = set()

    def add(inst: Install) -> None:
        try:
            key = inst.game_dir.resolve()
        except OSError:
            key = inst.game_dir
        if key in seen:
            return
        seen.add(key)
        found.append(inst)

    for steam_root in steam_root_candidates(home):
        if not steam_root.exists():
            continue
        for library in library_paths(steam_root):
            tree = library / "steamapps" / "common" / "World of Tanks"
            for inst in installs_from_wot_tree(tree, steam_root):
                add(inst)
    for tree in extra_trees or []:
        root = next((path for path in steam_root_candidates(home) if path.is_dir()), None)
        for inst in installs_from_wot_tree(tree, root):
            add(inst)
    for prefix in prefixes_under(home):
        for game in find_exe_dirs(prefix / "drive_c", 6):
            add(make_install(game, "wine", None, prefix))
    found.sort(
        key=lambda inst: (
            0 if inst.kind == "steam" else 1,
            REGION_ORDER.get(inst.game_dir.name.casefold(), 50),
            str(inst.game_dir).casefold(),
        )
    )
    return found


def discover_installs_for_user() -> list[Install]:
    return discover_installs(Path.home())


def replay_count(folder: Path) -> int | None:
    if not folder.is_dir():
        return None
    try:
        return sum(1 for path in folder.iterdir() if path.is_file() and path.suffix.casefold() == ".wotreplay")
    except OSError:
        return None


def install_label(inst: Install) -> str:
    name = inst.game_dir.name
    if name.casefold() in REGION_ORDER or name.casefold() in {"ct", "ko"}:
        title = name.upper()
    elif inst.kind == "wine":
        title = "Wine"
    else:
        title = "Game"
    count = replay_count(inst.replays_dir)
    if count is None:
        tail = "replays folder not created yet"
    elif count == 1:
        tail = "1 replay"
    else:
        tail = f"{count} replays"
    return f"{title} — {tail} — {display_path(inst.game_dir)}"


def game_dir_near(folder: Path) -> Path | None:
    if (folder / "WorldOfTanks.exe").is_file():
        return folder
    parent = folder.parent
    if (parent / "WorldOfTanks.exe").is_file():
        return parent
    return None


def interpret_picked_folder(folder: Path) -> tuple[Path, Path]:
    """Return game dir, replays dir. Game dir may still need the exe check."""
    if (folder / "WorldOfTanks.exe").is_file():
        return folder, folder / "replays"
    near = game_dir_near(folder)
    if near is not None:
        return near, folder
    return Path(), folder


def search_roots_from_mounts(home: Path, mounts_text: str) -> list[Path]:
    roots = [home]
    seen = [home.resolve()] if home.exists() else [home]
    skip_exact = {"/", "/boot", "/efi", "/boot/efi", "/home", "/usr", "/var", "/opt"}
    for line in mounts_text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mount = Path(parts[1].replace("\\040", " ").replace("\\011", "\t"))
        fstype = parts[2]
        if fstype not in DISK_FS and not fstype.startswith("fuse."):
            continue
        text = str(mount)
        if text in skip_exact or text.startswith(("/proc", "/sys", "/dev", "/run", "/tmp", "/snap", "/var/lib/docker")):
            continue
        if not mount.is_dir():
            continue
        try:
            resolved = mount.resolve()
        except OSError:
            continue
        if any(resolved == old or _under(resolved, old) or _under(old, resolved) for old in seen):
            continue
        roots.append(mount)
        seen.append(resolved)
    return roots


def search_roots() -> list[Path]:
    try:
        mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace")
    except OSError:
        mounts = ""
    return search_roots_from_mounts(Path.home(), mounts)


def find_replay_dirs(
    roots: list[Path],
    cancel=None,
    on_progress=None,
) -> tuple[list[tuple[Path, int]], bool]:
    counts: dict[str, int] = {}
    seen: list[Path] = []
    cancelled = False
    for root in roots:
        try:
            resolved = root.resolve()
        except OSError:
            continue
        if any(resolved == old or _under(resolved, old) for old in seen):
            continue
        seen.append(resolved)
        if not resolved.is_dir():
            continue
        last = 0.0
        for dirpath, dirnames, filenames in os.walk(resolved, followlinks=False, onerror=lambda _err: None):
            if cancel is not None and cancel():
                cancelled = True
                break
            dirnames[:] = [name for name in dirnames if name not in SEARCH_PRUNE]
            now = time.monotonic()
            found_here = 0
            for name in filenames:
                if name.casefold().endswith(".wotreplay"):
                    found_here += 1
            if found_here:
                counts[dirpath] = found_here
            if on_progress is not None and (found_here or now - last >= 0.25):
                on_progress(dirpath, len(counts))
                last = now
        if cancelled:
            break
    items = [(Path(path), count) for path, count in counts.items()]
    items.sort(key=lambda item: (-item[1], str(item[0]).casefold()))
    return items, cancelled


def parse_extra_env(text: str) -> tuple[dict[str, str], str | None]:
    env: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        if "=" not in raw:
            return {}, f"Line {number} needs NAME=value."
        key, value = raw.split("=", 1)
        key = key.strip()
        if _ENV_NAME.fullmatch(key) is None:
            return {}, f"Line {number} is not an environment name."
        env[key] = value
    return env, None


def windows_replay(replay: Path, game_dir: Path) -> str:
    replay_text = str(replay.resolve())
    game_text = str(game_dir.resolve())
    prefix = game_text if game_text.endswith(os.sep) else game_text + os.sep
    if replay_text == game_text:
        return ""
    if replay_text.startswith(prefix):
        return replay_text[len(prefix) :].replace("/", "\\")
    return "Z:" + replay_text.replace("/", "\\")


def library_of(game_dir: Path) -> Path | None:
    parts = game_dir.resolve().parts
    if "steamapps" not in parts:
        return None
    return Path(*parts[: parts.index("steamapps")])


def proton_script(path: Path) -> Path | None:
    if path.is_file():
        return path
    script = path / "proton"
    if script.is_file():
        return script
    return None


def find_proton(steam_root: Path | None, game_dir: Path, chosen: str) -> Path | None:
    if chosen.strip():
        script = proton_script(Path(chosen.strip()))
        if script is not None:
            return script
    commons: list[Path] = []
    if steam_root is not None:
        commons.append(steam_root / "steamapps" / "common")
    library = library_of(game_dir)
    if library is not None:
        common = library / "steamapps" / "common"
        if common not in commons:
            commons.append(common)
    for common in commons:
        beta = common / "Proton 9.0 (Beta)" / "proton"
        if beta.is_file():
            return beta
    found: list[Path] = []
    for common in commons:
        if not common.is_dir():
            continue
        try:
            children = list(common.iterdir())
        except OSError:
            continue
        for child in children:
            if child.is_dir() and child.name.casefold().startswith("proton"):
                script = child / "proton"
                if script.is_file():
                    found.append(script)
    found.sort(key=lambda path: path.parent.name)
    return found[-1] if found else None


def find_sniper(steam_root: Path | None, game_dir: Path) -> Path | None:
    commons: list[Path] = []
    if steam_root is not None:
        commons.append(steam_root / "steamapps" / "common")
    library = library_of(game_dir)
    if library is not None:
        common = library / "steamapps" / "common"
        if common not in commons:
            commons.append(common)
    for common in commons:
        entry = common / "SteamLinuxRuntime_sniper" / "_v2-entry-point"
        if entry.is_file() and os.access(entry, os.X_OK):
            return entry
    return None


def compat_dir(game_dir: Path, steam_root: Path | None) -> Path | None:
    library = library_of(game_dir)
    candidates = []
    if library is not None:
        candidates.append(library / "steamapps" / "compatdata" / APP_ID_STEAM)
    if steam_root is not None:
        candidates.append(steam_root / "steamapps" / "compatdata" / APP_ID_STEAM)
    for path in candidates:
        if path.is_dir():
            return path
    return candidates[0] if candidates else None


def apply_display_fallback(env: dict[str, str]) -> None:
    if env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"):
        return
    env["DISPLAY"] = ":1"
    env["WAYLAND_DISPLAY"] = "wayland-1"
    runtime = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    env["XDG_RUNTIME_DIR"] = runtime
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    if env.get("XAUTHORITY"):
        return
    runtime_path = Path(runtime)
    if runtime_path.is_dir():
        for candidate in sorted(runtime_path.glob("xauth_*")):
            env["XAUTHORITY"] = str(candidate)
            return
    home = env.get("HOME", "")
    if home and (Path(home) / ".Xauthority").exists():
        env["XAUTHORITY"] = str(Path(home) / ".Xauthority")


def steam_start_argv() -> list[str]:
    if shutil.which("steam"):
        return ["steam", "-silent"]
    if shutil.which("flatpak"):
        return ["flatpak", "run", "com.valvesoftware.Steam", "-silent"]
    return ["steam", "-silent"]


def make_launch_plan(
    *,
    mode: str,
    game_dir: Path,
    replay: Path,
    steam_root: Path | None,
    proton_choice: str,
    wine_prefix: str,
    wine_runner: str,
    extra_env: str,
    base_env: dict[str, str] | None = None,
) -> LaunchPlan:
    empty = LaunchPlan([], "", {}, "", False, steam_start_argv())
    exe = game_dir / "WorldOfTanks.exe"
    if not exe.is_file():
        empty.error = "Choose the folder that contains WorldOfTanks.exe."
        return empty
    if not replay.is_file():
        empty.error = "That replay is not there."
        return empty
    extra, extra_error = parse_extra_env(extra_env)
    if extra_error:
        empty.error = extra_error
        return empty
    env = host_process_env(os.environ if base_env is None else base_env)
    win = windows_replay(replay, game_dir)
    if mode == "wine":
        problems = wine_field_errors(wine_prefix, wine_runner)
        if problems:
            empty.error = "\n".join(problems)
            return empty
        runner, _runner_error = resolve_wine_runner(wine_runner)
        prefix = Path(expand_path(wine_prefix.strip()))
        if runner is None:
            empty.error = "The Wine runner box could not be found."
            return empty
        env["WINEPREFIX"] = str(prefix.resolve())
        env.update(extra)
        apply_display_fallback(env)
        env = host_process_env(env)
        empty.cmd = [runner, str(exe), win]
        empty.cwd = str(game_dir)
        empty.env = env
        empty.needs_steam = False
        return empty

    proton = find_proton(steam_root, game_dir, proton_choice)
    if proton is None:
        empty.error = "Proton was not found. Pick the Proton folder in Settings, or switch to Wine."
        return empty
    compat = compat_dir(game_dir, steam_root)
    if compat is None or not compat.is_dir():
        where = display_path(compat) if compat is not None else "steamapps/compatdata/" + APP_ID_STEAM
        empty.error = (
            "The Proton prefix for World of Tanks was not found.\n\n"
            f"{where}\n\n"
            "Open the game from Steam once, then try again."
        )
        return empty
    client = steam_root if steam_root is not None and steam_root.is_dir() else library_of(game_dir)
    if client is None:
        empty.error = "Steam was not found. Pick the Steam folder in Settings."
        return empty
    env["STEAM_COMPAT_DATA_PATH"] = str(compat)
    env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(client)
    env["STEAM_COMPAT_APP_ID"] = APP_ID_STEAM
    env.update(extra)
    apply_display_fallback(env)
    env = host_process_env(env)
    sniper = find_sniper(steam_root, game_dir)
    if sniper is not None:
        cmd = [str(sniper), "--verb=run", "--", str(proton), "run", str(exe), win]
    else:
        cmd = [str(proton), "run", str(exe), win]
    empty.cmd = cmd
    empty.cwd = str(game_dir)
    empty.env = env
    empty.needs_steam = True
    return empty


def _self_test_blocks_launch() -> None:
    if os.environ.get("GSTONE_WOT_SELF_TEST") == "1":
        raise SystemExit("self-test tried to launch the game")


def spawn(plan: LaunchPlan) -> str:
    _self_test_blocks_launch()
    log_file = cache_dir() / "launch.log"
    try:
        with log_file.open("ab", buffering=0) as log:
            subprocess.Popen(
                plan.cmd,
                cwd=plan.cwd,
                env=host_process_env(plan.env),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
    except OSError as exc:
        return str(exc)
    return ""


def start_steam(argv: list[str]) -> str:
    _self_test_blocks_launch()
    log_file = cache_dir() / "launch.log"
    try:
        with log_file.open("ab", buffering=0) as log:
            subprocess.Popen(
                argv,
                env=host_process_env(),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
    except OSError as exc:
        return str(exc)
    return ""


def game_is_running(run=None) -> bool:
    runner = subprocess.run if run is None else run
    result = runner(
        ["pgrep", "-u", str(os.getuid()), "-f", "[Ww]orldOfTanks\\.exe"],
        env=host_process_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def steam_is_ready(run=None) -> bool:
    runner = subprocess.run if run is None else run
    user = str(os.getuid())
    steam = runner(
        ["pgrep", "-u", user, "-x", "steam"],
        env=host_process_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if steam.returncode != 0:
        flatpak = runner(
            ["pgrep", "-u", user, "-f", "com.valvesoftware.Steam"],
            env=host_process_env(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if flatpak.returncode != 0:
            return False
    helper = runner(
        ["pgrep", "-u", user, "-f", "steamwebhelper"],
        env=host_process_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return helper.returncode == 0


def _percent_encode(text: str) -> str:
    safe = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/-._~")
    parts: list[str] = []
    for char in text:
        if char in safe:
            parts.append(char)
            continue
        for byte in char.encode("utf-8"):
            parts.append(f"%{byte:02X}")
    return "".join(parts)


def _mount_top(path: Path) -> Path:
    current = path.resolve().parent if path.is_file() else path.resolve()
    device = current.stat().st_dev
    while True:
        parent = current.parent
        if parent == current:
            return current
        try:
            if parent.stat().st_dev != device:
                return current
        except OSError:
            return current
        current = parent


def _usable_dir(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def _topdir_trash(target: Path) -> Path | None:
    """A Trash folder on the same drive as the file, from the freedesktop spec."""
    top = _mount_top(target)
    shared = top / ".Trash"
    uid = str(os.getuid())
    try:
        if shared.is_dir() and not shared.is_symlink() and shared.stat().st_mode & 0o1000:
            folder = shared / uid
            if not folder.exists():
                folder.mkdir()
            if _usable_dir(folder):
                return folder
    except OSError:
        pass
    private = top / f".Trash-{uid}"
    try:
        if private.is_symlink():
            return None
        private.mkdir(exist_ok=True)
        if _usable_dir(private):
            return private
    except OSError:
        return None
    return None


def _place_in_trash(trash: Path, target: Path) -> None:
    files = trash / "files"
    info = trash / "info"
    files.mkdir(parents=True, exist_ok=True)
    info.mkdir(parents=True, exist_ok=True)
    name = target.name
    number = 2
    while (files / name).exists() or (info / f"{name}.trashinfo").exists():
        name = f"{target.stem} {number}{target.suffix}"
        number += 1
        if number > 10000:
            raise OSError("the Trash folder already has too many copies of that name")
    original = str(target.resolve())
    os.rename(target, files / name)
    stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    (info / f"{name}.trashinfo").write_text(
        "[Trash Info]\n"
        f"Path={_percent_encode(original)}\n"
        f"DeletionDate={stamp}\n",
        encoding="utf-8",
    )


def freedesktop_trash(target: Path) -> tuple[bool, str]:
    """Move a file with the freedesktop Trash spec. This does not raise."""
    try:
        home = data_root()
        home.mkdir(parents=True, exist_ok=True)
        same_drive = target.stat().st_dev == home.stat().st_dev
        dest = (home / "Trash") if same_drive else _topdir_trash(target)
        if dest is None:
            return False, (
                "Could not move that replay to the Trash. "
                "gio is not installed, and this drive has no Trash folder."
            )
        _place_in_trash(dest, target)
        return True, ""
    except Exception as exc:
        return False, f"Could not move that replay to the Trash. {exc}"


def move_to_trash(path: Path, replays_dir: Path, run=None) -> tuple[bool, str]:
    try:
        target = path.resolve()
        root = replays_dir.resolve()
    except OSError as exc:
        return False, str(exc)
    if target.suffix.casefold() != ".wotreplay" or not target.is_file():
        return False, "Only a replay file can be moved to the Trash."
    try:
        target.relative_to(root)
    except ValueError:
        return False, "That file is outside the replays folder."
    runner = subprocess.run if run is None else run
    try:
        result = runner(
            ["gio", "trash", "--", str(target)],
            env=host_process_env(),
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return freedesktop_trash(target)
    except OSError as exc:
        return False, f"Could not move that replay to the Trash. {exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "gio trash failed").strip()
        return False, detail or "Could not move that replay to the Trash."
    return True, ""


class Store:
    def __init__(self) -> None:
        folder = config_dir()
        folder.mkdir(parents=True, exist_ok=True)
        self.qs = QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)

    def _text(self, key: str, default: str = "") -> str:
        value = self.qs.value(key, default)
        if value is None:
            return default
        return str(value)

    def game_dir(self) -> str:
        return self._text("game_dir")

    def replays_dir(self) -> str:
        return self._text("replays_dir")

    def mode(self) -> str:
        raw = self._text("mode", "steam")
        return raw if raw in {"steam", "wine"} else "steam"

    def proton_dir(self) -> str:
        return self._text("proton_dir")

    def steam_root(self) -> str:
        return self._text("steam_root")

    def wine_prefix(self) -> str:
        return self._text("wine_prefix")

    def wine_runner(self) -> str:
        return self._text("wine_runner")

    def extra_env(self) -> str:
        return self._text("extra_env")

    def menu_choice(self) -> str:
        raw = self._text("menu_choice").strip().casefold()
        return raw if raw in {"yes", "no"} else ""

    def set_menu_choice(self, choice: str) -> None:
        self.qs.setValue("menu_choice", choice)
        self.qs.sync()

    def font_pt(self) -> int:
        """Saved A−/A+ size, or the desktop size when the user has not chosen one."""
        if not self.qs.contains("font_pt"):
            return system_point_size()
        return clamp_font(self.qs.value("font_pt"))

    def set_font_pt(self, point_size: int) -> None:
        self.qs.setValue("font_pt", clamp_font(point_size))
        self.qs.sync()

    def ready(self) -> bool:
        game = Path(self.game_dir())
        return bool(self.replays_dir().strip()) and (game / "WorldOfTanks.exe").is_file()

    def save_geometry(self, window: QWidget) -> None:
        self.qs.setValue("geometry", window.saveGeometry())
        self.qs.sync()

    def restore_geometry(self, window: QWidget) -> None:
        geometry = self.qs.value("geometry")
        if geometry:
            window.restoreGeometry(geometry)

    def set_paths(self, game: Path, replays: Path) -> None:
        self.qs.setValue("game_dir", str(game))
        self.qs.setValue("replays_dir", str(replays))
        self.qs.sync()

    def set_install(self, inst: Install) -> None:
        self.qs.setValue("game_dir", str(inst.game_dir))
        self.qs.setValue("replays_dir", str(inst.replays_dir))
        self.qs.setValue("mode", inst.kind)
        if inst.steam_root is not None:
            self.qs.setValue("steam_root", str(inst.steam_root))
        if inst.wine_prefix is not None:
            self.qs.setValue("wine_prefix", str(inst.wine_prefix))
            if not self.wine_runner():
                self.qs.setValue("wine_runner", suggested_wine_runner())
        self.qs.sync()

    def write_settings(
        self,
        *,
        game: str,
        replays: str,
        mode: str,
        proton: str,
        steam_root: str,
        wine_prefix: str,
        wine_runner: str,
        extra_env: str,
    ) -> None:
        self.qs.setValue("game_dir", game)
        self.qs.setValue("replays_dir", replays)
        self.qs.setValue("mode", mode)
        self.qs.setValue("proton_dir", proton)
        self.qs.setValue("steam_root", steam_root)
        self.qs.setValue("wine_prefix", wine_prefix)
        self.qs.setValue("wine_runner", wine_runner)
        self.qs.setValue("extra_env", extra_env)
        self.qs.sync()


def expand_path(text: str) -> str:
    """Turn a typed ~/path into an absolute path. Other text is unchanged."""
    raw = text.strip()
    if raw == "~":
        return str(Path.home())
    if raw.startswith("~/"):
        return str(Path.home() / raw[2:])
    return raw


def display_path(path: str | Path) -> str:
    """Show a path under the home folder as ~/. The username stays hidden."""
    text = expand_path(str(path))
    if not text:
        return ""
    home = str(Path.home())
    if not home or home == "/":
        return text
    if text == home:
        return "~"
    prefix = home + os.sep
    if text.startswith(prefix):
        return "~" + text[len(home) :]
    return text


def hide_user(text: str) -> str:
    """Replace the home folder in a message so the username is not shown."""
    home = str(Path.home())
    if not home or home == "/":
        return text
    return text.replace(home, "~")


def prefix_above_drive_c(game_dir: Path) -> Path | None:
    parts = Path(game_dir).parts
    if "drive_c" not in parts:
        return None
    index = parts.index("drive_c")
    if index <= 0:
        return None
    return Path(*parts[:index])


def suggested_wine_runner(home: Path | None = None) -> str:
    """A Lutris wine build when one is installed, otherwise the name wine."""
    root = Path.home() if home is None else home
    lutris = root / ".local/share/lutris/runners/wine"
    found: list[Path] = []
    if lutris.is_dir():
        try:
            builds = list(lutris.iterdir())
        except OSError:
            builds = []
        for build in builds:
            for name in ("wine", "wine64"):
                exe = build / "bin" / name
                if exe.is_file():
                    found.append(exe)
    if found:
        found.sort(key=lambda path: str(path.parent.parent.name))
        return str(found[-1])
    if shutil.which("wine"):
        return "wine"
    return ""


def resolve_wine_runner(
    text: str,
    path_dirs: list[str] | None = None,
) -> tuple[str | None, str | None]:
    """Find the wine program. The error names the Wine runner box."""
    raw = text.strip()
    if not raw:
        return None, "The Wine runner box is empty. Put wine there, or browse to the wine program."
    expanded = expand_path(raw)
    candidate = Path(expanded)
    if candidate.is_file():
        return str(candidate), None
    if path_dirs is None:
        found = shutil.which(raw) or shutil.which(raw.casefold())
        if found:
            return found, None
        directories = os.environ.get("PATH", "").split(os.pathsep)
    else:
        directories = path_dirs
    for directory in directories:
        if not directory:
            continue
        folder = Path(directory)
        if not folder.is_dir():
            continue
        direct = folder / raw
        if direct.is_file():
            return str(direct), None
        try:
            children = list(folder.iterdir())
        except OSError:
            continue
        for child in children:
            if child.is_file() and child.name.casefold() == raw.casefold():
                return str(child), None
    shown = display_path(raw) if raw.startswith(("~", "/")) else raw
    return None, (
        f"The Wine runner box could not be found: {shown}. "
        "Use wine, or browse to the wine program."
    )


def wine_field_errors(prefix_text: str, runner_text: str) -> list[str]:
    """Say which Wine box is wrong. An empty list means both are usable."""
    problems: list[str] = []
    prefix_raw = prefix_text.strip()
    if not prefix_raw:
        problems.append("The Wine prefix box is empty. Choose the folder that holds drive_c.")
    else:
        prefix_path = Path(expand_path(prefix_raw))
        if not prefix_path.is_dir():
            problems.append(f"The Wine prefix box is not a folder: {display_path(prefix_raw)}.")
    _runner, runner_error = resolve_wine_runner(runner_text)
    if runner_error:
        problems.append(runner_error)
    return problems


def elide_path(path: str, limit: int = 90) -> str:
    if len(path) <= limit:
        return path
    return "…" + path[-(limit - 1) :]


class ReplaySearch(QThread):
    progress = Signal(str, int)

    def __init__(self, roots: list[Path]) -> None:
        super().__init__()
        self.roots = roots
        self._cancel = False
        self.folders: list[tuple[Path, int]] = []
        self.cancelled = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        folders, cancelled = find_replay_dirs(
            self.roots,
            cancel=lambda: self._cancel,
            on_progress=lambda path, count: self.progress.emit(path, count),
        )
        self.folders = folders
        self.cancelled = cancelled or self._cancel


def search_with_progress(parent: QWidget | None) -> list[tuple[Path, int]] | None:
    dialog = QDialog(parent)
    dialog.setWindowTitle(APP_TITLE)
    dialog.setModal(True)
    dialog.setFont(app_font(active_point_size()))
    layout = QVBoxLayout(dialog)
    title = QLabel("Searching the home folder and mounted drives for replays.")
    title.setWordWrap(True)
    detail = QLabel("Starting…")
    detail.setWordWrap(True)
    found_label = QLabel("Found 0 folders")
    cancel_btn = QPushButton("Cancel")
    layout.addWidget(title)
    layout.addWidget(detail)
    layout.addWidget(found_label)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(cancel_btn)
    layout.addLayout(row)
    dialog.setMinimumWidth(520)
    worker = ReplaySearch(search_roots())
    stopped = {"value": False}

    def on_progress(path: str, count: int) -> None:
        detail.setText(elide_path(display_path(path)))
        found_label.setText("Found 1 folder" if count == 1 else f"Found {count} folders")

    def on_cancel() -> None:
        stopped["value"] = True
        cancel_btn.setEnabled(False)
        cancel_btn.setText("Stopping…")
        worker.cancel()

    def on_done() -> None:
        dialog.done(0 if stopped["value"] or worker.cancelled else 1)

    worker.progress.connect(on_progress)
    worker.finished.connect(on_done)
    cancel_btn.clicked.connect(on_cancel)
    worker.start()
    code = dialog.exec()
    worker.wait(5000)
    if code != 1:
        return None
    return worker.folders


def choose_folder(parent: QWidget | None, folders: list[tuple[Path, int]]) -> Path | None:
    dialog = QDialog(parent)
    dialog.setWindowTitle(APP_TITLE)
    dialog.setFont(app_font(active_point_size()))
    layout = QVBoxLayout(dialog)
    words = QLabel("These folders contain replays. Choose one.")
    words.setWordWrap(True)
    layout.addWidget(words)
    listing = QListWidget()
    for path, count in folders:
        word = "replay" if count == 1 else "replays"
        item = QListWidgetItem(f"{count} {word} — {display_path(path)}")
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        listing.addItem(item)
    if listing.count():
        listing.setCurrentRow(0)
    layout.addWidget(listing)
    use = QPushButton("Use this folder")
    cancel = QPushButton("Cancel")
    buttons = QHBoxLayout()
    buttons.addStretch(1)
    buttons.addWidget(cancel)
    buttons.addWidget(use)
    layout.addLayout(buttons)
    use.clicked.connect(dialog.accept)
    cancel.clicked.connect(dialog.reject)
    listing.itemDoubleClicked.connect(lambda _item: dialog.accept())
    dialog.setMinimumWidth(640)
    dialog.resize(760, 380)
    if dialog.exec() != QDialog.DialogCode.Accepted or listing.currentItem() is None:
        return None
    return Path(str(listing.currentItem().data(Qt.ItemDataRole.UserRole)))


def pick_directory(parent: QWidget | None, title: str) -> Path | None:
    chosen = QFileDialog.getExistingDirectory(parent, title)
    if not chosen:
        return None
    return Path(chosen)


def pick_file(parent: QWidget | None, title: str) -> str:
    chosen, _selected = QFileDialog.getOpenFileName(parent, title)
    return chosen


def ask_game_folder(parent: QWidget | None) -> Path | None:
    while True:
        folder = pick_directory(parent, "Folder that contains WorldOfTanks.exe")
        if folder is None:
            return None
        if (folder / "WorldOfTanks.exe").is_file():
            return folder
        QMessageBox.warning(parent, APP_TITLE, "That folder does not contain WorldOfTanks.exe.")


def finish_folder_choice(parent: QWidget | None, folder: Path) -> tuple[Path, Path] | None:
    game, replays = interpret_picked_folder(folder)
    if not game.parts or not (game / "WorldOfTanks.exe").is_file():
        picked = ask_game_folder(parent)
        if picked is None:
            return None
        game = picked
        if replays == folder and folder.name.casefold() != "replays" and (game / "replays").is_dir() and folder == game:
            replays = game / "replays"
        if not replays.parts:
            replays = folder
    if not replays.is_dir():
        replays = game / "replays" if (game / "replays").is_dir() else replays
    return game, replays


class SetupDialog(QDialog):
    def __init__(self, installs: list[Install], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setFont(app_font(active_point_size()))
        self.action = ""
        self.selected: Install | None = None
        self._installs = installs
        layout = QVBoxLayout(self)
        if installs:
            text = (
                "More than one place was found. Choose the region you play."
                if len(installs) > 1
                else "World of Tanks was found. Use this one, or look somewhere else."
            )
        else:
            text = (
                "No World of Tanks replays folder was found.\n\n"
                "Replays usually sit in a replays folder next to WorldOfTanks.exe, "
                "often under eu, na, or asia inside the World of Tanks folder."
            )
        words = QLabel(text)
        words.setWordWrap(True)
        layout.addWidget(words)
        self.listing = QListWidget()
        self.listing.setObjectName("setupList")
        use_accent_selection(self.listing)
        for index, inst in enumerate(installs):
            item = QListWidgetItem(install_label(inst))
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.listing.addItem(item)
        if installs:
            self.listing.setCurrentRow(0)
        else:
            self.listing.hide()
        layout.addWidget(self.listing)
        use = QPushButton("Use this")
        browse = QPushButton("Browse…")
        search = QPushButton("Search my drives")
        cancel = QPushButton("Cancel")
        if not installs:
            use.hide()
        row = QHBoxLayout()
        row.addWidget(use)
        row.addWidget(browse)
        row.addWidget(search)
        row.addStretch(1)
        row.addWidget(cancel)
        layout.addLayout(row)
        use.clicked.connect(self._use)
        browse.clicked.connect(self._browse)
        search.clicked.connect(self._search)
        cancel.clicked.connect(self.reject)
        self.listing.itemDoubleClicked.connect(lambda _item: self._use())
        self.resize(780, 420)

    def _use(self) -> None:
        item = self.listing.currentItem()
        if item is None:
            return
        self.selected = self._installs[int(item.data(Qt.ItemDataRole.UserRole))]
        self.action = "use"
        self.accept()

    def _browse(self) -> None:
        self.action = "browse"
        self.accept()

    def _search(self) -> None:
        self.action = "search"
        self.accept()


def ensure_setup(store: Store) -> bool:
    found = discover_installs_for_user()
    while True:
        dialog = SetupDialog(found)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        if dialog.action == "use" and dialog.selected is not None:
            store.set_install(dialog.selected)
            return True
        if dialog.action == "browse":
            folder = pick_directory(dialog, "Replays folder")
            if folder is None:
                continue
            chosen = finish_folder_choice(dialog, folder)
            if chosen is None:
                continue
            store.set_paths(*chosen)
            return True
        if dialog.action == "search":
            folders = search_with_progress(dialog)
            if folders is None:
                continue
            if not folders:
                QMessageBox.information(dialog, APP_TITLE, "No replays were found.")
                continue
            folder = choose_folder(dialog, folders)
            if folder is None:
                continue
            chosen = finish_folder_choice(dialog, folder)
            if chosen is None:
                continue
            store.set_paths(*chosen)
            return True


def use_accent_selection(widget: QWidget) -> None:
    """Selected rows use the pale teal accent instead of the desktop's blue highlight."""
    palette = widget.palette()
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ON_ACCENT))
    widget.setPalette(palette)
    widget.setStyleSheet(
        f"""
        QListWidget {{
            background: #FFFEF8;
            color: {FG};
            selection-background-color: {ACCENT};
            selection-color: {ON_ACCENT};
        }}
        QListWidget::item:selected {{
            background: {ACCENT};
            color: {ON_ACCENT};
        }}
        """
    )


def radio_indicator_px(point_size: int) -> int:
    """Radio mark sized to the text line, so a larger font gets a larger indicator."""
    return max(12, QFontMetrics(app_font(point_size)).height() - 2)


class ScaledRadioStyle(QProxyStyle):
    """Keep the desktop's radio drawing, at a size that matches the font."""

    def __init__(self, pixels: int) -> None:
        super().__init__()
        self.pixels = pixels

    def pixelMetric(self, metric, option=None, widget=None) -> int:
        if metric in (
            QStyle.PixelMetric.PM_ExclusiveIndicatorWidth,
            QStyle.PixelMetric.PM_ExclusiveIndicatorHeight,
        ):
            return self.pixels
        return super().pixelMetric(metric, option, widget)


def paper_dialog_style(object_name: str, point_size: int) -> str:
    size = f"{point_size}pt"
    return f"""
        QDialog#{object_name} {{ background: {NOTE_BG}; color: {FG}; font-size: {size}; }}
        QLabel {{ color: {FG}; background: transparent; font-size: {size}; }}
        QPushButton#dialogOk {{
            background: transparent;
            color: {FG};
            border: none;
            border-radius: 4px;
            padding: 6px 18px;
            font-size: {size};
        }}
        QPushButton#dialogOk:pressed {{ background: rgba(0, 0, 0, 0.08); }}
    """


def window_style(point_size: int) -> str:
    """Light paper with a pale teal accent. Every text size is the one point size.

    Colours are set explicitly so a dark desktop theme does not hide the text.
    The point size is in the style sheet because a style sheet otherwise keeps
    the header, menus, buttons, and status bar on the size they had at startup.
    """
    size = f"{point_size}pt"
    return f"""
        QMainWindow {{ background: {PAPER}; color: {FG}; font-size: {size}; }}
        QStatusBar, QStatusBar QLabel {{ background: {PAPER}; color: {FG}; font-size: {size}; }}
        QMenuBar, QMenuBar::item {{ background: {PAPER}; color: {FG}; font-size: {size}; }}
        QMenuBar::item:selected {{ background: {ACCENT}; color: {ON_ACCENT}; }}
        QMenu {{ background: #FFFEF8; color: {FG}; font-size: {size}; }}
        QMenu::item:selected {{ background: {ACCENT}; color: {ON_ACCENT}; }}
        QWidget#accentHeader {{ background: {ACCENT}; border-radius: 6px; }}
        QLabel#headerTitle {{
            color: {ON_ACCENT};
            background: transparent;
            font-size: {size};
            font-weight: normal;
        }}
        QLabel#sizeReadout {{ color: {FG}; background: transparent; font-size: {size}; font-weight: normal; }}
        QTableWidget {{
            background: #FFFEF8;
            alternate-background-color: #F3F1E8;
            color: {FG};
            selection-background-color: {ACCENT};
            selection-color: {ON_ACCENT};
            gridline-color: #E4E0D4;
            font-size: {size};
        }}
        QTableWidget::item {{ padding: 3px 8px 3px 12px; }}
        QHeaderView::section {{
            background: {PAPER};
            color: {FG};
            border: none;
            border-bottom: 1px solid #D9D3C4;
            padding: 6px;
            font-size: {size};
            font-weight: normal;
        }}
        QLineEdit {{
            background: #FFFEF8;
            color: {FG};
            border: 1px solid #D9D3C4;
            border-radius: 4px;
            padding: 4px 8px;
            selection-background-color: {ACCENT};
            selection-color: {ON_ACCENT};
            font-size: {size};
        }}
        QPushButton {{
            background: #FFFEF8;
            color: {FG};
            border: 1px solid #D9D3C4;
            border-radius: 4px;
            padding: 4px 12px;
            font-size: {size};
        }}
        QPushButton#playButton {{
            background: {ACCENT};
            color: {ON_ACCENT};
            border: none;
            border-radius: 4px;
            padding: 6px 18px;
            font-size: {size};
            font-weight: bold;
        }}
        QPushButton#playButton:pressed {{ background: {ACCENT_DARK}; }}
        QPushButton#playButton:disabled {{ background: #E6E4DE; color: #6E6A60; }}
    """


class ReplaySelection(QStyledItemDelegate):
    """Bold text and a dark left bar, so the chosen replay is not shown by colour alone."""

    def initStyleOption(self, option: QStyleOptionViewItem, index) -> None:
        super().initStyleOption(option, index)
        if option.state & QStyle.StateFlag.State_Selected:
            option.font.setBold(True)

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        if index.column() != 0 or not (option.state & QStyle.StateFlag.State_Selected):
            return
        painter.save()
        painter.fillRect(option.rect.left(), option.rect.top(), 5, option.rect.height(), QColor(FG))
        painter.restore()


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("aboutGstone")
        self.setWindowTitle("About gStone WoT Replay Player")
        self.setModal(True)
        point_size = active_point_size()
        self.setFont(app_font(point_size))
        if icon_path().is_file():
            self.setWindowIcon(QIcon(str(icon_path())))
        self.setStyleSheet(paper_dialog_style("aboutGstone", point_size))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(8)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        if icon_path().is_file():
            mark = QLabel()
            mark.setObjectName("aboutIcon")
            mark.setPixmap(QIcon(str(icon_path())).pixmap(72, 72))
            layout.addWidget(mark)
        heading = app_font(point_size)
        heading.setBold(True)
        credit_font = app_font(point_size)
        credit_font.setBold(True)
        title = QLabel(APP_TITLE)
        title.setObjectName("aboutTitle")
        title.setFont(heading)
        title.setWordWrap(True)
        layout.addWidget(title)
        version = QLabel(f"Version {APP_VERSION}")
        version.setObjectName("aboutVersion")
        version.setFont(app_font(point_size))
        version.setWordWrap(True)
        layout.addWidget(version)
        credit = QLabel(ABOUT_CREDIT)
        credit.setObjectName("aboutCredit")
        credit.setFont(credit_font)
        credit.setWordWrap(True)
        layout.addWidget(credit)
        for name, text in (
            ("aboutCopyright", ABOUT_COPYRIGHT),
            ("aboutLicence", ABOUT_LICENCE),
            ("aboutUses", ABOUT_USES),
            ("aboutDisclaimer", ABOUT_DISCLAIMER),
        ):
            line = QLabel(text)
            line.setObjectName(name)
            line.setFont(app_font(point_size))
            line.setWordWrap(True)
            line.setStyleSheet(f"color: {MUTED};")
            layout.addWidget(line)
        support = QLabel(f'<a href="{SUPPORT_URL}" style="color: {FG};">Support gStone</a>')
        support.setObjectName("aboutSupport")
        support.setFont(app_font(point_size))
        support.setTextFormat(Qt.TextFormat.RichText)
        support.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        support.setOpenExternalLinks(False)
        support.setWordWrap(True)
        support.linkActivated.connect(open_support)
        layout.addWidget(support)
        ok = QPushButton("OK")
        ok.setObjectName("dialogOk")
        ok.setFont(app_font(point_size))
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(ok)
        layout.addSpacing(6)
        layout.addLayout(buttons)
        self.setMinimumWidth(520)


class HelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("helpGstone")
        self.setWindowTitle("Replay keys")
        self.setModal(True)
        point_size = active_point_size()
        self.setFont(app_font(point_size))
        self.setStyleSheet(paper_dialog_style("helpGstone", point_size))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(8)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        intro = QLabel(HELP_INTRO)
        intro.setObjectName("helpIntro")
        intro.setWordWrap(True)
        intro.setFont(app_font(point_size))
        layout.addWidget(intro)
        source = QLabel(HELP_SOURCE)
        source.setObjectName("helpSource")
        source.setWordWrap(True)
        source.setFont(app_font(point_size))
        layout.addWidget(source)
        for key, action in HELP_KEYS:
            row = QHBoxLayout()
            key_label = QLabel(key)
            key_label.setFont(app_font(point_size))
            key_label.setMinimumWidth(180)
            action_label = QLabel(action)
            action_label.setObjectName("helpAction")
            action_label.setFont(app_font(point_size))
            action_label.setWordWrap(True)
            row.addWidget(key_label, 0)
            row.addWidget(action_label, 1)
            layout.addLayout(row)
        note = QLabel(HELP_NOTE)
        note.setObjectName("helpNote")
        note.setWordWrap(True)
        note.setFont(app_font(point_size))
        layout.addWidget(note)
        ok = QPushButton("OK")
        ok.setObjectName("dialogOk")
        ok.setDefault(True)
        ok.setFont(app_font(point_size))
        ok.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(ok)
        layout.addSpacing(6)
        layout.addLayout(buttons)
        self.setMinimumWidth(560)


def open_support(_url: str = SUPPORT_URL) -> None:
    if os.environ.get("GSTONE_WOT_SELF_TEST") == "1":
        return
    subprocess.run(
        ["xdg-open", SUPPORT_URL],
        env=host_process_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=5,
        check=False,
    )


def trash_question(parent: QWidget | None, filename: str) -> QMessageBox:
    box = QMessageBox(parent)
    box.setWindowTitle(APP_TITLE)
    box.setIcon(QMessageBox.Icon.Question)
    box.setText("Move this replay to the Trash?")
    box.setInformativeText(filename)
    yes = box.addButton("Move to Trash", QMessageBox.ButtonRole.YesRole)
    no = box.addButton("No", QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    yes.setProperty("trashYes", True)
    return box


class SettingsDialog(QDialog):
    def __init__(self, store: Store, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Settings")
        self.setFont(app_font(active_point_size()))
        layout = QVBoxLayout(self)
        self.game = self._path_row(layout, "Game folder", store.game_dir(), self._browse_game)
        self.replays = self._path_row(layout, "Replays folder", store.replays_dir(), self._browse_replays)
        mode_row = QHBoxLayout()
        self.steam_radio = QRadioButton("Steam / Proton")
        self.wine_radio = QRadioButton("Wine / Lutris")
        self._radio_style = ScaledRadioStyle(radio_indicator_px(active_point_size()))
        self.steam_radio.setStyle(self._radio_style)
        self.wine_radio.setStyle(self._radio_style)
        if store.mode() == "wine":
            self.wine_radio.setChecked(True)
        else:
            self.steam_radio.setChecked(True)
        mode_row.addWidget(self.steam_radio)
        mode_row.addWidget(self.wine_radio)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)
        self.steam_box = QWidget()
        steam_layout = QVBoxLayout(self.steam_box)
        steam_layout.setContentsMargins(0, 0, 0, 0)
        self.proton = self._path_row(steam_layout, "Proton folder", store.proton_dir(), self._browse_proton)
        self.steam_root = self._path_row(steam_layout, "Steam folder", store.steam_root(), self._browse_steam)
        layout.addWidget(self.steam_box)
        self.wine_box = QWidget()
        wine_layout = QVBoxLayout(self.wine_box)
        wine_layout.setContentsMargins(0, 0, 0, 0)
        self.prefix = self._path_row(
            wine_layout,
            "Wine prefix",
            store.wine_prefix(),
            self._browse_prefix,
            hint=WINE_PREFIX_HINT,
        )
        self.runner = self._path_row(
            wine_layout,
            "Wine runner",
            store.wine_runner(),
            self._browse_runner,
            directory=False,
            hint=WINE_RUNNER_HINT,
        )
        layout.addWidget(self.wine_box)
        self.steam_radio.toggled.connect(lambda _checked: self._show_mode())
        self._fill_wine_from_game(overwrite_prefix=False)
        self._show_mode()
        extra_label = QLabel("Extra launch environment")
        layout.addWidget(extra_label)
        self.extra = QPlainTextEdit(store.extra_env())
        self.extra.setPlaceholderText("One NAME=value on each line. Leave this empty for a normal launch.")
        self.extra.setTabChangesFocus(True)
        self.extra.setMinimumHeight(90)
        layout.addWidget(self.extra)
        hint = QLabel("Optional. These values are added only to the game launch.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        search = QPushButton("Search my drives")
        search.clicked.connect(self._search)
        layout.addWidget(search)
        layout.addWidget(QLabel("App menu"))
        menu_row = QHBoxLayout()
        add_menu = QPushButton(MENU_ADD)
        remove_menu = QPushButton(MENU_REMOVE)
        add_menu.clicked.connect(self._add_menu)
        remove_menu.clicked.connect(self._remove_menu)
        menu_row.addWidget(add_menu)
        menu_row.addWidget(remove_menu)
        menu_row.addStretch(1)
        layout.addLayout(menu_row)
        save = QPushButton("Save")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)
        self.setMinimumWidth(640)
        self.resize(720, 520)

    def _path_row(
        self,
        layout: QVBoxLayout,
        label: str,
        value: str,
        browse,
        directory: bool = True,
        hint: str = "",
    ) -> QLineEdit:
        layout.addWidget(QLabel(label))
        if hint:
            words = QLabel(hint)
            words.setWordWrap(True)
            layout.addWidget(words)
        row = QHBoxLayout()
        edit = QLineEdit(display_path(value))
        button = QPushButton("Browse…")
        button.clicked.connect(browse)
        row.addWidget(edit, 1)
        row.addWidget(button)
        layout.addLayout(row)
        edit.setProperty("directory", directory)
        return edit

    def _show_mode(self) -> None:
        wine = self.wine_radio.isChecked()
        self.steam_box.setVisible(not wine)
        self.wine_box.setVisible(wine)

    def _fill_wine_from_game(self, overwrite_prefix: bool) -> None:
        game = expand_path(self.game.text())
        if not game:
            return
        prefix = prefix_above_drive_c(Path(game))
        if prefix is None:
            return
        if overwrite_prefix or not self.prefix.text().strip():
            self.prefix.setText(display_path(prefix))
        if not self.runner.text().strip():
            suggestion = suggested_wine_runner()
            if suggestion:
                self.runner.setText(display_path(suggestion))

    def _browse_game(self) -> None:
        folder = ask_game_folder(self)
        if folder is not None:
            self.game.setText(display_path(folder))
            self._fill_wine_from_game(overwrite_prefix=True)

    def _browse_replays(self) -> None:
        folder = pick_directory(self, "Replays folder")
        if folder is not None:
            self.replays.setText(display_path(folder))

    def _browse_proton(self) -> None:
        folder = pick_directory(self, "Proton folder")
        if folder is not None:
            self.proton.setText(display_path(folder))

    def _browse_steam(self) -> None:
        folder = pick_directory(self, "Steam folder")
        if folder is not None:
            self.steam_root.setText(display_path(folder))

    def _browse_prefix(self) -> None:
        folder = pick_directory(self, "Wine prefix")
        if folder is not None:
            self.prefix.setText(display_path(folder))

    def _browse_runner(self) -> None:
        chosen = pick_file(self, "Wine runner")
        if chosen:
            self.runner.setText(display_path(chosen))

    def _search(self) -> None:
        folders = search_with_progress(self)
        if folders is None:
            return
        if not folders:
            QMessageBox.information(self, APP_TITLE, "No replays were found.")
            return
        folder = choose_folder(self, folders)
        if folder is None:
            return
        chosen = finish_folder_choice(self, folder)
        if chosen is None:
            return
        game, replays = chosen
        self.game.setText(display_path(game))
        self.replays.setText(display_path(replays))
        self._fill_wine_from_game(overwrite_prefix=True)

    def _stored_path(self, text: str) -> str:
        raw = text.strip()
        if not raw or raw.startswith("~") or raw.startswith("/"):
            return expand_path(raw)
        return raw

    def _save(self) -> None:
        _extra, error = parse_extra_env(self.extra.toPlainText())
        if error:
            QMessageBox.warning(self, APP_TITLE, hide_user(error))
            return
        game = Path(expand_path(self.game.text()))
        replays = Path(expand_path(self.replays.text()))
        if not (game / "WorldOfTanks.exe").is_file():
            QMessageBox.warning(self, APP_TITLE, "Choose the folder that contains WorldOfTanks.exe.")
            return
        if not replays.is_dir():
            QMessageBox.warning(self, APP_TITLE, "Choose the replays folder.")
            return
        prefix = expand_path(self.prefix.text())
        runner = self._stored_path(self.runner.text())
        if self.wine_radio.isChecked():
            problems = wine_field_errors(prefix, runner)
            if problems:
                QMessageBox.warning(self, APP_TITLE, hide_user("\n".join(problems)))
                return
        self.store.write_settings(
            game=str(game),
            replays=str(replays),
            mode="wine" if self.wine_radio.isChecked() else "steam",
            proton=expand_path(self.proton.text()),
            steam_root=expand_path(self.steam_root.text()),
            wine_prefix=prefix,
            wine_runner=runner,
            extra_env=self.extra.toPlainText(),
        )
        self.accept()

    def _add_menu(self) -> None:
        self.store.set_menu_choice("yes")
        install_user_desktop()
        QMessageBox.information(self, APP_TITLE, "gStone WoT Replay Player is in your app menu.")

    def _remove_menu(self) -> None:
        self.store.set_menu_choice("no")
        remove_user_desktop()
        QMessageBox.information(self, APP_TITLE, "gStone WoT Replay Player was removed from your app menu.")


class MainWindow(QMainWindow):
    def __init__(self, store: Store) -> None:
        super().__init__()
        self.store = store
        self._entries: list[Replay] = []
        self._busy = False
        self._pending: LaunchPlan | None = None
        self._wait_ticks = 0
        self._launch_ticks = 0
        self._watched: list[str] = []
        self.setWindowTitle(APP_TITLE)
        if icon_path().is_file():
            self.setWindowIcon(QIcon(str(icon_path())))
        self.resize(960, 640)
        self.setMinimumSize(640, 400)
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 8)
        layout.setSpacing(8)
        self.header = QWidget()
        self.header.setObjectName("accentHeader")
        header_row = QHBoxLayout(self.header)
        header_row.setContentsMargins(12, 8, 12, 8)
        header_row.setSpacing(10)
        self.header_icon = QLabel()
        self.header_icon.setObjectName("headerIcon")
        self.header_title = QLabel(APP_TITLE)
        self.header_title.setObjectName("headerTitle")
        header_row.addWidget(self.header_icon)
        header_row.addWidget(self.header_title, 1)
        layout.addWidget(self.header)
        top = QHBoxLayout()
        self.play_button = QPushButton("Play")
        self.play_button.setObjectName("playButton")
        self.play_button.clicked.connect(self.play_current)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Type to filter")
        self.filter.textChanged.connect(self.apply_filter)
        self.smaller = QPushButton("A−")
        self.larger = QPushButton("A+")
        self.smaller.setToolTip("Smaller text")
        self.larger.setToolTip("Larger text")
        self.smaller.clicked.connect(lambda: self.change_font(-1))
        self.larger.clicked.connect(lambda: self.change_font(1))
        self.size_label = QLabel("")
        self.size_label.setObjectName("sizeReadout")
        top.addWidget(self.play_button)
        top.addWidget(self.filter, 1)
        top.addWidget(self.smaller)
        top.addWidget(self.larger)
        top.addWidget(self.size_label)
        layout.addLayout(top)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Date/time", "Map", "Tank", "File"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setItemDelegate(ReplaySelection(self.table))
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(lambda _index: self.play_current())
        self.table.installEventFilter(self)
        layout.addWidget(self.table, 1)
        self.setStatusBar(QStatusBar())
        self._build_menu()
        self._steam_timer = QTimer(self)
        self._steam_timer.setInterval(1000)
        self._steam_timer.timeout.connect(self._poll_steam)
        self._launch_timer = QTimer(self)
        self._launch_timer.setInterval(1000)
        self._launch_timer.timeout.connect(self._poll_launch)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(200)
        self._refresh_timer.timeout.connect(self.reload)
        self.watcher = None
        from PySide6.QtCore import QFileSystemWatcher

        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.schedule_reload)
        self.store.restore_geometry(self)
        self.apply_font(self.store.font_pt())
        self.reload()
        self.filter.setFocus()

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Play", self.play_current)
        file_menu.addAction("Move to Trash", self.trash_current)
        file_menu.addAction("Refresh", self.reload, QKeySequence("F5"))
        file_menu.addSeparator()
        file_menu.addAction("Settings", self.show_settings)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close, QKeySequence("Ctrl+Q"))
        help_menu = self.menuBar().addMenu("Help")
        help_menu.addAction("Replay keys", self.show_help, QKeySequence("F1"))
        help_menu.addAction("Support gStone", open_support)
        help_menu.addAction("About gStone WoT Replay Player", self.show_about)

    def change_font(self, step: int) -> None:
        self.apply_font(self.store.font_pt() + step, persist=True)

    def apply_font(self, point_size: int, *, persist: bool = False) -> None:
        point_size = clamp_font(point_size)
        font = app_font(point_size)
        app = QApplication.instance()
        if app is not None:
            app.setFont(font)
        self.setStyleSheet(window_style(point_size))
        self.setFont(font)
        self.menuBar().setFont(font)
        for menu in self.menuBar().findChildren(QMenu):
            menu.setFont(font)
        bar = self.statusBar()
        if bar is not None:
            bar.setFont(font)
        self.table.setFont(font)
        header_font = QFont(font)
        header_font.setBold(False)
        header_font.setWeight(QFont.Weight.Normal)
        self.table.horizontalHeader().setFont(header_font)
        self.filter.setFont(font)
        self.play_button.setFont(font)
        self.smaller.setFont(font)
        self.larger.setFont(font)
        self.size_label.setFont(font)
        self.header_title.setFont(font)
        side = max(16, QFontMetrics(font).height())
        if icon_path().is_file():
            self.header_icon.setPixmap(QIcon(str(icon_path())).pixmap(side, side))
        self.size_label.setText(f"{point_size} pt")
        self.smaller.setEnabled(point_size > FONT_MIN)
        self.larger.setEnabled(point_size < FONT_MAX)
        self.table.verticalHeader().setDefaultSectionSize(QFontMetrics(font).height() + 8)
        self.table.resizeColumnsToContents()
        if persist:
            self.store.set_font_pt(point_size)

    def schedule_reload(self) -> None:
        self._refresh_timer.start()

    def reload(self) -> None:
        selected = self.selected_path()
        raw = self.store.replays_dir().strip()
        folder = Path(raw) if raw else None
        self._entries = load_replays(folder) if folder is not None else []
        self._rewatch(folder)
        self.apply_filter()
        if selected is not None:
            self._select_path(selected)
        if folder is None or not folder.is_dir():
            self.statusBar().showMessage("The replays folder is not there yet.")

    def _rewatch(self, folder: Path | None) -> None:
        if self.watcher is None:
            return
        if self._watched:
            self.watcher.removePaths(self._watched)
            self._watched = []
        if folder is not None and folder.is_dir():
            self.watcher.addPath(str(folder))
            self._watched = [str(folder)]

    def apply_filter(self) -> None:
        rows = filter_replays(self._entries, self.filter.text())
        self.table.setRowCount(len(rows))
        for index, replay in enumerate(rows):
            values = (replay.when_text, replay.map_name, replay.tank, replay.filename)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, str(replay.path))
                self.table.setItem(index, column, item)
        self.table.resizeColumnsToContents()
        total = len(self._entries)
        shown = len(rows)
        if self.store.replays_dir().strip() and Path(self.store.replays_dir()).is_dir():
            if self.filter.text().strip():
                self.statusBar().showMessage(f"{shown} of {total}")
            elif total == 1:
                self.statusBar().showMessage("1 replay")
            else:
                self.statusBar().showMessage(f"{total} replays")

    def _select_path(self, path: Path) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == str(path):
                self.table.selectRow(row)
                return

    def selected_path(self) -> Path | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        if item is None:
            return None
        raw = item.data(Qt.ItemDataRole.UserRole)
        if not raw:
            return None
        return Path(str(raw))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.table and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.play_current()
                return True
            if event.key() == Qt.Key.Key_Delete:
                self.trash_current()
                return True
        return super().eventFilter(watched, event)

    def play_current(self) -> None:
        if self._busy:
            return
        path = self.selected_path()
        if path is None:
            self.statusBar().showMessage("Select a replay first.")
            return
        if game_is_running():
            QMessageBox.information(
                self,
                APP_TITLE,
                "World of Tanks is already running. Close it first, then try again.",
            )
            return
        steam_root = Path(self.store.steam_root()) if self.store.steam_root().strip() else None
        plan = make_launch_plan(
            mode=self.store.mode(),
            game_dir=Path(self.store.game_dir()),
            replay=path,
            steam_root=steam_root,
            proton_choice=self.store.proton_dir(),
            wine_prefix=self.store.wine_prefix(),
            wine_runner=self.store.wine_runner(),
            extra_env=self.store.extra_env(),
        )
        if plan.error:
            QMessageBox.warning(self, APP_TITLE, hide_user(plan.error))
            return
        if plan.needs_steam and not steam_is_ready():
            self._start_steam_then_play(plan)
            return
        self._spawn(plan)

    def _mark_starting(self, message: str) -> None:
        self._busy = True
        self.play_button.setEnabled(False)
        self.play_button.setText("Starting…")
        self.statusBar().showMessage(message)

    def _mark_idle(self, message: str) -> None:
        self._busy = False
        self.play_button.setEnabled(True)
        self.play_button.setText("Play")
        if message:
            self.statusBar().showMessage(message)

    def _start_steam_then_play(self, plan: LaunchPlan) -> None:
        self._pending = plan
        self._wait_ticks = 0
        self._mark_starting("Starting Steam…")
        error = start_steam(plan.steam_cmd)
        if error:
            self._pending = None
            self._mark_idle("Steam could not be started.")
            QMessageBox.warning(self, APP_TITLE, hide_user(f"Steam could not be started.\n\n{error}"))
            return
        self._steam_timer.start()

    def _poll_steam(self) -> None:
        self._wait_ticks += 1
        if steam_is_ready():
            self._steam_timer.stop()
            QTimer.singleShot(3000, self._spawn_pending)
            return
        if self._wait_ticks >= 90:
            self._steam_timer.stop()
            self._pending = None
            self._mark_idle("Steam did not become ready.")
            QMessageBox.warning(
                self,
                APP_TITLE,
                "Steam did not become ready in time. Start Steam and try again.",
            )

    def _spawn_pending(self) -> None:
        plan = self._pending
        self._pending = None
        if plan is None:
            self._mark_idle("")
            return
        self._spawn(plan)

    def _spawn(self, plan: LaunchPlan) -> None:
        error = spawn(plan)
        if error:
            self._mark_idle("Could not start the replay.")
            QMessageBox.warning(self, APP_TITLE, hide_user(error))
            return
        self._launch_ticks = 0
        self._mark_starting(STARTING_TEXT)
        self._launch_timer.start()

    def _poll_launch(self) -> None:
        self._launch_ticks += 1
        if game_is_running():
            self._launch_timer.stop()
            self._mark_idle("World of Tanks is open.")
            return
        if self._launch_ticks >= LAUNCH_WAIT_SECONDS:
            self._launch_timer.stop()
            self._mark_idle(
                "World of Tanks is still starting. If the game does not open, check Settings and try Play again."
            )

    def trash_current(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        box = trash_question(self, path.name)
        box.exec()
        yes = next((button for button in box.buttons() if button.property("trashYes")), None)
        if box.clickedButton() is not yes:
            return
        replays = Path(self.store.replays_dir())
        try:
            ok, detail = move_to_trash(path, replays)
        except Exception as exc:
            ok, detail = False, str(exc)
        if not ok:
            QMessageBox.warning(self, APP_TITLE, hide_user(detail) or "The replay could not be moved to the Trash.")
            return
        self.reload()

    def show_settings(self) -> None:
        dialog = SettingsDialog(self.store, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.reload()

    def show_help(self) -> None:
        HelpDialog(self).exec()

    def show_about(self) -> None:
        AboutDialog(self).exec()

    def closeEvent(self, event) -> None:
        self._steam_timer.stop()
        self._launch_timer.stop()
        self.store.save_geometry(self)
        super().closeEvent(event)


def desktop_text(exec_line: str) -> str:
    return (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={APP_TITLE}\n"
        "Comment=Play World of Tanks replays\n"
        f"Exec={exec_line}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=Game;\n"
        "StartupNotify=true\n"
        f"StartupWMClass={APP_ID}\n"
        f"X-AppImage-Version={APP_VERSION}\n"
    )


def data_root() -> Path:
    data = os.environ.get("XDG_DATA_HOME", "").strip()
    return Path(data) if data else Path.home() / ".local/share"


def user_desktop_file() -> Path:
    return data_root() / "applications" / f"{APP_ID}.desktop"


def user_icon_file() -> Path:
    return data_root() / "icons/hicolor/scalable/apps" / f"{APP_ID}.svg"


def install_user_desktop() -> None:
    """Write the per-user menu entry. Called only after the user says Yes."""
    apps = user_desktop_file().parent
    icons = user_icon_file().parent
    try:
        apps.mkdir(parents=True, exist_ok=True)
        icons.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    appimage = os.environ.get("APPIMAGE", "").strip()
    if appimage:
        exec_line = f'"{appimage}"'
    else:
        python = sys.executable or "python3"
        script = Path(__file__).resolve()
        exec_line = (
            'env PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM="xcb;wayland" '
            f'"{python}" "{script}"'
        )
    try:
        user_desktop_file().write_text(desktop_text(exec_line), encoding="utf-8")
        if icon_path().is_file():
            user_icon_file().write_bytes(icon_path().read_bytes())
    except OSError:
        return


def remove_user_desktop() -> None:
    for path in (user_desktop_file(), user_icon_file()):
        try:
            path.unlink()
        except OSError:
            pass


def apply_saved_menu(store: Store) -> None:
    """Refresh an existing menu entry only when the saved answer is Yes."""
    if store.menu_choice() == "yes":
        install_user_desktop()


def menu_dialog_width(point_size: int) -> int:
    """Wide enough for the title and for the question to wrap, at this font size."""
    metrics = QFontMetrics(app_font(point_size))
    title = metrics.horizontalAdvance(MENU_DIALOG_TITLE) + 160
    return max(420, title)


def center_on_parent(dialog: QDialog) -> None:
    """Put the dialog over the middle of its parent, and keep it on that screen."""
    parent = dialog.parentWidget()
    if parent is None:
        return
    dialog.adjustSize()
    size = dialog.sizeHint().expandedTo(dialog.minimumSize())
    dialog.resize(size)
    parent_rect = parent.frameGeometry()
    if parent_rect.width() < 80 or parent_rect.height() < 80:
        parent_rect = parent.geometry()
    if parent_rect.width() < 80 or parent_rect.height() < 80:
        return
    frame = dialog.frameGeometry()
    # The frame can still report the previous width. Centre the size just applied.
    extra_w = max(0, frame.width() - dialog.width())
    extra_h = max(0, frame.height() - dialog.height())
    frame.setWidth(dialog.width() + extra_w)
    frame.setHeight(dialog.height() + extra_h)
    frame.moveCenter(parent_rect.center())
    screen = parent.screen() or QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        if frame.left() < avail.left():
            frame.moveLeft(avail.left() + 8)
        if frame.top() < avail.top():
            frame.moveTop(avail.top() + 8)
        if frame.right() > avail.right():
            frame.moveRight(avail.right() - 8)
        if frame.bottom() > avail.bottom():
            frame.moveBottom(avail.bottom() - 8)
    dialog.move(frame.topLeft())


class MenuQuestion(QDialog):
    """The first-run menu question. Modal, and kept above the main window.

    A word-wrapped label reports a tiny width, so the dialog used to open as a
    small box in the top-left corner. The width is set from the font instead.
    QMessageBox drops the stay-on-top flag when it is shown, so this is a
    plain dialog with the same Yes / No choice.
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("menuQuestionDialog")
        self.setWindowTitle(MENU_DIALOG_TITLE)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setModal(True)
        point_size = active_point_size()
        self.setFont(app_font(point_size))
        self.setStyleSheet(
            f"""
            QDialog#menuQuestionDialog {{ background: {PAPER}; color: {FG}; font-size: {point_size}pt; }}
            QLabel {{ color: {FG}; background: transparent; font-size: {point_size}pt; }}
            QPushButton {{
                background: #FFFEF8;
                color: {FG};
                border: 1px solid #D9D3C4;
                border-radius: 4px;
                padding: 6px 18px;
                font-size: {point_size}pt;
            }}
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(14)
        words = QLabel(MENU_QUESTION)
        words.setObjectName("menuQuestion")
        words.setWordWrap(True)
        words.setFont(self.font())
        layout.addWidget(words)
        row = QHBoxLayout()
        row.addStretch(1)
        yes = QPushButton("Yes")
        no = QPushButton("No")
        yes.setObjectName("menuYes")
        no.setObjectName("menuNo")
        yes.setAutoDefault(False)
        no.setAutoDefault(True)
        no.setDefault(True)
        yes.clicked.connect(self.accept)
        no.clicked.connect(self.reject)
        row.addWidget(yes)
        row.addWidget(no)
        layout.addLayout(row)
        self._fit_to_text()

    def _fit_to_text(self) -> None:
        point_size = self.font().pointSize()
        if point_size <= 0:
            point_size = system_point_size()
        width = menu_dialog_width(point_size)
        label = self.findChild(QLabel, "menuQuestion")
        if label is not None:
            label.setFixedWidth(max(120, width - 36))
        self.setMinimumWidth(width)
        self.adjustSize()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit_to_text()
        parent = self.parentWidget()
        handle = self.windowHandle()
        if parent is not None and handle is not None and parent.windowHandle() is not None:
            handle.setTransientParent(parent.windowHandle())
        center_on_parent(self)
        QTimer.singleShot(0, lambda: center_on_parent(self))
        QTimer.singleShot(60, lambda: center_on_parent(self))


def menu_question_box(parent: QWidget) -> MenuQuestion:
    return MenuQuestion(parent)


def ask_menu_on_first_run(store: Store, parent: QWidget) -> None:
    if os.environ.get("GSTONE_WOT_SELF_TEST") == "1":
        return
    if store.menu_choice():
        apply_saved_menu(store)
        return
    box = menu_question_box(parent)
    parent.raise_()
    box.raise_()
    box.activateWindow()
    answer = box.exec()
    if answer == QDialog.DialogCode.Accepted:
        store.set_menu_choice("yes")
        install_user_desktop()
        return
    store.set_menu_choice("no")


def check_bundled_xcb(appdir: str | None = None) -> None:
    """Check xcb sonames only inside this app's own AppImage.

    Other AppImages, including the editor this may be launched from, also
    set APPDIR. Those are left alone.
    """
    if appdir is None:
        appdir = os.environ.get("APPDIR", "").strip()
    if not appdir:
        return
    root = Path(appdir)
    markers = (
        root / "opt/app/wot_replay_player.py",
        root / "usr/bin/wot_replay_player.py",
        root / "usr/share/gstone-wot-replay-player/wot_replay_player.py",
        root / "wot_replay_player.py",
    )
    if not any(path.is_file() for path in markers):
        return
    lib = root / "usr" / "lib"
    missing = [name for name in XCB_SONAMES if not (lib / name).exists()]
    if missing:
        raise SystemExit(f"xcb libraries missing {missing}")


def _fail(message: str) -> None:
    raise SystemExit(message)


def self_test() -> int:
    os.environ["GSTONE_WOT_SELF_TEST"] = "1"
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        _fail("expected offscreen")
    if APP_VERSION != "1.9.3":
        _fail("version")
    if SUPPORT_URL != "https://ko-fi.com/fletchgstoneapps":
        _fail("support url")
    if MENU_QUESTION != "Add gStone WoT Replay Player to your app menu?":
        _fail("menu question")
    if "Noto Sans" not in QFontDatabase.families():
        _fail("Noto Sans did not load")
    if _SYSTEM_FONT is None:
        _fail("system font was not captured")
    system_family = QFontInfo(_SYSTEM_FONT).family()
    ui_family = QFontInfo(app_font(system_point_size())).family()
    if system_family and ui_family != system_family:
        _fail(f"ui font {ui_family} is not the desktop font {system_family}")
    source = Path(__file__).read_text(encoding="utf-8")
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(("import urllib", "from urllib", "import requests", "import http", "import socket")):
            _fail(f"network import: {stripped}")
    desktop = (source_dir() / f"{APP_ID}.desktop").read_text(encoding="utf-8")
    if "MimeType" in desktop or "wotreplay" in desktop.casefold():
        _fail("desktop file associates replays")
    if "X-AppImage-Version=1.9.3" not in desktop:
        _fail("desktop version")
    personal = ("/ho" + "me/", "Bot-" + "info", "557c" + "2535")
    if any(token in source for token in personal):
        _fail("personal path in source")
    docs = [
        source_dir() / "README.md",
        source_dir().parent / "README.md",
        source_dir().parent / "build" / "pack-appimage.sh",
    ]
    for doc in docs:
        if not doc.is_file():
            continue
        doc_text = doc.read_text(encoding="utf-8")
        if any(token in doc_text for token in personal):
            _fail(f"personal path in {doc.name}")
        if doc.name == "README.md":
            long_form = "fusermount" in doc_text and "`fuse3`" in doc_text and "`fuse`" in doc_text
            short_form = "fuse3" in doc_text and "libegl1" in doc_text
            if not long_form and not short_form:
                _fail(f"fuse advice in {doc.name}")
            if "install libfuse2" in doc_text:
                _fail(f"old fuse advice in {doc.name}")
    install = (source_dir() / "install.sh").read_text(encoding="utf-8")
    if "MimeType" in install or "xdg-mime" in install:
        _fail("install associates replays")

    parsed = parse_replay_name("20241128_1500_ussr-R109_T54S_28_el_halluf.wotreplay")
    if parsed is None or parsed[1] != "R109_T54S" or parsed[2] != "el halluf":
        _fail(f"parse halluf {parsed}")
    if parsed[0].strftime("%Y-%m-%d %H:%M") != "2024-11-28 15:00":
        _fail("date format")
    sands = parse_replay_name("20230101_0900_usa-A116_XM551_68_desert_sands.wotreplay")
    if sands is None or sands[1] != "A116_XM551" or sands[2] != "desert sands":
        _fail(f"parse sands {sands}")
    if parse_replay_name("20111223_1429_germany-H39_captured_himmelsdorf.wotreplay") is not None:
        _fail("old name should fall back")
    if parse_replay_name("notes.txt") is not None:
        _fail("notes")

    folder = Path(tempfile.mkdtemp(prefix="gstone-wot-list-"))
    names = {
        "20241128_1500_ussr-R109_T54S_28_el_halluf.wotreplay": 1_700_000_000,
        "20230101_0900_usa-A116_XM551_68_desert_sands.wotreplay": 1_600_000_000,
        "20111223_1429_germany-H39_captured_himmelsdorf.wotreplay": 1_500_000_000,
    }
    for name, stamp in names.items():
        path = folder / name
        path.write_text("temp\n", encoding="utf-8")
        os.utime(path, (stamp, stamp))
    (folder / "notes.txt").write_text("no\n", encoding="utf-8")
    replays = load_replays(folder)
    if [replay.filename for replay in replays] != list(names):
        _fail(f"order {[replay.filename for replay in replays]}")
    if replays[2].map_name != DASH or replays[2].tank != DASH:
        _fail("fallback columns")
    filtered = filter_replays(replays, "desert")
    if len(filtered) != 1 or filtered[0].tank != "A116_XM551":
        _fail("filter")
    if len(filter_replays(replays, "H39")) != 1:
        _fail("filter raw name")

    home = Path(tempfile.mkdtemp(prefix="gstone-wot-home-"))
    library = Path(tempfile.mkdtemp(prefix="gstone-wot-lib-"))
    steam = home / ".local/share/Steam"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps/libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n"0"\n{{\n"path"\t\t"{library}"\n}}\n}}\n',
        encoding="utf-8",
    )
    for region in ("eu", "na"):
        game = library / "steamapps/common/World of Tanks" / region
        game.mkdir(parents=True)
        (game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
        (game / "replays").mkdir()
        (game / "replays/one.wotreplay").write_text("r\n", encoding="utf-8")
    flatpak = home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
    other = Path(tempfile.mkdtemp(prefix="gstone-wot-flat-"))
    (flatpak / "steamapps").mkdir(parents=True)
    (flatpak / "steamapps/libraryfolders.vdf").write_text(
        f'"path" "{other}"\n',
        encoding="utf-8",
    )
    asia = other / "steamapps/common/World of Tanks/asia"
    asia.mkdir(parents=True)
    (asia / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    wine_game = home / "Games/wot/drive_c/Games/World_of_Tanks"
    wine_game.mkdir(parents=True)
    (wine_game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    (wine_game / "replays").mkdir()
    (wine_game / "replays/a.wotreplay").write_text("r\n", encoding="utf-8")
    if not any("com.valvesoftware.Steam" in str(path) for path in steam_root_candidates(home)):
        _fail("flatpak candidate")
    installs = discover_installs(home)
    labels = [install_label(inst) for inst in installs]
    if len(installs) != 4:
        _fail(f"discover count {len(installs)} {labels}")
    joined = " ".join(labels)
    for word in ("EU", "NA", "ASIA", "Wine"):
        if word not in joined:
            _fail(f"missing {word} in {labels}")

    search_root = Path(tempfile.mkdtemp(prefix="gstone-wot-search-"))
    (search_root / "a/b").mkdir(parents=True)
    (search_root / "a/b/x.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "a/b/y.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "c").mkdir()
    (search_root / "c/z.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "skip/node_modules").mkdir(parents=True)
    (search_root / "skip/node_modules/no.wotreplay").write_text("r\n", encoding="utf-8")
    found_dirs, was_cancelled = find_replay_dirs([search_root])
    found_map = {path.name: count for path, count in found_dirs}
    if was_cancelled or found_map.get("b") != 2 or found_map.get("c") != 1 or "node_modules" in found_map:
        _fail(f"search {found_dirs}")
    _cancelled_dirs, did_cancel = find_replay_dirs([search_root], cancel=lambda: True)
    if not did_cancel:
        _fail("cancel")
    mount = Path(tempfile.mkdtemp(prefix="gstone-wot-mount-"))
    mount_home = mount / "home"
    mount_home.mkdir()
    # Not under /tmp: that prefix is skipped, and an AppImage mount is read-only.
    mount_disk = Path(tempfile.mkdtemp(prefix="gstone-wot-disk-", dir=str(Path.home())))
    roots = search_roots_from_mounts(
        mount_home,
        f"disk {mount_disk} ext4 rw 0 0\nproc /proc proc rw 0 0\nroot / ext4 rw 0 0\n",
    )
    if mount_home not in roots or mount_disk not in roots or Path("/") in roots:
        _fail(f"mounts {roots}")
    shutil.rmtree(mount_disk, ignore_errors=True)

    extra, extra_error = parse_extra_env("# note\n\nFOO=bar\n")
    if extra_error or extra != {"FOO": "bar"}:
        _fail("extra env")
    _none, bad = parse_extra_env("NOT A LINE")
    if bad is None:
        _fail("bad env")

    work = Path(tempfile.mkdtemp(prefix="gstone-wot-launch-"))
    steam_root = work / "steam"
    proton = steam_root / "steamapps/common/Proton 9.0 (Beta)/proton"
    proton.parent.mkdir(parents=True)
    proton.write_text("#!/bin/sh\n", encoding="utf-8")
    proton.chmod(0o755)
    sniper = steam_root / "steamapps/common/SteamLinuxRuntime_sniper/_v2-entry-point"
    sniper.parent.mkdir(parents=True)
    sniper.write_text("#!/bin/sh\n", encoding="utf-8")
    sniper.chmod(0o755)
    game = work / "library/steamapps/common/World of Tanks/eu"
    game.mkdir(parents=True)
    (game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    replay = game / "replays/20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    replay.parent.mkdir()
    replay.write_text("r\n", encoding="utf-8")
    compat = work / "library/steamapps/compatdata" / APP_ID_STEAM
    compat.mkdir(parents=True)
    base = {"HOME": str(work), "PATH": "/usr/bin", "DISPLAY": ":0"}
    plan = make_launch_plan(
        mode="steam",
        game_dir=game,
        replay=replay,
        steam_root=steam_root,
        proton_choice="",
        wine_prefix="",
        wine_runner="",
        extra_env="",
        base_env=base,
    )
    if plan.error:
        _fail(plan.error)
    if plan.cmd[:6] != [str(sniper), "--verb=run", "--", str(proton), "run", str(game / "WorldOfTanks.exe")]:
        _fail(f"proton cmd {plan.cmd}")
    if "\\" not in plan.cmd[-1] or plan.cwd != str(game):
        _fail("windows path")
    if plan.env.get("STEAM_COMPAT_APP_ID") != APP_ID_STEAM:
        _fail("app id")
    if plan.env.get("STEAM_COMPAT_DATA_PATH") != str(compat):
        _fail("compat")
    if "WINE_CPU_TOPOLOGY" in plan.env or "__NV_PRIME_RENDER_OFFLOAD" in plan.env:
        _fail("built-in gpu env")
    if not plan.needs_steam or plan.steam_cmd[0] not in {"steam", "flatpak"}:
        _fail("steam argv")
    sniper.chmod(0o644)
    no_sniper = make_launch_plan(
        mode="steam",
        game_dir=game,
        replay=replay,
        steam_root=steam_root,
        proton_choice="",
        wine_prefix="",
        wine_runner="",
        extra_env="FOO=bar\n",
        base_env=base,
    )
    if no_sniper.cmd[0] != str(proton) or no_sniper.env.get("FOO") != "bar":
        _fail("proton without sniper")
    prefix = work / "prefix"
    prefix.mkdir()
    runner = work / "wine"
    runner.write_text("#!/bin/sh\n", encoding="utf-8")
    runner.chmod(0o755)
    wine_plan = make_launch_plan(
        mode="wine",
        game_dir=game,
        replay=replay,
        steam_root=None,
        proton_choice="",
        wine_prefix=str(prefix),
        wine_runner=str(runner),
        extra_env="",
        base_env=base,
    )
    if wine_plan.needs_steam or wine_plan.env.get("WINEPREFIX") != str(prefix):
        _fail("wine plan")
    if "STEAM_COMPAT_APP_ID" in wine_plan.env:
        _fail("wine asked for steam")
    quiet = dict(base)
    quiet.pop("DISPLAY", None)
    quiet.pop("WAYLAND_DISPLAY", None)
    fallen = make_launch_plan(
        mode="wine",
        game_dir=game,
        replay=replay,
        steam_root=None,
        proton_choice="",
        wine_prefix=str(prefix),
        wine_runner=str(runner),
        extra_env="",
        base_env=quiet,
    )
    if fallen.env.get("DISPLAY") != ":1":
        _fail("display fallback")

    def fake_pgrep(argv, **_kwargs):
        if "orldOfTanks" not in argv[-1]:
            _fail(f"pgrep pattern {argv}")
        return subprocess.CompletedProcess(argv, 1)

    if game_is_running(run=fake_pgrep):
        _fail("running check")
    try:
        spawn(plan)
    except SystemExit as exc:
        if "launch" not in str(exc):
            _fail(str(exc))
    else:
        _fail("spawn was not blocked")

    # gio refuses /tmp (tmpfs) and this project folder when it sits on another
    # drive. The copy is an empty file created under the home directory.
    trash_root = Path(tempfile.mkdtemp(prefix="gstone-wot-trash-", dir=str(Path.home())))
    trash_file = trash_root / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    trash_file.write_text("temp copy\n", encoding="utf-8")
    outside_root = Path(tempfile.mkdtemp(prefix="gstone-wot-outside-"))
    outside = outside_root / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    outside.write_text("leave me\n", encoding="utf-8")
    refused, _detail = move_to_trash(outside, trash_root)
    if refused or not outside.is_file():
        _fail("trashed a file outside the temp dir")
    saved_data_home = os.environ.get("XDG_DATA_HOME")
    os.environ.pop("XDG_DATA_HOME", None)
    try:
        ok, detail = move_to_trash(trash_file, trash_root)
    finally:
        if saved_data_home is not None:
            os.environ["XDG_DATA_HOME"] = saved_data_home
    if not ok or trash_file.exists():
        _fail(f"gio trash {detail}")
    shutil.rmtree(trash_root, ignore_errors=True)

    def missing_gio(*_args, **_kwargs):
        raise FileNotFoundError("gio")

    fallback_root = Path(tempfile.mkdtemp(prefix="gstone-wot-fdtrash-"))
    fallback_data = fallback_root / "data"
    fallback_replays = fallback_root / "replays"
    fallback_data.mkdir()
    fallback_replays.mkdir()
    fallback_file = fallback_replays / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    fallback_file.write_text("temp copy\n", encoding="utf-8")
    os.environ["XDG_DATA_HOME"] = str(fallback_data)
    try:
        fallback_ok, fallback_detail = move_to_trash(fallback_file, fallback_replays, run=missing_gio)
    except Exception as exc:
        _fail(f"trash crashed without gio: {exc}")
    if not fallback_ok or fallback_file.exists():
        _fail(f"freedesktop trash {fallback_detail}")
    info_files = list((fallback_data / "Trash" / "info").glob("*.trashinfo"))
    trashed_files = list((fallback_data / "Trash" / "files").iterdir())
    if len(info_files) != 1 or len(trashed_files) != 1:
        _fail("freedesktop trash layout")
    info_text = info_files[0].read_text(encoding="utf-8")
    if not info_text.startswith("[Trash Info]\n") or "Path=" not in info_text or "DeletionDate=" not in info_text:
        _fail(f"trashinfo {info_text}")
    blocked = fallback_replays / "20240101_1201_ussr-R04_T-34_02_malinovka.wotreplay"
    blocked.write_text("leave me\n", encoding="utf-8")
    locked = fallback_root / "locked"
    locked.mkdir()
    os.chmod(locked, 0o500)
    os.environ["XDG_DATA_HOME"] = str(locked)
    try:
        blocked_ok, blocked_detail = move_to_trash(blocked, fallback_replays, run=missing_gio)
    except Exception as exc:
        os.chmod(locked, 0o700)
        _fail(f"trash crashed when it could not write: {exc}")
    os.chmod(locked, 0o700)
    if blocked_ok or not blocked.exists() or "Trash" not in blocked_detail:
        _fail(f"trash error {blocked_ok} {blocked_detail}")
    if saved_data_home is not None:
        os.environ["XDG_DATA_HOME"] = saved_data_home
    else:
        os.environ.pop("XDG_DATA_HOME", None)
    shutil.rmtree(fallback_root, ignore_errors=True)

    box = trash_question(None, trash_file.name)
    if box.defaultButton() is None or box.defaultButton().text() != "No":
        _fail("trash default")
    box.deleteLater()

    app = QApplication.instance()
    base = system_point_size()

    def _check_font(window: MainWindow, expected: int) -> None:
        named = {
            "list": window.table,
            "column header": window.table.horizontalHeader(),
            "title": window.header_title,
            "play": window.play_button,
            "filter": window.filter,
            "smaller": window.smaller,
            "larger": window.larger,
            "size label": window.size_label,
            "status": window.statusBar(),
            "menu bar": window.menuBar(),
        }
        for name, widget in named.items():
            found = widget.font().pointSize()
            if found != expected:
                _fail(f"{name} is {found} pt, expected {expected}")
        header_font = window.table.horizontalHeader().font()
        if header_font.bold() or header_font.weight() > QFont.Weight.Medium:
            _fail(f"column header weight {int(header_font.weight())}")
        if window.header_title.font().pointSize() != window.table.font().pointSize():
            _fail("title is a different size from the list")
        if window.size_label.text() != f"{expected} pt":
            _fail(f"pt label {window.size_label.text()}")
        for menu in window.menuBar().findChildren(QMenu):
            if menu.font().pointSize() != expected:
                _fail(f"menu {menu.title()} is {menu.font().pointSize()} pt")
        style = window.styleSheet()
        for marker in ("QHeaderView::section", "QLabel#headerTitle", "QStatusBar", "QPushButton#playButton", "QMenuBar"):
            block = style.split(marker, 1)[1].split("}", 1)[0]
            if f"font-size: {expected}pt" not in block:
                _fail(f"{marker} style is not {expected} pt: {block.strip()}")
        header_block = style.split("QHeaderView::section", 1)[1].split("}", 1)[0]
        if "font-weight: normal" not in header_block or "font-weight: bold" in header_block:
            _fail(f"column header style {header_block.strip()}")

    window = MainWindow(Store())
    window.store.set_paths(game, folder)
    window.reload()
    if window.table.rowCount() != 3:
        _fail(f"window rows {window.table.rowCount()}")
    if ACCENT != "#D6E9E6" or ACCENT_DARK != "#A9CFCA" or ON_ACCENT != FG or NOTE_BG != "#ECEAE4":
        _fail("accent colours")
    if ACCENT not in window.styleSheet() or "playButton" not in window.styleSheet():
        _fail("accent style")
    for retired in ("#E53935", "#DDE5B5", "#E7A8A6", "#B71C1C"):
        if retired in window.styleSheet():
            _fail(f"old colour {retired}")
    if not isinstance(window.table.itemDelegate(), ReplaySelection):
        _fail("selection delegate")
    window.table.selectRow(0)
    chosen = QStyleOptionViewItem()
    chosen.state = QStyle.StateFlag.State_Selected
    window.table.itemDelegate().initStyleOption(chosen, window.table.model().index(0, 0))
    if not chosen.font.bold():
        _fail("selection is not bold")
    if window.findChild(QWidget, "accentHeader") is None:
        _fail("accent header")
    if window.header_icon.pixmap().isNull():
        _fail("header icon")
    if window.play_button.objectName() != "playButton":
        _fail("play button")
    if window.table.item(0, 2).text() != "R109_T54S":
        _fail("window order")
    window.filter.setText("halluf")
    if window.table.rowCount() != 1:
        _fail("window filter")
    if window.store.qs.contains("font_pt"):
        _fail("font saved before a choice")
    _check_font(window, base)
    window.change_font(1)
    stepped = clamp_font(base + 1)
    if window.store.font_pt() != stepped:
        _fail(f"font plus {window.store.font_pt()} != {stepped}")
    _check_font(window, stepped)
    window.change_font(-1)
    if window.store.font_pt() != base:
        _fail(f"font minus {window.store.font_pt()}")
    _check_font(window, base)
    saved = clamp_font(base + 4)
    window.apply_font(saved, persist=True)
    if window.store.font_pt() != saved:
        _fail("saved font")
    _check_font(window, saved)
    window.apply_font(base, persist=True)
    _check_font(window, base)
    window.filter.setText("")
    window.apply_font(10, persist=False)
    app.processEvents()
    date_small = window.table.columnWidth(0)
    map_small = window.table.columnWidth(1)
    window.apply_font(24, persist=False)
    app.processEvents()
    if window.table.columnWidth(0) <= date_small or window.table.columnWidth(1) <= map_small:
        _fail(
            f"columns stayed narrow {date_small},{map_small} -> "
            f"{window.table.columnWidth(0)},{window.table.columnWidth(1)}"
        )
    window.apply_font(base, persist=True)
    window.filter.setText("halluf")

    def _radio_px(radio: QRadioButton) -> int:
        return radio.style().pixelMetric(QStyle.PixelMetric.PM_ExclusiveIndicatorWidth, None, radio)

    app.setFont(app_font(10))
    small_settings = SettingsDialog(window.store, window)
    small_px = _radio_px(small_settings.steam_radio)
    wine_small = _radio_px(small_settings.wine_radio)
    app.setFont(app_font(22))
    large_settings = SettingsDialog(window.store, window)
    large_px = _radio_px(large_settings.steam_radio)
    if small_px < 12 or large_px < small_px + 4 or wine_small != small_px or _radio_px(large_settings.wine_radio) != large_px:
        _fail(f"radio indicators {small_px}/{wine_small} -> {large_px}/{_radio_px(large_settings.wine_radio)}")
    small_settings.close()
    large_settings.close()
    app.setFont(app_font(base))

    setup = SetupDialog(
        [
            Install(Path("/tmp/wot-eu"), Path("/tmp/wot-eu/replays"), "steam", Path("/tmp/steam"), None),
            Install(Path("/tmp/wot-na"), Path("/tmp/wot-na/replays"), "steam", Path("/tmp/steam"), None),
        ]
    )
    setup.show()
    app.processEvents()
    highlight = setup.listing.palette().color(QPalette.ColorRole.Highlight)
    if highlight.name().lower() != QColor(ACCENT).name().lower():
        _fail(f"setup highlight {highlight.name()}")
    listing_style = setup.listing.styleSheet()
    if ACCENT not in listing_style or "item:selected" not in listing_style:
        _fail("setup list style")
    setup.listing.setCurrentRow(0)
    app.processEvents()
    item_rect = setup.listing.visualItemRect(setup.listing.item(0))
    shot = setup.listing.grab(item_rect)
    if shot.isNull() or shot.width() < 8 or shot.height() < 4:
        _fail("setup list grab")
    sample = shot.toImage().pixelColor(min(12, shot.width() - 1), shot.height() // 2)
    if sample.blue() > sample.red() + 25 and sample.blue() > sample.green() + 10:
        _fail(f"setup list blue {sample.red()} {sample.green()} {sample.blue()}")
    setup.close()
    about = AboutDialog(None)
    about.show()
    app.processEvents()
    about.adjustSize()
    app.processEvents()
    for label in about.findChildren(QLabel):
        if not label.text():
            continue
        needed = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
        if needed > 0 and label.height() + 2 < needed:
            _fail(f"clipped {label.objectName()} {label.height()} < {needed}")
    if about.findChild(QLabel, "aboutVersion").text() != "Version 1.9.3":
        _fail("about version")
    about_title = about.findChild(QLabel, "aboutTitle")
    about_version = about.findChild(QLabel, "aboutVersion")
    if about_title.font().pointSize() != base or about_version.font().pointSize() != base:
        _fail(
            f"about sizes {about_title.font().pointSize()} {about_version.font().pointSize()} expected {base}"
        )
    if f"font-size: {base}pt" not in about.styleSheet():
        _fail("about style size")
    icon_label = about.findChild(QLabel, "aboutIcon")
    if icon_label is None or icon_label.pixmap().isNull() or icon_label.pixmap().width() < 48:
        _fail("about icon")
    if ABOUT_DISCLAIMER not in about.findChild(QLabel, "aboutDisclaimer").text():
        _fail("disclaimer")
    if SUPPORT_URL not in about.findChild(QLabel, "aboutSupport").text():
        _fail("support")
    help_dialog = HelpDialog(None)
    help_dialog.show()
    app.processEvents()
    help_intro = help_dialog.findChild(QLabel, "helpIntro")
    if help_intro is None or help_intro.font().pointSize() != base:
        _fail("help size")
    if f"font-size: {base}pt" not in help_dialog.styleSheet():
        _fail("help style size")
    help_text = " ".join(label.text() for label in help_dialog.findChildren(QLabel))
    for phrase in (
        "Fast forward 20 seconds",
        "Pause or continue",
        "free camera",
        "Esc",
        "2013",
        "use your own keys instead",
    ):
        if phrase not in help_text:
            _fail(f"help missing {phrase}")
    if "can stop that replay action" in help_text:
        _fail("old help line")
    if "sniper" in help_text.casefold() or "middle-click" in help_text.casefold():
        _fail("help has extra keys")
    for label in help_dialog.findChildren(QLabel):
        if not label.text():
            continue
        needed = label.heightForWidth(max(label.width(), 200)) if label.wordWrap() else label.sizeHint().height()
        if needed > 0 and label.height() + 2 < needed:
            _fail(f"help clipped {label.text()}")
    foreign = tempfile.mkdtemp(prefix="gstone-wot-appdir-")
    check_bundled_xcb(foreign)
    marked = Path(tempfile.mkdtemp(prefix="gstone-wot-appdir-"))
    (marked / "usr/bin").mkdir(parents=True)
    (marked / "usr/bin/wot_replay_player.py").write_text("marker\n", encoding="utf-8")
    try:
        check_bundled_xcb(str(marked))
    except SystemExit as exc:
        if "xcb" not in str(exc):
            _fail(str(exc))
    else:
        _fail("xcb check missed a marked image")
    lib = marked / "usr/lib"
    lib.mkdir()
    for soname in XCB_SONAMES:
        (lib / soname).write_bytes(b"\n")
    check_bundled_xcb(str(marked))
    check_bundled_xcb()

    secret = Path.home().name
    home_game = Path.home() / ".wine/drive_c/Games/World_of_Tanks"
    if display_path(home_game) != "~/.wine/drive_c/Games/World_of_Tanks":
        _fail(f"display path {display_path(home_game)}")
    if secret and secret in display_path(home_game):
        _fail("username in display path")
    if secret and secret in hide_user(f"missing {home_game}"):
        _fail("username in message")
    if expand_path("~/.wine") != str(Path.home() / ".wine"):
        _fail("expand")
    if prefix_above_drive_c(home_game) != Path.home() / ".wine":
        _fail("drive_c prefix")
    runner_dir = Path(tempfile.mkdtemp(prefix="gstone-wot-winebin-"))
    wine_bin = runner_dir / "wine"
    wine_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    wine_bin.chmod(0o755)
    found_runner, runner_error = resolve_wine_runner("Wine", path_dirs=[str(runner_dir)])
    if runner_error or found_runner != str(wine_bin):
        _fail(f"wine case {found_runner} {runner_error}")
    _missing_runner, missing_error = resolve_wine_runner("not-a-real-wine", path_dirs=[str(runner_dir)])
    if not missing_error or "Wine runner" not in missing_error:
        _fail(f"missing runner {missing_error}")
    both_missing = wine_field_errors("", "")
    if not any("Wine prefix" in item for item in both_missing):
        _fail(f"prefix message {both_missing}")
    if not any("Wine runner" in item for item in both_missing):
        _fail(f"runner message {both_missing}")
    if wine_field_errors(str(runner_dir), str(wine_bin)):
        _fail("wine fields should pass")
    bad_prefix = wine_field_errors(str(runner_dir / "no-prefix"), str(wine_bin))
    if len(bad_prefix) != 1 or "Wine prefix" not in bad_prefix[0] or "Wine runner" in bad_prefix[0]:
        _fail(f"prefix box {bad_prefix}")
    if STARTING_TEXT != (
        "Starting World of Tanks... this can take a minute or two "
        "(first Wine run takes longer)"
    ):
        _fail("starting text")
    if LAUNCH_WAIT_SECONDS != 180:
        _fail("wait")
    lutris_home = Path(tempfile.mkdtemp(prefix="gstone-wot-lutris-"))
    lutris_wine = lutris_home / ".local/share/lutris/runners/wine/lutris-ge/bin/wine"
    lutris_wine.parent.mkdir(parents=True)
    lutris_wine.write_text("#!/bin/sh\n", encoding="utf-8")
    if suggested_wine_runner(lutris_home) != str(lutris_wine):
        _fail(f"lutris runner {suggested_wine_runner(lutris_home)}")
    home_label = install_label(make_install(home_game, "wine", None, Path.home() / ".wine"))
    if "~/.wine/drive_c/Games/World_of_Tanks" not in home_label or (secret and secret in home_label):
        _fail(f"label {home_label}")
    settings_store = Store()
    settings_store.write_settings(
        game=str(home_game),
        replays=str(home_game / "replays"),
        mode="steam",
        proton="",
        steam_root="",
        wine_prefix="",
        wine_runner="",
        extra_env="",
    )
    settings = SettingsDialog(settings_store, window)
    if settings.prefix.text() != "~/.wine":
        _fail(f"auto prefix {settings.prefix.text()}")
    visible_text = settings.game.text() + settings.prefix.text() + settings.runner.text()
    if secret and secret in visible_text:
        _fail(f"username in settings {visible_text}")
    settings.show()
    app.processEvents()
    if not settings.steam_box.isVisible() or settings.wine_box.isVisible():
        _fail("steam fields should show")
    settings.wine_radio.setChecked(True)
    app.processEvents()
    if not settings.wine_box.isVisible() or settings.steam_box.isVisible():
        _fail("wine fields should show")
    hint_text = " ".join(item.text() for item in settings.findChildren(QLabel))
    if WINE_PREFIX_HINT not in hint_text or WINE_RUNNER_HINT not in hint_text:
        _fail("wine hints")
    if secret and secret in hint_text:
        _fail("username in hints")
    button_text = [item.text() for item in settings.findChildren(QPushButton)]
    if MENU_ADD not in button_text or MENU_REMOVE not in button_text:
        _fail(f"menu buttons {button_text}")
    settings.close()
    settings.deleteLater()
    app.processEvents()

    old_desktop = user_desktop_file()
    old_desktop.parent.mkdir(parents=True, exist_ok=True)
    old_text = "X-AppImage-Version=0.2\n"
    old_desktop.write_text(old_text, encoding="utf-8")
    window.store.set_menu_choice("no")
    apply_saved_menu(window.store)
    if old_desktop.read_text(encoding="utf-8") != old_text:
        _fail("menu updated after No")
    window.store.set_menu_choice("yes")
    apply_saved_menu(window.store)
    written = old_desktop.read_text(encoding="utf-8")
    if "X-AppImage-Version=1.9.3" not in written or "MimeType" in written:
        _fail("menu was not updated after Yes")
    remove_user_desktop()
    if old_desktop.exists() or user_icon_file().exists():
        _fail("menu entry was not removed")
    window.store.set_menu_choice("")
    ask_menu_on_first_run(window.store, window)
    if old_desktop.exists():
        _fail("self-test wrote a menu entry")

    question = None
    screen = app.primaryScreen().availableGeometry()
    window.setGeometry(
        screen.x() + 30,
        screen.y() + 30,
        min(700, screen.width() - 60),
        min(480, screen.height() - 60),
    )
    window.show()
    app.processEvents()
    window.table.selectRow(0)
    app.processEvents()
    view = window.table.viewport().grab().toImage()
    marker = 0
    for y in range(2, min(18, view.height())):
        for x in range(0, min(5, view.width())):
            pixel = view.pixelColor(x, y)
            if pixel.red() < 50 and pixel.green() < 50 and pixel.blue() < 50:
                marker += 1
    if marker < 8:
        _fail(f"selection marker {marker}")
    svg_text = icon_path().read_text(encoding="utf-8")
    if GLOW not in svg_text or 'id="letter"' not in svg_text:
        _fail("icon svg")
    if "#E53935" in svg_text or "#FFE566" in svg_text or "#F2D24E" in svg_text:
        _fail("old icon colour")
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(icon_path()))
    if not renderer.isValid():
        _fail("icon render")
    image = QImage(64, 64, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    red = grey = yellow = teal = 0
    for y in range(64):
        for x in range(64):
            color = image.pixelColor(x, y)
            if color.alpha() < 40:
                continue
            red_value, green_value, blue_value = color.red(), color.green(), color.blue()
            if red_value > 200 and green_value > 170 and blue_value < 140:
                yellow += 1
            if red_value > 170 and green_value < 100 and blue_value < 100:
                red += 1
            if (
                y >= 36
                and green_value > red_value + 30
                and blue_value > red_value + 20
                and green_value > 110
                and blue_value > 100
                and red_value < 160
            ):
                teal += 1
            if 70 < red_value < 190 and abs(red_value - green_value) < 25 and abs(green_value - blue_value) < 25:
                grey += 1
    if yellow:
        _fail(f"icon still yellow {yellow}")
    if red:
        _fail(f"icon still red {red}")
    if teal < 8:
        _fail(f"icon glow {teal}")
    if grey < 20:
        _fail(f"icon stone {grey}")
    for point_size in (14, 22):
        app.setFont(app_font(point_size))
        question = menu_question_box(window)
        question.show()
        app.processEvents()
        if question.windowTitle() != MENU_DIALOG_TITLE:
            _fail(f"menu title {question.windowTitle()}")
        if question.width() < 420:
            _fail(f"menu width {question.width()} at {point_size}")
        title_width = QFontMetrics(app_font(point_size)).horizontalAdvance(MENU_DIALOG_TITLE)
        if question.width() < title_width:
            _fail(f"menu title wider than dialog at {point_size}")
        question_label = question.findChild(QLabel, "menuQuestion")
        if question_label is None or question_label.text() != MENU_QUESTION or not question_label.wordWrap():
            _fail("menu text")
        if question_label.font().pointSize() != point_size:
            _fail(f"menu font {question_label.font().pointSize()} at {point_size}")
        needed = question_label.heightForWidth(question_label.width())
        if needed > 0 and question_label.height() + 2 < needed:
            _fail(f"menu clipped at {point_size} {question_label.height()} < {needed}")
        if question.windowModality() != Qt.WindowModality.ApplicationModal or not question.isModal():
            _fail("menu is not modal")
        if not (question.windowFlags() & Qt.WindowType.WindowStaysOnTopHint):
            _fail("menu is not on top")
        if question.parentWidget() is not window:
            _fail("menu parent")
        names = [item.text() for item in question.findChildren(QPushButton)]
        if names != ["Yes", "No"] or not question.findChild(QPushButton, "menuNo").isDefault():
            _fail(f"menu buttons {names}")
        dialog_center = question.frameGeometry().center()
        parent_center = window.frameGeometry().center()
        if abs(dialog_center.x() - parent_center.x()) > 24 or abs(dialog_center.y() - parent_center.y()) > 40:
            _fail(
                f"menu position {dialog_center.x()},{dialog_center.y()} "
                f"parent {parent_center.x()},{parent_center.y()} at {point_size}"
            )
        question.close()
        question.deleteLater()
        app.processEvents()

    window.close()
    if not window.store.qs.value("geometry"):
        _fail("geometry was not saved")
    about.close()
    help_dialog.close()
    print("self-test ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    testing = "--self-test" in args
    if testing:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="gstone-wot-config-")
        os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="gstone-wot-data-")
        os.environ["GSTONE_WOT_SELF_TEST"] = "1"
    else:
        prefer_x11_platform()
    app = QApplication([sys.argv[0]])
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_TITLE)
    app.setDesktopFileName(APP_ID)
    remember_system_font(QFont(app.font()))
    load_fonts()
    if testing:
        return self_test()
    store = Store()
    app.setFont(app_font(store.font_pt()))
    if icon_path().is_file():
        app.setWindowIcon(QIcon(str(icon_path())))
    if not store.ready():
        if not ensure_setup(store):
            return 0
    window = MainWindow(store)
    window.show()
    # Ask after the window is on screen, so the question cannot open behind it.
    QTimer.singleShot(0, lambda: ask_menu_on_first_run(store, window))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
