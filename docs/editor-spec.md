# mabiscribe editor: specification

A score editor and player for Mabinogi MML, built as part of mabiscribe. It does the job MabiIcco
does for players: open a score, listen to it, fix notes, check it fits a Composing rank and copy
the MML into the game. Its code, design and wording are our own.

Status: draft. Sections marked **Open** need an answer before or during the milestone that uses them.

## 1. Ground rules

mmlTools (MabiIcco) has no license, so none of its code or assets may be copied, translated or
ported, in any language. Copyright protects code and assets, not facts, file formats or general
ideas, so this spec uses only:

- how the game behaves, tested in game or taken from community guides;
- file formats, as saved files show them, so our files open in other editors and theirs in ours;
- what an editor does, seen by running it as a black box;
- our own code (`src/mabiscribe`) and its tests.

While building:

- Nobody working on the editor opens mmlTools' source. When a question comes up, answer it with a
  test in game or in a running editor, then write the answer and its source into this spec.
- No icons, images, UI text, translations or resource files from mmlTools. The editor may have the
  same kinds of views (piano roll, MML text, part tabs) but its own layout and look.
- Third-party code may be used only under MIT, BSD, ISC, Apache-2.0, the Unlicense, or LGPL as a
  linked library, with its notice kept. GPL code is not copied in.
