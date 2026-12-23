#!/bin/sh
# Installs mabiscribe for this user, with an entry in the app menu. Run it again any time to update or
# repair it: it starts over each time. Needs only curl: no root, git or system Python (it brings its own).
#   curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh
# Options go after "sh -s --":
#   --demucs      also install Demucs, which makes the melody follow the singer in a recording (about
#                 320 MB to download, 1 GB on disk); later runs keep it. The window offers it too.
#   --dev         for testing mabiscribe: Scan for updates then finds every change pushed to the repository's
#                 main branch, not only releases; later runs keep it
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
	--dev) mkdir -p "$APP" && touch "$APP/follow-main" ;;
	--uninstall)
		rm -rf "$APP" "$MENU"
		for cmd in mabiscribe mabiscribe-mcp mabiscribe-http; do
			if [ -L "$BIN/$cmd" ]; then rm -f "$BIN/$cmd"; fi
		done
		echo "mabiscribe removed. FluidSynth, its SoundFont and ffmpeg came from your package manager, so they stay."
		exit 0 ;;
	*) echo "install.sh: unknown option $arg (use --demucs, --dev or --uninstall)" >&2; exit 2 ;;
	esac
done

# Install main as its newest commit: the window reads that commit from the install to tell when main has moved on.
if [ -e "$APP/follow-main" ] && [ -z "${MABISCRIBE_SOURCE:-}" ] && commit=$(curl -fsSL \
	-H "Accept: application/vnd.github.sha" https://api.github.com/repos/zurgace/ai-mml-mabinogi-transcribed/commits/main); then
	SOURCE="https://github.com/zurgace/ai-mml-mabinogi-transcribed/archive/$commit.tar.gz"
fi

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
# --torch-backend cpu: Demucs' PyTorch without NVIDIA's libraries, which add about 4 GB and need a graphics card.
"$UV" pip install --python "$PY" --torch-backend cpu --refresh-package mabiscribe "mabiscribe[$extras] @ $SOURCE"
# Basic Pitch without its own requirements, which pull in TensorFlow (see the README).
"$UV" pip install --python "$PY" --no-deps basic-pitch==0.4.0

if [ -e "$APP/with-demucs" ]; then
	echo "Getting Demucs' model (80 MB), unless it is here already"
	"$PY" -m mabiscribe.splitter || echo "Demucs' model did not download. It downloads by itself the first time
mabiscribe splits a song." >&2
fi

if ! "$PY" -c "import mabiscribe.gui"; then
	echo "The window needs your desktop's graphics libraries (see the error above). On Arch:
  sudo pacman -S --needed libglvnd fontconfig libxkbcommon" >&2
	exit 1
fi

# Playing songs needs FluidSynth and a General MIDI SoundFont, and reading opus, m4a and video files
# needs ffmpeg. Only the system's package manager has them.
sounds= video=
if ! "$PY" -c "import fluidsynth, mabiscribe.play as p; assert p.default_sounds()" 2>/dev/null; then sounds=1; fi
if ! command -v ffmpeg >/dev/null; then video=1; fi
if [ -n "$sounds$video" ]; then
	# ${x:+...} adds those packages only when x is set; Fedora's own ffmpeg is called ffmpeg-free.
	if command -v pacman >/dev/null; then
		set -- pacman -S --needed --noconfirm ${sounds:+fluidsynth soundfont-fluid} ${video:+ffmpeg}
	elif command -v apt-get >/dev/null; then
		set -- apt-get install -y ${sounds:+libfluidsynth3 fluid-soundfont-gm} ${video:+ffmpeg}
	elif command -v dnf >/dev/null; then
		set -- dnf install -y ${sounds:+fluidsynth-libs fluid-soundfont-gm} ${video:+ffmpeg-free}
	else set --; fi
	what="${sounds:+playing songs needs FluidSynth and a General MIDI SoundFont}"
	what="$what${sounds:+${video:+, and }}${video:+reading opus, m4a and video files needs ffmpeg}"
	if [ $# -gt 0 ]; then
		echo "Some parts come from your system: $what. Installing them:
  sudo $*"
		# </dev/null: this script itself may be arriving on stdin. sudo asks for the password on the terminal.
		sudo "$@" </dev/null || echo "That did not work, so those parts of mabiscribe won't work yet. Run the command
above yourself; nothing else needs doing after it." >&2
	else
		echo "Some parts come from your system: $what. Install them with your package manager." >&2
	fi
fi
# Fedora's own ffmpeg-free may not read the AAC sound in m4a and mp4 files; RPM Fusion's ffmpeg does.
if command -v ffmpeg >/dev/null && ! ffmpeg -hide_banner -decoders 2>/dev/null | grep -q ' aac '; then
	echo "Your ffmpeg can't read m4a or mp4 files. On Fedora, add RPM Fusion (https://rpmfusion.org/Configuration),
then run: sudo dnf swap ffmpeg-free ffmpeg --allowerasing" >&2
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
