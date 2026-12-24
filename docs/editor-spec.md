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
- The window's layout follows 3MLE's for now (decided on 2026-12-23), since players coming from it, the
  author first, know where things are. Only the arrangement and the keys: no 3MLE code, icons, pictures or
  text. It was learned by running 3MLE 2 as a black box. The plan is to move away from it step by step:
  a copy of a free program is no reason to use this one.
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
Built: `Score.texts` holds each part's text for the window. Typing in a part reads its notes again from
the text, and Save (`save_score(..., texts)`) and Copy keep the text as typed.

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

Six parts (section 7) take two tracks: the Mabi parts, then a track named `Extra parts` (`EXTRA_TRACK` in
`mml.py`) with the other three. So the first track alone is still what Mabinogi plays. The extra track has no
tempo changes of its own: they are in the melody and in the `tempo` key. Not tried yet: how MabiIcco plays
such a file.

**Reading:**
- Takes the first track and warns if there are more, except for a second and last one named `Extra parts`: that
  is a score with six parts.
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
- Built so far, for looking only (no editing yet): **Show the notes**, a list right of Play, picks
  one of the two views below, or none. It is kept in settings.json as `view` (`roll`, `sheet` or
  `none`). The view shows under the Hear row once there is a score.
  - **Bars beside a keyboard** (`PianoRoll` in `views.py`): the piano roll above, without the tempo
    strip, drawn with QPainter. The keyboard stays at the left while the roll scrolls across, and
    every row fits the height (two octaves at least, so there is no scrolling up and down). Blue is
    the tune, purple chord 1, orange chord 2, light blue, yellow and pink Six parts' extra parts, grey Full music's other
    notes; v0 notes are not drawn.
    A note the score's instrument can't play is red, and a red line, labelled "Notes above this line
    are too high for the Violin" (or below, too low), runs along the edge of its range where that is
    in sight. A green line marks where the music is. While it plays, the window's timer (every 40 ms) moves it, and when it passes 90% of
    the width the view turns the page, so the line starts again near the left. With The song you
    opened picked, the line goes through `song_times` to the same spot in the score. Seen in 3MLE
    by a player using it (its piano roll scrolls with the music); no code or images were taken.
  - **Sheet music** (`sheet.py`, `SheetMusic` in `views.py`): the score is written as Humdrum
    **kern, one staff per part that has notes, Melody on top, and drawn by verovio (LGPL-3.0, a
    separate library) as SVG. Notes and rests are cut at bar lines, then into lengths that have a
    note value (dotted ones too, and triplets for lengths that are not a multiple of 3 ticks), and
    tied. v0 notes are rests. A staff takes the treble clef when its middle note is middle C or
    higher, else the bass clef. Each tempo change is a "♩ = 90" mark. There is no key signature, so
    every sharp is written. verovio beams the notes (its `autobeam` filter) and shows triplets.
  - Qt's SVG Tiny skips an `<svg>` inside another and a `<tspan>` inside another, which verovio
    writes, so `sheet.flat()` turns the inner `<svg>` into a group and moves each text's words into
    its `<text>`. Each line of music is a page, so a drawing of its own, and the window paints only the ones
    in sight (`Paper`). It is drawn only while shown, and only when the score or the view's width changed.
    After a resize it waits 0.2 seconds, so dragging an edge draws it once, and the old one stays until the
    new one is ready. The line of music with the note that was at the top is then at the top again, and the
    green line stays in sight if it was.
  - **Why it has its own process:** verovio's Python module stops every thread of its program while it
    works, so on a thread of the window it still froze the window, for 2 to 3 seconds at a time. It runs in
    a process of its own (`sheet.elsewhere()`), which ends with the window, even one that crashed. verovio is
    already C++, so another language for the window would not make it faster.
  - **Drawn ahead:** the last 16 drawings are kept, by the notes and the width (`SheetMusic.kept`). Once the
    music shows, `Window.draw_ahead()` has a second process, which gives way to other programs, draw the
    same music for the screen's width (or the window's own, when maximized), then every other way in the first
    list at both widths. Not while there is typing that isn't saved, as the next letter changes it all.
    Measured on 2026-12-23 on a Ryzen 7 2700X busy with other work, with a made-up 4-minute song of 3,800
    notes, in seconds:

    | | Before | Now | Now, not drawn ahead yet |
    |---|---|---|---|
    | Maximize the window | 4.6 | 0.2 | 2.2 |
    | Another way, never picked before | 1.4 to 5.5 | 0.2 to 0.7 | 1.4 to 3.3 |
    | Another rank | 6.7 | 0.4 to 1.4 | 0.9 |
    | Longest time the window was frozen | 6.3 | 0.4 | 0.3 |

    Any other width takes about 2 seconds, more right after a few quick changes, and the window can be used
    meanwhile. Drawing all of it ahead takes 26 seconds, and the two processes take about 240 MB of memory.
  - The sheet music has the same green line. verovio's timemap says when each note and rest starts,
    in quarter notes, with its id (`sheet.onsets()`), and `sheet.pages()` reads each id's place across from the
    SVG. The line stands on a note as it starts (where several parts start at once, the leftmost) and slides
    on to the next one; after the last note on a line of music it slides to the line's end. The green line is as
    tall as that line of music, every part's staff. When it goes out of sight the view scrolls, with that line
    of music at the top.
  - A note the score's instrument can't play is marked in the **kern (`@`, a "marked note" in an
    `!!!RDF**kern` line) and verovio draws it red. Full music's other notes get a staff each, named
    Other notes, under Chord 2. Six parts' extra parts are named Extra 1, 2 and 3.
  - A click on either view moves the music there (`clicked`, then `Window.go_to()`, which seeks the
    score or The song you opened). In the bars, the tick is the click's place across. In the sheet
    music, `SheetMusic.tick_at()` does what the line does, the other way round: the line of music
    clicked, then between the notes either side. Paused, the passage to change moves there too.
