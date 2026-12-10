# To-do

Follow-ups from planning on 2026-12-09: the scope for alpha, what an LLM or SLM could add to
mabiscribe, and what should come first. Tick items off as you go. Build each item for Linux first,
then Windows. There is no macOS version.

The items below keep to three rules:

- **Nobody needs an LLM.** The window does the whole job without one, and an LLM stays an optional
  extra.
- **It runs on an ordinary laptop's CPU, with no graphics card.** On an i7-1185G7 laptop, a
  32-second recording transcribes in about 7 seconds.
- **Users may know nothing about music.** Tell them what mabiscribe measured, in plain words, and
  let them compare versions by ear instead of asking them to describe what they want.

## Next, in this order

- [x] **Play, Pause and Stop in the window.** Today a score only plays through `mabiscribe play` in a
  terminal. Everything below depends on hearing the result, and Pause gives the passage edits a
  "here". `play()` in `src/mabiscribe/play.py` already plays a score.
  - Play (▶) turns into Pause (⏸) while music plays, and Stop is ■: Qt's standard icons
    (`QStyle.SP_MediaPlay`, `SP_MediaPause`, `SP_MediaStop`), each with a short word. Space plays
    and pauses.
  - Done on Linux. `Player` in `src/mabiscribe/play.py` keeps the paused spot in time and in bars
    (`tick`, `time`, `bar`) and can `seek()`, for the passage edits and Compare by ear.
  - [ ] Try it on Windows: Play, Pause, Stop and Space with the download's own FluidSynth and
    SoundFont, and its default sound output (`DRIVERS` is empty there).
- [x] **Plain words in the window.** Explain or replace "Melody and chords" and "MML". Errors say
  what to do next. Done: "Main tune only" and "Main tune and backing", with tooltips; MML is
  explained where it appears; `plain_error()` in `src/mabiscribe/gui.py` turns each failure into what
  happened and what to do; `summary()` and the report's change lines are reworded. The rank list and "Split instruments first" are part of the several-scrolls and
  splitter items below.
