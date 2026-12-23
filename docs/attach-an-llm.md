# Attach an LLM to mabiscribe

mabiscribe has no LLM in it and calls none. It offers one tool, `mabiscribe_convert`, and whatever
LLM you use calls it: Claude, ChatGPT, or a model running on your own computer. Everything runs on
your computer, with no API keys of mabiscribe's own.

Pick the way in by where your LLM runs:

| Your LLM runs in | Attach it with |
|---|---|
| An app that speaks MCP: Claude Desktop, Claude Code, opencode and many others | [The MCP server](#mcp-server), `mabiscribe-mcp` |
| Your own code, against any OpenAI-compatible API: OpenAI, llama.cpp, Ollama, LM Studio, vLLM | [The OpenAI-style tool](#openai-style-function-calling), `openai-tool.json` |
| Anything else that can send JSON: a script, an automation tool | [The HTTP endpoint](#local-http-endpoint), `mabiscribe-http` |

To use a local model from an app, use an app that speaks MCP and lets you choose the model, such as
opencode ([below](#opencode)). The model has to support tool calling.

## Install

- **Linux, one-command install** (see the [README](../README.md#install)): it includes everything here.
  The commands are `~/.local/bin/mabiscribe-mcp` and `~/.local/bin/mabiscribe-http`.
- **From source:** `pip install ".[mcp]"` adds the MCP server, which needs Python 3.10 or newer.
  `mabiscribe-http` and the OpenAI-style tool need nothing extra.
- **Windows installer:** it has the app and the `mabiscribe` command only. To attach an LLM on
  Windows, install from source.

## The tool

Every way in takes the same JSON request and gives back the same report, or `{"error": "..."}`.
`REQUEST_SCHEMA` and `REPORT_SCHEMA` in [`src/mabiscribe/tool.py`](../src/mabiscribe/tool.py) describe
both, and `mabiscribe.tool.run(request)` checks a request and converts. All three ways in go through it.

A request names the input file and, if you like, any of the
[command-line options](../README.md#use):

```json
{"input_path": "/home/me/music/song.mid", "mode": "chords", "rank": "5"}
```

The keys are `input_path`, `output_path`, `mode` (`melody`, `chords`, or `six` for a game that takes six
parts: the report's `mml_six` is then the text with all six), `rank`, `limits` (a list such as `[1200, 800, 500]`),
`grid`, `melody_track`, `title`, `exclude_song`, `separate` and `instrument` (the game
instrument's number, such as 21 for Piano). Unknown keys and wrong types are
refused with an error that says what is wrong, so a model can correct its call.

The report is what `mabiscribe song.mid --json` prints: the written file (`output_path`), the
`MML@...;` text for the game's clipboard (`mml`), each part's characters (`chars`), the lowest rank
it fits (`min_rank`), and everything changed or left out (`changes`).

Give absolute paths. A relative path is read from the folder the server was started in, which is
the client's choice, not yours.

## MCP server

`mabiscribe-mcp` talks MCP over stdio and has one tool, `mabiscribe_convert`. An MCP client starts
it by itself: you give the client the command's full path, with no arguments. On Linux after the
one-command install that is `/home/<you>/.local/bin/mabiscribe-mcp`; from source, run
`which mabiscribe-mcp` (Windows: `where mabiscribe-mcp`) with the virtual environment active.

### Claude Code

```sh
claude mcp add mabiscribe -- "$HOME/.local/bin/mabiscribe-mcp"
```

### Claude Desktop

In `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mabiscribe": {"command": "/home/me/.local/bin/mabiscribe-mcp"}
  }
}
```

### opencode

opencode runs any model you set up in it, including one on your own computer. Add this to
`~/.config/opencode/opencode.json`, or to an `opencode.json` in a project:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "mabiscribe": {"type": "local", "command": ["/home/me/.local/bin/mabiscribe-mcp"]}
  }
}
```

Then `opencode mcp list`, run in that project's folder if you used a project's file, should show
`mabiscribe  connected`.

### Other MCP clients

Most take the same two things: a name, and the command to start over stdio. If yours asks for a
transport, it is stdio.

## OpenAI-style function calling

[`openai-tool.json`](../openai-tool.json) is the function definition, built from the same schema; from
Python it is `mabiscribe.tool.openai_tool()`. Pass it as a tool, and hand each call's arguments to
`run`. With the `openai` package, which works with any OpenAI-compatible server:

```python
import json
from openai import OpenAI
from mabiscribe.tool import openai_tool, run

# A local server: OpenAI(base_url="http://127.0.0.1:8080/v1", api_key="none")
client = OpenAI()
messages = [{"role": "user", "content": "Make /home/me/music/song.mid fit rank 5, with chords."}]
while True:
    message = client.chat.completions.create(model="...", messages=messages,
                                             tools=[openai_tool()]).choices[0].message
    messages.append(message)
    if not message.tool_calls:
        break
    for call in message.tool_calls:
        result = run(json.loads(call.function.arguments))  # the report, or {"error": "..."}
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
print(message.content)
```

[`tests/test_live_llm.py`](../tests/test_live_llm.py) does the same with only the standard library.

## Local HTTP endpoint

```sh
mabiscribe-http                  # serves http://127.0.0.1:8765/convert; --port to change it
curl -X POST http://127.0.0.1:8765/convert -H "Content-Type: application/json" \
     -d '{"input_path": "/home/me/music/song.mid", "mode": "chords"}'
```

It answers 200 with the report, or 400 with `{"error": "..."}`. It needs only the standard library.
Since it reads and writes your files, web pages must not be able to use it: it listens on
127.0.0.1 only, accepts only `Content-Type: application/json` (so a browser must ask first, and it
always says no), and refuses any `Host` but `localhost` or `127.0.0.1`.

## Check that it works

From an MCP client, ask: "Use mabiscribe to turn /full/path/to/examples/twinkle.mid into MML with
chords." It should call `mabiscribe_convert` once, write `twinkle.mmi` next to the MIDI file, and
show you the `MML@` text.

For a model behind an OpenAI-compatible API, run the live test from a source checkout. It asks the
model for chords at rank 5, and passes when the model calls the tool with those options and the file
is written:

```sh
MABISCRIBE_LLM_URL=http://127.0.0.1:11434/v1 MABISCRIBE_LLM_MODEL=qwen3 pytest tests/test_live_llm.py
```

`MABISCRIBE_LLM_MODEL` defaults to the server's first model, and `MABISCRIBE_LLM_KEY` is sent as the
API key if you set it. Without `MABISCRIBE_LLM_URL` the test is skipped.

## Good to know

- The tool converts only. Checking, playing and exporting a score are command-line only
  (`mabiscribe check`, `play`, `export`): an agent with a shell can run those itself.
- Audio input can take minutes, more with `separate`. If your client gives up on slow tool calls,
  raise its timeout.
- When a call fails, the error says why, such as a missing file or limits too small for the first
  bar. Models read it and try again or tell you.

## Tested

On 2026-12-09, on Arch Linux, with mabiscribe from `main` (cd2151d) through the one-command install:

| Way in | Model | Client | Result |
|---|---|---|---|
| MCP | Claude Haiku 5.5 | Claude Code 2.1.340 (`claude -p`) | Chords with limits 200,100,100: one call, `.mmi` written, 6 s |
| MCP | Qwen3.8-Flash-Next, on a local OpenAI-compatible server | opencode 2.5.0 | Melody to `.mne`: one call, `.mne` written, 1.5 min |
| OpenAI-style | The same Qwen | `tests/test_live_llm.py`, and the loop above | Chords at rank 5 on the first call. A missing file: it read the error, tried two other paths, then stopped |
| HTTP | none | curl | 200 with the report; 400 with the error for limits too small |
