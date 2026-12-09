#!/bin/sh
# On Windows, use build-windows.bat. That builds the one-folder app, then
# compiles build/installer.iss with Inno Setup.
# This script does not compile the installer here: PyInstaller still needs
# Windows Python, which Wine does not have.

set -e
cd "$(dirname "$0")/.."

echo "The setup program has to be built on Windows."
echo "On the Windows 10 VM, install Inno Setup 6, then run: build\\build-windows.bat"
echo "Waiting for that machine."
exit 0
