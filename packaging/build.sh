#!/usr/bin/env bash
# Builds the release bundle for the system it runs on: dist/mabiscribe-windows.zip or dist/mabiscribe-linux.tar.gz.
# It holds MabiIcco with its own Java runtime and a standalone mabiscribe, so users need neither Java nor Python.
# Build MabiIcco first, in an mmlTools-EN checkout (MMLTOOLS, default ./mmlTools-EN): ant app-image
# Needs Python 3.9 or newer.
set -euo pipefail
cd "$(dirname "$0")/.."
MMLTOOLS="${MMLTOOLS:-mmlTools-EN}"
OUT=dist/mabiscribe
rm -rf build dist
mkdir -p build "$OUT"

cp -r "$MMLTOOLS/dist/MabiIcco" "$OUT/"

python3 -m venv build/venv 2>/dev/null || python -m venv build/venv
PY=build/venv/bin/python
[ -e "$PY" ] || PY=build/venv/Scripts/python
"$PY" -m pip install -q pyinstaller .
echo 'from mabiscribe.cli import main; raise SystemExit(main())' > build/entry.py
"$PY" -m PyInstaller --log-level WARN --onefile --name mabiscribe \
	--distpath "$OUT" --workpath build/pyinstaller --specpath build build/entry.py
cp -r examples README.md LICENSE "$OUT/"

case "$OSTYPE" in
	msys* | cygwin*) (cd dist && "../$PY" -m zipfile -c mabiscribe-windows.zip mabiscribe/) ;;
	*) cp packaging/install.sh "$OUT/" && tar -C dist -czf dist/mabiscribe-linux.tar.gz mabiscribe ;;
esac
ls -l dist
