#!/usr/bin/env bash
# Builds the release bundle for the system it runs on: dist/mabiscribe-windows.zip or dist/mabiscribe-linux.tar.gz.
# It holds a standalone mabiscribe, so users need no Python.
# Needs Python 3.9 or newer.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=dist/mabiscribe
rm -rf build dist
mkdir -p build "$OUT"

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
	*) tar -C dist -czf dist/mabiscribe-linux.tar.gz mabiscribe ;;  # for testing the build; Linux uses install.sh
esac
ls -l dist
