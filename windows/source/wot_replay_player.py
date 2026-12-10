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

"""List World of Tanks replays and play one. Windows. No network calls."""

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

APP_VERSION = "2.0.2"
APP_ID = "gstone-wot-replay-player"
APP_TITLE = "gStone WoT Replay Player"
MENU_ADD = "Add to menu"
MENU_REMOVE = "Remove from menu"
SUPPORT_URL = "https://ko-fi.com/fletchgstoneapps"
GAME_CENTER_DIR = Path(r"C:\Games\World_of_Tanks")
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

ABOUT_CREDIT = (
    "Designed and tested by Fletch, built with the help of Manny "
    "and with the help of AI coding tools."
)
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
STARTING_TEXT = "Starting World of Tanks... this can take a minute or two."
LAUNCH_WAIT_SECONDS = 180
STEAM_WAIT_SECONDS = 180
STEAM_SETTLE_SECONDS = 5
HELP_SMARTSCREEN = (
    'Windows may say "Windows protected your PC" the first time this program opens. '
    "Click More info, then Run anyway."
)
HELP_UNINSTALL = (
    "To uninstall, open Settings, then Apps, then Installed apps, "
    "choose gStone WoT Replay Player, and choose Uninstall. "
    'It asks "Also remove your settings?" No is the default, so your settings stay. '
    "Uninstall does not remove replays or the game."
)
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

REGION_ORDER = {"eu": 0, "na": 1, "asia": 2}
SKIP_REGION_NAMES = {"ru", "cn"}
ENGINE_DIR_NAMES = {"win32", "win64"}
FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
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
    ".trash",
    ".trash-1000",
    "$recycle.bin",
    "recovery",
    "system volume information",
    "windows",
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