- **MML text:** one box per part. Problems are underlined, with the reason shown on hover.
- **Status:** characters per part against the chosen rank's limits, and the lowest rank that fits.
  Any part over its limit is shown in red.
- **The window**, built: menus and buttons on top, then a tab per part, the instrument and Copy. Below, at
  the left, the **Song** tab (what makes a score from a song, and the report) and the **Note list** tab;
  at the right the notes, with the chosen part's box under them; at the bottom the status line, with what
  is in force at the cursor (`t`, `o`, `v`, `l`), the line and character, and the first problem.
  `Window.add_editor()` in `gui.py`; the box and the note list are in `editor.py`.
  - The bars are drawn on dark grey, as 3MLE's, with a ruler that counts bars from 1 (3MLE counts from 0).
    The part chosen in the tabs is thick and on top; the others are thin.
  - Keys, as 3MLE's settings file has them: Space, Ctrl+Space (play from the cursor), Ctrl+Left and
    Ctrl+Right (one bar), Alt+Left and Alt+Right (part), Ctrl+N, O, S and Ctrl+Shift+S. The box leaves
    Space and Ctrl+arrows to the window, and Ctrl+Z too when it has no typing to undo (then it undoes the
    last passage change).

### 7.2 Editing

- Add, move, resize and delete notes with the mouse. Notes snap to a grid from 1/1 to 1/64 notes,
  including triplet grids.
- Select notes by box or click. Copy, paste, and move them by semitone or octave with the keyboard.
- A note placed over another note in the same part shortens or replaces it, so a part never plays
  two notes at once.
- Add, move and delete tempo changes, and change the time signature.
- Undo and redo for every edit.
- Built: **typing MML**. Each key press reads the part again (`read_part()`, which can also list where each
  command is in the text and when it plays: `Spot`). In a song with 2,800 characters a part that takes
  about 20 ms. Typing pauses the music and keeps the spot (`Player.change()`).
  - While music plays, the note sounding is marked in the text; the cursor stays where the player left it.
    Pausing, or clicking the notes, puts the cursor on that note.
  - Typing over a version makes the score the player's own (`Window.by_hand`). The version stays as it was
    in the Version list, the passage buttons rest, and picking another way waits for Run again: all of
    them would take the place of the typing.
  - Changes not saved are never dropped without asking: before opening, New, Run again, picking a version,
    updating and closing (`may_replace()`).
  - Save asks for another name when the file is one mabiscribe writes itself (`song.mmi` beside
    `song.mid`), or when something in the file could not be read, such as a second track, since saving
    would lose it.
  - Copy copies the text as typed. Over the rank's limits, or with a note held across a tempo change
    (`t90&`, open question 2), the notes are spelled again, then split into scrolls (`for_game()`).
