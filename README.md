# mabiscribe

Turn a MIDI file into Mabinogi MML you can play in game. mabiscribe writes a
[Musical Nexus Editor](https://musicalnexus.net/software/mne) project (`.mne`), so you can listen to
the result, tweak it and copy the MML from there.

**Status:** MIDI input works. Audio input (mp3, wav, flac) and ready-made hooks for LLM agents
(MCP server, OpenAI-style tool schema, local HTTP endpoint) come next.

## Install

You need Python 3.9 or newer.

```sh
git clone <this repository>
cd <its folder>
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install .
```

Arch-based systems such as CachyOS refuse `pip install` into the system Python, so use the
virtual environment above, or `pipx install .`.

## Use

```sh
mabiscribe song.mid                        # melody only, writes song.mne
mabiscribe song.mid --mode chords          # melody, chord 1 (inner voice) and chord 2 (bass)
mabiscribe song.mid --rank 5               # cut at a bar line to fit rank 5's character limits
mabiscribe song.mid --limits 1200,800,500  # or give the limits yourself
mabiscribe song.mid --json                 # the report as JSON, with the MML@ text
```

From Python:

```python
from mabiscribe import convert

report = convert("song.mid", mode="chords")
print(report["mml"])  # MML@...;  ready for the game's clipboard
```

| Option | Default | What it does |
|---|---|---|
| `--mode melody` or `chords` | `melody` | One part, or the melody plus two chord parts (inner voice and bass). |
| `--rank R` | off | Cut the song at a bar line so it fits a Composing rank: F to A, 9 to 1 (no data for rank 3 yet). |
| `--limits M,C1,C2` | off | The same, with character limits you give for melody, chord 1 and chord 2. |
| `--grid N` | `16` | Snap notes to 1/N notes. Use 48 for music with triplets. |
| `--melody-track N` | none | Take the melody from this MIDI track. `--json` lists the tracks. |
| `--title T` | file name | Title stored in the `.mne` file. |
| `-o PATH` | next to the input | Where to write the `.mne` file. |

Nothing is cut unless you pass `--rank` or `--limits`. The report always gives each part's
character count and the lowest rank it fits, and lists everything that was changed or left out.

## Getting it into the game

1. Open the `.mne` file in Musical Nexus Editor and listen to it.
2. Copy the part as Mabinogi `MML@` text, or take `mml` from the `--json` report.
3. In game, compose a score scroll and click **Read from the Clipboard**.

`examples/` has a public-domain tune with both outputs, to check by ear.

## How it works

1. Read the MIDI notes and tempo changes. Drums on channel 10 are skipped.
2. Snap notes to the grid, move notes outside o1c to o8c by octaves, and drop empty bars at the start.
3. Split the music into parts that play one note at a time. The melody is the highest note at each
   moment. In chords mode, chord 2 is the lowest of what is left and chord 1 the highest of the rest.
4. Spell each part in as few characters as possible: the best default length (`l`), ties (`&`) for
   odd lengths, and `<`, `>`, `b+` or `c-` for octave moves.
5. Put tempo changes in the melody only: the game applies them to all parts.

## Game rules it relies on

These come from community sources and from real `.mne` files, not from Nexon.

- The game reads `MML@melody,chord1,chord2;` from the clipboard. Each part plays one note at a time.
- Tempo `t32` to `t255` (default 120) applies to the whole song. Lengths `l1` to `l64`, with dots.
  The default octave is 4.
- Nothing above `n96` (o8c) plays, and octave 0 needs the `n` command, so mabiscribe stays in o1c to o8c.
- Character limits by rank are in `RANK_LIMITS` in `src/mabiscribe/mml.py`. They count the song part
  as included; ticking "exclude song part" in game gives the other parts more room.

Sources: [MML](https://wiki.mabinogiworld.com/view/MML) and
[Compose](https://wiki.mabinogiworld.com/view/Compose) on the Mabinogi World Wiki,
[Opalthira's MML Guide](https://musicalnexus.net/games/mabinogi/guides/opalthiras-mml-guide-g2),
[NamuWiki: Composer](https://en.namu.wiki/w/%EC%9E%91%EA%B3%A1(%EB%A7%88%EB%B9%84%EB%85%B8%EA%B8%B0)).

## Known limits

- One instrument part (melody and two chords). The song part and ensembles are not written.
- No volume changes: every part plays at the game's default `v8`.
- A song over the limits is cut short, not split across several scrolls.
- When a higher note cuts a held melody note, the rest of the held note is dropped.
- Instruments have their own ranges in game; check very low or high notes on yours.

## Copyright

mabiscribe does not check what you feed it. Most songs are under copyright: arranging one for your
own play may be fine where you live, but sharing the result can need the rights holder's permission.

## License

MIT, see [LICENSE](LICENSE).