def bundle_dir() -> Path:
    """Folder that holds the fonts and the icon. Beside the exe when packaged."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def source_dir() -> Path:
    return bundle_dir()


def appdata_dir() -> Path:
    """Roaming AppData. The self-test points this at a temporary folder."""
    raw = os.environ.get("APPDATA", "").strip()
    if raw:
        return Path(raw)
    return Path.home() / "AppData" / "Roaming"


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
    return appdata_dir() / APP_ID


def cache_dir() -> Path:
    raw = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(raw) if raw else Path.home() / "AppData" / "Local"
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


def steam_root_candidates() -> list[Path]:
    """Usual Steam folders, plus the folder recorded by the Steam client."""
    found: list[Path] = []

    def add(path: Path) -> None:
        if path not in found:
            found.append(path)

    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        raw = os.environ.get(key, "").strip()
        if raw:
            add(Path(raw) / "Steam")
    add(Path(r"C:\Program Files (x86)\Steam"))
    add(Path(r"C:\Program Files\Steam"))
    for path in _steam_roots_from_registry():
        add(path)
    return found


def _steam_roots_from_registry() -> list[Path]:
    if sys.platform != "win32":
        return []
    import winreg

    found: list[Path] = []
    keys = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
    )
    for hive, subkey in keys:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _kind = winreg.QueryValueEx(key, "SteamPath")
        except OSError:
            continue
        text = str(value).strip()
        if text:
            found.append(Path(text))
    return found


def region_title(name: str) -> str | None:
    """EU, NA, or ASIA when the folder is a region or a World_of_Tanks_EU style name."""
    folded = name.casefold()
    if folded in REGION_ORDER or folded in {"ct", "ko"}:
        return folded.upper()
    for suffix, title in (("_eu", "EU"), ("_na", "NA"), ("_asia", "ASIA")):
        if folded.endswith(suffix):
            return title
    return None


def region_rank(name: str) -> int:
    title = region_title(name)
    order = {"EU": 0, "NA": 1, "ASIA": 2, "CT": 3, "KO": 4}
    if title is None:
        return 50
    return order.get(title, 50)


def game_center_folders(games_dirs: list[Path]) -> list[Path]:
    """Every Games folder named World_of_Tanks*. Lesta / RU is left out."""
    found: list[Path] = []
    for games in games_dirs:
        if not games.is_dir():
            continue
        try:
            children = list(games.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            if not child.name.casefold().startswith("world_of_tanks"):
                continue
            if _is_lesta_or_ru(child):
                continue
            found.append(child)
    found.sort(key=lambda path: (region_rank(path.name), path.name.casefold()))
    return found


def game_center_candidates() -> list[Path]:
    """Wargaming folders on C:\\ and every other ready drive. Lesta / RU is left out."""
    drives = ready_drives()
    if not drives:
        drives = [Path("C:/")]
    return game_center_folders([drive / "Games" for drive in drives])


def _is_lesta_or_ru(path: Path) -> bool:
    parts = [part.casefold() for part in path.parts]
    if any(part in {"world_of_tanks_ru", "mir_tankov"} for part in parts):
        return True
    return path.name.casefold() in SKIP_REGION_NAMES


def _is_engine_dir(path: Path) -> bool:
    """win64 and win32 ship their own WorldOfTanks.exe. They are not another install."""
    return path.name.casefold() in ENGINE_DIR_NAMES


def _under(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
    except ValueError:
        return False
    return child != parent


def _norm_key(path: Path) -> str:
    try:
        text = os.path.normpath(str(path.resolve()))
    except OSError:
        text = os.path.normpath(str(path))
    return os.path.normcase(text)


def path_is_within(child: Path, parent: Path) -> bool:
    """True when child is parent, or a folder inside parent."""
    child_key = _norm_key(child)
    parent_key = _norm_key(parent)
    if not child_key or not parent_key or child_key == parent_key:
        return child_key == parent_key and bool(child_key)
    prefix = parent_key if parent_key.endswith(os.sep) else parent_key + os.sep
    return child_key.startswith(prefix)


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


def _path_has_steam_wot(game_dir: Path) -> bool:
    """True when the folder sits in a Steam copy of World of Tanks."""
    parts = [part.casefold() for part in game_dir.parts]
    if "steamapps" not in parts:
        return False
    return any(part == "world of tanks" or part.startswith("world_of_tanks") for part in parts)


def steam_root_for_game(
    game_dir: Path,
    *,
    saved_steam_root: Path | None = None,
    steam_roots: list[Path] | None = None,
) -> Path | None:
    """Steam client folder when this game is a Steam install. None for Wargaming.

    The saved kind is not enough. A Wargaming install used to be read back as steam.
    The game folder has to sit under a Steam library, or under steamapps.
    """
    roots: list[Path] = []
    if saved_steam_root is not None and str(saved_steam_root).strip() not in {"", "."}:
        roots.append(saved_steam_root)
    extra = steam_root_candidates() if steam_roots is None else steam_roots
    for root in extra:
        if all(_norm_key(root) != _norm_key(old) for old in roots):
            roots.append(root)
    existing = [root for root in roots if root.exists()]
    for root in existing:
        for library in library_paths(root):
            tree = library / "steamapps" / "common" / "World of Tanks"
            if path_is_within(game_dir, tree):
                return root
    if _path_has_steam_wot(game_dir):
        for root in existing:
            if (root / "steam.exe").is_file():
                return root
    return None


def _looks_like_wargaming(game_dir: Path) -> bool:
    name = game_dir.name.casefold()
    parent = game_dir.parent.name.casefold()
    return name.startswith("world_of_tanks") or parent.startswith("world_of_tanks")


def classify_install(
    game_dir: Path,
    *,
    steam_roots: list[Path] | None = None,
) -> tuple[str, Path | None]:
    """Return install kind and Steam root from the game folder itself."""
    root = steam_root_for_game(game_dir, steam_roots=steam_roots)
    if root is not None:
        return "steam", root
    if _looks_like_wargaming(game_dir):
        return "gamecenter", None
    return "game", None


def installs_from_wot_tree(tree: Path, steam_root: Path | None, kind: str) -> list[Install]:
    """One install for the folder that holds WorldOfTanks.exe. Nothing inside that folder counts again."""
    if not tree.is_dir() or _is_lesta_or_ru(tree) or _is_engine_dir(tree):
        return []
    dirs: list[Path] = []
    if (tree / "WorldOfTanks.exe").is_file():
        dirs.append(tree)
    else:
        try:
            children = list(tree.iterdir())
        except OSError:
            children = []
        for child in children:
            if not child.is_dir() or _is_lesta_or_ru(child) or _is_engine_dir(child):
                continue
            if (child / "WorldOfTanks.exe").is_file():
                dirs.append(child)
    found = [make_install(game, kind, steam_root, None) for game in dirs]
    found.sort(key=lambda inst: (region_rank(inst.game_dir.name), inst.game_dir.name.casefold()))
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
            dirnames[:] = [name for name in dirnames if name.casefold() not in WALK_PRUNE]
        if "WorldOfTanks.exe" in filenames:
            found.append(Path(dirpath))
    return found


def discover_installs(
    extra_trees: list[Path] | None = None,
    steam_roots: list[Path] | None = None,
    game_centers: list[Path] | None = None,
) -> list[Install]:
    """Find Game Center and Steam installs. Lesta / RU is never added."""
    found: list[Install] = []
    seen: set[Path] = set()

    def add(inst: Install) -> None:
        if _is_lesta_or_ru(inst.game_dir):
            return
        try:
            key = inst.game_dir.resolve()
        except OSError:
            key = inst.game_dir
        if key in seen:
            return
        seen.add(key)
        found.append(inst)

    roots = steam_root_candidates() if steam_roots is None else steam_roots
    centers = game_center_candidates() if game_centers is None else game_centers
    for steam_root in roots:
        if not steam_root.exists():
            continue
        for library in library_paths(steam_root):
            tree = library / "steamapps" / "common" / "World of Tanks"
            for inst in installs_from_wot_tree(tree, steam_root, "steam"):
                add(inst)
    for center in centers:
        for inst in installs_from_wot_tree(center, None, "gamecenter"):
            add(inst)
    for tree in extra_trees or []:
        for inst in installs_from_wot_tree(tree, None, "game"):
            add(inst)
    found = [inst for inst in found if not _inside_another_install(inst, found)]
    found.sort(
        key=lambda inst: (
            0 if inst.kind == "gamecenter" else 1,
            region_rank(inst.game_dir.name),
            str(inst.game_dir).casefold(),
        )
    )
    return found


def _inside_another_install(inst: Install, installs: list[Install]) -> bool:
    """True when this folder sits inside an install already found."""
    try:
        key = inst.game_dir.resolve()
    except OSError:
        key = inst.game_dir
    for other in installs:
        if other is inst:
            continue
        try:
            parent = other.game_dir.resolve()
        except OSError:
            parent = other.game_dir
        if _under(key, parent):
            return True
    return False


def discover_installs_for_user() -> list[Install]:
    return discover_installs()


def replay_count(folder: Path) -> int | None:
    if not folder.is_dir():
        return None
    try:
        return sum(1 for path in folder.iterdir() if path.is_file() and path.suffix.casefold() == ".wotreplay")
    except OSError:
        return None


def install_source(kind: str) -> str:
    if kind == "steam":
        return "Steam"
    if kind == "gamecenter":
        return "Wargaming"
    return ""


def install_label(inst: Install) -> str:
    title = region_title(inst.game_dir.name)
    source = install_source(inst.kind)
    if title is None and inst.kind == "gamecenter":
        title = "Game Center"
    elif title is None and inst.kind == "steam":
        title = "Steam"
    elif title is None:
        title = "Game"
    if source and source.casefold() not in title.casefold():
        title = f"{title} ({source})"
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


def ready_drives() -> list[Path]:
    """Drive letters that are present, such as C:\\ and D:\\."""
    if sys.platform != "win32":
        return []
    import string

    found: list[Path] = []
    for letter in string.ascii_uppercase:
        drive = Path(f"{letter}:\\")
        if drive.exists():
            found.append(drive)
    return found


def search_roots_from_drives(home: Path, drives: list[Path]) -> list[Path]:
    """Home folder, then each ready drive that is not already inside that home folder."""
    roots = [home]
    seen: list[Path] = []
    if home.exists():
        try:
            seen.append(home.resolve())
        except OSError:
            seen.append(home)
    else:
        seen.append(home)
    for drive in drives:
        if not drive.is_dir():
            continue
        try:
            resolved = drive.resolve()
        except OSError:
            continue
        if any(resolved == old or _under(resolved, old) or _under(old, resolved) for old in seen):
            continue
        roots.append(drive)
        seen.append(resolved)
    return roots


def replay_search_roots(
    home: Path,
    drives: list[Path],
    steam_roots: list[Path] | None = None,
    game_centers: list[Path] | None = None,
) -> list[Path]:
    """Steam and Wargaming replay folders first, then a full drive walk.

    Install-time detection already reads Steam's libraryfolders.vdf. Search uses
    that same list so a library on another drive is found before any drive walk.
    """
    ordered: list[Path] = []
    seen: list[str] = []

    def add(path: Path) -> None:
        key = _norm_key(path)
        if not key or key in seen:
            return
        if any(path_is_within(path, Path(old)) for old in seen):
            return
        seen.append(key)
        ordered.append(path)

    found = discover_installs(steam_roots=steam_roots, game_centers=game_centers)
    for inst in found:
        if inst.replays_dir.is_dir():
            add(inst.replays_dir)
        else:
            add(inst.game_dir)
    roots = steam_root_candidates() if steam_roots is None else steam_roots
    for steam_root in roots:
        if not steam_root.exists():
            continue
        for library in library_paths(steam_root):
            add(library / "steamapps" / "common" / "World of Tanks")
    centers = game_center_candidates() if game_centers is None else game_centers
    for center in centers:
        add(center)
    for root in search_roots_from_drives(home, drives):
        add(root)
    return ordered


def search_roots() -> list[Path]:
    return replay_search_roots(Path.home(), ready_drives())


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
            dirnames[:] = [name for name in dirnames if name.casefold() not in SEARCH_PRUNE]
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
    """Replay path for WorldOfTanks.exe. Relative inside the game folder, otherwise absolute."""
    replay_text = os.path.normpath(str(replay.resolve()))
    game_text = os.path.normpath(str(game_dir.resolve()))
    replay_cmp = replay_text.casefold()
    game_cmp = game_text.casefold()
    if replay_cmp == game_cmp:
        return ""
    prefix = game_text if game_text.endswith("\\") or game_text.endswith("/") else game_text + os.sep
    prefix_cmp = prefix.casefold()
    if replay_cmp.startswith(prefix_cmp):
        return replay_text[len(prefix) :].replace("/", "\\")
    return replay_text.replace("/", "\\")


def make_launch_plan(
    *,
    game_dir: Path,
    replay: Path,
    extra_env: str,
    base_env: dict[str, str] | None = None,
    kind: str = "",
    steam_root: Path | None = None,
    steam_roots: list[Path] | None = None,
) -> LaunchPlan:
    """Run WorldOfTanks.exe with the replay path, from the game folder.

    A Steam install also names steam.exe. The game is still started directly once
    Steam is running. Launching through steam.exe -applaunch does not reliably
    pass the replay path. `kind` is ignored on purpose: a saved mode of steam is
    not proof, because Wargaming installs used to be read back as steam.
    """
    del kind
    empty = LaunchPlan([], "", {}, "", False, [])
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
    env = dict(os.environ if base_env is None else base_env)
    env.update(extra)
    win = windows_replay(replay, game_dir)
    empty.cmd = [str(exe), win] if win else [str(exe)]
    empty.cwd = str(game_dir)
    empty.env = env
    root = steam_root_for_game(game_dir, saved_steam_root=steam_root, steam_roots=steam_roots)
    if root is None:
        empty.needs_steam = False
        empty.steam_cmd = []
        return empty
    empty.needs_steam = True
    empty.steam_cmd = [str(root / "steam.exe")]
    return empty


def steam_client_ready(running: bool, active_user: int | None) -> bool:
    """True when Steam is up far enough to launch World of Tanks.

    active_user 0 means the client is open and nobody is logged in yet.
    None means the registry could not be read, so the process is enough.
    """
    if not running:
        return False
    if active_user is None:
        return True
    return active_user > 0


def steam_active_user() -> int | None:
    """Logged-in Steam user id, or 0 when Steam is open with no user yet."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
            value, _kind = winreg.QueryValueEx(key, "ActiveUser")
    except OSError:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def steam_process_running(run=None) -> bool:
    """True when steam.exe is running. WebHelper is not counted on its own."""
    if run is not None:
        return bool(run("steam.exe"))
    return _image_is_running("steam.exe")


