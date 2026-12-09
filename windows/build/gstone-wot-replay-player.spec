# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder build. Inno Setup packs this folder into the installer."""

from pathlib import Path

root = Path(SPECPATH).resolve().parent
source = root / "source"

datas = [
    (str(source / "fonts" / "NotoSans-Regular.ttf"), "fonts"),
    (str(source / "fonts" / "NotoSans-Bold.ttf"), "fonts"),
    (str(source / "gstone.svg"), "."),
    (str(source / "gstone.ico"), "."),
]
ofl = source / "fonts" / "OFL.txt"
if ofl.is_file():
    datas.append((str(ofl), "fonts"))

a = Analysis(
    [str(source / "wot_replay_player.py")],
    pathex=[str(source)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gStone WoT Replay Player",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=str(source / "gstone.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="gStone WoT Replay Player",
)
