"""The JSON contract (mabiscribe.tool) and the adapters on it: OpenAI schema, HTTP, MCP."""
import http.client
import json
import shutil
import sys
import threading
from pathlib import Path

import pytest

from mabiscribe import convert
from mabiscribe.http_server import make_server
from mabiscribe.tool import ERROR_SCHEMA, REPORT_SCHEMA, REQUEST_SCHEMA, check, openai_tool, run

ROOT = Path(__file__).parent.parent
TWINKLE = ROOT / "examples" / "twinkle.mid"


@pytest.fixture
def song(tmp_path):
    path = tmp_path / "twinkle.mid"
    shutil.copy(TWINKLE, path)
    return path


# The shared function

def test_run_returns_the_same_report_as_convert(song, tmp_path):
    report = run({"input_path": str(song), "mode": "chords", "rank": "1", "grid": 16,
                  "output_path": None, "title": "Twinkle", "exclude_song": False})
    assert check(report, REPORT_SCHEMA) is None
    assert Path(report["output_path"]).exists()
    assert report == convert(song, mode="chords", rank="1", title="Twinkle")


def test_report_schema_covers_audio_tracks():
    report = {"output_path": "a.mmi", "mml": "MML@;", "chars": {"melody": 0, "chord1": 0, "chord2": 0},
              "min_rank": "Practice", "limits": [200, 100], "duration_s": 1.5, "tempo_bpm": 96,
              "changes": [], "tracks": [{"index": 1, "name": "vocals", "notes": 3, "faint": 2}],
              "instrument": {"number": 21, "name": "Piano"},
              "scrolls": [{"path": "a.mmi", "mml": "MML@;", "chars": {"melody": 0, "chord1": 0, "chord2": 0},
                           "bars": [1, 1], "start_s": 0.0, "end_s": 1.5}],
              "song_times": [[0, 12.5], [384, 14.0]]}
    assert check(report, REPORT_SCHEMA) is None
    assert check({**report, "song_times": [[0]]}, REPORT_SCHEMA)
    assert check({**report, "extra": 1}, REPORT_SCHEMA)


@pytest.mark.parametrize("request_, message", [
    ({"input_path": 5}, "input_path must be string, not integer"),
    ({"input_path": "a.mid", "grid": "16"}, "grid must be integer, not string"),
    ({"input_path": "a.mid", "grid": 5}, "grid must be one of 1, 2, 3"),
    ({"input_path": "a.mid", "grid": 16.0}, "grid must be integer, not number"),
    ({"input_path": "a.mid", "melody_track": True}, "melody_track must be integer or null, not boolean"),
    ({"input_path": "a.mid", "melody_track": -1}, "melody_track must be at least 0"),
    ({"input_path": "a.mid", "separate": "yes"}, "separate must be boolean, not string"),
    ({"input_path": "a.mid", "mode": "harmony"}, "mode must be one of melody, chords"),
    ({"input_path": "a.mid", "rank": "Z"}, "rank must be one of Practice, F,"),
    ({"input_path": "a.mid", "limits": [1200, 0]}, "limits[1] must be at least 1"),
    ({"input_path": "a.mid", "limits": [1, 2, 3, 4, 5, 6, 7]}, "limits must have 1 to 6 items"),
    ({"input_path": "a.mid", "limits": [1, 2, 3, 4]}, "limits are 1 to 3 positive character counts"),
    ({"input_path": "a.mid", "limits": "1200"}, "limits must be array or null, not string"),
    ({"input_path": ""}, "input_path must not be empty"),
    ({}, "request is missing input_path"),
    ({"input_path": "a.mid", "rm": "-rf"}, "request has an unknown key 'rm'"),
    (["a.mid"], "request must be object, not array"),
    (None, "request must be object, not null"),
])
def test_run_rejects_bad_requests(request_, message):
    result = run(request_)
    assert check(result, ERROR_SCHEMA) is None
    assert result["error"].startswith(message)


def test_run_turns_convert_errors_into_error_objects(song, tmp_path):
    missing = run({"input_path": str(tmp_path / "nope.mid")})
    assert check(missing, ERROR_SCHEMA) is None and "nope.mid" in missing["error"]
    both = run({"input_path": str(song), "rank": "1", "limits": [100]})
    assert both == {"error": "give rank or limits, not both"}
    broken = tmp_path / "broken.mid"
    broken.write_bytes(b"MThd\x00")
    assert check(run({"input_path": str(broken)}), ERROR_SCHEMA) is None


# OpenAI-style tool

