"""Songs from links: getting yt-dlp and Deno, downloading with them, and the part of a song to use.

The real yt-dlp and YouTube are never used. A small local web server stands in for GitHub, and a
script that acts like yt-dlp stands in for it.
"""
import hashlib
import http.server
import io
import os
import shutil
import sys
import threading
import zipfile
from pathlib import Path

import pytest

from mabiscribe import audio, cli, link
from mabiscribe.audio import parse_time

needs_posix = pytest.mark.skipif(sys.platform == "win32", reason="the fake yt-dlp is a shell-run script")


@pytest.fixture
def github(tmp_path, monkeypatch):
    """A local web server holding yt-dlp's and Deno's release files, with their checksum files."""
    (ytdlp, _), (deno, _) = link.assets()
    root = tmp_path / "server"
    root.mkdir()
    (root / ytdlp).write_bytes(b"#!/bin/sh\necho fake yt-dlp\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(link.exe("deno"), "#!/bin/sh\necho fake deno\n")
    (root / deno).write_bytes(buf.getvalue())
    sha = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (ytdlp, deno)}
    (root / "SHA2-256SUMS").write_text(f"{'0' * 64}  yt-dlp_other\n{sha[ytdlp]}  {ytdlp}\n")
    (root / f"{deno}.sha256sum").write_text(f"{sha[deno]}  {deno}\n")

    handler = lambda *a: http.server.SimpleHTTPRequestHandler(*a, directory=str(root))  # noqa: E731
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.RequestHandlerClass.log_message = lambda *a: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    monkeypatch.setattr(link, "YT_DLP", url)
    monkeypatch.setattr(link, "DENO", url)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield root
    server.shutdown()


def test_the_first_time_it_says_what_it_will_download_and_how_big(tmp_path):
    ask = link.offer(tmp_path)
    assert "yt-dlp" in ask and "Deno" in ask and "two free programs" in ask
    assert f"about {sum(mb for _, mb in link.missing(tmp_path))} MB" in ask
    (tmp_path / link.exe("yt-dlp")).write_text("")
    assert "Deno" in link.offer(tmp_path) and "yt-dlp," not in link.offer(tmp_path)
    (tmp_path / link.exe("deno")).write_text("")
    assert link.offer(tmp_path) is None


def test_get_tools_fetches_both_checks_them_and_keeps_them(tmp_path, github):
    tools = tmp_path / "tools"
    said = []
    link.get_tools(tools, say=said.append)
    assert said == ["Downloading yt-dlp…", "Downloading Deno…"]
    assert link.tool("yt-dlp", tools) and link.tool("deno", tools) and not link.missing(tools)
    assert os.access(tools / link.exe("deno"), os.X_OK) and os.access(tools / link.exe("yt-dlp"), os.X_OK)
    assert sorted(p.name for p in tools.iterdir()) == sorted([link.exe("deno"), link.exe("yt-dlp"), "yt-dlp.checked"])
    said.clear()
    link.get_tools(tools, say=said.append)  # nothing left to fetch
    assert said == []


def test_a_damaged_download_is_thrown_away(tmp_path, github):
    (ytdlp, _), _ = link.assets()
    (github / ytdlp).write_bytes(b"something else")
    with pytest.raises(OSError, match="damaged"):
        link.get_tools(tmp_path, say=lambda _: None)
    assert not link.tool("yt-dlp", tmp_path) and not list(tmp_path.glob("*.part"))


def test_offline_it_says_so_in_plain_words(tmp_path, monkeypatch):
    monkeypatch.setattr(link, "YT_DLP", "http://no-such-host.invalid/")
    with pytest.raises(OSError, match="Could not download the programs for links") as e:
        link.get_tools(tmp_path, say=lambda _: None)
    assert "Traceback" not in str(e.value)


def test_checksums_from_either_kind_of_file():
    assert link.checksum(f"{'a' * 64}  yt-dlp\n{'b' * 64}  yt-dlp_linux\n", "yt-dlp_linux") == "b" * 64
    powershell = f"\nAlgorithm : SHA256\nHash      : {'C' * 64}\nPath      : C:\\a\\deno.zip\n"
    assert link.checksum(powershell) == "c" * 64
    with pytest.raises(ValueError):
        link.checksum("nothing here", "yt-dlp")


