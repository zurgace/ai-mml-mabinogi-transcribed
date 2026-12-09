# To-do

Follow-ups from planning on 2026-12-09 about what an LLM or SLM could add to mabiscribe, and what
should come first. Tick items off as you go.

The items below keep to three rules:

- **Nobody needs an LLM.** The window does the whole job without one, and an LLM stays an optional
  extra.
- **It runs on an ordinary laptop's CPU, with no graphics card.** On an i7-1185G7 laptop, a
  32-second recording transcribes in about 7 seconds.
- **Users may know nothing about music.** Tell them what mabiscribe measured, in plain words, and
  let them compare versions by ear instead of asking them to describe what they want.

## Next, in this order

- [ ] **A Play button in the window.** Today a score only plays through `mabiscribe play` in a
  terminal. Everything below depends on hearing the result, and Pause gives the passage edits a
  "here". `play()` in `src/mabiscribe/play.py` already plays a score.
- [ ] **Change the notes of one passage.** In chords mode, `arrange()` in `src/mabiscribe/midi.py`
  uses one rule for the whole song. The highest note is the melody, the lowest of the rest is the
  bass and the highest of what's left is chord 1. The rest are dropped. Let the user change that
  for some bars, such as "in bars 12-16, chord 1 takes the next note down" or "leave the bass out
  here".
  - Convert again from the original notes. For a recording, keep Basic Pitch's notes so it doesn't
    listen again.
  - In the window, offer buttons such as "try the other note", then Play.
  - Every change can be undone.
- [ ] **A "Find on Musical Nexus" button.** It opens `https://musicalnexus.net/search?q=<title>` in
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

## Other jobs an SLM could do

- [ ] Pick the melody track of a MIDI file from its track names, such as "Vocal" or "Lead". Without
  `--melody-track`, the highest note across all tracks becomes the melody. That's wrong when strings
  play above the singer.
- [ ] Explain the report in plain words. For example, "it sounds empty" → "46 notes were left out
  because melody mode plays one note at a time; try chords mode".
- [ ] Answer in the player's own language.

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
- [ ] `--separate` needs Demucs, which is about 5 GB in the one-command install and not in the
  Windows installer. So Windows users don't get the fix above.

## To check

- [ ] How easily MabiIcco's piano roll deletes a single note. On Windows it may already cover part
  of "Change the notes of one passage".
- [ ] Finish the workflow for a user with no music experience: what they do after mabiscribe has
  built the score (step 3 onward).
