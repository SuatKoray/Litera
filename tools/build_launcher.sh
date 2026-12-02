#!/usr/bin/env sh
# Builds Litera.exe from any OS (Go 1.22+). Run from the repository root.
set -e
cd "$(dirname "$0")/../launcher"
if command -v x86_64-w64-mingw32-windres >/dev/null 2>&1; then WINDRES=x86_64-w64-mingw32-windres
elif command -v llvm-windres >/dev/null 2>&1; then WINDRES=llvm-windres; fi
if [ -n "$WINDRES" ]; then
  "$WINDRES" --target=pe-x86-64 -O coff -i litera.rc -o rsrc_windows_amd64.syso
fi
GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-H windowsgui -s -w" -o ../Litera.exe .
echo "built $(cd .. && pwd)/Litera.exe"