def test_tools_live_outside_the_python_an_update_rebuilds(monkeypatch, tmp_path):
    app = tmp_path / "mabiscribe"
    monkeypatch.setattr(link, "installed_by", lambda: "linux")
    monkeypatch.setattr(sys, "prefix", str(app / "venv"))
    assert link.tools_dir() == app / "tools"  # install.sh deletes only venv; --uninstall deletes all of it


@pytest.mark.parametrize("text, url", [
    ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
    ("  youtu.be/abc?t=4 ", "https://youtu.be/abc?t=4"),
    ("www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
])
def test_a_pasted_link_is_tidied(text, url):
    assert link.as_link(text) == url


@pytest.mark.parametrize("text", ["", "twinkle twinkle", "C:\\Music\\song.mp3", "https://"])
def test_text_that_is_not_a_link_is_refused_in_plain_words(text):
    with pytest.raises(ValueError, match="(Paste a link|isn't a link)"):
        link.as_link(text)


@pytest.mark.parametrize("said, words, retry", [
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", "private", True),
    ("ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader", "removed", True),
    ("ERROR: Unsupported URL: https://example.com/", "isn't to a video", False),
    ("ERROR: [generic] Unable to download webpage: <urlopen error [Errno -2] Name or service not known>",
     "offline", False),
    ("ERROR: [youtube] abc: Sign in to confirm your age", "adults", True),
    ("ERROR: [youtube] abc: Sign in to confirm you're not a bot", "refusing", True),
    ("ERROR: [youtube] abc: nsig extraction failed", "nsig extraction failed", True),
])
def test_failures_in_plain_words(said, words, retry):
    reason, again = link.why("WARNING: something\n" + said)
    assert words in reason and again is retry and "ERROR" not in reason


FAKE = """#!/bin/sh
# Acts like yt-dlp: -U counts updates; a download fails until it has been updated, if told to.
tools=$(dirname "$0")
if [ "$1" = "-U" ]; then echo x >> "$tools/updates"; echo "Updated yt-dlp"; exit 0; fi
echo "$@" > "$tools/args"
if [ -e "$tools/offline" ]; then echo "ERROR: Unable to download webpage: Name or service not known" >&2; exit 1; fi
if [ -e "$tools/broken" ] && [ ! -e "$tools/updates" ]; then echo "ERROR: [youtube] nsig extraction failed" >&2; exit 1; fi
if [ -e "$tools/private" ]; then echo "ERROR: [youtube] abc: Private video" >&2; exit 1; fi
for out; do :; done
while [ $# -gt 0 ]; do case "$1" in --output) shift; template=$1 ;; esac; shift; done
file=$(echo "$template" | sed 's/%(title).80B/Twinkle/; s/%(ext)s/webm/')
cp "$tools/song.webm" "$file"
echo "$file"
"""


@pytest.fixture
def fake_tools(tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "yt-dlp").write_text(FAKE)
    (tools / "deno").write_text("")
    (tools / "yt-dlp").chmod(0o755)
    (tools / "yt-dlp.checked").touch()
    (tools / "song.webm").write_bytes(b"pretend sound")
    return tools


@needs_posix
def test_get_song_downloads_into_the_songs_folder(tmp_path, fake_tools):
    said = []
    path = link.get_song("https://youtu.be/abc", tmp_path / "songs", fake_tools, say=said.append)
    assert path == tmp_path / "songs" / "Twinkle.webm" and path.read_bytes() == b"pretend sound"
    args = (fake_tools / "args").read_text()
    assert f"--js-runtimes deno:{fake_tools / 'deno'}" in args and "--no-playlist" in args
    assert args.rstrip().endswith("-- https://youtu.be/abc")
    assert said == ["Downloading the song…"] and not (fake_tools / "updates").exists()


@needs_posix
def test_a_failed_download_updates_yt_dlp_and_tries_once_more(tmp_path, fake_tools):
    (fake_tools / "broken").touch()
    said = []
    assert link.get_song("https://youtu.be/abc", tmp_path, fake_tools, say=said.append).name == "Twinkle.webm"
    assert (fake_tools / "updates").read_text() == "x\n" and "updating yt-dlp" in said[-1]


@needs_posix
def test_a_private_video_fails_after_one_more_try(tmp_path, fake_tools):
    (fake_tools / "private").touch()
    with pytest.raises(OSError, match="private"):
        link.get_song("https://youtu.be/abc", tmp_path, fake_tools, say=lambda _: None)
    assert (fake_tools / "updates").read_text() == "x\n"


@needs_posix
def test_offline_it_does_not_update_or_try_again(tmp_path, fake_tools):
    (fake_tools / "offline").touch()
    with pytest.raises(OSError, match="offline"):
        link.get_song("https://youtu.be/abc", tmp_path, fake_tools, say=lambda _: None)
    assert not (fake_tools / "updates").exists()


@needs_posix
def test_yt_dlp_checks_for_its_own_update_once_a_week(tmp_path, fake_tools):
    old = (fake_tools / "yt-dlp.checked").stat().st_mtime - link.STALE - 60
    os.utime(fake_tools / "yt-dlp.checked", (old, old))
    link.get_song("https://youtu.be/abc", tmp_path, fake_tools, say=lambda _: None)
    link.get_song("https://youtu.be/abc", tmp_path, fake_tools, say=lambda _: None)
    assert (fake_tools / "updates").read_text() == "x\n"


@needs_posix
def test_the_command_line_takes_a_link(tmp_path, fake_tools, monkeypatch):
    seen = {}
    monkeypatch.setattr(link, "tools_dir", lambda: fake_tools)
    monkeypatch.setattr(link, "songs_dir", lambda: tmp_path / "songs")
    monkeypatch.setattr(cli, "convert", lambda src, *a: seen.update(src=src, times=a[-2:]) or {
        "output_path": "x.mmi", "duration_s": 1, "chars": {"melody": 1, "chord1": 0, "chord2": 0},
        "min_rank": "F", "changes": []})
    assert cli.main(["https://youtu.be/abc", "--start", "0:45", "--end", "1:30"]) == 0
    assert seen == {"src": tmp_path / "songs" / "Twinkle.webm", "times": (45.0, 90.0)}


@pytest.mark.parametrize("text, s", [("1:30", 90), ("0:45", 45), ("90", 90), ("1:02:03", 3723),
                                     (" 2:05.5 ", 125.5), ("", None)])
def test_times_as_the_player_types_them(text, s):
    assert parse_time(text) == s


@pytest.mark.parametrize("text", ["1m30", "abc", "1:2:3:4", "-5", "1:300"])
def test_a_time_it_cannot_read_says_how_to_write_one(text):
    with pytest.raises(ValueError, match="such as 1:30"):
        parse_time(text)


def write_tone(path, secs, rate=8000):
    import numpy
    import soundfile
    t = numpy.arange(int(secs * rate)) / rate
    soundfile.write(str(path), 0.3 * numpy.sin(2 * numpy.pi * 440 * t), rate)


def test_only_the_chosen_part_of_a_recording_is_kept(tmp_path):
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("numpy")
    song = tmp_path / "song.wav"
    write_tone(song, 10)
    out = audio.readable(song, tmp_path, 2, 5.5)
    assert out != song and soundfile.info(str(out)).duration == pytest.approx(3.5, abs=0.01)
    assert soundfile.info(str(audio.readable(song, tmp_path, 7, None))).duration == pytest.approx(3, abs=0.01)
    assert audio.readable(song, tmp_path) == song  # the whole song needs no copy
    with pytest.raises(ValueError, match="only 0:10 long, so it can't start at 0:12"):
        audio.readable(song, tmp_path, 12, None)
    with pytest.raises(ValueError, match="must come after the start"):
        audio.readable(song, tmp_path, 5, 4)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_ffmpeg_cuts_the_formats_it_converts(tmp_path):
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("numpy")
    write_tone(tmp_path / "tone.wav", 10)
    song = tmp_path / "song.opus"
    os.system(f"ffmpeg -loglevel error -y -i {tmp_path / 'tone.wav'} {song}")
    out = audio.readable(song, tmp_path, 2, 5.5)
    assert soundfile.info(str(out)).duration == pytest.approx(3.5, abs=0.05)
    with pytest.raises(ValueError, match="can't start at 0:12"):
        audio.readable(song, tmp_path, 12, None)


def test_times_are_for_recordings_only(tmp_path):
    from test_mabiscribe import write_midi
    from mabiscribe import convert
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    with pytest.raises(ValueError, match="recordings and videos only"):
        convert(song, start=3)


def test_the_report_says_which_part_was_used(tmp_path, monkeypatch):
    from mabiscribe import convert
    from mabiscribe.midi import TPQN, Note
    seen = []

    def heard(path, separate, start, end):
        seen.append((start, end))
        return [Note(0, TPQN, 60, 1)], [(0, 120)], (4, 4), [{"index": 1, "name": "audio", "notes": 1, "faint": 0}]
    monkeypatch.setattr("mabiscribe.read_audio", heard)
    (tmp_path / "song.wav").write_bytes(b"")
    report = convert(tmp_path / "song.wav", start=45, end=90)
    assert seen == [(45, 90)] and report["changes"][0] == "Used only the part of the recording from 0:45 to 1:30."
    report = convert(tmp_path / "song.wav", start=45)
    assert report["changes"][0] == "Used only the part of the recording from 0:45 to the end."


def window_app(monkeypatch, tmp_path):
    pytest.importorskip("PySide6", reason="needs the gui extra")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from mabiscribe.gui import QInputDialog, Window
    # No saved rank, so the window asks for it: answer "I don't know", as test_gui.py does.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(QInputDialog, "getItem", lambda parent, title, text, items, *a: (items[0], True))
    return QApplication.instance() or QApplication([]), Window


def wait(app, window):
    import time
    deadline = time.monotonic() + 30
    while not (window.open.isEnabled() and window.get.isEnabled()) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    return window.report.toPlainText()


@needs_posix
def test_the_window_asks_first_then_downloads_and_opens_the_song(tmp_path, fake_tools, monkeypatch):
    app, Window = window_app(monkeypatch, tmp_path)
    from PySide6.QtWidgets import QMessageBox
    asked, opened = [], []
    monkeypatch.setattr(link, "tools_dir", lambda: fake_tools)
    monkeypatch.setattr(link, "songs_dir", lambda: tmp_path / "songs")
    monkeypatch.setattr("mabiscribe.gui.QMessageBox.question", lambda *a: asked.append(a[2]) or QMessageBox.No)
    (fake_tools / "deno").unlink()
    window = Window()
    monkeypatch.setattr(window, "run", opened.append)

    window.link.setText("twinkle twinkle")
    window.get.click()
    assert "isn't a link" in window.report.toPlainText() and not asked

    window.link.setText("youtu.be/abc")
    window.get.click()  # the player says No
    assert "Deno" in asked[0] and "MB" in asked[0] and "Nothing was downloaded" in window.report.toPlainText()

    (fake_tools / "deno").write_text("")
    window.get.click()  # nothing to ask now
    wait(app, window)
    assert len(asked) == 1 and opened == [tmp_path / "songs" / "Twinkle.webm"] and window.link.text() == ""

    (fake_tools / "private").touch()
    window.link.setText("youtu.be/abc")
    window.get.click()
    assert "private" in wait(app, window) and len(opened) == 1


def test_the_window_checks_the_times_before_it_starts(tmp_path, monkeypatch):
    app, Window = window_app(monkeypatch, tmp_path)
    from test_mabiscribe import write_midi
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    window.start.setText("1m30")
    window.run(song)
    assert "such as 1:30" in window.report.toPlainText() and window.open.isEnabled()
    window.start.setText("0:45")
    window.end.setText("0:30")
    window.run(tmp_path / "song.wav")
    assert window.report.toPlainText() == "The end (0:30) must come after the start (0:45)."
    window.run(song)
    assert "recordings and videos only" in window.report.toPlainText()
    window.start.clear(), window.end.clear()
    window.run(song)
    assert wait(app, window).startswith("Wrote")
