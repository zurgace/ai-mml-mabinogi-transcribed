# mabiscribe (in alpha, barely playtest ready)

Turn a MIDI file, a recording (mp3, wav, flac, ogg, opus, m4a) or a video's sound (webm, mkv, mp4)
into Mabinogi MML you can play in game.
In its window you listen to the result, change it, and copy the MML for the game. You can also type
notes yourself, as in 3MLE: see [Type notes yourself](#type-notes-yourself). It saves scores (`.mmi`)
and Musical Nexus Editor files (`.mne`), which [other editors](#editors) open too.

**Status:** alpha, released as v0.0.x: expect bugs and changes. MIDI and audio input work, from the command line, from Python,
or from an LLM agent through an MCP server, an OpenAI-style tool schema or a local HTTP endpoint.

## Install

### Linux (CachyOS, Arch, Ubuntu and others)

Paste this into a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh
```

Then start **mabiscribe** from your app menu. Open a MIDI, audio or video file to turn it into MML,
or a `.mmi` or `.mne` score to check its MML. You can also drag a file onto the window. **Copy MML for the game** puts the result on the clipboard.
**Paste MML…** saves MML you copied as a score, such as a part copied from a song's
page on [Musical Nexus](https://musicalnexus.net/): one part at a time, kept as written.
**Play** (or the Space bar) lets you hear the song it made, or the score you opened. While it plays,
Play turns into **Pause**, which stops at that spot; Play goes on from there. **Stop** goes back to
the start. The time next to them shows how far it has played and how long the song is, such as
0:12 / 0:45.

The **Song** tab at the left has everything that turns a song into a score: the ways to arrange it, your
Composing rank, the versions, the passage buttons and the report. The **Note list** tab beside it lists
every note of the part chosen in the tabs at the top (**Melody**, **Chord 1** and **Chord 2**). At the
right are the notes, and under them the text of that part, to [type in](#type-notes-yourself).

**Show the notes** (at the right of the Play row) shows the song's notes in one of two ways, or not at all; the
window remembers your choice:

- **As bars beside a piano keyboard**: each bar is a note. Higher bars are higher notes, and longer
  bars are held longer. The keyboard at the left shows which piano key each row is, with each C
  named (C4 is the middle of a piano, the game's `o4c`), and the ruler at the top counts the bars. The
  part chosen in the tabs has thick bars, the others thin ones. Blue is the tune, purple the higher backing
  part and orange the low one. With **Six parts**, light blue, yellow and pink are the three extra parts.
  Grey notes, with **Full music**, are ones a score scroll leaves out. Red notes are too high or too low for the instrument you chose: a red line marks where they
  start, such as "Notes above this line are too high for the Violin". A green line shows where the
  music is and moves across as it plays, and the view turns the page to keep it in sight. It
  follows **The song you opened** too.
- **As sheet music**, for players who read music: a staff for each part (Melody, Chord 1 and Chord
  2, as the score scroll names them), with the tempo, bar numbers, and notes tied across bar lines.
  The same green line stands on each note as it plays, and the view scrolls down to keep it in
  sight. Notes the instrument can't play are red. With **Full music**, the notes a
  score scroll leaves out are on staves of their own, named Other notes, under Chord 2. With **Six parts**,
  the three extra parts are there as Extra 1, 2 and 3. It is drawn by [verovio](https://www.verovio.org/) (LGPL). It has no key signature yet:
  every sharp is written beside its note. A long song's sheet music takes a few seconds to write the first
  time. Then mabiscribe goes on to write it for the other ways in the first list, and for a window as large as
  the screen, so those show at once when you pick them (for a 4-minute song, that takes about half a minute).

Click anywhere on the notes, in either view, to move the music there. If it's playing, it plays on
from there; if it's paused, the passage to change (see below) moves there too.

To compare by ear, pick **The song you opened** in the Song tab: Play, Pause and Stop then play the
recording, video or MIDI file you opened, at the same spot as the score. Pick **The score** to go
back; it goes on from where the song was. Music that is playing keeps playing as you switch. For a
recording, "the same spot" follows the recording's own beat, even where it speeds up or slows down,
and allows for the From time you typed. A MIDI file plays with all its tracks.

Each time you click **Run again**, the new score is kept in the **Version** list, up to five of
them, named by how they were made ("2. Mabi parts, Lute"). Pick one to hear it at the
same spot as the one before. The version you pick is the one **Copy** copies and the one saved as
`song.mmi`. Opening another song starts a new list.

Something sounds wrong in one spot? Press **Pause** right after it. The window then shows that
passage as times, such as "the passage from 0:32 to 0:40", and lets you change it:

- Choose which sound to change: **the tune**, **the higher backing part** or **the low backing
  part** (the deepest notes). The backing parts are there with **Full music**, **Mabi parts** and
  **Six parts**.
- **Hear only this part**: tick it to hear the part you chose alone, and choose another part to
  hear that one instead. This way you can tell which part sounds wrong. Untick it to hear all the
  parts again. The music goes on from the same spot, and the time beside Play says "Only the tune
  is playing" while it's on. It changes only what you hear: Copy and the saved files keep every
  part. It isn't there with **Main tune only**, and it does nothing while **The song you opened**
  is picked.
- **Try another note**: that part plays a different note there, the next one down (for the low
  part, the next one up). Click again to go one note further. When the tune steps down, the high
  note it gave up is left out, so a high instrument that covered the singer is gone.
- **Leave it out here**: that part plays nothing there. The other parts play as before.
- **Longer** and **Shorter** change the passage a bar at a time. Right after a change, the change
  grows or shrinks with it.
- **Undo** (or Ctrl+Z) takes back the last change. Keep clicking to go back to the first version.

After each change, the song plays again from a little before the passage, so you hear it. The song
is not heard again (a recording takes a while), only arranged again, so a change takes a moment.
The report, Copy and the scrolls follow the changed version. Your changes are kept in the
**Version** list too: the first one makes a new version, such as "2. Mabi parts, Lute,
changed by hand", and the next ones change it. Pick the version before it to hear the difference.
**Run again** keeps your changes when it uses the notes it already heard (see below). With **Main
tune only**, only the changes to the tune stay. Opening another song starts afresh.

Pick another way in the first list, such as **Mabi parts** after **Full music**, and you hear it at
once, from the same spot: the music plays on while it changes. A way you tried already comes back
from the **Version** list; a new one takes a moment and is added to it. Picking another instrument
or rank works the same way (another rank sounds the same, so it takes the place of the version shown).

**Run again** doesn't listen to a recording again: it uses the notes it heard the first time, so it takes a moment
instead of a while. It listens again only when the file has changed, or when you change **Melody follows the
singer** or the From and To times.

The first time you open a song, the window asks for your Composing skill's rank in the game, and
remembers it. The rank sets how long one score scroll can be. A song too long for one scroll is
split at bar lines into several, saved as `song-1.mmi`, `song-2.mmi` and so on, to play one after
another. The button then reads **Copy scroll 1 of 3**: paste that scroll in game, click again for
the next, and the window says which one is on the clipboard. **Play** still plays the whole song.
To change your rank, or not split at all, use the second list in the Song tab. The song is split again at once.

#### Type notes yourself

The box under the notes holds the text of one part, as MML: the text the game reads a song from. Type in
it, and the notes show at once. You can start from nothing (**New**, or just start typing), from a score
you opened, or from one mabiscribe made. If you know 3MLE, it works the same way.

- `c d e f g a b` are the notes, with `+` or `-` after one for sharp or flat. A number is its length: `d4`
  is a quarter note, `d8` half as long. `o1` to `o8` sets how high the notes after it are, and `<` and `>`
  go one lower or higher. So `o1d4` is a low d, a quarter note long. **Help > How to type notes** (F1)
  lists the rest: `l`, `r`, `v`, `t`, `.` and `&`.
- The tabs **Melody**, **Chord 1** and **Chord 2** choose the part (Alt+Left and Alt+Right).
- **Space** plays and pauses, also while you type, as MML needs no spaces. **Ctrl+Space** plays from the
  cursor. Ctrl+Left and Ctrl+Right move the music one bar. While it plays, the note you hear is marked in
  the text. Pause, or click the notes, and the cursor goes to that note. Typing pauses the music.
- What isn't MML is underlined in red. The line at the bottom says why, how many characters the part has
  (red when it is over your rank's limit), and what is in force at the cursor, such as `t120 o4 v8 l4`.
- **Save** (Ctrl+S) saves the score with your text as you typed it. mabiscribe writes `song.mmi` itself
  each time you open `song.mid`, so typing over a song's score is saved under another name, such as
  `song-edited.mmi`. When you open or start something else, or close the window, it asks about changes
  you haven't saved.
- **Copy MML for the game** copies your text as it is. If it's too long for your rank, mabiscribe looks for
  a shorter spelling of the same notes, then splits it into scrolls.
- After typing over a score made from a song, the passage buttons rest, since they would undo your typing.
  Pick the version again in the **Version** list to go back to it.
- Pasting a whole `MML@...;` text in the box (Ctrl+V) fills all three parts, or all six.
- **Save** with **Six parts** writes a `.mmi` file with two tracks: the Mabi parts, then the extra parts. It
  opens again with all six. A `.mne` file can't hold them.
- **Copy all six parts** is there only with **Six parts**. It copies one text with all six, for a game that
  takes six: `MML@melody,chord 1,extra 3,chord 2,extra 1,extra 2;`, the three high parts and then the three
  low ones. Mabinogi can't read it.

The window speaks plainly, for players who know no music:

- The first list says how to arrange the song. **Full music**, the first choice, plays every note of
  the song. A score scroll plays at most three notes at once, so Copy copies only the Mabi parts,
  and the other notes are grey. **Mabi parts** plays only what the game plays: the tune and two
  softer backing parts under it, without the notes that clash with the tune. **Main tune only**
  plays just the tune you would hum. The choices ending in **notes moved to fit** move the red notes, the ones the instrument can't play, up or down to
  the same note higher or lower, which it can play. **Six parts (not for Mabinogi)** plays up to six
  notes at once, for a fuller sound: the Mabi parts, and Extra 1, 2 and 3, which fill in the harmony a
  little softer, with notes the three have no room for. Each has its own tab, to read, change and copy. **Copy MML for the game** still copies only
  the Mabi parts, and **Copy all six parts** is for a game that takes six. It needs the song itself: a finished score (`.mmi`, `.mne`) has no other notes to add, and
  the window says so. Listen to a few.
- After a score is made, the window lists the steps to get it into the game (see
  [Getting it into the game](#getting-it-into-the-game)).
- **Find on Musical Nexus** asks for the song's name (it guesses from the file name) and searches
  [Musical Nexus](https://musicalnexus.net/) for it in your browser. A song another player made by
  hand often sounds better than a transcription. If it's there, copy its MML and click
  **Paste MML…**. mabiscribe only opens the page: the site's terms forbid reading it from code.
- When something goes wrong, the window says what happened and what to do next, such as "this file
  isn't a MIDI file mabiscribe can read; try another copy of the song". The report's lines are
  plainer too, on the command line as well: "Fits on a score scroll at Composing rank F or higher"
  instead of "fits rank F".

mabiscribe doesn't download songs. To use a song from a video, such as one on YouTube, save it as
a file first, then open that file.

A video often runs 3 to 4 minutes, and a low Composing rank holds far less. To use only part of a
recording or video, type where it starts and ends in the boxes next to **Use only part of a recording
or video**, in minutes and seconds, such as 0:45 and 1:30. Leave a box empty for the very start or
end. This works for recordings and videos; a MIDI file is always used whole.

About the installer:

- It needs only curl: no git or Python of your own. It brings its own Python, kept apart from the
  system's, so system updates don't break it. Everything goes in `~/.local/share/mabiscribe`, plus
  the app menu entry and the `mabiscribe` commands in `~/.local/bin`
  (`mabiscribe-mcp` and `mabiscribe-http` are for [LLM agents](docs/attach-an-llm.md)).
- The first time, it asks for your password once: it installs FluidSynth and a General MIDI
  SoundFont (instrument sounds) to play songs with, and ffmpeg to read opus, m4a and video files,
  with your system's package manager. On Arch that is
  `sudo pacman -S fluidsynth soundfont-fluid ffmpeg`. If that step fails, the rest still installs,
  and it shows the command to run yourself.
- On Fedora it installs Fedora's own `ffmpeg-free`. If that can't read m4a or mp4 files, the
  installer says so: install the full ffmpeg from [RPM Fusion](https://rpmfusion.org/Configuration)
  with `sudo dnf swap ffmpeg-free ffmpeg --allowerasing`.
- To update, click **Scan for updates** at the bottom right of the window: it says whether a newer
  release is out and installs it if you agree. A bar moves beside the button while it works, then
  the window opens again. Or run the same command again, which also repairs it: it starts over each
  time.
- To test mabiscribe as it changes, install it once with `--dev`. **Scan for updates** then finds every
  change pushed to the `main` branch, says what the newest one is, and installs it if you agree. These
  changes are newer than any release and may be broken. If one stops the window from opening, run the
  install command again once it is fixed. To go back to releases only, delete
  `~/.local/share/mabiscribe/follow-main`.

  ```bash
  curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh -s -- --dev
  ```

- In a recording, mabiscribe takes the highest notes as the melody, so a violin or synth playing
  above the singer can take it over. Tick **Melody follows the singer** to pick the singer's voice
  out of the recording first ([Demucs](#for-audio-input)). The first time, the window asks before it
  downloads this part: about 330 MB, taking 1.0 GB on your computer. You can keep using mabiscribe
  while it downloads, and updates keep it. A 3-minute song then takes about a minute longer. To
  install it from a terminal instead, run the installer once with `--demucs`:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh -s -- --demucs
  ```

- To remove it:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh -s -- --uninstall
  ```

### Windows

For Windows 10 and 11 (64-bit). Each [release](https://github.com/zurgace/ai-mml-mabinogi-transcribed/releases)
has an installer that brings everything mabiscribe needs. While in alpha, releases are marked **Pre-release**.

1. Download `mabiscribe-setup.exe` from the newest release and open it.
2. If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. This appears
   because mabiscribe isn't code-signed.
3. Choose where to install it, then click **Install**. The folder it suggests is fine, and needs no
   administrator rights. If you pick one it can't use, it says so before installing anything.
4. Start **mabiscribe** from the Start menu.

- It also adds the `mabiscribe` command for Command Prompt and PowerShell windows opened after
  installing, such as `mabiscribe play song.mmi` to hear a score.
- To update, click **Scan for updates** at the bottom right of the window: it says whether a newer
  release is out and installs it if you agree. A bar moves beside the button while it downloads, then
  the window opens again. Or run the newest `mabiscribe-setup.exe` again, which also repairs it.
- To remove it, use **Settings > Apps**.
- **Melody follows the singer** (Demucs, `--separate`) is not in the Windows download yet.
- Opus, m4a and video files (webm, mkv, mp4) don't open on Windows yet: the installer doesn't bring
  ffmpeg yet. Use mp3, wav, flac or ogg.

## Install from source

For working on mabiscribe. You need Python 3.9 or newer, and git. On Arch-based systems such as CachyOS:
`sudo pacman -S --needed git python`.

```sh
git clone https://github.com/zurgace/ai-mml-mabinogi-transcribed.git
cd ai-mml-mabinogi-transcribed
python -m venv .venv
source .venv/bin/activate        # fish, CachyOS's default shell: source .venv/bin/activate.fish
pip install .                    # Windows: .venv\Scripts\activate, then pip install .
```

Activate the environment again (the `source` line) in each new terminal before running mabiscribe.
Arch-based systems refuse `pip install` into the system Python, so use the virtual environment
above, or `pipx install .`.

To follow mabiscribe's changes, install it with `pip install -e ".[test]"` instead. Then `git pull`
updates it, and `pytest` runs the tests. For the window and `mabiscribe play`, add the `gui` extra
(Python 3.10 or newer; it brings verovio, which draws the sheet music), and install FluidSynth and a SoundFont from the system: on Arch,
`sudo pacman -S fluidsynth soundfont-fluid`. Run the window with `mabiscribe-gui`.

To build the Windows installer yourself, run `packaging/build.sh` on Windows in Git Bash, with
Python 3.12 and [Inno Setup 6](https://jrsoftware.org/isinfo.php); it writes `dist/mabiscribe-setup.exe`
and checks it. To publish a release, open **Actions > Release > Run workflow** on GitHub, tick
**Publish a release** and run it on `main`: it tags the version in `pyproject.toml`, builds the
installer and publishes it. Pushing a tag such as `v0.0.2` does the same. Raise the version in
`pyproject.toml` and `src/mabiscribe/__init__.py` first: the window offers a release only when its
version is above its own. To look for one, the window asks GitHub's API each time it starts (naming a newer release on its
button) and when **Scan for updates** is clicked.

### For audio input

[Basic Pitch](https://github.com/spotify/basic-pitch) hears the notes. Install what it runs on, then
Basic Pitch itself without its own requirements: those pull in TensorFlow, which has no builds for
new Pythons and breaks with numpy 2. mabiscribe runs the ONNX model that ships with Basic Pitch instead.

```sh
pip install ".[audio]"
pip install --no-deps basic-pitch==0.4.0
```

mp3, wav, flac and ogg are read as they are. Opus, m4a, webm, mkv and mp4 also need
[ffmpeg](https://ffmpeg.org/) from your system (`sudo pacman -S ffmpeg` on Arch,
`sudo apt install ffmpeg` on Ubuntu): mabiscribe turns the file's first sound track into a
temporary WAV file with it first, and reads that. In Python, `mabiscribe.audio.to_wav(path, out)`
does that step on its own.

Tested on Linux with Python 3.9, 3.13 and 3.14. Audio needs Python 3.14 or older, as onnxruntime,
which runs Basic Pitch's model, has no build for newer Pythons yet. If your system's Python is newer,
make the environment with [uv](https://docs.astral.sh/uv/) instead of `python -m venv`
(`sudo pacman -S uv` on Arch): `uv venv --seed --python 3.14 .venv`.

`--separate` also needs [Demucs](https://github.com/adefossez/demucs), which splits a song into
vocals, bass and other instruments first, and [SwiftF0](https://github.com/lars76/swift-f0), which
follows the singer (its model is 135 KB and comes with it). Demucs brings PyTorch, and downloads its model
(80 MB) the first time it runs. Install PyTorch's CPU-only build first:

```sh
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install ".[separate]"
```

That downloads about 250 MB and takes 930 MB. Without the first line, pip's PyTorch comes with
NVIDIA's CUDA libraries, about 5 GB. Those only help with an NVIDIA graphics card, where Demucs
runs much faster; on the CPU, a 3-minute song takes about a minute (measured on 4 cores). install.sh
and the window always install the CPU-only build. In install.sh's copy, the model is kept in
`~/.local/share/mabiscribe/models`, so removing mabiscribe removes it too.

## Use

```sh
mabiscribe song.mid                        # melody only, writes song.mmi
mabiscribe song.mid -o song.mne            # a Musical Nexus Editor file instead
mabiscribe song.mid --mode chords          # melody, chord 1 (inner voice) and chord 2 (bass)
mabiscribe song.mid --mode six             # those three and three extra parts, for a game that takes six
mabiscribe song.mid --rank 5               # split into scrolls that each fit rank 5's limits
mabiscribe song.mid --limits 1200,800,500  # or give the limits yourself
mabiscribe song.mid --json                 # the report as JSON, with the MML@ text
mabiscribe song.mp3                        # a recording: Basic Pitch hears the notes
mabiscribe song.mp3 --separate             # split the stems first; the singer gets the melody
mabiscribe song.mp3 --start 0:45 --end 1:30  # only that part of the recording
mabiscribe song.mid --mode chords --edit 12-16:chord1:next_note  # change one part for some bars
mabiscribe check song.mmi                  # check the MML in a file: problems, characters, rank
mabiscribe song.mid --instrument Lute      # for the lute: notes it can't play move by octaves
mabiscribe instruments                     # the game's instruments, with their numbers and notes
mabiscribe play song.mmi                   # hear a .mmi or .mne score; Ctrl+C stops it
mabiscribe export song.mmi                 # save it as song.mid; -o song.wav saves the sound instead
```

`mabiscribe check` reads the MML in a `.mmi` or `.mne` file, or any text file holding `MML@...;`, the
way the game plays it. It lists what the game would read differently from how it looks, such as an
unknown character, a value out of range, or a tie (`&`) not followed by the same note, each with the
part and character it is at, and anything odd about the file itself. It exits with 1 when it finds a
problem. A `.mmi` file says whether it leaves out the song part; for other files, add `--exclude-song`.

`mabiscribe play` and `mabiscribe export` play the score as the game reads it, through
[FluidSynth](https://www.fluidsynth.org/), on the instrument the score is for. Add `--sounds FILE` to
use a sound bank of your own instead (SF2, SF3 or DLS).

`--edit BARS:PART:CHOICE` changes which notes one part takes for some bars, as the window's passage
buttons do. BARS is a bar or a range, counted from 1 in the score mabiscribe writes (the report's
times and the scroll lines show where bars fall). PART is `melody`, `chord1` (the higher backing
part) or `chord2` (the low one, in chords mode only). CHOICE is `next_note` (the next note down; for
`chord2`, the next one up) or `leave_out` (the part is silent there). Give `--edit` again for more
edits; they apply in order, and the report lists each one with its times. LLM agents pass the same
edits as `edits`, a list of `{"first", "last", "part", "choice"}` (see `src/mabiscribe/passage.py`).

### The game's own sounds

A score scroll plays on one instrument, the one you hold in game. Choose it in the window (the list
next to **Game sounds…**) or with `--instrument`; the score saves it. In the window, notes it can't
play stay where they are, show in red, and the report says how many; pick a way ending in **notes
moved to fit** to move them up or down by octaves. With `--instrument`, they move by octaves, and
the report says how many.

To sound like the game, mabiscribe plays your game's own instruments. They are all in one file,
`MSXSpirits.DLS`, in the `MP3` folder of the game's install folder. mabiscribe looks for it by
itself: on Linux in Steam (and its Proton folders), and in Wine, Lutris and Bottles folders; on
Windows in the Nexon and Steam folders. If it doesn't find it, click **Game sounds…** and choose the
file, such as one copied from a Windows PC, or run
`mabiscribe instruments --sounds FILE --remember`. mabiscribe remembers where it is and reads it
there. It never copies or shares it.

Without that file, each instrument plays its nearest General MIDI sound, such as a nylon guitar for
the lute. `mabiscribe instruments` lists the instruments, and says whether it found the game's file.

From Python:

```python
from mabiscribe import convert

report = convert("song.mid", mode="chords")
print(report["mml"])  # MML@...;  ready for the game's clipboard
```

| Option | Default | What it does |
|---|---|---|
| `--mode melody`, `chords` or `six` | `melody` | One part, the melody plus two chord parts (inner voice and bass), or those three and three softer extra parts, for a game that takes six. Mabinogi can't play the extra ones: `--rank` and `--limits` are about the first three. `--json` gives the text with all six as `mml_six`. |
| `--rank R` | off | Split a song too long for one score scroll at this Composing rank (Practice, F to A, then 9 to 1) into several that each fit, cut at bar lines. They are saved as `song-1.mmi`, `song-2.mmi` and so on, to play one after another; `song.mmi` keeps the whole song. A song that fits stays one scroll. |
| `--limits M,C1,C2` | off | The same, with character limits you give for melody, chord 1 and chord 2. |
| `--exclude-song` | off | For a score without the song part, which gives each part a third of the melody limit more. Changes `--rank` and the rank reported, and marks the `.mmi` file. |
| `--grid N` | `16`, or `32` | Snap notes to 1/N notes. Use 48 for music with triplets. The default is 32 for a recording with fast notes over a slow beat (under 120), else 16. |
| `--separate` | off | Audio only: split the song with Demucs first (see [How it works](#how-it-works)). |
| `--melody-track N` | none | Take the melody from this MIDI track, or with `--separate` this stem: 1 vocals, 2 other, 3 bass, 4 backing vocals. `--json` lists them. Without it, a MIDI track named for the singer or the tune is taken (see [How it works](#how-it-works)). |
| `--title T` | file name | Title stored in the file. |
| `-o PATH` | next to the input | Where to write: a `.mmi` file, or a `.mne` file for Musical Nexus Editor. |

Nothing is split unless you pass `--rank` or `--limits`. The report always gives each part's
character count and the lowest rank it fits, and lists everything that was changed or left out.
When the song is split, it lists each scroll with its time span, bars, file and characters. In the
`--json` report, `scrolls` holds each scroll's `path`, `mml`, `chars`, `bars` and `start_s` to
`end_s`; `mml` is the first scroll's, so it always fits, while `chars` and `min_rank` are the whole
song's. `song_times` pairs the score's ticks with seconds into the file you opened, at each bar line
and at the end, so a program can play the same spot of the song.

## Use from an LLM agent

mabiscribe is not tied to one LLM. It offers one tool, `mabiscribe_convert`, that any LLM can call:
through an MCP server (Claude Desktop, Claude Code, opencode and other MCP apps), an OpenAI-style
tool schema (your own code, against OpenAI or a local server such as llama.cpp or Ollama), or a local
HTTP endpoint. Everything runs on your computer. The Linux install includes all three.
[Attach an LLM](docs/attach-an-llm.md) shows how, for each.

## Editors

mabiscribe's window plays and edits scores itself. These free editors also open what it writes. None of them is part of mabiscribe or made by its authors.

- [MabiIcco](https://fourthline.jp/mabiicco/), by Fourthline (たんらる), for Windows: opens `.mmi` files.
  On first start it asks for the game's instrument files.
- [Musical Nexus Editor](https://musicalnexus.net/software/mne), for Windows: opens `.mne` files
  (`mabiscribe song.mid -o song.mne`).
- [MabiMmlEmu](https://github.com/logue/MabiMmlEmu), open source (MIT), plays `.mmi` files in a web
  browser with sounds close to the game's. There is no public copy to use: you run it yourself with
  Node.js, as its README explains. It plays a melody note held across a tempo change as two notes.

## Getting it into the game

1. Listen to it with **Play** in the window, and pick **The song you opened** to hear the same spot
   of the song. Not right? Choose another way to arrange it in the first list: you hear it at once,
   from the same spot. Each try is kept in the **Version** list: hear them in turn and pick the best.
   Wrong in one spot only? Pause there and change that passage.
2. Click the copy button under the report. (Without the window: open the `.mmi` or `.mne` file in an
   [editor](#editors) and copy the MML there, or take `mml` from the `--json` report.)
3. In game, compose a score scroll (with the Composing skill) and click **Read from the Clipboard**.

The window shows these steps each time it makes a score.

MabiIcco writes its own game MML when it opens a file, so its character counts can differ from
mabiscribe's, by up to about a tenth either way in tests. Close to a rank's limit, go by the rank
MabiIcco shows, or paste mabiscribe's `mml` text, which is what its counts are for.

`examples/` has a public-domain tune with both outputs, to check by ear.

## How it works

1. Read the MIDI notes and tempo changes. Drums on channel 10 are skipped.
2. Snap notes to the grid, move notes outside o1c to o8c by octaves, and drop empty bars at the start.
3. Split the music into parts that play one note at a time. The melody is the highest note at each
   moment. In chords mode, chord 2 is the lowest of what is left and chord 1 the highest of the rest.
   Both play softer than the melody (`v5`, and the melody `v8`), so the tune stands out. Chord 1 is
   moved down by octaves where it would play above the melody. A note that clashes with the melody or
   chord 2 for more than a quarter of its length is left out: one a semitone away, or that and whole
   octaves. A major seventh, such as B under A sharp, is no clash: it is a chord many songs are built on.
   - A MIDI file's track names can say which track is the tune: names such as Vocal, Voice, Vox,
     Sing, Lead or Melody, in any letter case, or メロディ, ボーカル, 歌, 멜로디 and 보컬. Then that
     track is the melody, and where it is silent for a bar or more, the melody follows the other
     tracks. A melody or lead vocal track wins over a plain vocal, and a vocal over a lead
     instrument. Backing vocals, a chorus or a harmony track never count. If two tracks match
     equally well, or the track plays for less than a tenth of the song, the highest note is the
     melody as before. The report says which track it took, and why. `--melody-track N` picks
     another one.
   - Passage edits change this rule for some bars (`--edit`, or the passage buttons in the window).
     They are kept as data (`Edit` in `src/mabiscribe/passage.py`), and `arrange()` applies them
     while it picks each part's notes, so a note one part gives up or takes changes what the next
     part can take.
   - Japanese and Korean track names are often saved as Shift-JIS or EUC-KR, not UTF-8. mabiscribe
     reads them either way, so `--json` lists them as they were written.
4. Spell each part in as few characters as possible: the best default length (`l`), ties (`&`) for
   odd lengths, and `<`, `>`, `b+` or `c-` for octave moves.
5. Place tempo changes the way MabiIcco does. A `t` in any part sets the tempo for all three, so each
   change goes in the one part where it needs the fewest extra rests. Only when every part holds a
   note across a change is the melody note split there, and the rest of it is silent (`v0`). The
   saved file keeps every change in the melody, tied across notes, the way MabiIcco saves files. So does the
   text with six parts.

A recording is turned into notes like this, then goes through steps 2 to 5:

- An opus, m4a, webm, mkv or mp4 file, or one that libsndfile can't read, becomes a temporary WAV
  file first, with ffmpeg. Everything below reads that file.

- librosa finds the beats. Each beat becomes a quarter note, so notes keep to the music's own timing
  even where it drifts. The score gets one tempo, the average beat.
- Basic Pitch hears the notes, down to 60 ms long. Only notes it hears start count, not the ones it
  guesses. A note that still sounds counts as played again only when Basic Pitch is surer of it, so
  that a ringing note stays one note. mabiscribe then leaves out overtones (a note struck together
  with a much stronger one an octave or other overtone below it), and notes heard far less surely
  than the rest.
- Notes in a recording ring on, so step 3 differs a little from a MIDI file's. The melody may step
  down by up to 7 semitones to a new note while its last one still sounds. Low notes that show
  through a gap in the melody, more than 15 semitones below it, go to the chords. A note too short
  for the grid lasts one grid step, unless another note starts in that step. A quick slide into a note
  of the melody is written as a 1/64 note just before it. Why, and what it
  gained: [docs/editor-spec.md](docs/editor-spec.md), section 7, The tune of a recording.
- Each bar plays as loud as the recording is there, beside its middle bar: the melody from `v5` to
  `v11`, one step for every 4 dB, and the chords softer in the same proportion as `v5` to `v8`.
- With `--separate`, Demucs first splits the song into vocals, bass and other instruments; drums are
  left out. Basic Pitch hears each stem on its own. Since it also hears notes in a stem that is
  nearly silent, a stem's notes count only where that stem is clearly heard in the mix. When the
  singer sings for a tenth of the song or more, the melody comes from the vocals. There,
  [SwiftF0](https://github.com/lars76/swift-f0) follows the pitch of the one singer, so vibrato and
  slides stay in one note, and a new note starts where librosa hears a new syllable. The other voices
  Basic Pitch hears in the vocals, such as a harmony, go to the backing parts. Where the singer
  is silent for a bar or more, such as in an intro or a solo, the melody follows the other
  instruments, and the report says in which bars.

## Game rules it relies on

These come from community sources, real `.mne` files and MabiIcco's source code, not from Nexon.

- The game reads `MML@melody,chord1,chord2;` from the clipboard. Each part plays one note at a time.
- Tempo `t32` to `t255` (default 120) applies to all parts, whichever part it is in. Lengths `l1` to
  `l64`, with dots. The default octave is 4.
- Nothing above `n96` (o8c) plays, and octave 0 needs the `n` command, so mabiscribe stays in o1c to o8c.
- Character limits by rank are in `RANK_LIMITS` in `src/mabiscribe/mml.py`, matching MabiIcco.
  They count the song part as included. Leaving the song part out gives each part a third of the
  melody limit more.

Sources: [MML](https://wiki.mabinogiworld.com/view/MML) on the Mabinogi World Wiki,
[Opalthira's MML Guide](https://musicalnexus.net/games/mabinogi/guides/opalthiras-mml-guide-g2),
[NamuWiki: Composer](https://en.namu.wiki/w/%EC%9E%91%EA%B3%A1(%EB%A7%88%EB%B9%84%EB%85%B8%EA%B8%B0)).

`tests/test_mabimmlemu.py` checks that MabiMmlEmu's reader
([@logue/smfplayer](https://www.npmjs.com/package/@logue/smfplayer), MIT) reads mabiscribe's `.mmi`
files and `MML@` text back note for note. It is skipped unless Node.js is installed and you have run
`npm install --prefix tests`. No MabiIcco code is part of mabiscribe.

## Known limits

- One instrument part (melody and two chords). The song part and ensembles are not written.
- A score made from a recording gets louder and softer bar by bar, not note by note. One made from a MIDI
  file keeps one volume for each part: the melody the game's default `v8`, the chords `v5`. You can type
  other volumes (`v`).
- The instrument numbers and ranges come from community posts, and most are not yet checked
  against the game: `mabiscribe instruments` marks those. Which instruments play only the melody is
  not known yet.
- A song over the limits is split into scrolls, each taking as many bars as fit, so the last one
  can be short. A note held across the cut ends there, and is not played again in the next scroll.
  Each scroll begins at a bar line, so one bar must fit a scroll on its own.
- When a higher note cuts a held melody note, the rest of the held note is dropped. In a recording, a
  note up to 7 semitones lower cuts it too.
- Audio is transcribed, not read: expect wrong and missing notes, and fix them by ear.
- In a recording, some held notes still come back as repeats of the same note, mostly low ones. The
  other way round, a note played again fast, while it still rings, can join the one before.
- Without **Melody follows the singer**, a sung note with strong vibrato can come back as several short
  notes, a step apart.
- With **Melody follows the singer**, a syllable sung at the same pitch as the one before, without a
  consonant between them, can join it. Shouted or growled singing still gets wrong notes.
- From audio, the tempo can come out at half or double speed, and where the bar starts is a guess, so
  bar lines can be off. Audio always gets one tempo and 4/4 time.

## Report a problem

Report problems and ideas on GitHub, in
[Issues](https://github.com/zurgace/ai-mml-mabinogi-transcribed/issues) (it needs a free GitHub
account). Say what you opened, what you clicked and what the window said.

## Copyright

mabiscribe does not check what you feed it. Most songs are under copyright: arranging one for your
own play may be fine where you live, but sharing the result can need the rights holder's permission.

YouTube's [terms of service](https://www.youtube.com/t/terms) forbid downloading videos, except where
YouTube offers a download button or link, or the rights holder agrees. mabiscribe doesn't download
songs: it only reads files you already have.

## License

MIT, see [LICENSE](LICENSE).