- Built so far: **passage edits**, for players who can't read notes. Pause where it sounds wrong;
  the passage is that bar and the one before it, shown as times. For the part chosen (the tune, the
  higher backing part, the low backing part): **Try another note** (the next note down; up for the
  low part; again goes one further) or **Leave it out here**. **Longer** and **Shorter** move the
  passage a bar at a time, and the last change with it. **Undo** and Ctrl+Z go back one change at a
  time, to the first version. Each change plays the passage again from a bar before it.
  - An edit is data: `{"first", "last", "part", "choice"}`, bars counted from 1 in the written score
    (`Edit` in `passage.py`). The command line takes it as `--edit 12-16:chord1:next_note`, the tool
    schema as `edits`. A later, optional small model is to turn a request such as "drop that middle
    note there" into exactly this.
  - `arrange()` applies the edits while it picks the parts (`pick()` in `midi.py`). A note that
    belongs to the passage is one that starts in it. A note the part gave up is left out, not handed
    to another part, nor played as one of Full music's grey notes or in Six parts' extra parts; the note it takes is no longer there for the parts picked after it (the tune,
    then the low part, then the higher backing part).
  - **The tune of a recording** has its own rules, since a recording's notes are heard, not read, and ring on.
    - `played()` in `audio.py` keeps only the notes Basic Pitch hears start, from 60 ms (`SHORTEST`), and not the
      ones it guesses. Where that pitch still sounds, the start must be surer, 0.65 in place of 0.5 (`AGAIN`).
      Otherwise the note before goes on.
    - `skyline()` lets the tune step down by up to 7 semitones (`STEP_DOWN`) while its last note still sounds.
    - `without_backing()` keeps low notes out of the tune's gaps: those more than 15 semitones (`FAR_BELOW`) under
      the middle one of the tune's notes, from two bars before to two bars after. They can go to the backing. What
      the singer sings stays, and **Try another note** still reaches every note the tune covers.
    - A note too short for the grid lasts one grid step, unless another note of its track starts in that step
      (`crowded()`). A recording slower than 120 gets a 1/32 grid when 1/16 would lose more than 1 in 30 of the
      notes the tune is picked from that way.
    - A quick slide into a note of the tune (a grace note) is a 1/64 note just before it (`SLIDE`), at the end of the
      note before. It is a note under 0.25 s, up to 3 semitones away, that starts 20 to 110 ms before its note but in
      the same grid step (`join_slides()`, `write_slides()`). Before, the two played together, or the slide was lost.
      A slide into a note the tune doesn't play is left for Full music.
    - Each bar plays as loud as the recording is there (`bar_volumes()` in `audio.py`): v8 where it is as loud as the
      song's middle bar, a step for every 4 dB (`VOLUME_STEP`), from v5 to v11 (`VOLUMES`). The other parts keep their
      proportion to the tune (`softer()`): under a v5 tune, the backing plays at v3.
    - Why the slides and the loudness (2026-12-24): a listener said a piano sheet of I Miss You carries its feeling
      better than the score. The sheet writes these slides, and the recording is some 11 dB louder in its middle than
      in its theme. The listener chose a version with both, and with the major sevenths below, by ear. It takes 18%
      more text in I Miss You's tune, and 1 to 20% more in the tunes of six pop songs, one minute each.
    - Also tried with that sheet: a finer grid (1/32 and 1/64 for every note; up to twice the text, and no more of
      the marked notes), and keeping quick notes that Basic Pitch is sure start but not that they last (only 1 in 4
      is clear in the sound).
    - Why so (2026-12-24): a listener found about 80% of the tune right in Ichika Nito's I Miss You (guitar, no
      singer), and long notes broken into short ones. So 93 notes of its tune were marked by eye, on pictures of
      the sound. Ten Japanese and Korean pop songs, one minute each, were checked against the pitch SwiftF0 hears in
      the vocals, as shares of the clearly sung time. Seven scores (six that mabiscribe had made, and a riff typed by
      hand) were played by a guitar and a piano, with General MIDI sounds, and heard again: there, every note is known.

      | | Before | Now |
      |---|---|---|
      | I Miss You: marked notes in the tune | 72 of 93 | 85 of 93 |
      | I Miss You: wrong notes in the same passages | 19 | 7 |
      | I Miss You: notes broken up, all three parts | 56 | 28 |
      | Pop songs: right note, wrong note, no note | 40%, 37%, 23% | 47%, 29%, 25% |
      | Pop songs with `--separate` | 75%, 17%, 8% | 75%, 17%, 8% |
      | Known scores, the tune: notes found, notes right | 57%, 61% | 61%, 69% |
      | Known scores, all three parts | 77%, 69% | 77%, 79% |

    - The right note plays more in all ten pop songs. With strings, pads or voices playing the known scores, about
      as many notes are found, and far more of the notes heard are right: 38%, 44% and 60% before, 66%, 64% and 88%
      now. Played back on an organ, the new score is closer to the recording in 12 of 13 songs, a little further off
      in one (Epik High), and about the same with `--separate`.
    - Tried and left out: measuring whether the pitch got louder at each start (it lost about half of the real
      repeats in the known scores), keeping Basic Pitch's longer guesses (no closer), and asking for a surer
      start beside a pitch that already sounds. That one stops strong vibrato from turning into short notes, but it
      lost 3 to 8 of the 93 marked notes, and the right note's share in the pop songs fell from 47% to 41 to 44%.
  - **The backing parts** play at v5 under the tune's v8 (`BACKING_VOLUME`). `apart()` leaves out a backing note that
    is a semitone, or that and whole octaves, from the tune or the low part for more than a quarter of its length
    (`CLASH`), and `under()` moves the higher part down by octaves until it is below the tune, but not below o2c. The
    higher part's notes are judged once moved, as they will sound. Leaving a part
    out of a passage changes nothing in the others. Full music still plays every note: those left out, at v4.
    - Why so: a listener found the backing of natori's Serenade too busy, and clashing with the tune (2026-12-23).
      The higher part was above the tune 85% of the time there, and as loud. In one minute each of ten Japanese and
      Korean songs, the backing clashed with the tune for 4 to 15% of the time the tune plays; now for 0.2 to 1.2%,
      and 3.5% in NIGHT DANCER. More than half of those clashes were in the recording too, in nine of the ten songs,
      so they are the song's own chords, which sound harsher when every part is as loud. The listener chose this
      version by ear, over the old one and over the same notes at v8.
    - Why a major seventh (a semitone less than an octave) stays: until 2026-12-24 it counted as a clash too. In Ichika
      Nito's I Miss You that threw away the B under the tune's A sharp, the root of the chord the song is built on: 55
      of the 65 notes left out as clashes were B. Now only a semitone and a flat ninth do. Played back on a piano, I Miss
      You and five of six pop songs came closer to the recording (I Miss You from 0.778 to 0.794, ichikoro's Ally from
      0.739 to 0.756, the others by 0.001 to 0.005, Serenade also with `--separate`) and one stayed level; this counts
      the slides and the loudness too. A
      semitone or a flat ninth sounds for 0 to 0.8% of the time the tune plays, against 0 to 0.6% before.
  - **Six parts (not for Mabinogi)**, last in the first list, adds three parts, Extra 1, 2 and 3, each with
    a tab, a text and a colour of its own (`Score.named` is 6). The first three stay the Mabi parts, letter
    for letter, and Copy MML for the game copies only those. It is `arrange()`'s mode `six`, also on the command
    line (`--mode six`) and in the tool. The extra ones are picked from every note
    the three leave unplayed (`uncovered()` in `midi.py`): notes no part took, what is left of
    held notes the three cut short, and, for a recording, notes of the instruments that Basic Pitch hears less
    surely (`UNSURE` in `audio.py`), which the Mabi parts never use. Notes an edit took away stay out. Each part
    takes the lowest note left at each moment (`skyline()`), and plays at v4, while the tune plays at v8
    and the two backing parts at v5. Notes that clash with the tune or the low part stay out, as in the Mabi parts.
    - Why so (measured before the backing became softer): one minute each of five pop songs was rendered and
      compared with the recording without its drums, note by note over time, on 2026-12-23. 1 would be the same sound. Three parts: 0.468. Six, as they
      were (the highest notes left, at v8): 0.492. The lowest first: 0.495. At v6 too: 0.497. With the rest of
      held notes: 0.501. With the unsure notes: 0.502, and the extra parts sound for 78%, 64% and 46% of the
      song in place of 56%, 36% and 18%. Even less sure notes came no closer. Six beat three on all five songs,
      and also without the splitter.
    - It is saved as a `.mmi` file with two tracks (section 6.1). A `.mne` file can't hold it.
    - **Copy all six parts** (`clipboard_six()`), and `mml_six` in the report, give one text for a game that takes
      six: `MML@melody,chord 1,extra 3,chord 2,extra 1,extra 2;`, always with all five commas. The three high parts
      come first and then the three low ones, so that game can tell them apart (`SIX_ORDER` in `mml.py`).
      A note held across a change of speed is tied there, as in files, so it goes on sounding: `v0` is only for
      Mabinogi. `read_mml()` puts the parts back in the tabs' order. A text with four parts is Mabinogi's three and the song part.
    - Ranks, limits and scrolls are about the first three parts. A long text with six is not split.
    - An opened score has no other notes, so there it stays at three parts, and the report says why.
  - The notes a song was read as are kept (`Song` in `__init__.py`), so an edit arranges, fits the
    instrument, splits into scrolls and writes again, without hearing a recording again. That takes
    a few seconds at most (a busy 4-minute song split into 55 scrolls: 5 seconds), off the window's
    thread.
  - Run again reuses the kept notes too, unless the file or the reading choices (Melody follows the
    singer, From and To) changed. Then it keeps the passage edits too, since the bars are the same;
    in Main tune only, only the tune's. Reading the song again drops them.
  - Picking another way in the first list, or another instrument (`switch_way()`), does Run again at
    once when the kept
    notes can be used, and the music plays on while it arranges; the new version goes on from the
    same spot. A version already made with the same song, choices and edits is picked instead, so
    flipping between two ways adds no versions. When the song would have to be read again, it
    waits for Run again.