def replay_key_allowed(
    *,
    block_play: bool,
    modal_open: bool,
    window_active: bool,
    list_focused: bool,
    now: float,
    ignore_until: float,
) -> bool:
    """Enter plays a replay only from the focused list, with no dialog in the way."""
    if block_play or modal_open or not window_active or not list_focused:
        return False
    if now < ignore_until:
        return False
    return True


def next_launch_step(needs_steam: bool, running: bool, active_user: int | None) -> str:
    """What to do before the replay starts: start-steam, wait-steam, or start-game."""
    if not needs_steam or steam_client_ready(running, active_user):
        return "start-game"
    if running:
        return "wait-steam"
    return "start-steam"


def steam_settled(ready_since: float, now: float) -> bool:
    """True once Steam has stayed ready long enough to accept the game."""
    if ready_since <= 0:
        return False
    return now - ready_since >= STEAM_SETTLE_SECONDS


def _self_test_blocks_launch() -> None:
    if os.environ.get("GSTONE_WOT_SELF_TEST") == "1":
        raise SystemExit("self-test tried to launch the game")


def _windows_creation_flags() -> int:
    """Detach the game from this window so closing the player leaves the game open."""
    if sys.platform != "win32":
        return 0
    return int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200))


def start_steam(plan: LaunchPlan) -> str:
    """Start the Steam client. Does not start the game."""
    _self_test_blocks_launch()
    if not plan.steam_cmd:
        return "Steam was not found. Open Steam, then play the replay."
    steam_exe = Path(plan.steam_cmd[0])
    if not steam_exe.is_file():
        return "Steam was not found. Open Steam, then play the replay."
    flags = _windows_creation_flags()
    try:
        kwargs = {
            "cwd": str(steam_exe.parent),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if flags:
            kwargs["creationflags"] = flags
        subprocess.Popen(plan.steam_cmd, **kwargs)
    except OSError as exc:
        return str(exc)
    return ""


def spawn(plan: LaunchPlan) -> str:
    _self_test_blocks_launch()
    log_file = cache_dir() / "launch.log"
    flags = _windows_creation_flags()
    try:
        with log_file.open("ab", buffering=0) as log:
            kwargs = {
                "cwd": plan.cwd,
                "env": plan.env,
                "stdin": subprocess.DEVNULL,
                "stdout": log,
                "stderr": subprocess.STDOUT,
            }
            if flags:
                kwargs["creationflags"] = flags
            subprocess.Popen(plan.cmd, **kwargs)
    except OSError as exc:
        return str(exc)
    return ""


def game_is_running(run=None) -> bool:
    """True when WorldOfTanks.exe is already open."""
    if run is not None:
        return bool(run("WorldOfTanks.exe"))
    return _image_is_running("WorldOfTanks.exe")


def _image_is_running(image: str) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    invalid = ctypes.c_void_p(-1).value
    if snapshot == invalid:
        return False
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    try:
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return False
        wanted = image.casefold()
        while True:
            if str(entry.szExeFile).casefold() == wanted:
                return True
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                return False
    finally:
        kernel32.CloseHandle(snapshot)


def recycle_flags() -> int:
    """ALLOWUNDO moves the file to the Recycle Bin. It is never a hard delete."""
    return FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI


def shell_recycle(target: Path) -> tuple[bool, str]:
    """Ask Windows to put one file in the Recycle Bin."""
    if sys.platform != "win32":
        return False, "Could not move that replay to the Recycle Bin."
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    file_path = os.path.normpath(str(target.resolve()))
    # SHFileOperation wants a double-null-terminated list of paths.
    buffer = ctypes.create_unicode_buffer(file_path + "\0")
    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buffer, ctypes.c_wchar_p)
    op.pTo = None
    op.fFlags = recycle_flags()
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted:
        return False, "Could not move that replay to the Recycle Bin."
    return True, ""


def move_to_recycle(path: Path, replays_dir: Path, recycle=None) -> tuple[bool, str]:
    """Move one replay from the replays folder to the Recycle Bin."""
    try:
        target = path.resolve()
        root = replays_dir.resolve()
    except OSError as exc:
        return False, str(exc)
    if target.suffix.casefold() != ".wotreplay" or not target.is_file():
        return False, "Only a replay file can be moved to the Recycle Bin."
    try:
        target.relative_to(root)
    except ValueError:
        return False, "That file is outside the replays folder."
    mover = shell_recycle if recycle is None else recycle
    try:
        return mover(target)
    except Exception as exc:
        return False, f"Could not move that replay to the Recycle Bin. {exc}"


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

    def install_kind(self) -> str:
        raw = self._text("mode").strip().casefold()
        if raw in {"steam", "gamecenter", "game", "wine"}:
            return raw
        return ""

    def mode(self) -> str:
        """Saved install kind. A Wargaming install stays gamecenter, not steam."""
        return self.install_kind()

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

    def desktop_choice(self) -> str:
        raw = self._text("desktop_choice").strip().casefold()
        return raw if raw in {"yes", "no"} else ""

    def set_desktop_choice(self, choice: str) -> None:
        self.qs.setValue("desktop_choice", choice)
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

    def _store_game(self, game: str, replays: str, extra_env: str | None) -> None:
        kind, root = classify_install(Path(game)) if game.strip() else ("", None)
        self.qs.setValue("game_dir", game)
        self.qs.setValue("replays_dir", replays)
        if kind:
            self.qs.setValue("mode", kind)
        self.qs.setValue("steam_root", "" if root is None else str(root))
        if extra_env is not None:
            self.qs.setValue("extra_env", extra_env)
        self.qs.sync()

    def set_paths(self, game: Path, replays: Path) -> None:
        self._store_game(str(game), str(replays), None)

    def set_install(self, inst: Install) -> None:
        self.qs.setValue("game_dir", str(inst.game_dir))
        self.qs.setValue("replays_dir", str(inst.replays_dir))
        self.qs.setValue("mode", inst.kind)
        self.qs.setValue("steam_root", "" if inst.steam_root is None else str(inst.steam_root))
        self.qs.sync()

    def write_settings(
        self,
        *,
        game: str,
        replays: str,
        extra_env: str,
    ) -> None:
        self._store_game(game, replays, extra_env)


def expand_path(text: str) -> str:
    """Turn a typed ~/path into an absolute path. A normal Windows path is kept."""
    raw = text.strip().strip('"')
    if raw == "~":
        return str(Path.home())
    if raw.startswith("~/") or raw.startswith("~\\"):
        return str(Path.home() / raw[2:])
    return raw


def display_path(path: str | Path) -> str:
    """Show a path under the home folder as ~/. The username stays hidden."""
    text = expand_path(str(path))
    if not text:
        return ""
    home = str(Path.home())
    if not home or home in {"/", "\\"}:
        return text
    folded = text.casefold()
    home_folded = home.casefold()
    if folded == home_folded:
        return "~"
    for sep in ("/", "\\"):
        if folded.startswith(home_folded + sep):
            return "~" + text[len(home) :]
    return text


def hide_user(text: str) -> str:
    """Replace the home folder in a message so the username is not shown."""
    home = str(Path.home())
    if not home or home in {"/", "\\"}:
        return text
    variants = []
    for item in {home, home.replace("/", "\\"), home.replace("\\", "/")}:
        if item and item not in variants:
            variants.append(item)
    result = text
    for variant in variants:
        needle = variant.casefold()
        if not needle:
            continue
        folded = result.casefold()
        pieces: list[str] = []
        index = 0
        while True:
            at = folded.find(needle, index)
            if at < 0:
                pieces.append(result[index:])
                break
            pieces.append(result[index:at])
            pieces.append("~")
            index = at + len(needle)
        result = "".join(pieces)
    return result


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
    title = QLabel("Searching Steam libraries, Wargaming folders, and ready drives for replays.")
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


def browse_start_dir(replays_text: str, game_text: str) -> Path | None:
    """Folder the replays Browse button should open. The app folder is not used."""
    replays = Path(expand_path(replays_text)) if replays_text.strip() else None
    game = Path(expand_path(game_text)) if game_text.strip() else None
    if replays is not None and replays.is_dir():
        return replays
    if game is not None and game.is_dir():
        return game
    return None