def test_openai_tool_file_is_in_sync():
    saved = json.loads((ROOT / "openai-tool.json").read_text(encoding="utf-8"))
    assert saved == openai_tool(), (
        "openai-tool.json is stale; regenerate it with: python -c \"import json, mabiscribe.tool as t; "
        "print(json.dumps(t.openai_tool(), indent=2, ensure_ascii=False))\" > openai-tool.json")
    assert saved["function"]["parameters"] == REQUEST_SCHEMA


def test_openai_tool_call_dispatches_to_run(song):
    # The shape of a tool call in an OpenAI chat completion: arguments arrive as a JSON string.
    call = {"id": "call_1", "type": "function",
            "function": {"name": "mabiscribe_convert", "arguments": json.dumps({"input_path": str(song)})}}
    assert call["function"]["name"] == openai_tool()["function"]["name"]
    report = run(json.loads(call["function"]["arguments"]))
    assert report["mml"].startswith("MML@") and Path(report["output_path"]).exists()


# HTTP endpoint

@pytest.fixture
def server():
    httpd = make_server(port=0)  # a free port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_port
    httpd.shutdown()
    httpd.server_close()


def post(port, body, headers=None, method="POST", path="/convert"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    headers = {"Content-Type": "application/json", **(headers or {})}
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    response = conn.getresponse()
    status, data = response.status, json.loads(response.read())
    conn.close()
    return status, data, response


def test_http_converts(server, song):
    status, report, response = post(server, {"input_path": str(song), "mode": "chords"})
    assert status == 200 and check(report, REPORT_SCHEMA) is None
    assert Path(report["output_path"]).exists()
    assert "Access-Control-Allow-Origin" not in response.headers


def test_http_returns_error_objects(server, tmp_path):
    status, result, _ = post(server, {"input_path": str(tmp_path / "nope.mid")})
    assert status == 400 and check(result, ERROR_SCHEMA) is None
    status, result, _ = post(server, {"input_path": "a.mid", "grid": "x"})
    assert status == 400 and result["error"].startswith("grid must be integer")


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded",
                                          "multipart/form-data; boundary=x"])
def test_http_refuses_what_a_web_page_can_send_without_preflight(server, song, content_type):
    status, result, _ = post(server, {"input_path": str(song)}, {"Content-Type": content_type})
    assert status == 415 and "application/json" in result["error"]
    assert not song.with_suffix(".mmi").exists()


def test_http_never_approves_a_preflight(server):
    status, _, response = post(server, None, {"Origin": "http://evil.example",
                                              "Access-Control-Request-Method": "POST"}, method="OPTIONS")
    assert status == 405 and "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "localhost.evil.example", "[::1]"])
def test_http_refuses_other_hosts(server, song, host):
    status, result, _ = post(server, {"input_path": str(song)}, {"Host": host})
    assert status == 403 and "Host" in result["error"]
    assert not song.with_suffix(".mmi").exists()


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1:8765", "LOCALHOST:1"])
def test_http_accepts_local_hosts(server, song, host):
    status, _, _ = post(server, {"input_path": str(song)}, {"Host": host})
    assert status == 200


def test_http_rejects_bad_json(server):
    conn = http.client.HTTPConnection("127.0.0.1", server, timeout=30)
    conn.request("POST", "/convert", body=b"{not json", headers={"Content-Type": "application/json"})
    response = conn.getresponse()
    assert response.status == 400 and "not JSON" in json.loads(response.read())["error"]


# MCP server

def test_mcp_tool_call_over_stdio(song, tmp_path):
    pytest.importorskip("mcp", reason="the mcp extra is not installed")
    import anyio
    from mcp import Client, StdioServerParameters

    params = StdioServerParameters(command=sys.executable, args=["-m", "mabiscribe.mcp_server"])

    async def session():
        async with Client(params) as client:
            tools = (await client.list_tools()).tools
            ok = await client.call_tool("mabiscribe_convert", {"input_path": str(song), "mode": "chords"})
            bad = await client.call_tool("mabiscribe_convert", {"input_path": str(tmp_path / "nope.mid")})
            unknown = await client.call_tool("mabiscribe_convert", {"input_path": str(song), "x": 1})
            return tools, ok, bad, unknown

    tools, ok, bad, unknown = anyio.run(session)
    assert [t.name for t in tools] == ["mabiscribe_convert"]
    assert tools[0].input_schema == REQUEST_SCHEMA
    assert not ok.is_error
    report = json.loads(ok.content[0].text)
    assert report == ok.structured_content == convert(song, mode="chords")
    assert bad.is_error and "nope.mid" in json.loads(bad.content[0].text)["error"]
    assert unknown.is_error and "unknown key 'x'" in json.loads(unknown.content[0].text)["error"]
