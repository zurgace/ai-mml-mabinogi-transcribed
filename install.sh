#!/bin/sh
# Installs mabiscribe for this user, with an entry in the app menu. Run it again any time to update or
# repair it: it starts over each time. Needs only curl: no root, git or system Python (it brings its own).
#   curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh
# Options go after "sh -s --":
#   --demucs      also install Demucs, which splits instruments before transcribing audio (about 5 GB);
#                 later runs keep it
#   --uninstall   remove mabiscribe and everything this script installed
# MABISCRIBE_SOURCE installs from somewhere else, such as a checkout: file:///home/me/mabiscribe
set -eu
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/mabiscribe"
MENU="$DATA/applications/mabiscribe.desktop"
BIN="$HOME/.local/bin"
SOURCE="${MABISCRIBE_SOURCE:-https://github.com/zurgace/ai-mml-mabinogi-transcribed/archive/refs/heads/main.tar.gz}"

for arg in "$@"; do
	case "$arg" in
	--demucs) mkdir -p "$APP" && touch "$APP/with-demucs" ;;
	--uninstall)
		rm -rf "$APP" "$MENU"
		for cmd in mabiscribe mabiscribe-mcp mabiscribe-http; do
			if [ -L "$BIN/$cmd" ]; then rm -f "$BIN/$cmd"; fi
		done
		echo "mabiscribe removed. FluidSynth and its SoundFont came from your package manager, so they stay."
		exit 0 ;;
	*) echo "install.sh: unknown option $arg (use --demucs or --uninstall)" >&2; exit 2 ;;
	esac
done

trap 'if [ $? -ne 0 ]; then echo "
mabiscribe is not installed: something above went wrong. Run the same command again; it starts over." >&2; fi' EXIT
echo "Installing mabiscribe in $APP"
mkdir -p "$APP/uv" "$BIN" "$DATA/applications"
# Everything goes inside $APP, so a reinstall or --uninstall leaves nothing behind.
export UV_CACHE_DIR="$APP/cache" UV_PYTHON_INSTALL_DIR="$APP/python"

echo "Getting uv, which fetches Python and mabiscribe's packages"
curl -fsSL "https://github.com/astral-sh/uv/releases/latest/download/uv-$(uname -m)-unknown-linux-gnu.tar.gz" |
	tar xz -C "$APP/uv" --strip-components=1
UV="$APP/uv/uv"

# Its own Python, not the system's: a system update to a newer Python would break the install.
rm -rf "$APP/venv"
"$UV" venv -q --managed-python --python 3.14 "$APP/venv"
PY="$APP/venv/bin/python"
# mcp: the MCP server an LLM agent attaches to (docs/attach-an-llm.md).
extras=audio,gui,mcp
if [ -e "$APP/with-demucs" ]; then extras="$extras,separate"; fi
"$UV" pip install --python "$PY" --refresh-package mabiscribe "mabiscribe[$extras] @ $SOURCE"
# Basic Pitch without its own requirements, which pull in TensorFlow (see the README).
"$UV" pip install --python "$PY" --no-deps basic-pitch==0.4.0

if ! "$PY" -c "import mabiscribe.gui"; then
	echo "The window needs your desktop's graphics libraries (see the error above). On Arch:
  sudo pacman -S --needed libglvnd fontconfig libxkbcommon" >&2
	exit 1
fi

# Playing songs needs FluidSynth and a General MIDI SoundFont, which only the system's package manager has.
if ! "$PY" -c "import fluidsynth, mabiscribe.play as p; assert p.default_sounds()" 2>/dev/null; then
	if command -v pacman >/dev/null; then set -- pacman -S --needed --noconfirm fluidsynth soundfont-fluid
	elif command -v apt-get >/dev/null; then set -- apt-get install -y libfluidsynth3 fluid-soundfont-gm
	elif command -v dnf >/dev/null; then set -- dnf install -y fluidsynth-libs fluid-soundfont-gm
	else set --; fi
	if [ $# -gt 0 ]; then
		echo "Playing songs needs FluidSynth and a General MIDI SoundFont from your system. Installing them:
  sudo $*"
		# </dev/null: this script itself may be arriving on stdin. sudo asks for the password on the terminal.
		sudo "$@" </dev/null || echo "That did not work, so mabiscribe cannot play songs yet. Run the command above
yourself; nothing else needs doing after it." >&2
	else
		echo "To play songs, install FluidSynth and a General MIDI SoundFont with your package manager." >&2
	fi
fi

for cmd in mabiscribe mabiscribe-mcp mabiscribe-http; do ln -sf "$APP/venv/bin/$cmd" "$BIN/$cmd"; done
cat >"$MENU" <<END
[Desktop Entry]
Type=Application
Name=mabiscribe
GenericName=Mabinogi MML maker
Comment=Turn MIDI or audio into Mabinogi MML, and check scores
Exec="$APP/venv/bin/mabiscribe-gui" %f
Icon=audio-x-generic
Terminal=false
Categories=AudioVideo;Audio;
END
if command -v update-desktop-database >/dev/null; then update-desktop-database -q "$DATA/applications" || true; fi

echo "
Done. Start mabiscribe from your app menu."
case ":$PATH:" in
*":$BIN:"*) echo "In a terminal: mabiscribe song.mid, mabiscribe check song.mmi, or mabiscribe play song.mmi" ;;
*) echo "In a terminal: $BIN/mabiscribe song.mid" ;;
esac
echo "To update or repair it, run the same install command again."