def pick_directory(parent: QWidget | None, title: str, start: Path | None = None) -> Path | None:
    if start is not None and start.is_dir():
        start_dir = str(start)
    elif start is not None and start.parent.is_dir():
        start_dir = str(start.parent)
    else:
        home = Path.home()
        start_dir = str(home) if home.is_dir() else ""
    chosen = QFileDialog.getExistingDirectory(parent, title, start_dir)
    if not chosen:
        return None
    return Path(chosen)


def pick_file(parent: QWidget | None, title: str) -> str:
    chosen, _selected = QFileDialog.getOpenFileName(parent, title)
    return chosen


def ask_game_folder(parent: QWidget | None, start: Path | None = None) -> Path | None:
    while True:
        folder = pick_directory(parent, "Folder that contains WorldOfTanks.exe", start)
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
        smartscreen = QLabel(HELP_SMARTSCREEN)
        smartscreen.setObjectName("helpSmartScreen")
        smartscreen.setWordWrap(True)
        smartscreen.setFont(app_font(point_size))
        layout.addWidget(smartscreen)
        uninstall = QLabel(HELP_UNINSTALL)
        uninstall.setObjectName("helpUninstall")
        uninstall.setWordWrap(True)
        uninstall.setFont(app_font(point_size))
        layout.addWidget(uninstall)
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
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl(SUPPORT_URL))


def trash_question(parent: QWidget | None, filename: str) -> QMessageBox:
    box = QMessageBox(parent)
    box.setWindowTitle(APP_TITLE)
    box.setIcon(QMessageBox.Icon.Question)
    box.setText("Move this replay to the Recycle Bin?")
    box.setInformativeText(filename)
    yes = box.addButton("Move to Recycle Bin", QMessageBox.ButtonRole.YesRole)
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
        self.advanced = QPushButton("Advanced")
        self.advanced.setObjectName("advancedLaunch")
        self.advanced.setCheckable(True)
        self.advanced.setChecked(False)
        self.advanced.toggled.connect(self._toggle_advanced)
        layout.addWidget(self.advanced)
        self.extra_label = QLabel("Extra launch environment")
        self.extra_label.setObjectName("extraEnvLabel")
        layout.addWidget(self.extra_label)
        self.extra = QPlainTextEdit(store.extra_env())
        self.extra.setObjectName("extraEnv")
        self.extra.setPlaceholderText("One NAME=value on each line. Leave this empty for a normal launch.")
        self.extra.setTabChangesFocus(True)
        self.extra.setMinimumHeight(90)
        layout.addWidget(self.extra)
        self.extra_hint = QLabel("Optional. These values are added only to the game launch.")
        self.extra_hint.setWordWrap(True)
        layout.addWidget(self.extra_hint)
        self._toggle_advanced(False)
        search = QPushButton("Search my drives")
        search.clicked.connect(self._search)
        layout.addWidget(search)
        layout.addWidget(QLabel("Start menu"))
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
        self.resize(720, 420)

    def _path_row(
        self,
        layout: QVBoxLayout,
        label: str,
        value: str,
        browse,
        directory: bool = True,
    ) -> QLineEdit:
        layout.addWidget(QLabel(label))
        row = QHBoxLayout()
        edit = QLineEdit(display_path(value))
        button = QPushButton("Browse…")
        button.clicked.connect(browse)
        row.addWidget(edit, 1)
        row.addWidget(button)
        layout.addLayout(row)
        edit.setProperty("directory", directory)
        return edit

    def _toggle_advanced(self, open_section: bool) -> None:
        self.extra_label.setVisible(open_section)
        self.extra.setVisible(open_section)
        self.extra_hint.setVisible(open_section)

    def _browse_game(self) -> None:
        folder = ask_game_folder(self, browse_start_dir("", self.game.text()))
        if folder is not None:
            self.game.setText(display_path(folder))

    def _browse_replays(self) -> None:
        folder = pick_directory(
            self,
            "Replays folder",
            browse_start_dir(self.replays.text(), self.game.text()),
        )
        if folder is not None:
            self.replays.setText(display_path(folder))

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
        self.store.write_settings(
            game=str(game),
            replays=str(replays),
            extra_env=self.extra.toPlainText(),
        )
        self.accept()

    def _add_menu(self) -> None:
        self.store.set_menu_choice("yes")
        install_shortcut("start")
        QMessageBox.information(self, APP_TITLE, "gStone WoT Replay Player is in the Start menu.")

    def _remove_menu(self) -> None:
        self.store.set_menu_choice("no")
        self.store.set_desktop_choice("no")
        remove_user_shortcuts()
        QMessageBox.information(self, APP_TITLE, "gStone WoT Replay Player was removed from the Start menu.")


class MainWindow(QMainWindow):
    def __init__(self, store: Store) -> None:
        super().__init__()
        self.store = store
        self._entries: list[Replay] = []
        self._busy = False
        self._block_play = False
        self._ignore_enter_until = 0.0
        self._steam_ready_since = 0.0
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
        self.play_button.setAutoDefault(False)
        self.play_button.setDefault(False)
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
        self.table.viewport().installEventFilter(self)
        self.play_button.installEventFilter(self)
        layout.addWidget(self.table, 1)
        self.setStatusBar(QStatusBar())
        self._build_menu()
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
        file_menu.addAction("Move to Recycle Bin", self.trash_current)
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

    def changeEvent(self, event: QEvent) -> None:
        if event.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowDeactivate):
            if not self.isActiveWindow():
                self._ignore_enter_until = time.monotonic() + 0.75
        super().changeEvent(event)

    def _run_dialog(self, dialog: QDialog) -> int:
        """Run a modal dialog. A key left over from it must not start a replay."""
        self._block_play = True
        self._ignore_enter_until = time.monotonic() + 3600
        try:
            return int(dialog.exec())
        finally:
            self._block_play = False
            self._ignore_enter_until = time.monotonic() + 0.75

    def _enter_should_play(self) -> bool:
        focus = QApplication.focusWidget()
        list_focused = focus is self.table or focus is self.table.viewport()
        return replay_key_allowed(
            block_play=self._block_play,
            modal_open=QApplication.activeModalWidget() is not None,
            window_active=self.isActiveWindow(),
            list_focused=list_focused,
            now=time.monotonic(),
            ignore_until=self._ignore_enter_until,
        )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        on_list = watched is self.table or watched is self.table.viewport()
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if watched is self.play_button or on_list:
                if on_list and not event.isAutoRepeat() and self._enter_should_play():
                    self._play_selected()
                return True
        if on_list and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Delete:
            self.trash_current()
            return True
        return super().eventFilter(watched, event)

    def play_current(self) -> None:
        self._play_selected()

    def _play_selected(self) -> None:
        if self._block_play or QApplication.activeModalWidget() is not None:
            return
        if not self.isActiveWindow():
            return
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
        root_text = self.store.steam_root().strip()
        plan = make_launch_plan(
            game_dir=Path(self.store.game_dir()),
            replay=path,
            extra_env=self.store.extra_env(),
            kind=self.store.install_kind(),
            steam_root=Path(root_text) if root_text else None,
        )
        if plan.error:
            QMessageBox.warning(self, APP_TITLE, hide_user(plan.error))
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

    def _begin_game(self, plan: LaunchPlan) -> None:
        error = spawn(plan)
        if error:
            self._mark_idle("Could not start the replay.")
            QMessageBox.warning(self, APP_TITLE, hide_user(error))
            return
        self._launch_ticks = 0
        self._mark_starting(STARTING_TEXT)
        self._launch_timer.start()

    def _spawn(self, plan: LaunchPlan) -> None:
        step = next_launch_step(plan.needs_steam, steam_process_running(), steam_active_user())
        if step == "start-steam":
            error = start_steam(plan)
            if error:
                self._mark_idle("Could not start Steam.")
                QMessageBox.warning(self, APP_TITLE, hide_user(error))
                return
        if step != "start-game":
            self._pending = plan
            self._wait_ticks = 0
            self._steam_ready_since = 0.0
            self._launch_ticks = 0
            self._mark_starting("Starting Steam...")
            self._launch_timer.start()
            return
        self._pending = None
        self._begin_game(plan)

    def _poll_launch(self) -> None:
        if self._pending is not None:
            self._wait_ticks += 1
            step = next_launch_step(True, steam_process_running(), steam_active_user())
            if step == "start-game":
                now = time.monotonic()
                if self._steam_ready_since <= 0:
                    self._steam_ready_since = now
                if steam_settled(self._steam_ready_since, now):
                    plan = self._pending
                    self._pending = None
                    self._steam_ready_since = 0.0
                    self._launch_timer.stop()
                    self._launch_ticks = 0
                    self._begin_game(plan)
                    return
            else:
                self._steam_ready_since = 0.0
            if self._wait_ticks >= STEAM_WAIT_SECONDS:
                self._pending = None
                self._steam_ready_since = 0.0
                self._launch_timer.stop()
                self._mark_idle("Steam did not finish starting. Open Steam, then try Play again.")
            return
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
        self._block_play = True
        self._ignore_enter_until = time.monotonic() + 3600
        try:
            box.exec()
        finally:
            self._block_play = False
            self._ignore_enter_until = time.monotonic() + 0.75
        yes = next((button for button in box.buttons() if button.property("trashYes")), None)
        if box.clickedButton() is not yes:
            return
        replays = Path(self.store.replays_dir())
        try:
            ok, detail = move_to_recycle(path, replays)
        except Exception as exc:
            ok, detail = False, str(exc)
        if not ok:
            QMessageBox.warning(self, APP_TITLE, hide_user(detail) or "The replay could not be moved to the Recycle Bin.")
            return
        self.reload()

    def show_settings(self) -> None:
        dialog = SettingsDialog(self.store, self)
        if self._run_dialog(dialog) == int(QDialog.DialogCode.Accepted):
            self.reload()

    def show_help(self) -> None:
        self._run_dialog(HelpDialog(self))

    def show_about(self) -> None:
        self._run_dialog(AboutDialog(self))

    def closeEvent(self, event) -> None:
        self._launch_timer.stop()
        self.store.save_geometry(self)
        super().closeEvent(event)


