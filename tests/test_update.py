"""Updates: which release is newer, and installing one the way the copy was installed. No network."""
import json
import re
import sys
from pathlib import Path

import pytest

from mabiscribe import __version__, update

RELEASE = {"tag_name": "v0.0.2", "html_url": "https://example.invalid/v0.0.2",
           "assets": [{"name": "mabiscribe-setup.exe", "browser_download_url": "https://example.invalid/setup.exe"}]}


def test_the_version_matches_pyproject():
    pyproject = (Path(__file__).parent.parent / "pyproject.toml").read_text()
    assert re.search(r'^version = "(.+)"', pyproject, re.M).group(1) == __version__


def test_newer_release(monkeypatch):
    monkeypatch.setattr(update, "fetch", lambda url: json.dumps([RELEASE]).encode())
    assert update.newer_release("0.0.1") == RELEASE
    assert update.newer_release("0.0.2") is None
    assert update.newer_release("0.0.10") is None  # numbers, not text: 10 is above 2
    monkeypatch.setattr(update, "fetch", lambda url: b"[]")  # no releases yet
    assert update.newer_release("0.0.1") is None


def test_a_dev_copy_follows_main(tmp_path, monkeypatch):
    app = tmp_path / "mabiscribe"
    (app / "uv").mkdir(parents=True)
    (app / "uv" / "uv").touch()
    monkeypatch.setattr(sys, "prefix", str(app / "venv"))
    main = {"sha": "b" * 40, "html_url": "https://example.invalid/b", "commit": {"message": "Fix a note\n\nMore."}}
    monkeypatch.setattr(update, "fetch", lambda url: json.dumps(main if url.endswith("/commits/main") else []).encode())
    source = {}
    monkeypatch.setattr(update.metadata, "distribution", lambda name: type(
        "Installed", (), {"read_text": lambda self, file: json.dumps(source) if source else None})())
    assert update.newer_release() is None  # not a dev copy: only releases count
    (app / "follow-main").touch()
    newest = {"tag_name": "b" * 40, "html_url": "https://example.invalid/b", "change": "Fix a note"}
    assert update.newer_release() == newest  # installed some other way, so its commit is unknown
    source["url"] = f"https://github.com/x/y/archive/{'a' * 40}.tar.gz"
    assert update.newer_release() == newest
    source["url"] = f"https://github.com/x/y/archive/{'b' * 40}.tar.gz"
    assert update.newer_release() is None


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh and its sh are Linux's")
def test_linux_runs_that_releases_install_sh_on_this_copy(tmp_path, monkeypatch):
    app = tmp_path / "share" / "mabiscribe"
    (app / "uv").mkdir(parents=True)
    (app / "uv" / "uv").touch()
    monkeypatch.setattr(sys, "prefix", str(app / "venv"))
    assert update.installed_by() == "linux"
    got = []
    script = f'echo "$MABISCRIBE_SOURCE $XDG_DATA_HOME" > {tmp_path / "ran"}'
    monkeypatch.setattr(update, "fetch", lambda url: got.append(url) or script.encode())
    update.install(RELEASE)
    assert got == ["https://raw.githubusercontent.com/zurgace/ai-mml-mabinogi-transcribed/v0.0.2/install.sh"]
    assert (tmp_path / "ran").read_text().split() == [
        "https://github.com/zurgace/ai-mml-mabinogi-transcribed/archive/v0.0.2.tar.gz", str(tmp_path / "share")]

    monkeypatch.setattr(update, "fetch", lambda url: b"echo it broke; exit 3")
    with pytest.raises(RuntimeError, match="it broke"):
        update.install(RELEASE)


def test_windows_starts_the_installer_silently(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert update.installed_by() == "windows"
    saved, started = [], []
    monkeypatch.setattr(update, "fetch", lambda url, to: saved.append(url) or Path(to).write_bytes(b"exe"))
    monkeypatch.setattr(update.subprocess, "Popen", started.append)
    update.install(RELEASE)
    assert saved == ["https://example.invalid/setup.exe"]
    assert started[0][1:] == ["/SILENT", "/CLOSEAPPLICATIONS", "/STARTAFTER=1"]
    assert Path(started[0][0]).read_bytes() == b"exe"
    with pytest.raises(RuntimeError, match="no mabiscribe-setup.exe"):
        update.install({**RELEASE, "assets": []})


def test_a_source_copy_is_neither(monkeypatch):
    monkeypatch.setattr(sys, "prefix", "/nowhere/venv")
    assert update.installed_by() is None
