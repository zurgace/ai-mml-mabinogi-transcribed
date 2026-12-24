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
  - [x] Pause, seek and Play no longer crash now and then (found on 2026-12-10, about one time in
    twenty): the sound output stops while FluidSynth's player is made or deleted, as its documentation
    asks. See docs/editor-spec.md section 7.3.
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
    notes into its range by octaves. Since 2026-12-10 the window keeps them where they are and shows
    them red, past a red line; the ways ending in "notes moved to fit" move them (`fit=True`).
  - [ ] Check in game what an instrument does with a note outside its range: silent, or played
    anyway? The window says the red notes are too high or too low, and the ranges themselves are
    unchecked (docs/editor-spec.md, section 8).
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
  conversion.
  - [ ] Windows: ship an LGPL build of ffmpeg (no `--enable-gpl`, `--enable-nonfree` or x264) in
    the installer, with its notice and source link in `packaging/NOTICE.txt`. `ffmpeg()` in
    `audio.py` finds it only on the PATH today, so also look beside the program. Then change
    `ffmpeg_missing()`'s Windows message, which says these files don't open on Windows yet.
  - [ ] Fedora: check on a real install that `ffmpeg-free` reads m4a. The installer warns when
    ffmpeg has no AAC decoder, and points to RPM Fusion.
