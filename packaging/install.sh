#!/bin/sh
# Installs this download of mabiscribe and MabiIcco for the current user (no root needed).
#   ./install.sh               install, or update from a newer download
#   ./install.sh --uninstall   remove them (MabiIcco's settings in ~/.mabiicco.config stay)
# PREFIX picks where they go; the default is ~/.local.
set -e
PREFIX="${PREFIX:-$HOME/.local}"
APP_DIR="$PREFIX/share/mabiscribe"
BIN="$PREFIX/bin"
DESKTOP="$PREFIX/share/applications/mabiicco.desktop"

SRC=$(cd "$(dirname "$0")" && pwd -P)
if [ -d "$APP_DIR" ] && [ "$SRC" = "$(cd "$APP_DIR" && pwd -P)" ]; then
	echo "Run install.sh from the folder you downloaded and extracted, not from $APP_DIR." >&2
	exit 1
fi
rm -rf "$APP_DIR" "$BIN/mabiscribe" "$BIN/mabiicco" "$DESKTOP"
if [ "$1" = "--uninstall" ]; then
	echo "mabiscribe and MabiIcco removed."
	exit 0
fi

cd "$SRC"
mkdir -p "$APP_DIR" "$BIN" "$PREFIX/share/applications"
cp -r MabiIcco mabiscribe examples README.md LICENSE "$APP_DIR/"
ln -s "$APP_DIR/mabiscribe" "$BIN/mabiscribe"
ln -s "$APP_DIR/MabiIcco/bin/MabiIcco" "$BIN/mabiicco"

cat > "$DESKTOP" <<END
[Desktop Entry]
Type=Application
Name=MabiIcco
Comment=Mabinogi MML editor
Exec="$APP_DIR/MabiIcco/bin/MabiIcco" %f
Icon=audio-x-generic
Terminal=false
Categories=AudioVideo;Audio;Midi;
END

echo "Installed. Start MabiIcco from your app menu; in a terminal, run mabiscribe or mabiicco (both in $BIN)."
