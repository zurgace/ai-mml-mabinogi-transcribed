# mabiscribe

Turn a MIDI file or a recording (mp3, wav, flac, ogg) into Mabinogi MML you can play in game.
mabiscribe writes a score (`.mmi`) or a Musical Nexus Editor file (`.mne`) that you open in an MML
editor to listen to the result, tweak it and copy the MML from there. No editor comes with mabiscribe;
see [Editors](#editors) for free ones.

**Status:** alpha, released as v0.0.x: expect bugs and changes. MIDI and audio input work, from the command line, from Python,
or from an LLM agent through an MCP server, an OpenAI-style tool schema or a local HTTP endpoint.

## Install

### Linux (CachyOS, Arch, Ubuntu and others)

Paste this into a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/main/install.sh | sh
```

Then start **mabiscribe** from your app menu. Open a MIDI or audio file to turn it into MML, or a
`.mmi` or `.mne` score to check its MML. **Copy MML for the game** puts the result on the clipboard.
**Paste MML…** (or Ctrl+V) saves MML you copied as a score, such as a part copied from a song's
page on [Musical Nexus](https://musicalnexus.net/): one part at a time, kept as written.
To hear a score, run `mabiscribe play song.mmi` in a terminal.

- It needs only curl: no git or Python of your own. It brings its own Python, kept apart from the
  system's, so system updates don't break it. Everything goes in `~/.local/share/mabiscribe`, plus
  the app menu entry and a `mabiscribe` command in `~/.local/bin`.
- The first time, it asks for your password once: it installs FluidSynth and a General MIDI
  SoundFont (instrument sounds) with your system's package manager, to play songs with. On Arch that
  is `sudo pacman -S fluidsynth soundfont-fluid`. If that step fails, the rest still installs, and it
  shows the command to run yourself.
- When a new release is out, the window says so at the top when it starts: click it to update. Or
  run the same command again, which also repairs it: it starts over each time.
- To also split instruments before transcribing audio ([Demucs](#for-audio-input), about 5 GB more),
  run it once with `--demucs`; later runs keep it:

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
- When a new release is out, the window says so at the top when it starts: click it to update, and
  it opens again when done. Or run the newest `mabiscribe-setup.exe` again, which also repairs it.
- To remove it, use **Settings > Apps**.
- Splitting instruments with Demucs (`--separate`) is not in the Windows download.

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
(Python 3.10 or newer), and install FluidSynth and a SoundFont from the system: on Arch,
`sudo pacman -S fluidsynth soundfont-fluid`. Run the window with `mabiscribe-gui`.

To build the Windows installer yourself, run `packaging/build.sh` on Windows in Git Bash, with
Python 3.12 and [Inno Setup 6](https://jrsoftware.org/isinfo.php); it writes `dist/mabiscribe-setup.exe`
and checks it. To publish a release, open **Actions > Release > Run workflow** on GitHub, tick
**Publish a release** and run it on `main`: it tags the version in `pyproject.toml`, builds the
installer and publishes it. Pushing a tag such as `v0.0.2` does the same. Raise the version in
`pyproject.toml` and `src/mabiscribe/__init__.py` first: the window offers a release only when its
version is above its own. To look for one, the window asks GitHub's API each time it starts.

### For audio input

[Basic Pitch](https://github.com/spotify/basic-pitch) hears the notes. Install what it runs on, then
Basic Pitch itself without its own requirements: those pull in TensorFlow, which has no builds for
new Pythons and breaks with numpy 2. mabiscribe runs the ONNX model that ships with Basic Pitch instead.

```sh
pip install ".[audio]"
pip install --no-deps basic-pitch==0.4.0
```

Tested on Linux with Python 3.9, 3.13 and 3.14. Audio needs Python 3.14 or older, as onnxruntime,
which runs Basic Pitch's model, has no build for newer Pythons yet. If your system's Python is newer,
make the environment with [uv](https://docs.astral.sh/uv/) instead of `python -m venv`
(`sudo pacman -S uv` on Arch): `uv venv --seed --python 3.14 .venv`.

`--separate` also needs [Demucs](https://github.com/adefossez/demucs), which splits a song into
vocals, bass and other instruments first. It brings PyTorch, and downloads its model (80 MB) the
first time it runs:

```sh
pip install ".[separate]"
```

On Linux, pip's PyTorch comes with NVIDIA's CUDA libraries, about 5 GB. With an NVIDIA card and its
driver, Demucs uses the card by itself, which is much faster. It also runs fine on the CPU; to skip
CUDA, install the CPU build first:
`pip install torch --index-url https://download.pytorch.org/whl/cpu`

## Use

```sh
mabiscribe song.mid                        # melody only, writes song.mmi
mabiscribe song.mid -o song.mne            # a Musical Nexus Editor file instead
mabiscribe song.mid --mode chords          # melody, chord 1 (inner voice) and chord 2 (bass)
mabiscribe song.mid --rank 5               # cut at a bar line to fit rank 5's character limits
mabiscribe song.mid --limits 1200,800,500  # or give the limits yourself
mabiscribe song.mid --json                 # the report as JSON, with the MML@ text
mabiscribe song.mp3                        # a recording: Basic Pitch hears the notes
mabiscribe song.mp3 --separate             # split the stems first; the singer gets the melody
mabiscribe check song.mmi                  # check the MML in a file: problems, characters, rank
mabiscribe play song.mmi                   # hear a .mmi or .mne score; Ctrl+C stops it
mabiscribe export song.mmi                 # save it as song.mid; -o song.wav saves the sound instead
```

`mabiscribe check` reads the MML in a `.mmi` or `.mne` file, or any text file holding `MML@...;`, the
way the game plays it. It lists what the game would read differently from how it looks, such as an
unknown character, a value out of range, or a tie (`&`) not followed by the same note, each with the
part and character it is at, and anything odd about the file itself. It exits with 1 when it finds a
problem. A `.mmi` file says whether it leaves out the song part; for other files, add `--exclude-song`.

`mabiscribe play` and `mabiscribe export` play the score as the game reads it, through
[FluidSynth](https://www.fluidsynth.org/), with General MIDI sounds: for now every part is a piano.
Add `--sounds FILE` to use a sound bank of your own instead (SF2, SF3 or DLS).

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
| `--separate` | off | Audio only: split the song with Demucs first (see [How it works](#how-it-works)). |
| `--melody-track N` | none | Take the melody from this MIDI track, or with `--separate` this stem: 1 vocals, 2 other, 3 bass. `--json` lists them. |
| `--title T` | file name | Title stored in the file. |
| `-o PATH` | next to the input | Where to write: a `.mmi` file, or a `.mne` file for Musical Nexus Editor. |

Nothing is cut unless you pass `--rank` or `--limits`. The report always gives each part's
character count and the lowest rank it fits, and lists everything that was changed or left out.

## Use from an LLM agent

One JSON contract serves every agent: a request (the input file and `convert`'s options) goes in,
and the report `convert` returns (what `--json` prints), or `{"error": "..."}`, comes out.
`REQUEST_SCHEMA` and `REPORT_SCHEMA` in `src/mabiscribe/tool.py` describe both, and
`mabiscribe.tool.run(request)` checks a request against its schema and converts. The adapters below all go through it. Everything runs on your computer,
with no API keys. Give absolute paths: a relative path is read from the folder the server runs in.

A request names the input and, if you like, any option from the table above:

```json
{"input_path": "/home/me/music/song.mid", "mode": "chords", "rank": "5"}
```

The keys are `input_path`, `output_path`, `mode`, `rank`, `limits` (a list such as `[1200, 800, 500]`),
`grid`, `melody_track`, `title`, `exclude_song` and `separate`. Unknown keys and wrong types are
refused with an error.

### MCP server

For Claude Desktop, Claude Code and other MCP clients. The MCP SDK needs Python 3.10 or newer:

```sh
pip install ".[mcp]"
```

This installs `mabiscribe-mcp`, which talks MCP over stdio and has one tool, `mabiscribe_convert`.
Add it to Claude Desktop's `claude_desktop_config.json`, with the full path to the command in your
virtual environment (`which mabiscribe-mcp`; on Windows, `where mabiscribe-mcp`):

```json
{
  "mcpServers": {
    "mabiscribe": {"command": "/home/me/mabiscribe/.venv/bin/mabiscribe-mcp"}
  }
}
```

Or in Claude Code: `claude mcp add mabiscribe -- /home/me/mabiscribe/.venv/bin/mabiscribe-mcp`

### OpenAI-style function calling

`openai-tool.json` is the function definition, built from the same schema; from Python it is
`mabiscribe.tool.openai_tool()`. Pass it as a tool, and hand each call's arguments to `run`:

```python
import json
from openai import OpenAI
from mabiscribe.tool import openai_tool, run

client = OpenAI()  # or any OpenAI-compatible local server, with base_url=...
messages = [{"role": "user", "content": "Make /home/me/music/song.mid fit rank 5, with chords."}]
reply = client.chat.completions.create(model="...", messages=messages, tools=[openai_tool()])
message = reply.choices[0].message
messages.append(message)
for call in message.tool_calls or []:
    if call.function.name == "mabiscribe_convert":
        result = run(json.loads(call.function.arguments))  # the report, or {"error": "..."}
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
```

### Local HTTP endpoint

```sh
mabiscribe-http                  # serves http://127.0.0.1:8765/convert; --port to change it
curl -X POST http://127.0.0.1:8765/convert -H "Content-Type: application/json" \
     -d '{"input_path": "/home/me/music/song.mid", "mode": "chords"}'
```

It answers 200 with the report, or 400 with `{"error": "..."}`. It needs only the standard library.
Since it reads and writes your files, web pages must not be able to use it: it listens on
127.0.0.1 only, accepts only `Content-Type: application/json` (so a browser must ask first, and it
always says no), and refuses any `Host` but `localhost` or `127.0.0.1`.

## Editors

Free editors that open what mabiscribe writes. None of them is part of mabiscribe or made by its authors.

- [MabiIcco](https://fourthline.jp/mabiicco/), by Fourthline (たんらる), for Windows: opens `.mmi` files.
  On first start it asks for the game's instrument files.
- [Musical Nexus Editor](https://musicalnexus.net/software/mne), for Windows: opens `.mne` files
  (`mabiscribe song.mid -o song.mne`).
- [MabiMmlEmu](https://github.com/logue/MabiMmlEmu), open source (MIT), plays `.mmi` files in a web
  browser with sounds close to the game's. There is no public copy to use: you run it yourself with
  Node.js, as its README explains. It plays a melody note held across a tempo change as two notes.

## Getting it into the game

1. Open the `.mmi` or `.mne` file in an [editor](#editors) and listen to it.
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

A recording is turned into notes like this, then goes through steps 2 to 5:

- librosa finds the beats. Each beat becomes a quarter note, so notes keep to the music's own timing
  even where it drifts. The score gets one tempo, the average beat.
- Basic Pitch lists the notes it hears. mabiscribe leaves out overtones (a note struck together with
  a much stronger one an octave or other overtone below it), then notes heard far less surely than
  the rest.
- With `--separate`, Demucs first splits the song into vocals, bass and other instruments; drums are
  left out. Basic Pitch hears each stem on its own. Since it also hears notes in a stem that is
  nearly silent, a stem's notes count only where that stem is clearly heard in the mix. When the
  singer sings for a tenth of the song or more, the melody comes from the vocals.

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
- No volume changes: every part plays at the game's default `v8`.
- `mabiscribe play` uses General MIDI sounds, not the game's, and plays every part as a piano.
- A song over the limits is cut short, not split across several scrolls.
- When a higher note cuts a held melody note, the rest of the held note is dropped.
- Instruments have their own ranges in game; check very low or high notes on yours.
- Audio is transcribed, not read: expect wrong and missing notes, and fix them in an editor by ear.
- Basic Pitch breaks some held notes into repeats of the same note: a sung note with vibrato, or a
  note held while another instrument strikes its octave.
- From audio, the tempo can come out at half or double speed, and where the bar starts is a guess, so
  bar lines can be off. Audio always gets one tempo and 4/4 time.

## Copyright

mabiscribe does not check what you feed it. Most songs are under copyright: arranging one for your
own play may be fine where you live, but sharing the result can need the rights holder's permission.

## License

MIT, see [LICENSE](LICENSE).
