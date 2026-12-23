# CLAUDE.md

mabiscribe turns music into Mabinogi MML that a player pastes into the game. A recording, a video,
a MIDI file or MML copied from elsewhere goes in; a score scroll (melody, chord 1, chord 2) comes
out. README.md says what works today, TODO.md what comes next, and docs/editor-spec.md how the
editor is meant to work. Keep all three in step with what you change.

## Who it is for

Build every feature, message and install step for this player:

- **They know no music and can't read it.** They judge the result only by ear.
  - Every result can be played in the window. Choices are made by listening (play this version,
    play that one), never by reading notes or MML.
  - Sound matters. Every instrument the game has should be heard as the game plays it, using the
    sounds from the player's own game install (see the rules below). General MIDI sounds are only
    the fallback.
  - No music words in the window (chord, octave, tempo, rank) without a plain explanation.
  - Typing notes as MML (`o1d4`) is there for players who want it, such as those who know 3MLE. It is an
    extra: everything else still works by ear, without typing. The window's layout follows 3MLE's for now,
    and is to become its own bit by bit (docs/editor-spec.md section 1).
- **They are new to computers.**
  - Installing and updating take no technical knowledge. On Linux, one pasted command installs it;
    on Windows, a setup file and Next, Install. After that, one button updates. Nothing else asks
    them to type a command, install Python or fetch a tool by hand.
  - Big extras, such as the instrument splitter, are not in the installer. The window offers each
    one the first time it's needed, says how big it is, and keeps it through updates.
  - Controls look the way they do in every media player: Play (▶) turns into Pause (⏸) while
    music plays, and Stop is ■. Use Qt's standard icons (`QStyle.SP_MediaPlay`, `SP_MediaPause`,
    `SP_MediaStop`) with a short word next to each.
  - Errors say what went wrong and what to do next, in plain words. No stack traces.
- **They have an ordinary laptop.** Everything runs on its CPU, with no graphics card.
- **An LLM is optional.** The window does the whole job without one.

## What goes in

- Audio and video files: mp3, wav, flac, ogg, opus, m4a, webm, mkv and mp4. `EXTENSIONS` in
  `src/mabiscribe/audio.py` lists what is read today; the others need ffmpeg.
- No links: mabiscribe doesn't download songs. A player saves a song from YouTube or elsewhere as a
  file, then opens it. This may change if it puts players off (TODO.md, Later).
- MIDI files, and MML pasted from the clipboard or saved as `.mmi`, `.mne` or text.

## What comes out: the game's limits

The result is always something the game plays as written. The one exception is the choice named Six parts,
which is for the author's own game: README.md, "Six parts, for another game".

- A score scroll has three instrument parts: melody, chord 1 and chord 2. Each plays one note at a
  time, so at most three notes sound at once. Arranging means choosing the three that keep the song
  recognisable, and letting the player compare versions by ear.
- Each part has a character limit set by the player's Composing rank (`RANK_LIMITS` in
  `src/mabiscribe/mml.py`), so a low rank holds only a short piece. A longer song is to be split
  across several scrolls, played one after another (TODO.md).
- Details and sources: README.md, "Game rules it relies on", and docs/editor-spec.md section 3.

## Platforms, and what waits

- Linux first, then Windows. No macOS.
- English only during alpha. Other languages come after it.
- The Windows download stays unsigned during alpha. The README tells testers to click More info,
  then Run anyway, when Windows warns about it.
- Players report problems in GitHub Issues. A Discord server comes later, if mabiscribe gets
  popular.
- Later, not now: the song (singing) part, and ensembles (several players).

## Rules you must not break

- Never open MabiIcco's (mmlTools') source code: it has no license. Learn how the game or an editor
  behaves by testing it, and write the answer and its source into docs/editor-spec.md.
- Never ship the game's sounds, including community sound banks made from them. Read them from the
  player's own game install while mabiscribe runs.
- Third-party code only under MIT, BSD, ISC, Apache-2.0, the Unlicense, or LGPL as a separate
  library with its notice kept. No GPL code, so ship an LGPL build of ffmpeg.

## Working on it

- For development: `pip install -e ".[test]"`, then `pytest`. Add the `gui` extra for the window
  (Python 3.10 or newer), and `audio` plus `pip install --no-deps basic-pitch==0.4.0` for recordings
  (Python 3.14 or older).
- A tool the program needs while running must reach both installs: `install.sh` for Linux, and
  `packaging/` (a PyInstaller folder in an Inno Setup installer) for Windows.
- A release raises the version in both `pyproject.toml` and `src/mabiscribe/__init__.py`.
- Write UI text, docs and commit messages in plain English: short sentences, everyday words.
