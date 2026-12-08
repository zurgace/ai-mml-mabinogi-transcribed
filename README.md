# mabiscribe

Turn a MIDI file into Mabinogi MML you can play in game. mabiscribe writes a
[MabiIcco](https://fourthline.jp/mabiicco/) score (`.mmi`), so you can listen to the result, tweak it
and copy the MML from there. MabiIcco itself is for Windows;
[mmlTools-EN](https://github.com/zurgace/mmlTools-EN) is an English build of it that also runs on Linux.
For [Musical Nexus Editor](https://musicalnexus.net/software/mne), write a `.mne` file instead.

**Status:** beta, released as v0.x. MIDI input works. Audio input (mp3, wav, flac) and ready-made hooks for LLM agents
(MCP server, OpenAI-style tool schema, local HTTP endpoint) come next.

## Download

Each [release](https://github.com/zurgace/ai-mml-mabinogi-transcribed/releases) comes with MabiIcco
(the English build from mmlTools-EN), so you can open what mabiscribe writes straight away. Neither
needs Java or Python installed. While in beta, releases are marked **Pre-release**.

MabiIcco is made by Fourthline (たんらる); mmlTools-EN only translates it and adds Linux support.
Japanese players: please use the original MabiIcco from https://fourthline.jp/mabiicco/.
日本語版は本家をご利用ください。

### Windows

1. Download `mabiscribe-windows.zip` from the newest release.
2. Right-click it, choose **Extract All...**, and extract it to a folder you own, such as `Documents`
   (not `Program Files`).
3. In the extracted `mabiscribe` folder, drag a `.mid` file onto `mabiscribe.exe`. It writes a `.mmi`
   file next to the MIDI file. For the options under [Use](#use), run it from Command Prompt instead,
   for example `mabiscribe.exe song.mid --mode chords`.
4. Open `MabiIcco\MabiIcco.exe`, then open the `.mmi` file in it. On first start MabiIcco asks for the
   game's instrument files; see
   [Instruments](https://github.com/zurgace/mmlTools-EN#instruments-dls-files).
5. If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. This appears
   because the programs aren't code-signed.

To update, delete the old `mabiscribe` folder and extract the new zip.

### Linux (Ubuntu, Arch and others)

Download `mabiscribe-linux.tar.gz` from the newest release, then, in the folder you downloaded it to:

```bash
tar xzf mabiscribe-linux.tar.gz
```

```bash
./mabiscribe/install.sh
```

This installs both for your user only, with no root needed. Start MabiIcco from your app menu, and run
`~/.local/bin/mabiscribe song.mid` in a terminal (plain `mabiscribe` once `~/.local/bin` is on your
`PATH`). To update, do the same with a newer download. To remove both:

```bash
./mabiscribe/install.sh --uninstall
```

## Install from source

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

To build the release downloads yourself, run `ant app-image` in `mabiicco/` (needs a JDK 17 or newer
and Apache Ant), then `packaging/build.sh`. It makes the download for the
system it runs on, in `dist/`. Pushing a tag such as `v0.1` makes GitHub Actions build both and
publish them as a release.

`mabiicco/` is a copy of [mmlTools-EN](https://github.com/zurgace/mmlTools-EN). To bring in its newer
changes:

```bash
git subtree pull --prefix=mabiicco https://github.com/zurgace/mmlTools-EN master --squash
```

## Use

```sh
mabiscribe song.mid                        # melody only, writes song.mmi
mabiscribe song.mid -o song.mne            # a Musical Nexus Editor file instead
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
| `--rank R` | off | Cut the song at a bar line so it fits a Composing rank: Practice, F to A, then 9 to 1. |
| `--limits M,C1,C2` | off | The same, with character limits you give for melody, chord 1 and chord 2. |
| `--exclude-song` | off | For a score without the song part, which gives each part a third of the melody limit more. Changes `--rank` and the rank reported, and marks the `.mmi` file. |
| `--grid N` | `16` | Snap notes to 1/N notes. Use 48 for music with triplets. |
| `--melody-track N` | none | Take the melody from this MIDI track. `--json` lists the tracks. |
| `--title T` | file name | Title stored in the file. |
| `-o PATH` | next to the input | Where to write: a `.mmi` file, or a `.mne` file for Musical Nexus Editor. |

Nothing is cut unless you pass `--rank` or `--limits`. The report always gives each part's
character count and the lowest rank it fits, and lists everything that was changed or left out.

## Getting it into the game

1. Open the `.mmi` file in MabiIcco (or the `.mne` file in Musical Nexus Editor) and listen to it.
2. Copy the MML from the editor, or take `mml` from the `--json` report.
3. In game, compose a score scroll and click **Read from the Clipboard**.

MabiIcco writes its own game MML when it opens a file, so its character counts can differ from
mabiscribe's, by up to about a tenth either way in tests. Close to a rank's limit, go by the rank
MabiIcco shows, or paste mabiscribe's `mml` text, which is what its counts are for.

`examples/` has a public-domain tune with both outputs, to check by ear.

## How it works

1. Read the MIDI notes and tempo changes. Drums on channel 10 are skipped.
2. Snap notes to the grid, move notes outside o1c to o8c by octaves, and drop empty bars at the start.
3. Split the music into parts that play one note at a time. The melody is the highest note at each
   moment. In chords mode, chord 2 is the lowest of what is left and chord 1 the highest of the rest.
4. Spell each part in as few characters as possible: the best default length (`l`), ties (`&`) for
   odd lengths, and `<`, `>`, `b+` or `c-` for octave moves.
5. Place tempo changes the way MabiIcco does. A `t` in any part sets the tempo for all three, so each
   change goes in the one part where it needs the fewest extra rests. Only when every part holds a
   note across a change is the melody note split there, and the rest of it is silent (`v0`). The
   saved file keeps every change in the melody, tied across notes, the way MabiIcco saves files.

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

`tests/test_mabiicco.py` checks that MabiIcco's own parser reads mabiscribe's `.mmi` files and `MML@`
text back note for note. It is skipped unless you point `MABIICCO_SRC` at a MabiIcco checkout and
have a JDK 17 or newer; no MabiIcco code is part of mabiscribe.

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