- [x] **Use only part of a song.** A video often runs 3 to 4 minutes, and a low Composing rank holds
  far less. The player types where the part starts and ends, in the From and To boxes or with
  `--start` and `--end`. It works for recordings and videos; a MIDI file is always used whole.
  - YouTube links were built too, then taken out for alpha (see Later): players save the song as a
    file and open it.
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
- [x] **Compare by ear.** Play the same spot of the original recording, to compare. Keep the last
  few versions (melody only, melody and chords) to play one after the other, instead of running
  again.
  - Done on Linux: **Hear: The score / The song you opened** under Play, and the **Version** list
    (the last 5 runs). `src/mabiscribe/compare.py`; docs/editor-spec.md section 7.3. A recording
    plays with Qt Multimedia, part of PySide6; a MIDI file plays all its tracks through FluidSynth.
  - Picking a version saves its files again, and leaves other versions' files alone, such as a
    `song-3.mmi` only another version has. Deleting them was left out on 2026-12-10, to be safe.
  - [ ] Try it on a real Linux desktop: switch back and forth while music plays, with an mp3, a
    video and a MIDI file, and listen for whether "the same spot" sounds the same. Qt Multimedia
    plays through PulseAudio (PipeWire's pulse service on newer systems), not through FluidSynth.
  - [ ] Windows: build the download and check that it brings Qt Multimedia and its FFmpeg DLLs
    (`hiddenimports` in `packaging/mabiscribe.spec`), then try the same as on Linux.
  - [ ] Maybe: Qt Multimedia's FFmpeg also reads opus, m4a and video files, so on Windows it could
    turn them into WAV in place of shipping ffmpeg (see More file formats).
  - [ ] After live testing, decide whether LLM tools need `song_times` in the report (about 120
    pairs for a 4-minute song). If not, `tool.run` can leave it out.
  - [x] Passage edits are kept as versions: one per run, "..., changed by hand", which later edits
    change (`Window.keep_edit()`).
- [x] **Change the notes of one passage.** In chords mode, `arrange()` in `src/mabiscribe/midi.py`
  uses one rule for the whole song. The highest note is the melody, the lowest of the rest is the
  bass and the highest of what's left is chord 1. The rest are dropped. Let the user change that
  for some bars, such as "in bars 12-16, chord 1 takes the next note down" or "leave the bass out
  here".
  - Done on Linux. An edit is plain data, `{"first", "last", "part", "choice"}` (`Edit` in
    `src/mabiscribe/passage.py`); `arrange()` applies a list of them. Choices: `next_note` and
    `leave_out`.
  - `Song` in `src/mabiscribe/__init__.py` keeps the notes that were read, and `Song.arrange()`
    re-runs only the fast steps. `convert()` is `Song(...).arrange(...)`, with the same arguments
    and report, plus `edits`.
  - The window: Pause where it sounds wrong, then Try another note or Leave it out here, for the
    tune or a backing part, on a passage shown as times, with Longer, Shorter, and Undo (Ctrl+Z).
    The passage plays again after each change. The report, Copy and the scrolls follow.
  - Also on the command line (`--edit 12-16:chord1:next_note`) and in the tool schema (`edits`).
  - [ ] Try it on a real desktop with sound: does the passage start where the player expects, after
    pausing a moment late? Is a bar before it enough to hear the change? Is "the higher backing
    part" clear enough?
  - [ ] Windows, after Linux.
  - [x] Each change is kept in the Version list (see Compare by ear above).
  - [x] Run again reuses the kept notes when only the arranging choices changed (mode, rank,
    instrument). It reads the song again when the file changed (its size or time) or the reading
    choices did (Melody follows the singer, From and To). `song_key()` in `src/mabiscribe/gui.py`.
  - [x] Run again keeps the passage edits when it reuses the kept notes. In Main tune only, it keeps
    only the tune's.
  - [x] Picking another way in the first list is heard at once, from the same spot, without Run
    again (asked for on 2026-12-10). A way already made comes back from the Version list.
  - [x] The instrument list does the same (asked for on 2026-12-10).
  - [x] The rank list does the same (2026-12-23). It changes only where the song is split, not its sound, so it
    takes the place of the version shown and doesn't add one.
  - [ ] "The next note up" for the tune, only if testers run into it (decided on 2026-12-10). Today
    the tune only steps down, and Undo goes back up.
  - [x] Let the player hear one part alone, so they can tell which part sounds wrong before they
    choose it. Done on Linux: **Hear only this part** beside the part list (`Player.play_alone()`
    in `src/mabiscribe/play.py`). It changes only what Play plays.
  - [ ] Try it on a real desktop with sound: does the switch keep the spot without a gap or a
    click? Is it clear that the other parts are still there?
  - [ ] Maybe: hear one part alone in a score that was opened or pasted (.mmi, .mne, MML). The
    tick box is in the passage row, which shows only for a score the window made from a song.
- [x] **A "Find on Musical Nexus" button.** It opens `https://musicalnexus.net/search?q=<title>` in
  the browser. If someone already arranged the song, their MML beats any transcription, and
  **Paste MML…** already takes it. Don't fetch from the site in code: its
  [terms of service](https://musicalnexus.net/page/terms-of-service) forbid scraping.
- [x] **See the notes, two ways.** Asked for on 2026-12-10, after using 3MLE: **Show the notes**,
  right of Play, shows them as bars beside a piano keyboard, with a line that moves across as
  the music plays and pages along with it (as 3MLE's piano roll does), or as sheet music for
  players who read music, or not at all. The choice is remembered. Done on Linux: `PianoRoll` and
  `SheetMusic` in `src/mabiscribe/views.py`, and `src/mabiscribe/sheet.py`, which writes the score
  for verovio to draw (docs/editor-spec.md section 7.1).
  - [ ] Windows: build the download and check that the sheet music shows (verovio's fonts are
    collected by `packaging/mabiscribe.spec`).
  - [ ] Try both views with real songs on a real desktop: is the line smooth, is a busy 4-minute
    song readable, and do players find the choice?
  - [x] The sheet music has the line too (asked for on 2026-12-10). It stands on each note as
    it starts, slides on to the next one, and the view scrolls down a line of music at a time.
  - [x] The sheet music is drawn again when the window is resized, so it fills the new width.
  - [x] Resizing the window and picking another way or rank are quick, and never freeze the window (asked for on
    2026-12-23): verovio runs in a process of its own, only the lines in sight are painted, and what the player may
    pick next is drawn ahead. Numbers: docs/editor-spec.md section 7.1.
  - [ ] Windows: check in the download that the sheet music shows, as it is now drawn by a second and third
    `mabiscribe-gui.exe` (`freeze_support()` in `packaging/run_gui.py`), and that both end with the window.
  - [ ] Try it on an ordinary laptop: is drawing ahead too much for its battery, fan or memory?
  - [ ] Maybe: a key signature, so fewer sharps are written.
  - [x] Click the notes, in either view, to move the music there; the line is green (asked for on
    2026-12-10). Chord 1 turned purple so the line stands out.
  - [ ] Maybe: grey out the parts not heard while **Hear only this part** is ticked.
- [x] **Full music, and every note seen.** Asked for on 2026-12-10. The first list is now Full
  music (the first choice), Mabi parts, Mabi parts with notes moved to fit, Main tune only, and Main
  tune only with notes moved to fit. Full music plays and shows every note: the notes the three parts
  leave out (`Song.left_out`) are grey, as more parts the window alone plays; Copy copies the Mabi
  parts. Notes the instrument can't play are red, in both views, past a red line in the bars.
  - [ ] Try Full music with real recordings: a busy one can make many grey lines. Is it readable,
    and is it clear that Copy gives only the Mabi parts?
  - [x] **Leave it out here** and **Try another note** change what Full music plays (fixed on
    2026-12-23). The note they took away went on playing as a grey one.
- [x] **Type notes, in a window laid out like 3MLE's.** Asked for on 2026-12-23: everyone has a computer
  keyboard, so typing `o1d4` for octave 1's d, a quarter note, is quick. Done on Linux:
  docs/editor-spec.md sections 7.1 and 7.2.
  - [ ] Try it on a real desktop with sound, side by side with 3MLE: what is missing or in the wrong place?
  - [ ] Find and replace in the text, as 3MLE has.
  - [ ] Then change it bit by bit, so it is better than 3MLE and not a copy of it.
  - [ ] Maybe: hear each note as it is typed; keep a copy of typing not saved yet, in case of a crash; the
    time signature, title and author of a typed score.
  - [ ] Windows, after Linux.
- [ ] **Six-part scores.** In the window since 2026-12-23. Asked for on 2026-12-23: three notes at once is too few for music written for
  two hands. Mabinogi stays at three parts; this is one more way to arrange a song, for games that hold
  more. On a made-up two-hand piece, three parts kept 44% of the sound and six kept 89%.
  - The first three parts stay exactly today's Mabi parts, and chords 3 to 5 come from the notes those
    leave out. So passage edits work as they do now, and the first three parts still play in Mabinogi.
  - [x] In the window: **Six parts (not for Mabinogi)**, last in the first list, with a tab, a text, a colour
    and a staff for each part. Saved as `.mmi` and opened again. **Copy all six parts** is for a game that takes six. How the extra parts are picked, and the
    measurements behind it: docs/editor-spec.md, section 7, Six parts.
  - [x] Do held notes stop too soon? They do in the Mabi parts, so the extra parts play the rest of them.
  - [ ] Listen to it on a few real songs, next to Mabi parts and Full music.
  - [ ] **Hear only this part**, **Try another note** and **Leave it out here** for Extra 1, 2 and 3. They offer
    only the first three parts. The branch `claude/project-thread-l7j8c2` has one way to do it (`MODE_PARTS` in
    `passage.py`), with other part names.
  - [x] The command line and the tool: `--mode six`, and the text with all six in the report (`mml_six`).
  - [ ] Open a six-part `.mmi` file in MabiIcco, and hear whether both tracks play, at the right speed.
  - [ ] Split a long text with six parts, once a game that takes six says how much each part holds.
  - Not planned: any other number of parts, or more than one instrument in a score.
- [x] **Scan for updates follows the repository, for testing.** Asked for on 2026-12-23: a copy installed with
  `install.sh --dev` offers each change pushed to `main`, not only releases (`newer_release()` in
  `src/mabiscribe/update.py`). Other players still get only releases.
  - [x] A bar moves beside the button while mabiscribe looks for an update and installs it.
  - [ ] If an update fails halfway, the old version is already gone, though the window says it stays: `install.sh`
    removes it before it builds the new one. Build the new one beside it, then swap.
- [ ] **An optional SLM on top of the passage edits.** It turns "drop that middle note there" into
  a part, a choice and a range of bars, and mabiscribe makes the edit. The edit is the data in
  `src/mabiscribe/passage.py` (also the tool schema's `edits`), so the model only fills in four
  fields. It can take the paused spot's bar from the window.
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

- Modern Japanese songs come first, then Korean and Chinese pop (decided on 2026-12-23): choose test songs from them.
- [x] With `--separate`, hear the singer better than Basic Pitch does. Done on 2026-12-23 with SwiftF0, a pitch
  tracker for one voice (`sung_notes()` in `src/mabiscribe/audio.py`). Measured on one minute each of ten songs,
  eight Japanese (Ado, imase, natori) and two Korean (Epik High), against the pitch CREPE hears in the vocals
  stem. The numbers are shares of the clearly sung time, averaged over the songs:

  | | Right note | Wrong note | No note |
  |---|---|---|---|
  | Notes heard, before | 79% | 4% | 18% |
  | Notes heard, now | 88% | 5% | 8% |
  | Finished tune, before | 72% | 7% | 21% |
  | Finished tune, now | 78% | 8% | 14% |

  - The right note plays more of the time in all ten songs, and the wrong one a little more, too.
  - On a made-up singer whose notes are known, it found 332 of 361 notes with 6 extra ones. Basic Pitch found 338,
    with 180 extra ones, half of them held notes cut into repeats.
  - Tried and left out: librosa's `pyin` (the right note a little more often than SwiftF0 with its own settings,
    but the wrong one nearly twice as often, and several times slower), Basic Pitch's own pitch curve (far
    worse), and Basic Pitch's note starts for telling syllables apart (they cut vibrato into pieces). GAME, which
    writes sung notes directly, has a model for non-commercial use only.
- [ ] The finished tune plays the right note 78% of the time, and the notes heard 88%. Find out how much of that
  comes from snapping notes to the beat.
- [ ] Try the singer on Chinese songs: none has been measured yet.
- [ ] Shouted and growled singing still gets wrong notes and gaps, such as in Ado's Show and Usseewa.
- [x] Would knowing the scale, or the usual chords of Japanese pop, fix the tune? Not by moving notes into the scale:
  in one minute each of five Japanese songs and a Korean one (2026-12-23, with `--separate`, before SwiftF0), 114
  right notes were outside the song's scale, and only 5 of the 97 wrong ones. These songs leave their scale on
  purpose. The larger loss was notes not heard at all. Chord patterns themselves were not tried.
- [x] The backing clashed with the tune and sounded too busy, a listener said of natori's Serenade. Done on 2026-12-23:
  the backing plays softer, stays under the tune, and leaves out notes that clash with it. The clashes fell from 4
  to 15% of the time the tune plays to 0.2 to 1.2% in nine of ten songs, and to 3.5% in NIGHT DANCER. Numbers and
  reasons: docs/editor-spec.md, section 7, The backing parts.
  - [ ] Listen to it in the game: is `v5` soft enough, or too soft, on each instrument?
  - [ ] Ado's Usseewa, from 1:15, has a bass that clashes on purpose: B, F and E on every eighth note, under a tune on
    E and F sharp. It is softer now, and its clashing notes are left out. Does it still sound like the song?
  - [ ] A MIDI file's backing follows the same rules. Try some whose backing is written to clash.
- [x] A piano sheet of I Miss You carried the song's feeling better than the score. Done on 2026-12-24: the backing
  keeps major sevenths, which had counted as clashes, so the song's main chord has its root again; quick slides are
  short notes just before their note; and each bar plays as loud as the recording is there. Numbers and reasons:
  docs/editor-spec.md, section 7, The tune of a recording and The backing parts.
  - [ ] Listen to the volumes in the game: is `v5` to `v11` the right range? How much louder one step of `v` is in the
    game has not been measured.
  - [ ] In the middle of I Miss You (from 1:15), the tune still drops into the low notes: 25 of its 65 notes there are
    below o4a+, and only half of those start clearly in the sound.
  - [ ] Loudness follows bars, not single notes, so accents are lost.
- [x] A recording without a singer lost notes of its tune, and long notes came back as several short ones: a
  listener heard about 80% of the tune in Ichika Nito's I Miss You (guitar). Done on 2026-12-24, without another
  model: most of the missing notes had been heard, then thrown away. Of 93 notes marked by eye, 85 are in the
  tune now (72 before), with 7 wrong ones (19 before), and half as many notes are broken up. In ten pop songs without
  `--separate`, the right note plays 47% of the sung time (40% before), and the wrong one 29% (37% before). With
  `--separate`, the tune stays as it was. Rules, numbers and what was tried: docs/editor-spec.md, section 7, The
  tune of a recording.
  - [ ] Listen to more music without a singer, such as piano and electronic music. Only I Miss You was marked by
    eye, and no Chinese song has been tried.
  - [ ] Low held notes in the backing are still broken up now and then (19 in I Miss You).
  - [ ] Without `--separate`, a note sung with strong vibrato can come back as short notes a step apart.
  - [ ] If guitar pieces need more, try a model made for guitar. `xavriley/hf_midi_transcription` (95 MB) says it is
    MIT, but its license file was missing on 2026-12-24, and it is made for single notes, not chords. MuScriptor's
    model is for non-commercial use only, so mabiscribe can't ship it.
- [ ] Recordings with fast notes now make about 1.6 times as much text, so they need more scrolls. If that puts
  players off, join notes over gaps of a 1/32 note: it saved about 10%, for 1 to 5% more wrong moments. Since
  2026-12-24 this happens more without `--separate` too: four of ten pop songs get the finer grid there (one did
  before), and the ten together make 23% more text.
- [ ] Without `--separate`, the melody is the highest note at each moment, so the singer gets lost
  under higher instruments. If that matters, try an audio model that picks out the lead line in a
  mix (melody extraction), not an LLM.

## Later

- [ ] The song (singing) part, and ensembles (several players).
- [ ] YouTube links, if saving a song as a file first puts players off. Built on Linux, then taken
  out on 2026-12-10 for alpha: mabiscribe doesn't download songs. To bring them back, revert the
  commit "Take out YouTube links" (a link box that fetches yt-dlp and Deno the first time, in
  `src/mabiscribe/link.py`). Then try it against YouTube on a real install, and on Windows remove
  its tools folder on uninstall.
- [ ] A Discord server for players, if mabiscribe gets popular. Until then, players report problems
  in GitHub Issues.
- [ ] Languages other than English, once mabiscribe is out of alpha: in the window, and in what an
  optional LLM answers.

## To check

- [ ] How easily MabiIcco's piano roll deletes a single note. On Windows it may already cover what
  the passage edits can't, such as one wrong note.
- [x] Finish the workflow for a user with no music experience: what they do after mabiscribe has
  built the score (step 3 onward). The window lists the steps under the report after each score:
  listen with Play, copy it, then in game compose a score scroll and click Read from the Clipboard.
  - [ ] Check the in-game words on a real install: how a player starts composing a score scroll.