- [ ] **The game's own instruments.** Built on Linux (`src/mabiscribe/instruments.py`,
  docs/editor-spec.md section 8.1); what's left needs the game's own file.
  - [ ] On a current install, check what community posts say: every instrument is in one file,
    `MSXSpirits.DLS`, in the game's `MP3` folder. Run `mabiscribe instruments` and see whether it
    finds the file.
  - [x] FluidSynth reads DLS on Linux: Debian's, Ubuntu's and Arch's builds come with libinstpatch,
    and a test plays a small DLS file. Still to check: Fedora's build.
  - [x] Find the game by itself on Linux (Steam and its Proton folders, Wine, Lutris and Bottles
    prefixes), or let the player choose the file and remember it. Read it where it is: mabiscribe
    never ships or shares it.
  - [ ] Match each game instrument to its place in that file, with the number `.mmi` and `.mne`
    files use for it and the notes it can play (open question 4 in `docs/editor-spec.md`). The window
    already lists the instruments the file names. Check that its numbers are the game's, and fill in
    mabiscribe's own list (drums, harp, music bottles, festival instruments). Learn these by testing
    in game or in a running editor, never from MabiIcco's source.
  - [x] Choose the instrument in the window, once for all three parts (`Score.program`), and move
    notes into its range by octaves.
  - [ ] Check which instruments play only the melody, and mark them (`Instrument.melody_only`): the
    report then says the chord parts will be silent.
  - [x] Without the game's file, use the nearest General MIDI instrument rather than a piano.
  - [ ] Windows, after Linux: ship libinstpatch with FluidSynth in `packaging/build.sh` (only
    `libfluidsynth-3.dll` and `sndfile.dll` ship today, so the Windows download can't read DLS yet),
    and test finding the game in the Nexon and Steam folders.
- [x] **More file formats.** Read opus, m4a, webm, mkv and mp4 by converting them to a temporary WAV
  with ffmpeg first; nothing after that step changes. `install.sh` installs ffmpeg from the package
  manager, as it does FluidSynth, and the Windows installer ships an LGPL build. Also open a file
  dropped onto the window. Done on Linux: `to_wav()` in `src/mabiscribe/audio.py` does the
  conversion, for the YouTube links item to call too.
  - [ ] Windows: ship an LGPL build of ffmpeg (no `--enable-gpl`, `--enable-nonfree` or x264) in
    the installer, with its notice and source link in `packaging/NOTICE.txt`. `ffmpeg()` in
    `audio.py` finds it only on the PATH today, so also look beside the program. Then change
    `ffmpeg_missing()`'s Windows message, which says these files don't open on Windows yet.
  - [ ] Fedora: check on a real install that `ffmpeg-free` reads m4a. The installer warns when
    ffmpeg has no AAC decoder, and points to RPM Fusion.
- [x] **YouTube links.** A box to paste a link into.
  - The first time, download the official yt-dlp and Deno into mabiscribe's folder. Since yt-dlp
    2025.11.12, YouTube needs a JavaScript runtime, and Deno is the one yt-dlp recommends.
  - Keep yt-dlp up to date with `yt-dlp -U`, since YouTube breaks it every few weeks. If a download
    fails, update it and try once more.
  - Let the player choose where the song starts and ends: a video often runs 3 to 4 minutes.
  - Add to the README's Copyright section that YouTube's terms forbid downloading.
  - Done on Linux, in `src/mabiscribe/link.py`. Each download is checked against its release's
    checksum. yt-dlp also looks for its own update once a week. Start and end work for opened
    recordings too (`--start`, `--end`), and the command line takes a link.
  - [ ] Try it on a real Linux install against YouTube: tests use a fake yt-dlp and a local server.
  - [ ] Windows: the code fetches `yt-dlp.exe` and Deno's Windows zip into
    `%LOCALAPPDATA%\mabiscribe\tools`, untested. Remove that folder on uninstall (an
    `[UninstallDelete]` entry in `packaging/mabiscribe.iss`). Cutting opus, m4a and video files
    needs the ffmpeg item above, and YouTube serves only those.
  - [ ] Maybe: a link dropped onto the window, as a file is.
- [x] **The instrument splitter from the window.** `--separate` makes the melody follow the singer.
  Its checkbox is now **Melody follows the singer (recordings)**.
  - Done on Linux. The first time the player ticks the box, the window says how big the download is
    and asks. Then `install()` in `src/mabiscribe/splitter.py` adds Demucs to install.sh's Python
    with the `uv` beside it, fetches the model, and creates `with-demucs`, so updates put it back.
    The model is kept in mabiscribe's own folder (`models`). A copy installed with pip is told what
    to run instead.
  - PyTorch's CPU-only build, from the window and in `install.sh --demucs` (`--torch-backend cpu`).
    Measured with Python 3.14: 330 MB to download with the model, 1.0 GB on disk, instead of about
    5 GB. An update downloads almost nothing more: uv's cache keeps the packages. A minute of audio
    splits in 22 seconds on 4 CPU cores.
  - [ ] Try it on a real Linux desktop: tick the box, watch the progress bar, then split a song.
  - [ ] Windows, after Linux: the app can't install Python packages into itself, so build a separate
    download for Windows.
- [x] **Split long songs across several scrolls.** Today a song over the rank's limits is cut short.
  Cut it at bar lines into scrolls that each fit, to play one after another, and copy each scroll's
  MML in turn.
  - Put the rank list ("Fit rank 5") in plain words. Ask for the player's Composing rank once and
    remember it (`save_setting()` in `src/mabiscribe/instruments.py`).
- [ ] **Compare by ear.** Play the same spot of the original recording, to compare. Keep the last
  few versions (melody only, melody and chords) to play one after the other, instead of running
  again.
- [ ] **Change the notes of one passage.** In chords mode, `arrange()` in `src/mabiscribe/midi.py`
  uses one rule for the whole song. The highest note is the melody, the lowest of the rest is the
  bass and the highest of what's left is chord 1. The rest are dropped. Let the user change that
  for some bars, such as "in bars 12-16, chord 1 takes the next note down" or "leave the bass out
  here".
  - Convert again from the original notes. For a recording, keep Basic Pitch's notes so it doesn't
    listen again.
  - In the window, offer buttons such as "try the other note", then Play.
  - Every change can be undone.
- [x] **A "Find on Musical Nexus" button.** It opens `https://musicalnexus.net/search?q=<title>` in
  the browser. If someone already arranged the song, their MML beats any transcription, and
  **Paste MML…** already takes it. Don't fetch from the site in code: its
  [terms of service](https://musicalnexus.net/page/terms-of-service) forbid scraping.
- [ ] **An optional SLM on top of the passage edits.** It turns "drop that middle note there" into
  a part, a choice and a range of bars, and mabiscribe makes the edit.
  - It never edits notes or retypes MML itself. Small models drop characters, and one wrong
    character breaks a song.
  - It asks when a request is unclear. For example, does "lower" mean the lower note or the bass
    part?
  - Run it on the CPU. Start testing with Qwen3 1.7B and 4B through `tests/test_live_llm.py`, and
    look for newer small models.
  - Fine-tune only if it keeps turning requests into the wrong edits. Train it on example requests,
    not on music knowledge.

- [x] **Pick the melody track of a MIDI file from its track names.** Without `--melody-track`, the
  highest note across all tracks became the melody, which is wrong when strings play above the
  singer. Done without an LLM, by track names: Vocal, Lead, Melody and the like, in English,
  Japanese and Korean (`pick_melody()` in `src/mabiscribe/midi.py`). The other tracks fill in where
  it is silent, and the report says which track it took.
  - [ ] Try it on real MIDI files from the web, and add the names they use that it misses.

## Other jobs an SLM could do

- [ ] Explain the report in plain words. For example, "it sounds empty" → "46 notes were left out
  because melody mode plays one note at a time; try chords mode".

## The melody follows the instruments where the singer stops

Added on 2026-12-09. With `--separate`, wherever the singer is silent for a bar or more, the melody
takes the highest instrument notes. The report says in which bars. The code is `fill_gaps()` in
`src/mabiscribe/midi.py`.

- [ ] Try it on a real song with a solo, since it's only been tested with made-up notes. Also listen
  for instrument notes cut short where the singer comes back in: each moved note stops there.
- [ ] Decide how long a silence has to be. At 1 bar, a singer who rests a bar between lines makes
  the report list many places. Changing it to 2 bars means changing one number in `fill_gaps()`.
- [ ] Decide whether it should also apply when the user picks the melody with `--melody-track`.
  Today it doesn't.

## Open problems

- [ ] Without `--separate`, the melody is the highest note at each moment, so the singer gets lost
  under higher instruments. If that matters, try an audio model that picks out the lead line in a
  mix (melody extraction), not an LLM.

## Later

- [ ] The song (singing) part, and ensembles (several players).
- [ ] Languages other than English, once mabiscribe is out of alpha: in the window, and in what an
  optional LLM answers.

## To check

- [ ] How easily MabiIcco's piano roll deletes a single note. On Windows it may already cover part
  of "Change the notes of one passage".
- [x] Finish the workflow for a user with no music experience: what they do after mabiscribe has
  built the score (step 3 onward). The window lists the steps under the report after each score:
  listen with Play, copy it, then in game compose a score scroll and click Read from the Clipboard.
  - [ ] Check the in-game words on a real install: how a player starts composing a score scroll.
