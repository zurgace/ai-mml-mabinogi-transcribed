#!/bin/sh
# Installs this download of mabiscribe for the current user (no root needed).
#   ./install.sh               install, or update from a newer download
#   ./install.sh --uninstall   remove it
# PREFIX picks where it goes; the default is ~/.local.
set -e
PREFIX="${PREFIX:-$HOME/.local}"
APP_DIR="$PREFIX/share/mabiscribe"
BIN="$PREFIX/bin"

SRC=$(cd "$(dirname "$0")" && pwd -P)
if [ -d "$APP_DIR" ] && [ "$SRC" = "$(cd "$APP_DIR" && pwd -P)" ]; then
	echo "Run install.sh from the folder you downloaded and extracted, not from $APP_DIR." >&2
	exit 1
fi
rm -rf "$APP_DIR" "$BIN/mabiscribe"
if [ "$1" = "--uninstall" ]; then
	echo "mabiscribe removed."
	exit 0
fi

cd "$SRC"
mkdir -p "$APP_DIR" "$BIN"
cp -r mabiscribe examples README.md LICENSE "$APP_DIR/"
ln -s "$APP_DIR/mabiscribe" "$BIN/mabiscribe"
echo "Installed. In a terminal, run mabiscribe (in $BIN)."
