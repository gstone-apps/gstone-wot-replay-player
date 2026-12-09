@echo off
setlocal
cd /d "%~dp0\.."
py -3 -m pip install --user PySide6 pyinstaller
if errorlevel 1 exit /b 1
py -3 -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyi build\gstone-wot-replay-player.spec
if errorlevel 1 exit /b 1
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Inno Setup 6 was not found. Install it from https://jrsoftware.org/isinfo.php and run this script again.
  exit /b 1
)
"%ISCC%" "build\installer.iss"
if errorlevel 1 exit /b 1
echo Built dist\gStone-WoT-Replay-Player-2.0.1-Setup.exe
exit /b 0
