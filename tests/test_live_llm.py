"""A real LLM drives mabiscribe through the OpenAI-style tool. Skipped unless you point it at one.

Any OpenAI-compatible chat server works: llama.cpp's llama-server, Ollama, LM Studio, vLLM, OpenAI.
    MABISCRIBE_LLM_URL=http://127.0.0.1:11434/v1 MABISCRIBE_LLM_MODEL=qwen3 pytest tests/test_live_llm.py
MABISCRIBE_LLM_MODEL defaults to the server's first model; MABISCRIBE_LLM_KEY, if set, is sent as the
API key. It checks that the model calls the tool with the options it was asked for and that the file
is written. What the model says afterwards is not checked: that differs from model to model.
"""
import json
import os
import shutil
import urllib.request
from pathlib import Path

import pytest

from mabiscribe.tool import NAME, REPORT_SCHEMA, check, openai_tool, run

URL = os.environ.get("MABISCRIBE_LLM_URL", "").rstrip("/")
KEY = os.environ.get("MABISCRIBE_LLM_KEY")
pytestmark = pytest.mark.skipif(not URL, reason="set MABISCRIBE_LLM_URL to an OpenAI-compatible /v1 URL")


def api(path, body=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {KEY}"} if KEY else {})}
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(URL + path, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=600) as response:  # a local model can be slow
        return json.load(response)


def ask(prompt, turns=4):
    """Chat until the model stops calling tools. Returns each (arguments, result) it got."""
    model = os.environ.get("MABISCRIBE_LLM_MODEL") or api("/models")["data"][0]["id"]
    messages, calls = [{"role": "user", "content": prompt}], []
    for _ in range(turns):
        message = api("/chat/completions", {"model": model, "messages": messages,
                                             "tools": [openai_tool()]})["choices"][0]["message"]
        # Send back only the standard fields: some servers refuse others, such as reasoning_content.
        messages.append({k: message[k] for k in ("role", "content", "tool_calls") if message.get(k)})
        if not message.get("tool_calls"):
            break
        for call in message["tool_calls"]:
            try:
                arguments = json.loads(call["function"]["arguments"])
            except ValueError as e:
                arguments, result = None, {"error": f"the arguments are not JSON: {e}"}
            else:
                result = run(arguments) if call["function"]["name"] == NAME else {"error": "no such tool"}
            calls.append((arguments, result))
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
    return calls


def test_llm_converts_with_the_options_asked_for(tmp_path):
    song = tmp_path / "twinkle.mid"
    shutil.copy(Path(__file__).parent.parent / "examples" / "twinkle.mid", song)
    calls = ask(f"Turn {song} into Mabinogi MML with chords, cut to fit Composing rank 5. "
                f"Which rank does it fit?")
    done = [(a, r) for a, r in calls if "error" not in r]
    assert done, f"no call succeeded: {calls}"
    arguments, report = done[-1]
    assert arguments.get("mode") == "chords" and arguments.get("rank") == "5", arguments
    assert check(report, REPORT_SCHEMA) is None and Path(report["output_path"]).exists()
