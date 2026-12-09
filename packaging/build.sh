#!/usr/bin/env bash
# Builds the Windows download, dist/mabiscribe-setup.exe: an installer that asks where to put mabiscribe,
# then installs it with its window, a Start menu entry, FluidSynth and a SoundFont, and no Python needed.
# Run it on Windows in Git Bash, with Python 3.12 and Inno Setup 6 (GitHub Actions does, for each release).
# On Linux it builds and checks the folder only (dist/mabiscribe), to try out changes to the build quickly.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=dist/mabiscribe
rm -rf build dist
mkdir -p build dist
WINDOWS=false EXE=
case "$OSTYPE" in msys* | cygwin*) WINDOWS=true EXE=.exe ;; esac

python3 -m venv build/venv 2>/dev/null || python -m venv build/venv
PY=build/venv/bin/python
[ -e "$PY" ] || PY=build/venv/Scripts/python
"$PY" -m pip install -q pyinstaller ".[audio,gui]"
"$PY" -m pip install -q --no-deps basic-pitch==0.4.0  # see "For audio input" in the README
"$PY" -m PyInstaller --log-level WARN --noconfirm --distpath dist --workpath build/pyinstaller packaging/mabiscribe.spec
VERSION=$("$PY" -c "from importlib.metadata import version; print(version('mabiscribe'))")

# FluidSynth plays songs. It is LGPL, so it stays in its own folder where users can swap in their own build.
if $WINDOWS; then
	FS=fluidsynth-v2.6.3-win10-x64-cpp11
	curl -fsSL -o build/fluidsynth.zip "https://github.com/FluidSynth/fluidsynth/releases/download/v2.6.3/$FS.zip"
	echo "5522023a247de0e7d27c7678733d5abe7a591ef3b5fa400a520b8b50e0ae3791  build/fluidsynth.zip" | sha256sum -c -
	"$PY" -m zipfile -e build/fluidsynth.zip build
	mkdir -p "$OUT/fluidsynth"
	cp "build/$FS/bin/libfluidsynth-3.dll" "build/$FS/bin/sndfile.dll" "$OUT/fluidsynth/"
fi

# The General MIDI sounds: Fluid (R3) Mono GM (MIT), from the Debian package Ubuntu ships, with its copyright file.
DEB=fluidr3mono-gm-soundfont_2.315-7_all.deb
curl -fsSL -o build/sounds.deb "http://archive.ubuntu.com/ubuntu/pool/universe/f/fluidr3mono-gm-soundfont/$DEB"
echo "f4c90355eff569d0101997066ae62e50b0c1e62afe0dd8b87ed20926d03bbe72  build/sounds.deb" | sha256sum -c -
mkdir -p "$OUT/sounds"
"$PY" - build/sounds.deb "$OUT/sounds" <<'END'
import io, sys, tarfile
deb, out = open(sys.argv[1], "rb").read(), sys.argv[2]
at = 8  # an ar archive: "!<arch>\n", then members, each with a 60-byte header
while not deb[at:at + 16].startswith(b"data.tar"):
    at += 60 + int(deb[at + 48:at + 58]) + int(deb[at + 48:at + 58]) % 2
with tarfile.open(fileobj=io.BytesIO(deb[at + 60:at + 60 + int(deb[at + 48:at + 58])])) as tar:
    for name, to in (("fluidr3mono-gm-soundfont/FluidR3Mono_GM.sf3", "FluidR3Mono_GM.sf3"),
                     ("doc/fluidr3mono-gm-soundfont/copyright", "FluidR3Mono_GM license.txt")):
        with open(f"{out}/{to}", "wb") as f:
            f.write(tar.extractfile(f"./usr/share/{name}").read())
END

# The license of everything inside, as most of them ask.
mkdir -p "$OUT/licenses"
cp LICENSE "$OUT/licenses/mabiscribe.txt"
cp packaging/NOTICE.txt README.md "$OUT/"
cp packaging/LGPL-2.1.txt "$OUT/licenses/FluidSynth and libsndfile (LGPL-2.1).txt"
"$PY" - "$OUT/licenses" <<'END'
import re, shutil, sys
from importlib.metadata import distributions
from pathlib import Path
base = Path(sys.base_prefix) / "LICENSE.txt"  # Python's own, on Windows
if base.is_file():
    shutil.copy(base, Path(sys.argv[1]) / "Python.txt")
for dist in distributions():
    for file in dist.files or ():
        if re.match(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", file.name, re.I) and ".dist-info" in str(file):
            folder = Path(sys.argv[1]) / dist.metadata["Name"]
            folder.mkdir(exist_ok=True)
            shutil.copy(file.locate(), folder / file.name)
END

# Check that what it built works: MIDI in, a score checked, played into a WAV file, and audio heard back.
APP="$OUT/mabiscribe$EXE"
"$APP" examples/twinkle.mid -o build/smoke.mmi
"$APP" check build/smoke.mmi
"$APP" export build/smoke.mmi -o build/smoke.wav
"$PY" - build/smoke.wav <<'END'
import array, sys, wave
with wave.open(sys.argv[1]) as w:
    assert max(map(abs, array.array("h", w.readframes(w.getnframes())))) > 1000, "the WAV file is silent"
END
"$APP" build/smoke.wav -o build/heard.mmi
if ! $WINDOWS; then
	ls -l dist
	exit 0
fi

# The window must open, titled mabiscribe (an error box would have another title).
powershell -NoProfile -Command "\$p = Start-Process '$(cygpath -w "$OUT/mabiscribe-gui.exe")' -PassThru
	Start-Sleep 30; \$p.Refresh(); \$t = \$p.MainWindowTitle; Stop-Process \$p
	if (\$t -ne 'mabiscribe') { throw \"the window is titled '\$t'\" }"

# The installer. Windows paths must fit in 260 characters, so the folder chosen gets what the longest file leaves.
LONGEST=$("$PY" -c "import os, sys; print(max(len(os.path.relpath(os.path.join(d, f), sys.argv[1])) for d, _, fs in os.walk(sys.argv[1]) for f in fs))" "$OUT")
ISCC="/c/Program Files (x86)/Inno Setup 6/ISCC.exe"
[ -e "$ISCC" ] || choco install innosetup -y --no-progress
MSYS2_ARG_CONV_EXCL="*" "$ISCC" /Q "/DVersion=$VERSION" "/DMaxDir=$((259 - 1 - LONGEST))" packaging/mabiscribe.iss

# Install it silently in a folder named as a Korean or Japanese user's might be, use it, and remove it.
TARGET="$PWD/build/테스트 テスト/mabiscribe"
MSYS2_ARG_CONV_EXCL="*" dist/mabiscribe-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /STARTAFTER=1 "/DIR=$(cygpath -w "$TARGET")"
# /STARTAFTER=1, which the window's update button passes, opens the window once installed.
powershell -NoProfile -Command "Start-Sleep 20; Stop-Process -Name mabiscribe-gui -ErrorAction Stop"
mkdir -p "build/테스트 テスト/temp"
SCRATCH="$(cygpath -w "$PWD/build/테스트 テスト/temp")"
TEMP="$SCRATCH" TMP="$SCRATCH" "$TARGET/mabiscribe.exe" export build/smoke.mmi -o "build/테스트 テスト/song.wav"
MSYS2_ARG_CONV_EXCL="*" "$TARGET/unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES
sleep 15  # the uninstaller finishes in the background
if [ -e "$TARGET/mabiscribe.exe" ]; then echo "the uninstaller left mabiscribe.exe behind" >&2; exit 1; fi
ls -l dist