- Game sound samples are not shipped (see [Sounds](#8-sounds)).

Facts that came from MabiIcco in the past, and stay because they are facts, not expression: the
character limits per rank (`RANK_LIMITS` in `src/mabiscribe/mml.py`) and the rule that a tempo
change in any part sets the tempo for the whole score scroll (confirmed by Opalthira's guide).

## 2. Scope

**Version 1 does this:**

1. Opens `.mmi`, `.mne` and MIDI files, and audio and video files through mabiscribe's
   transcription, from **Open** or dropped onto the window.
2. Shows one score scroll (melody, chord 1, chord 2) as a piano roll and as MML text, kept in sync.
3. Edits notes, rests and tempo changes.
4. Plays the score.
5. Counts characters per part and shows the lowest rank that fits.
6. Copies `MML@...;` for the game and saves `.mmi` and `.mne`.

**Not in version 1:** several tracks (ensembles), the song part, drum kits, editing volume, WAV
export, a choice of UI languages. These come later if wanted.

## 3. The MML the game reads

Sources: [Opalthira's MML Guide](https://musicalnexus.net/games/mabinogi/guides/opalthiras-mml-guide-g2)
(G), mabiscribe's tests in game (M), and the README's
[Game rules](../README.md#game-rules-it-relies-on) (R).

### 3.1 Layout

The game reads the clipboard text `MML@melody,chord1,chord2;` (R). Each part plays one note at a
time (R). Letters may be upper or lower case (G).

**Open:** the song part. `.mmi` files hold a fourth field for it. How the game takes a song part
from the clipboard, and its limits, are not yet known.

### 3.2 Commands

Each part keeps its own octave, default length and volume. They start at `o4`, `l4` and `v8` in
every part (G).

| Command | Meaning | Range, default | Source |
|---|---|---|---|
| `c d e f g a b` | A note in the current octave. Then optionally `+` or `#` (sharp) or `-` (flat), a length and a dot. | | G |
| `r` | A rest. Takes a length and dot like a note. | | G |
| `n`*k* | The note numbered *k*, at the default length. `n` = MIDI note − 12, so `n48` is `o4c`. | `n0` to `n96`; nothing above `n96` plays | R |
| `o`*k* | Set the octave. | `o1` to `o8`, default 4. **Open:** `o0` | G, R |
| `<` `>` | Octave down, up. | | G |
| `l`*k* | Set the default length; may take a dot. | `l1` to `l64`, default 4 | G, R |
| `v`*k* | Set the volume for the notes after it. `v0` is silent. | `v0` to `v15`, default 8; above 15 counts as 15 | G, M |
| `t`*k* | Set the tempo, in quarter notes per minute, for the whole score scroll from here on. | `t32` to `t255`, default 120; outside that, 120 | G, R |
| `.` | After a length: half as long again. | | G |
| `&` | After a note: join it to the next note of the same pitch, played as one held note. | | G |

Length *k* is a 1/*k* note. Editors count 96 ticks per quarter note, so a 1/*k* note lasts 384/*k*
ticks. mabiscribe writes only lengths that come out to whole ticks: 1, 2, 3, 4, 6, 8, 12, 16, 24,
32, 48 and 64.

### 3.3 Tempo changes

- A `t` in any part sets the tempo for all three parts (G, R). The game needs each change only once,
  in any part.
- To change the tempo during a held note, put the `t` before the `&`, as in `c4t90&c4` (G). Saved
  `.mmi` files do it this way.
- For the game, mabiscribe instead ends the note at the change and fills the rest with a silent note
  (`c4t90v0c4v8`).

**Open:**
- Is the `t&` form safe in game? If it is, it is shorter than the silent note.
- What does the game do with lengths that are not whole ticks (`l5`, `l7`), with `&` between
  different pitches, and with `o0`?

### 3.4 Character limits

A part's character count is the length of its text, without `MML@`, the commas and `;`. The limits
for each rank are in `RANK_LIMITS` in `src/mabiscribe/mml.py`. They assume the score keeps its song
part; leaving the song part out gives each part a third of the melody limit more.

## 4. The score model

- **Score:** title, author, time signature, tempo changes (tick, BPM), and one track.
- **Track:** name, instrument number, and three parts: melody, chord 1, chord 2.
- **Part:** notes, each with a start tick, an end tick, a MIDI note and a volume. Notes in a part
  never overlap.

The notes are the source of truth. MML text is made from them by mabiscribe's `encode`, which
already finds the shortest spelling. If the user types MML into a part, that text is kept exactly as
written until a note in that part is changed in the piano roll; then the part is spelled again.

`encode` writes a `v` before each note whose volume differs from the note before, so a saved file
keeps the volumes it was opened with.

## 5. Reading MML

This is new code; mabiscribe only writes MML today. It is the first thing to build.

- Input: one part's text, or a whole `MML@...;`.
- Output: notes as in the score model, tempo changes, and a list of problems, each with its position
  in the text.
- Follows section 3. Ignores spaces and line breaks, even inside a command: Musical Nexus Editor
  wraps long MML every 70 characters, wherever that falls.
- An out-of-range value is a problem, not a failure. For playback it takes the value the game
  would use, where section 3 says what that is, and otherwise the nearest allowed value.
- An unknown character is a problem and is skipped.
- A `&` with no note after it, or before a different pitch, is a problem. The notes are then played
  separately.

**Done when:**
- For the random songs in `tests/test_mabimmlemu.py`, reading back what `encode` writes gives the
  same notes and tempos.
- On hand-written cases, the reader agrees with MabiMmlEmu's reader (`@logue/smfplayer`) wherever
  that reader follows section 3.

## 6. Files

### 6.1 `.mmi` (read and write)

A text file of `key=value` lines under `[mml-score]`. The keys mabiscribe writes, in this order, are
those MabiIcco's saved files use. See `write_mmi` in `src/mabiscribe/mml.py`.

| Key | Holds |
|---|---|
| `version` | `1` |
| `title`, `author` | Text on one line |
| `time` | Time signature, such as `4/4` |
| `tempo` | Every tempo change, as `tickTbpm` joined by commas: `0T120,768T90` |
| `mml-track` | `MML@melody,chord1,chord2,song;`, with every tempo change in the melody, tied across notes as in 3.3 |
| `name`, `program`, `panpot`, `visible` | The track's name, instrument number, pan (64 is centre) and visibility |
| `songProgram` | The song part's voice; `-1` for none, `-2` when the score leaves the song part out |

`mml-track` and the keys after it repeat once for each track.

**Reading:**
- Takes the first track and warns if there are more.
- Ignores keys it does not know and warns once about them.
- Takes the tempo changes from the MML, every part's (a change repeated in several parts counts
  once), and reports it if the `tempo` key disagrees.
- Takes `songProgram=-2` to mean the score leaves the song part out. A song part with notes is
  reported and left out, until the song part is supported.
- Tries UTF-8, then Shift_JIS, which Japanese editors may use.

### 6.2 `.mne` (read and write)

These are Musical Nexus Editor files. Each one is a header of `// KEY: value` lines, then the
`MML@...;` block wrapped at 70 characters. See `write_mne`. The reader takes `TITLE`, `AUTHOR`,
`BEAT`, `PART 1 INSTRUMENT` and the first `MML@...;` block, reports it if `MODE` is not `mabinogi` or
there are more blocks, and ignores the rest. (`TPQN` does not matter: MML lengths do not depend on it.)

### 6.3 MIDI and audio (read)

These come through mabiscribe's existing `read_midi`, `arrange` and audio code, with the options the
command line has.
Audio and video files are the types in `EXTENSIONS` in `src/mabiscribe/audio.py`. Opus, m4a, webm,
mkv and mp4 go through ffmpeg (`to_wav`) into a temporary WAV file first.

### 6.4 Our own format

None. `.mmi` is the save format, so files keep working in other editors.

## 7. The editor

### 7.1 Views

- **Piano roll:** time across, pitch up. Each part has its own colour, and only the selected part
  can be edited. Bar lines follow the time signature. Tempo changes are shown in a strip above the
  roll.
- **MML text:** one box per part. Problems are underlined, with the reason shown on hover.
- **Status:** characters per part against the chosen rank's limits, and the lowest rank that fits.
  Any part over its limit is shown in red.

### 7.2 Editing

- Add, move, resize and delete notes with the mouse. Notes snap to a grid from 1/1 to 1/64 notes,
  including triplet grids.
- Select notes by box or click. Copy, paste, and move them by semitone or octave with the keyboard.
- A note placed over another note in the same part shortens or replaces it, so a part never plays
  two notes at once.
- Add, move and delete tempo changes, and change the time signature.
- Undo and redo for every edit.

### 7.3 Playback

- Play from the cursor, stop, and loop a selection. The cursor follows playback.
- Built so far: Play (▶, turns into Pause ⏸ while music plays), Stop (■) and Space to play and
  pause, with the time played and the song's length. Pause keeps the spot, and Play goes on from
  there. `Player` in `play.py` does this without Qt: it plays from any tick by writing the rest of the
  score as a new MIDI file, because FluidSynth 2.3's own pause, resume and seek corrupt its memory
  (tested on Ubuntu 24.04's FluidSynth 2.3.4: a resume or a seek, then deleting the player).
- Mute or play each part alone.
- What you hear follows section 3: one note at a time per part, with tempo changes for the whole
  score scroll.

### 7.4 Getting it into the game

- **Copy MML:** puts `MML@melody,chord1,chord2;` on the clipboard, spelled for the game (tempo
  changes placed as mabiscribe places them).
- **Cut to rank:** does what `--rank` does, on a copy, after confirming with the user.

## 8. Sounds

Playback needs instrument sounds that we may ship, or that the user supplies.

- The user may choose a sound bank file (SF2 or DLS) of their own, such as one made from their own
  game install. The editor remembers the choice and never redistributes the file.
- Without one, the editor uses a General MIDI SoundFont whose license allows redistribution. Check
  the license of the chosen file before shipping it.
- No game samples ship with mabiscribe, including the community sound banks bundled in other
  projects, unless their authors grant permission in writing.

On Linux the General MIDI SoundFont comes from the system's package manager, as FluidSynth does:
`install.sh` installs `soundfont-fluid` on Arch or `fluid-soundfont-gm` elsewhere, both FluidR3_GM
(MIT). So mabiscribe ships no sounds there. The Windows download ships Fluid (R3) Mono GM (MIT,
24 MB), the SF3 version MuseScore made, taken with its copyright file from the Debian package.

**Open:** the game's instruments, their numbers in `.mmi` and `.mne` files, and each one's playable
range. Until then every part plays as General MIDI program 0, a piano.

## 9. Platform

**Decided: Python with PySide6 (Qt), playing sound through FluidSynth.** This reuses mabiscribe
directly, keeps one language, and ships in the same release.

- The window's packages are an optional extra, `pip install ".[gui]"`: PySide6 (LGPL-3.0) and
  pyfluidsynth (MIT), which plays songs. That way the command line stays light. The window starts as
  a converter and checker (`mabiscribe-gui`) and grows into the editor.
- PySide6 needs Python 3.10 or newer; mabiscribe's core stays on 3.9 or newer, as the `mcp` extra does.
- On Linux, `install.sh` installs everything for the user, with its own Python 3.14 from uv, and adds
  the app menu entry. Qt and FluidSynth stay separate shared libraries there, as the LGPL needs.
- pyfluidsynth only wraps the FluidSynth library (LGPL-2.1), which pip does not install. On Linux it
  comes from the system's package manager: `install.sh` installs it with `sudo`, which asks for the
  password once, and carries on without it if that fails. On Windows the release ships FluidSynth's
  own Windows build (`libfluidsynth-3.dll` and `sndfile.dll`) in a `fluidsynth` folder.
- On Windows, `packaging/build.sh` builds an Inno Setup installer, `mabiscribe-setup.exe`. It asks
  where to install first, refuses a folder it could not write to or whose path is too long, needs no
  administrator rights, adds a Start menu entry and the `mabiscribe` command, and updates or repairs
  an installation when run again. The build installs it silently and uses it before it is released.
- Qt and FluidSynth are LGPL. Linking them is fine, but users must be able to swap in their own
  copies, so:
  - the editor's Windows download is a folder (PyInstaller's `--onedir`), not a single file;
  - it includes both licenses and says where to get Qt's and FluidSynth's source.

## 10. Milestones

Each one is usable on its own and comes with tests.

1. **Read MML** (section 5), done: `mabiscribe.read`, plus a command `mabiscribe check song.mmi`
   that lists problems, characters and rank.
2. **Files** (section 6), done: `mabiscribe.score` reads and saves `.mmi` and `.mne`; `encode`
   writes volumes.
3. **Play** (section 8), done: `mabiscribe.play`, with `mabiscribe play song.mmi` and
   `mabiscribe export song.mmi` (to `.mid`, or `.wav` rendered by FluidSynth).
4. **Editor** (section 7), in PySide6.
5. **Release:** the editor ships in the same downloads as mabiscribe, as a folder with the LGPL
   notices (section 9).

## 11. Open questions

| # | Question | How to answer |
|---|---|---|
| 1 | Song part: clipboard form, limits, `songProgram` values | Test in game |
| 2 | Is `t` before `&` safe in game text? | Test in game |
| 3 | Lengths that are not whole ticks, `&` between different pitches, `o0` | Test in game |
| 4 | Instrument list, numbers and ranges | Community guides, test in game |
| 5 | Is there a better General MIDI SoundFont to ship on Windows than Fluid (R3) Mono GM? | Listen; MuseScore_General is also MIT |