### 7.3 Playback

- Play from the cursor, stop, and loop a selection. The cursor follows playback.
- Built so far: Play (▶, turns into Pause ⏸ while music plays), Stop (■) and Space to play and
  pause, with the time played and the song's length. Pause keeps the spot, and Play goes on from
  there. `Player` in `play.py` does this without Qt: it plays from any tick by writing the rest of the
  score as a new MIDI file, because FluidSynth 2.3's own pause, resume and seek corrupt its memory
  (tested on Ubuntu 24.04's FluidSynth 2.3.4: a resume or a seek, then deleting the player).
  - FluidSynth must not make or delete a player while the sound output runs: its documentation for
    `delete_fluid_player` says so, because the output's thread runs the player's timer. Pausing,
    seeking and Play did that, and crashed about one time in twenty on FluidSynth 2.6.3 (a test that
    seeks 400 times crashed every run). So the output runs only while a player plays:
    `start_player()` makes the player and then starts the output, and `halt_player()` stops the
    output, then deletes the player and silences every channel at once, so no fading note is heard
    when the output starts again. Restarting the PipeWire output takes about 3 ms. The 2.3.4
    trouble above may have been the same thing; FluidSynth's own seek is not tried again yet.
- **Compare by ear**, built: under Play, **Hear: The score / The song you opened**. Play, Pause, Stop
  and Space work on the one picked, and switching keeps the spot and keeps music playing.
  `src/mabiscribe/compare.py` does it without drawing anything:
  - The report's `song_times` gives `[score tick, seconds into the opened file]` at each bar line and
    at the end, with straight lines between (`song_second`, `score_tick`). For a recording, a score
    tick goes back through the empty bars `arrange()` dropped, the ticks `read_audio()` moved the
    notes by to start on a beat, and each beat librosa found (a beat is a quarter note, so the score
    drifts from the recording's clock wherever the music changes speed), then adds the From time.
    For a MIDI file it goes through the file's own tempo changes, not the score's, which are rounded
    and kept within 32 to 255.
  - A recording or video plays its own sound with Qt Multimedia (`RecordingSong`), which is part of
    PySide6 (LGPL) and reads every kind mabiscribe opens with the LGPL FFmpeg that comes with it.
    Qt forgets a seek asked for before the file has loaded, so `RecordingSong` keeps it until then.
  - A MIDI file plays with all its tracks through FluidSynth and General MIDI sounds (`MidiSong`),
    from any second, by writing the rest of the file as a new MIDI file timed in milliseconds, as
    `Player` does for scores. Instruments, controls and bends set before the spot come first, and
    notes held across it start again.
  - Tested with fakes and FluidSynth's file output; not yet heard through a real desktop's speakers.
- **Versions**, built: each run of a song is kept (`compare.Versions`, the last 5), with copies of
  the files it saved in a temporary folder. Picking one in the **Version** list saves its files
  again as `song.mmi` (and its scroll files; files only other versions saved, such as `song-3.mmi`,
  stay), makes it what Copy copies, and plays it from the same spot, mapped through each version's
  `song_times`, so versions with other From and To times line up too. `Window.add_version()` is the
  one way in.
- **Passage edits as versions**, built: one version per run. The first edit on a version makes a new
  one from it, "..., changed by hand", and later edits and Undo change that one in place
  (`Window.keep_edit()`); Undo back to no changes drops it. Each version keeps the notes, arranging
  choices and edits it was made with, so after picking one the passage buttons go on changing it,
  and Undo takes its edits back one by one.
- **Hear only this part**, built: a tick box beside the part list in the passage row plays only the
  part chosen there; choosing another part plays that one instead. `Player.play_alone()` in
  `play.py` leaves the other parts' notes out of the MIDI file it writes at each play(), and keeps
  the choice through load(), so Play, Pause, Stop, Space, picking a version and the passage replay
  after an edit all follow it. The window's score is never changed (several places check
  `player.score is self.heard`), so Copy, the saved files and the report keep every part. Turning
  it on or off while music plays goes on from the same spot. The time beside Play says which part is
  playing alone. It is hidden with Main tune only (one part), and disabled while The song you opened
  is picked.
- Still to build: muting one part while the others play (not asked for yet).
- What you hear follows section 3: one note at a time per part, with tempo changes for the whole
  score scroll.

### 7.4 Getting it into the game

- **Copy MML:** puts `MML@melody,chord1,chord2;` on the clipboard, spelled for the game (tempo
  changes placed as mabiscribe places them).
- **Split to rank:** does what `--rank` does: cuts the song at bar lines into scrolls that each fit
  the player's rank, saved as copies (`song-1.mmi`, `song-2.mmi`, ...). Each scroll starts the way
  the game starts one (tempo 120, octave 4, length 4), so it begins with the tempo in force there.
  Copy MML then copies each scroll in turn ("Copy scroll 2 of 3").
- **Next steps:** after a score is made, the window lists how to get it into the game: listen, copy,
  then in game compose a score scroll and click Read from the Clipboard.
- **Find on Musical Nexus:** opens `https://musicalnexus.net/search?q=<title>` in the browser, with
  a title the player can change (guessed from the file name). Never fetched in code: the site's
  terms of service forbid scraping. A score found there comes in through Paste MML….

## 8. Sounds

Playback needs instrument sounds that we may ship, or that the user supplies.

- The game's own sounds are read from the player's install (8.1). The player may also choose a
  sound bank file (SF2 or DLS) of their own. mabiscribe remembers the choice and never redistributes
  the file.
- Without one, the editor uses a General MIDI SoundFont whose license allows redistribution. Check
  the license of the chosen file before shipping it.
- No game samples ship with mabiscribe, including the community sound banks bundled in other
  projects, unless their authors grant permission in writing.

On Linux the General MIDI SoundFont comes from the system's package manager, as FluidSynth does:
`install.sh` installs `soundfont-fluid` on Arch or `fluid-soundfont-gm` elsewhere, both FluidR3_GM
(MIT). So mabiscribe ships no sounds there. The Windows download ships Fluid (R3) Mono GM (MIT,
24 MB), the SF3 version MuseScore made, taken with its copyright file from the Debian package.

### 8.1 The game's own sounds

Built in `src/mabiscribe/instruments.py`. A score scroll plays on one instrument, the one the player
holds, so the score has one instrument number for all three parts (`program=` in `.mmi`,
`PART 1 INSTRUMENT` in `.mne`; `Score.program`).

- **Where the sounds are.** Every instrument is in one file, `MSXSpirits.DLS`, in the game's `MP3`
  folder. Sources: the 3MLE thread on Mabinogi World Wiki
  ([3MLE Information and the In-Game MML Engine](https://wiki.mabinogiworld.com/view/Thread:Talk:MML/3MLE_Information_and_the_In-Game_MML_Engine_(2)),
  default path `C:/nexon/mabinogi/mp3/msxspirits.dls`) and the MML 101 Guide on the same wiki. These
  posts are years old. **Open:** check on a current install.
- **Finding it.** mabiscribe looks in each Steam library's `steamapps/common` (any folder with
  "mabinogi" in its name, other libraries from `libraryfolders.vdf`), in Steam's Proton prefixes
  (`steamapps/compatdata/*/pfx`), in `~/.wine` or `$WINEPREFIX`, in Lutris (each `prefix:` in its game settings,
  `~/.config/lutris/games/*.yml` or `~/.local/share/lutris/games/*.yml`, then `~/Games/*`) and
  Bottles prefixes, and on Windows in `C:\Nexon\Mabinogi`, `C:\Nexon\Library\mabinogi\appdata`,
  `Program Files` and Steam. Inside a prefix it tries the same Nexon and Steam folders under
  `drive_c`. Folder and file names match in any case. The player can also choose the file; the
  choice is saved as a path in `~/.config/mabiscribe/settings.json` (`%APPDATA%\mabiscribe` on
  Windows). The file is read where it is and never copied.
- **Reading it.** FluidSynth reads DLS only when built with libinstpatch. Debian's and Ubuntu's
  `libfluidsynth3` depend on `libinstpatch-1.0-2` (checked on Ubuntu 24.04, FluidSynth 2.3.4), and
  Arch's `fluidsynth` has depended on `libinstpatch` since 2.1.1
  ([arch-commits, February 2020](https://lists.archlinux.org/pipermail/arch-commits/2020-February/705381.html)).
  `tests/test_instruments.py` builds a small DLS file and checks that FluidSynth plays it.
  **Open:** Fedora's build, and the Windows build mabiscribe ships.
- **The instrument list.** mabiscribe reads the names and numbers of the instruments in bank 0 of the
  DLS file itself, without loading the sounds, and offers those. A DLS instrument's number is taken
  to be the number `.mmi` and `.mne` files use. **Open:** check that with the game's file. The 3MLE
  thread says 3MLE's numbers are slots in whatever DLS is loaded (it puts the tuba at 19), and
  Musical Nexus Editor's notes say 3MLE's numbers were remapped in 2021.
- **Without the file,** each instrument plays its nearest General MIDI program (`Instrument.gm`), and
  the list in the window is mabiscribe's own (below). A DLS file is played with the game's numbers;
  an SF2 or SF3 file with General MIDI ones.

| # | Instrument | Range | General MIDI stand-in | Number from |
|---|---|---|---|---|
| 0 | Lute | o1e to o7e | 24 nylon guitar | community posts, unchecked |
| 1 | Ukulele | o1e to o7e | 24 nylon guitar | community posts, unchecked |
| 2 | Mandolin | o1e to o7e | 25 steel guitar | community posts, unchecked |
| 3 | Whistle | o1c to o7e | 78 whistle | community posts, unchecked |
| 4 | Roncadora | o1c to o7e | 74 recorder | community posts, unchecked |
| 5 | Flute | o1d+ to o7e | 73 flute | community posts, unchecked |
| 6 | Chalumeau | o1d+ to o7e | 71 clarinet | MNE release notes ("Program 6 … Chalumeau") |
| 18 | Tuba | o1c to o7b | 58 tuba | community posts, unchecked |
| 19 | Lyre | o0a to o6g+ | 46 harp | community posts, unchecked |
| 20 | Electric guitar | o0e to o8c | 29 overdriven guitar | community posts, unchecked |
| 21 | Piano | o0c to o7c | 0 piano | saved `.mmi` and `.mne` files |
| 22 | Violin | o1e to o4b | 40 violin | community posts, unchecked |
| 23 | Cello | o0c to o3a+ | 42 cello | community posts, unchecked |
| 28 | Gayageum | not known | 107 koto | [MNE release notes](https://musicalnexus.net/software/mne), v0.6.1 |
| 29 | Bass | not known | 33 electric bass | MNE release notes, v0.6.1 |

Ranges are from Mabinogi World Wiki's
[Instrument Types](https://wiki.mabinogiworld.com/view/Instrument_Types) page, as search results
quote it (the wiki refuses automated reading), and are not checked in game. That page gives tuned
and festival versions narrower ranges (tuned whistle and flute stop at o6b), and the electric guitar
two ranges. MNE's notes also say the 10th Anniversary instruments are 30 to 34 and their Festival
counterparts 50 to 54; their names are not known yet. Drums, the harp and the music bottles are not
in the list yet.

**Fitting a score.** When the player chooses an instrument, `convert` moves notes outside its range
by octaves (`instruments.fit`) and says how many. `Song.arrange(fit=False)` keeps them where they
are and says how many are outside. The window does that unless the player picks a way ending in
"notes moved to fit", and shows those notes red (section 7.1). `mabiscribe check` says how many notes are outside
the range of the score's instrument. Without a chosen instrument, `convert` saves Piano (21) and keeps
notes anywhere from o1c to o8c, as before.

**Open:** which instruments play only the melody. Community guides say some wind instruments do. The
code (`Instrument.melody_only`) reports that the chord parts will be silent, but no instrument is
marked yet.

## 9. Platform

**Decided: Python with PySide6 (Qt), playing sound through FluidSynth.** This reuses mabiscribe
directly, keeps one language, and ships in the same release.

- The window's packages are an optional extra, `pip install ".[gui]"`: PySide6 (LGPL-3.0) and
  pyfluidsynth (MIT), which plays songs. That way the command line stays light. The window starts as
  a converter and checker (`mabiscribe-gui`) and grows into the editor.
- PySide6 needs Python 3.10 or newer; mabiscribe's core stays on 3.9 or newer, as the `mcp` extra does.
- On Linux, `install.sh` installs everything for the user, with its own Python 3.14 from uv, and adds
  the app menu entry. Qt and FluidSynth stay separate shared libraries there, as the LGPL needs.
- The instrument splitter (Demucs, with PyTorch's CPU-only build) is not in the normal install. On
  Linux the window adds it to install.sh's Python the first time the player ticks **Melody follows
  the singer**, after asking (`src/mabiscribe/splitter.py`), and creates `with-demucs` beside the
  `venv` so updates put it back. Demucs (MIT) and PyTorch (BSD-3-Clause) are allowed licenses. SwiftF0
  (MIT, code and model), which follows the singer's pitch in the vocals, comes with it.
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
| 4 | Instrument list, numbers and ranges. Partly answered (8.1): check the numbers against `mabiscribe instruments` with the game's file, and the ranges and melody-only instruments in game | The game's `MSXSpirits.DLS`, test in game |
| 5 | Is there a better General MIDI SoundFont to ship on Windows than Fluid (R3) Mono GM? | Listen; MuseScore_General is also MIT |