def _counted_utf16(text: str) -> bytes:
    return len(text).to_bytes(2, "little") + text.encode("utf-16le")


def _link_info(target: str) -> bytes:
    """Local path block for a .lnk file, with an ASCII copy and a Unicode copy."""
    try:
        ansi = target.encode("ascii")
    except UnicodeEncodeError:
        ansi = target.encode("utf-8", errors="replace")
    ansi_path = ansi + b"\x00"
    suffix = b"\x00"
    unicode_path = target.encode("utf-16le") + b"\x00\x00"
    unicode_suffix = b"\x00\x00"
    # VolumeID: size, fixed drive, serial 0, then an empty label in both encodings.
    label = b"\x00"
    label_u = b"\x00\x00"
    volume_rest = b"".join(
        (
            (3).to_bytes(4, "little"),
            (0).to_bytes(4, "little"),
            (0x14).to_bytes(4, "little"),
            (0x15).to_bytes(4, "little"),
            label,
            label_u,
        )
    )
    volume = (4 + len(volume_rest)).to_bytes(4, "little") + volume_rest
    header_size = 0x24
    volume_offset = header_size
    local_offset = volume_offset + len(volume)
    suffix_offset = local_offset + len(ansi_path)
    unicode_offset = suffix_offset + len(suffix)
    unicode_suffix_offset = unicode_offset + len(unicode_path)
    total = unicode_suffix_offset + len(unicode_suffix)
    header = b"".join(
        (
            total.to_bytes(4, "little"),
            header_size.to_bytes(4, "little"),
            (1).to_bytes(4, "little"),
            volume_offset.to_bytes(4, "little"),
            local_offset.to_bytes(4, "little"),
            (0).to_bytes(4, "little"),
            suffix_offset.to_bytes(4, "little"),
            unicode_offset.to_bytes(4, "little"),
            unicode_suffix_offset.to_bytes(4, "little"),
        )
    )
    return header + volume + ansi_path + suffix + unicode_path + unicode_suffix


