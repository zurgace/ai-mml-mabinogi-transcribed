#!/bin/sh
# Builds MabiIcco and installs it for the current user (no root needed).
#   ./install.sh               build and install (run again to update)
#   ./install.sh --uninstall   remove it (your settings in ~/.mabiicco.config stay)
# PREFIX picks where it goes; the default is ~/.local.
set -e
PREFIX="${PREFIX:-$HOME/.local}"
APP_DIR="$PREFIX/share/mabiicco"
BIN="$PREFIX/bin/mabiicco"
DESKTOP="$PREFIX/share/applications/mabiicco.desktop"

if [ "$1" = "--uninstall" ]; then
	rm -rf "$APP_DIR" "$BIN" "$DESKTOP"
	echo "MabiIcco removed."
	exit 0
fi

cd "$(dirname "$0")"
for tool in java ant; do
	command -v "$tool" >/dev/null || { echo "'$tool' not found: install a JDK (17 or newer) and Apache Ant first, see README.md." >&2; exit 1; }
done
ant -q jar

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/lib" "$PREFIX/bin" "$PREFIX/share/applications"
cp MabiIcco.jar "$APP_DIR/"
cp -r lib/commons-compress lib/flatlaf "$APP_DIR/lib/"

cat > "$BIN" <<EOF
#!/bin/sh
exec java -jar "$APP_DIR/MabiIcco.jar" "\$@"
EOF
chmod +x "$BIN"

cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=MabiIcco
Comment=Mabinogi MML editor
Exec="$BIN" %f
Icon=audio-x-generic
Terminal=false
Categories=AudioVideo;Audio;Midi;
EOF

echo "MabiIcco installed. Start it from your app menu, or run: $BIN"