def write_shortcut(
    path: Path,
    target: str,
    workdir: str = "",
    arguments: str = "",
    description: str = "",
    icon: str = "",
) -> None:
    """Write a Start menu or Desktop shortcut. The real path stays inside the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    target = os.path.normpath(target)
    workdir = os.path.normpath(workdir) if workdir else ""
    icon = os.path.normpath(icon) if icon else ""
    flags = 0x00000002 | 0x00000080
    if description:
        flags |= 0x00000004
    if workdir:
        flags |= 0x00000010
    if arguments:
        flags |= 0x00000020
    if icon:
        flags |= 0x00000040
    header = bytearray(76)
    header[0:4] = (76).to_bytes(4, "little")
    header[4:20] = bytes.fromhex("0114020000000000C000000000000046")
    header[20:24] = flags.to_bytes(4, "little")
    header[24:28] = (0x20).to_bytes(4, "little")
    header[60:64] = (1).to_bytes(4, "little")
    strings = b""
    if description:
        strings += _counted_utf16(description)
    if workdir:
        strings += _counted_utf16(workdir)
    if arguments:
        strings += _counted_utf16(arguments)
    if icon:
        strings += _counted_utf16(icon)
    path.write_bytes(bytes(header) + _link_info(target) + strings + (0).to_bytes(4, "little"))


def user_profile() -> Path:
    raw = os.environ.get("USERPROFILE", "").strip()
    return Path(raw) if raw else Path.home()


def _desktop_from_registry() -> Path | None:
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            value, _kind = winreg.QueryValueEx(key, "Desktop")
    except OSError:
        return None
    text = os.path.expandvars(str(value).strip())
    return Path(text) if text else None


def desktop_dir() -> Path:
    found = _desktop_from_registry()
    if found is not None:
        return found
    return user_profile() / "Desktop"


def start_menu_dir() -> Path:
    return appdata_dir() / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def shortcut_path(where: str) -> Path:
    folder = desktop_dir() if where == "desktop" else start_menu_dir()
    return folder / f"{APP_TITLE}.lnk"


def launch_target() -> tuple[str, str, str]:
    """Program, working folder, and arguments for the shortcut."""
    if getattr(sys, "frozen", False):
        exe = str(Path(sys.executable).resolve())
        return exe, str(Path(exe).parent), ""
    python = sys.executable or "python"
    script = str(Path(__file__).resolve())
    return python, str(Path(script).resolve().parent), f'"{script}"'


def shortcut_icon() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve())
    icon = bundle_dir() / "gstone.ico"
    return str(icon) if icon.is_file() else ""


def install_shortcut(where: str) -> None:
    target, workdir, arguments = launch_target()
    write_shortcut(
        shortcut_path(where),
        target=target,
        workdir=workdir,
        arguments=arguments,
        description=APP_TITLE,
        icon=shortcut_icon(),
    )


def remove_shortcut(where: str) -> None:
    try:
        shortcut_path(where).unlink()
    except OSError:
        pass


def remove_user_shortcuts() -> None:
    remove_shortcut("start")
    remove_shortcut("desktop")


def apply_saved_menu(store: Store) -> None:
    """Refresh shortcuts only when the saved answer was Yes."""
    if store.menu_choice() == "yes":
        install_shortcut("start")
    if store.desktop_choice() == "yes":
        install_shortcut("desktop")


def _fail(message: str) -> None:
    raise SystemExit(message)


def self_test() -> int:
    os.environ["GSTONE_WOT_SELF_TEST"] = "1"
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        _fail("expected offscreen")
    if APP_VERSION != "2.0.2":
        _fail("version")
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
    banned_bits = (
        ("pg", "rep"),
        ("xdg-", "open"),
        ("start_new_", "session"),
        ("gio ", "trash"),
        ("APP", "IMAGE"),
        ("lib", "xcb"),
    )
    for left, right in banned_bits:
        if left + right in source:
            _fail("linux-only text")
    marker = "Software" + "\\Classes\\" + ".wotreplay"
    if marker in source or ("Assoc" + "Query") in source:
        _fail("file type association")
    personal = ("/ho" + "me/", "Bot-" + "info", "557c" + "2535")
    if any(token in source for token in personal):
        _fail("personal path in source")
    docs = [
        source_dir().parent / "README.md",
        source_dir() / "README.md",
    ]
    for doc in docs:
        if not doc.is_file():
            _fail(f"missing {doc.name}")
        doc_text = doc.read_text(encoding="utf-8")
        if any(token in doc_text for token in personal):
            _fail(f"personal path in {doc.name}")
        if "More info" not in doc_text or "Run anyway" not in doc_text:
            _fail(f"smartscreen advice in {doc.name}")
        if "Also remove your settings?" not in doc_text or "Uninstall" not in doc_text:
            _fail(f"uninstall advice in {doc.name}")
        if "wotreplay" in doc_text and "does not take over" not in doc_text and "leave" not in doc_text.casefold():
            _fail(f"file type note in {doc.name}")
        if SUPPORT_URL not in doc_text:
            _fail(f"support url in {doc.name}")

    if "ask_menu_on_" + "first_run" in source:
        _fail("first-run menu question is still in the app")
    iss_path = source_dir().parent / "build" / "installer.iss"
    if not iss_path.is_file():
        _fail("missing installer")
    iss = iss_path.read_text(encoding="utf-8")
    if any(token in iss for token in personal):
        _fail("personal path in installer")
    for phrase in (
        "PrivilegesRequired=lowest",
        "{localappdata}\\Programs\\gStone\\WoT Replay Player",
        "Also remove your settings?",
        "MB_DEFBUTTON2",
        "gStone-WoT-Replay-Player-2.0.2-Setup",
        'MyAppPublisher "gStone"',
        'MyAppVersion "2.0.2"',
        "Open gStone WoT Replay Player",
        "Start menu shortcut",
        "Desktop shortcut",
    ):
        if phrase not in iss:
            _fail(f"installer missing {phrase}")
    if "wotreplay" in iss.casefold():
        _fail("installer claims replays")
    if SUPPORT_URL not in iss:
        _fail("support url in installer")
    if "fletchgtoneapps" in iss or "fletchgstone\"" in source:
        _fail("old support url")
    if "startmenuicon" not in iss or "desktopicon" not in iss:
        _fail("shortcut tasks")
    # 2.0.2: desktop shortcut is ticked by default, so no task may be unchecked.
    if "unchecked" in iss:
        _fail("a shortcut task is unchecked")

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
        replay_path = folder / name
        replay_path.write_text("temp\n", encoding="utf-8")
        os.utime(replay_path, (stamp, stamp))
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

    library = Path(tempfile.mkdtemp(prefix="gstone-wot-lib-"))
    steam = Path(tempfile.mkdtemp(prefix="gstone-wot-steam-"))
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n"0"\n{\n"path"\t\t"' + str(library).replace("\\", "\\\\") + '"\n}\n}\n',
        encoding="utf-8",
    )
    for region in ("eu", "na", "asia", "ru"):
        region_dir = library / "steamapps" / "common" / "World of Tanks" / region
        region_dir.mkdir(parents=True)
        (region_dir / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
        (region_dir / "replays").mkdir()
        (region_dir / "replays" / "one.wotreplay").write_text("r\n", encoding="utf-8")
    steam_top = library / "steamapps" / "common" / "World of Tanks"
    for engine in ("win64", "win32"):
        engine_dir = steam_top / engine
        engine_dir.mkdir()
        (engine_dir / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
        (engine_dir / "replays").mkdir()
    center = Path(tempfile.mkdtemp(prefix="gstone-wot-center-")) / "World_of_Tanks"
    (center / "eu").mkdir(parents=True)
    (center / "eu" / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    (center / "eu" / "replays").mkdir()
    (center / "ru").mkdir()
    (center / "ru" / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    lesta = Path(tempfile.mkdtemp(prefix="gstone-wot-lesta-")) / "World_of_Tanks_RU"
    lesta.mkdir()
    (lesta / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    installs = discover_installs(steam_roots=[steam], game_centers=[center, lesta])
    labels = [install_label(inst) for inst in installs]
    names_found = sorted(inst.game_dir.name.casefold() for inst in installs)
    if any(_is_lesta_or_ru(inst.game_dir) for inst in installs):
        _fail(f"lesta or ru returned {labels}")
    if names_found.count("eu") != 2 or "na" not in names_found or "asia" not in names_found:
        _fail(f"discover {names_found} {labels}")
    if len(installs) != 4:
        _fail(f"discover count {len(installs)} {labels}")
    if any(part.casefold() in ENGINE_DIR_NAMES for inst in installs for part in inst.game_dir.parts):
        _fail(f"engine folder counted {labels}")
    joined = " ".join(labels)
    for word in ("EU", "NA", "ASIA"):
        if word not in joined:
            _fail(f"missing {word} in {labels}")
    if "EU (Steam)" not in joined or "EU (Wargaming)" not in joined:
        _fail(f"source labels {labels}")

    drive_a = Path(tempfile.mkdtemp(prefix="gstone-wot-drivea-"))
    drive_b = Path(tempfile.mkdtemp(prefix="gstone-wot-driveb-"))
    kept = ("World_of_Tanks", "World_of_Tanks_EU", "World_of_Tanks_NA", "World_of_Tanks_ASIA")
    for name in kept + ("World_of_Tanks_RU", "Notes"):
        games = (drive_b if name == "World_of_Tanks_NA" else drive_a) / "Games" / name
        games.mkdir(parents=True)
        if name == "Notes":
            continue
        (games / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
        (games / "replays").mkdir()
    na_root = drive_b / "Games" / "World_of_Tanks_NA"
    for engine in ("win64", "Win32"):
        engine_dir = na_root / engine
        engine_dir.mkdir()
        (engine_dir / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
        (engine_dir / "replays").mkdir()
    nested = drive_a / "Games" / "World_of_Tanks" / "res_mods"
    nested.mkdir()
    (nested / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    picked = game_center_folders([drive_a / "Games", drive_b / "Games"])
    picked_names = sorted(path.name for path in picked)
    if picked_names != sorted(kept):
        _fail(f"game folders {picked_names}")
    if any(path.name.casefold() == "world_of_tanks_ru" for path in picked):
        _fail("ru folder was detected")
    wargaming = discover_installs(steam_roots=[], game_centers=picked)
    wargaming_labels = " ".join(install_label(inst) for inst in wargaming)
    if len(wargaming) != 4:
        _fail(f"wargaming count {len(wargaming)} {wargaming_labels}")
    for word in ("EU", "NA", "ASIA", "Game Center", "EU (Wargaming)"):
        if word not in wargaming_labels:
            _fail(f"wargaming label {word} in {wargaming_labels}")
    if "EU (Steam)" in wargaming_labels:
        _fail(f"wargaming labeled as steam {wargaming_labels}")
    if any(_is_lesta_or_ru(inst.game_dir) for inst in wargaming):
        _fail("wargaming included ru")
    if any(part.casefold() in ENGINE_DIR_NAMES for inst in wargaming for part in inst.game_dir.parts):
        _fail(f"engine folder counted {wargaming_labels}")
    if any(inst.game_dir.name.casefold() == "res_mods" for inst in wargaming):
        _fail(f"nested folder counted {wargaming_labels}")
    na_only = [inst for inst in wargaming if inst.game_dir.name.casefold() == "world_of_tanks_na"]
    if len(na_only) != 1 or na_only[0].game_dir != na_root:
        _fail(f"na folder {[(inst.game_dir, install_label(inst)) for inst in wargaming]}")

    steam_one = Path(tempfile.mkdtemp(prefix="gstone-wot-steam-one-"))
    steam_game = steam_one / "steamapps" / "common" / "World of Tanks"
    steam_game.mkdir(parents=True)
    (steam_game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    (steam_game / "replays").mkdir()
    for engine in ("win64", "win32"):
        engine_dir = steam_game / engine
        engine_dir.mkdir()
        (engine_dir / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    steam_installs = discover_installs(steam_roots=[steam_one], game_centers=[])
    if len(steam_installs) != 1 or steam_installs[0].game_dir != steam_game or steam_installs[0].kind != "steam":
        _fail(f"steam top folder {[(inst.game_dir, inst.kind) for inst in steam_installs]}")

    search_root = Path(tempfile.mkdtemp(prefix="gstone-wot-search-"))
    (search_root / "a" / "b").mkdir(parents=True)
    (search_root / "a" / "b" / "x.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "a" / "b" / "y.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "c").mkdir()
    (search_root / "c" / "z.wotreplay").write_text("r\n", encoding="utf-8")
    (search_root / "skip" / "$Recycle.Bin").mkdir(parents=True)
    (search_root / "skip" / "$Recycle.Bin" / "no.wotreplay").write_text("r\n", encoding="utf-8")
    found_dirs, was_cancelled = find_replay_dirs([search_root])
    found_map = {item_path.name: count for item_path, count in found_dirs}
    if was_cancelled or found_map.get("b") != 2 or found_map.get("c") != 1 or "$Recycle.Bin" in found_map:
        _fail(f"search {found_dirs}")
    _cancelled_dirs, did_cancel = find_replay_dirs([search_root], cancel=lambda: True)
    if not did_cancel:
        _fail("cancel")
    mount_home = Path(tempfile.mkdtemp(prefix="gstone-wot-home-"))
    mount_disk = Path(tempfile.mkdtemp(prefix="gstone-wot-disk-"))
    roots = search_roots_from_drives(mount_home, [mount_disk, mount_home / "missing"])
    if mount_home not in roots or mount_disk not in roots:
        _fail(f"drives {roots}")
    shutil.rmtree(mount_disk, ignore_errors=True)

    seek_home = Path(tempfile.mkdtemp(prefix="gstone-wot-seek-home-"))
    seek_drive = Path(tempfile.mkdtemp(prefix="gstone-wot-seek-drive-"))
    seek_steam = Path(tempfile.mkdtemp(prefix="gstone-wot-seek-steam-"))
    seek_lib = Path(tempfile.mkdtemp(prefix="gstone-wot-seek-lib-"))
    (seek_steam / "steamapps").mkdir(parents=True)
    (seek_steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n"0"\n{\n"path"\t\t"' + str(seek_lib).replace("\\", "\\\\") + '"\n}\n}\n',
        encoding="utf-8",
    )
    seek_replay = seek_lib / "steamapps" / "common" / "World of Tanks" / "eu" / "replays"
    seek_replay.mkdir(parents=True)
    (seek_replay.parent / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    (seek_replay / "steam.wotreplay").write_text("r\n", encoding="utf-8")
    seek_wg = Path(tempfile.mkdtemp(prefix="gstone-wot-seek-wg-")) / "Games" / "World_of_Tanks_EU"
    (seek_wg / "replays").mkdir(parents=True)
    (seek_wg / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    (seek_wg / "replays" / "wg.wotreplay").write_text("r\n", encoding="utf-8")
    seek_roots = replay_search_roots(seek_home, [seek_drive], steam_roots=[seek_steam], game_centers=[seek_wg])
    seek_text = [str(path.resolve()) for path in seek_roots]
    if str(seek_replay.resolve()) not in seek_text:
        _fail(f"search roots missed steam {seek_text}")
    if str((seek_wg / "replays").resolve()) not in seek_text:
        _fail(f"search roots missed wargaming {seek_text}")
    drive_only, _drive_cancel = find_replay_dirs(search_roots_from_drives(seek_home, [seek_drive]))
    drive_only_text = {str(path.resolve()) for path, _count in drive_only}
    if str(seek_replay.resolve()) in drive_only_text or str((seek_wg / "replays").resolve()) in drive_only_text:
        _fail("fixture was on the plain drive walk")
    seek_found, seek_cancelled = find_replay_dirs(seek_roots)
    seek_found_text = {str(path.resolve()) for path, _count in seek_found}
    if seek_cancelled or str(seek_replay.resolve()) not in seek_found_text:
        _fail(f"search missed steam replays {seek_found}")
    if str((seek_wg / "replays").resolve()) not in seek_found_text:
        _fail(f"search missed wargaming replays {seek_found}")

    extra, extra_error = parse_extra_env("# note\n\nFOO=bar\n")
    if extra_error or extra != {"FOO": "bar"}:
        _fail("extra env")
    _none, bad = parse_extra_env("NOT A LINE")
    if bad is None:
        _fail("bad env")

    work = Path(tempfile.mkdtemp(prefix="gstone-wot-launch-"))
    game = work / "World_of_Tanks" / "eu"
    game.mkdir(parents=True)
    (game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    replay = game / "replays" / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    replay.parent.mkdir()
    replay.write_text("r\n", encoding="utf-8")
    plan = make_launch_plan(
        game_dir=game,
        replay=replay,
        extra_env="FOO=bar\n",
        base_env={"PATH": ""},
        kind="steam",
        steam_roots=[],
    )
    if plan.error:
        _fail(plan.error)
    if Path(plan.cmd[0]).name != "WorldOfTanks.exe":
        _fail(f"exe {plan.cmd}")
    if "Z:" in plan.cmd[-1] or "\\" not in plan.cmd[-1] or not plan.cmd[-1].casefold().startswith("replays"):
        _fail(f"replay path {plan.cmd}")
    if plan.cwd != str(game) or plan.needs_steam or plan.steam_cmd:
        _fail("launch plan shape")
    if plan.env.get("FOO") != "bar" or "STEAM_COMPAT_APP_ID" in plan.env or "WINEPREFIX" in plan.env:
        _fail("launch env")
    if next_launch_step(False, False, None) != "start-game":
        _fail("wargaming step")
    steam_root = work / "Steam"
    (steam_root / "steamapps").mkdir(parents=True)
    (steam_root / "steam.exe").write_text("steam\n", encoding="utf-8")
    steam_lib = work / "SteamLibrary"
    (steam_root / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n"0"\n{\n"path"\t\t"' + str(steam_lib).replace("\\", "\\\\") + '"\n}\n}\n',
        encoding="utf-8",
    )
    steam_game = steam_lib / "steamapps" / "common" / "World of Tanks" / "eu"
    steam_game.mkdir(parents=True)
    (steam_game / "WorldOfTanks.exe").write_text("exe\n", encoding="utf-8")
    steam_replay = steam_game / "replays" / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    steam_replay.parent.mkdir()
    steam_replay.write_text("r\n", encoding="utf-8")
    misread = make_launch_plan(
        game_dir=game,
        replay=replay,
        extra_env="",
        base_env={"PATH": ""},
        kind="steam",
        steam_root=steam_root,
        steam_roots=[steam_root],
    )
    if misread.needs_steam or misread.steam_cmd:
        _fail("wargaming was treated as steam")
    steam_plan = make_launch_plan(
        game_dir=steam_game,
        replay=steam_replay,
        extra_env="",
        base_env={"PATH": ""},
        kind="gamecenter",
        steam_roots=[steam_root],
    )
    if steam_plan.error or not steam_plan.needs_steam:
        _fail(f"steam plan {steam_plan}")
    if Path(steam_plan.cmd[0]).name.casefold() != "worldoftanks.exe":
        _fail(f"steam exe {steam_plan.cmd}")
    if Path(steam_plan.steam_cmd[0]).name.casefold() != "steam.exe":
        _fail(f"steam cmd {steam_plan.steam_cmd}")
    if next_launch_step(True, False, None) != "start-steam":
        _fail("start steam")
    if next_launch_step(True, True, 0) != "wait-steam":
        _fail("wait steam")
    if next_launch_step(True, True, 5) != "start-game":
        _fail("steam ready")
    if next_launch_step(True, True, None) != "start-game":
        _fail("steam ready without registry")
    if steam_client_ready(False, 5) or steam_client_ready(True, 0) or not steam_client_ready(True, 5):
        _fail("steam ready check")
    if not steam_client_ready(True, None):
        _fail("steam ready without registry")
    if steam_settled(0, 100) or steam_settled(10, 10 + STEAM_SETTLE_SECONDS - 0.01):
        _fail("settled early")
    if not steam_settled(10, 10 + STEAM_SETTLE_SECONDS):
        _fail("settled")
    if not replay_key_allowed(
        block_play=False,
        modal_open=False,
        window_active=True,
        list_focused=True,
        now=10,
        ignore_until=0,
    ):
        _fail("enter should play")
    for blocked in (
        {"block_play": True},
        {"modal_open": True},
        {"window_active": False},
        {"list_focused": False},
        {"now": 10, "ignore_until": 11},
    ):
        fields = {
            "block_play": False,
            "modal_open": False,
            "window_active": True,
            "list_focused": True,
            "now": 10,
            "ignore_until": 0,
        }
        fields.update(blocked)
        if replay_key_allowed(**fields):
            _fail(f"enter played {blocked}")
    try:
        start_steam(steam_plan)
    except SystemExit as exc:
        if "launch" not in str(exc):
            _fail(str(exc))
    else:
        _fail("steam was not blocked")
    kind_store = Store()
    kind_store.set_install(make_install(game, "gamecenter", None, None))
    if kind_store.mode() != "gamecenter" or kind_store.steam_root():
        _fail(f"wargaming stored as {kind_store.mode()!r} {kind_store.steam_root()!r}")
    kind_store.set_install(make_install(steam_game, "steam", steam_root, None))
    if kind_store.install_kind() != "steam" or Path(kind_store.steam_root()) != steam_root:
        _fail(f"steam root stored as {kind_store.install_kind()!r} {kind_store.steam_root()!r}")
    classified, classified_root = classify_install(steam_game, steam_roots=[steam_root])
    if classified != "steam" or classified_root != steam_root:
        _fail(f"classify steam {classified} {classified_root}")
    plain_kind, plain_root = classify_install(game, steam_roots=[steam_root])
    if plain_kind == "steam" or plain_root is not None:
        _fail(f"classify wargaming {plain_kind} {plain_root}")
    kind_store.set_paths(game, folder)
    if game_is_running(run=lambda image: image.casefold() == "worldoftanks.exe"):
        pass
    else:
        _fail("running check true")
    if game_is_running(run=lambda _image: False):
        _fail("running check false")
    try:
        spawn(plan)
    except SystemExit as exc:
        if "launch" not in str(exc):
            _fail(str(exc))
    else:
        _fail("spawn was not blocked")

    trash_root = Path(tempfile.mkdtemp(prefix="gstone-wot-trash-"))
    trash_file = trash_root / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    trash_file.write_text("temp copy\n", encoding="utf-8")
    outside_root = Path(tempfile.mkdtemp(prefix="gstone-wot-outside-"))
    outside = outside_root / "20240101_1200_ussr-R04_T-34_01_malinovka.wotreplay"
    outside.write_text("leave me\n", encoding="utf-8")
    refused, _detail = move_to_recycle(outside, trash_root, recycle=lambda _target: (_ for _ in ()).throw(AssertionError("recycled outside")))
    if refused or not outside.is_file():
        _fail("moved a file outside the replays folder")
    bin_dir = Path(tempfile.mkdtemp(prefix="gstone-wot-bin-"))

    def fake_recycle(target: Path) -> tuple[bool, str]:
        os.rename(target, bin_dir / target.name)
        return True, ""

    ok, detail = move_to_recycle(trash_file, trash_root, recycle=fake_recycle)
    moved = bin_dir / trash_file.name
    if not ok or trash_file.exists() or not moved.is_file():
        _fail(f"recycle {detail}")
    if moved.read_text(encoding="utf-8") != "temp copy\n":
        _fail("recycle lost the copy")
    shutil.rmtree(trash_root, ignore_errors=True)
    shutil.rmtree(bin_dir, ignore_errors=True)

    box = trash_question(None, trash_file.name)
    if box.defaultButton() is None or box.defaultButton().text() != "No":
        _fail("recycle default")
    if box.text() != "Move this replay to the Recycle Bin?":
        _fail("recycle question")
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
    if about.findChild(QLabel, "aboutVersion").text() != "Version 2.0.2":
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
        "More info",
        "Run anyway",
        "Also remove your settings?",
        "Uninstall",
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
    secret = Path.home().name
    home_game = Path.home() / "Games" / "World_of_Tanks"
    shown = display_path(home_game)
    if shown != "~/Games/World_of_Tanks" and shown != "~\\Games\\World_of_Tanks":
        _fail(f"display path {shown}")
    if secret and secret in shown:
        _fail("username in display path")
    if secret and secret in hide_user(f"missing {home_game}"):
        _fail("username in message")
    if expand_path("~/Games") != str(Path.home() / "Games"):
        _fail("expand slash")
    if expand_path("~\\Games") != str(Path.home() / "Games"):
        _fail("expand backslash")
    if expand_path(r"C:\Games\World_of_Tanks") != r"C:\Games\World_of_Tanks":
        _fail("windows path changed")
    if STARTING_TEXT != "Starting World of Tanks... this can take a minute or two.":
        _fail("starting text")
    if LAUNCH_WAIT_SECONDS != 180:
        _fail("wait")
    if FOF_ALLOWUNDO & recycle_flags() == 0:
        _fail("recycle flag")
    home_label = install_label(make_install(home_game, "gamecenter", None, None))
    if "Game Center" not in home_label or (secret and secret in home_label):
        _fail(f"label {home_label}")
    settings_store = Store()
    settings_store.write_settings(
        game=str(home_game),
        replays=str(home_game / "replays"),
        extra_env="",
    )
    settings = SettingsDialog(settings_store, window)
    visible_text = settings.game.text() + settings.replays.text()
    if secret and secret in visible_text:
        _fail(f"username in settings {visible_text}")
    settings.show()
    app.processEvents()
    hint_text = " ".join(item.text() for item in settings.findChildren(QLabel))
    for banned in ("Proton", "Wine", "Lutris"):
        if banned in hint_text:
            _fail(f"linux setting still shown: {banned}")
    if "Game folder" not in hint_text or "Replays folder" not in hint_text:
        _fail("settings folders")
    if secret and secret in hint_text:
        _fail("username in hints")
    if settings.extra.isVisible() or settings.extra_label.isVisible():
        _fail("extra env is visible")
    if settings.extra_label.text() != "Extra launch environment":
        _fail("extra label")
    settings.advanced.setChecked(True)
    app.processEvents()
    if not settings.extra.isVisible() or not settings.extra_label.isVisible():
        _fail("advanced did not show the launch field")
    settings.advanced.setChecked(False)
    app.processEvents()
    if settings.extra.isVisible():
        _fail("advanced did not hide the launch field")
    settings.extra.setPlainText("FOO=bar")
    settings.game.setText(str(game))
    settings.replays.setText(str(replay.parent))
    settings._save()
    if settings_store.extra_env().strip() != "FOO=bar":
        _fail("hidden extra env was not saved")
    if settings_store.mode() == "steam":
        _fail("saving a wargaming folder stored steam")
    if browse_start_dir(str(replay.parent), str(game)) != replay.parent:
        _fail("browse starts away from replays")
    if browse_start_dir("", str(game)) != game:
        _fail("browse did not fall back to the game folder")
    if browse_start_dir("", "") is not None:
        _fail("browse start empty")
    button_text = [item.text() for item in settings.findChildren(QPushButton)]
    if MENU_ADD not in button_text or MENU_REMOVE not in button_text:
        _fail(f"menu buttons {button_text}")
    settings.close()
    settings.deleteLater()
    app.processEvents()

    window.store.set_menu_choice("no")
    window.store.set_desktop_choice("no")
    apply_saved_menu(window.store)
    if shortcut_path("start").exists() or shortcut_path("desktop").exists():
        _fail("menu written after No")
    window.store.set_menu_choice("yes")
    window.store.set_desktop_choice("yes")
    apply_saved_menu(window.store)
    for where in ("start", "desktop"):
        link = shortcut_path(where)
        if not link.is_file():
            _fail(f"missing shortcut {where}")
        blob = link.read_bytes()
        if "wot_replay_player.py".encode("utf-16le") not in blob and Path(sys.executable).name.encode("utf-16le") not in blob:
            _fail(f"shortcut target {where}")
        if b"wotreplay" in blob.lower():
            _fail("shortcut claims replays")
    remove_user_shortcuts()
    if shortcut_path("start").exists() or shortcut_path("desktop").exists():
        _fail("shortcuts were not removed")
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
    from PySide6.QtGui import QKeyEvent

    window._block_play = True
    window.play_current()
    if window._busy:
        _fail("replay started while a dialog was open")
    leftover = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    window._block_play = False
    window._ignore_enter_until = time.monotonic() + 60
    window.eventFilter(window.table, leftover)
    window.eventFilter(window.table.viewport(), leftover)
    window.eventFilter(window.play_button, leftover)
    if window._busy:
        _fail("leftover enter started a replay")
    window._ignore_enter_until = 0.0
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
        os.environ["APPDATA"] = tempfile.mkdtemp(prefix="gstone-wot-appdata-")
        os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="gstone-wot-local-")
        os.environ["USERPROFILE"] = tempfile.mkdtemp(prefix="gstone-wot-profile-")
        os.environ["GSTONE_WOT_SELF_TEST"] = "1"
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
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
