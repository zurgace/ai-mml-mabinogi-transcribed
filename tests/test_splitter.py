"""Installing the splitter (Demucs) into install.sh's copy, with a stand-in uv and Python. No network."""
import os
import sys
from collections import namedtuple
from pathlib import Path

import pytest

from mabiscribe import splitter, update

linux_only = pytest.mark.skipif(sys.platform == "win32", reason="install.sh's copy is Linux's")
Usage = namedtuple("Usage", "total used free")


def fake_copy(tmp_path, monkeypatch, uv='echo "$@" > "$(dirname "$0")/../uv-args"; echo "$UV_CACHE_DIR" >> '
                                       '"$(dirname "$0")/../uv-args"'):
    """An install.sh folder whose uv and Python are small shell scripts that write what they were asked."""
    app = tmp_path / "mabiscribe"
    (app / "uv").mkdir(parents=True)
    (app / "venv" / "bin").mkdir(parents=True)
    for path, script in ((app / "uv" / "uv", uv),
                         (app / "venv" / "bin" / "python", 'echo "$@" > "$(dirname "$0")/../../python-args"')):
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)
    monkeypatch.setattr(sys, "prefix", str(app / "venv"))
    monkeypatch.setattr(sys, "executable", str(app / "venv" / "bin" / "python"))
    return app


def test_the_packages_come_from_pyprojects_separate_extra():
    assert any(r.startswith("demucs") for r in splitter.requirements())
    assert any(r.startswith("swift-f0") for r in splitter.requirements())


def test_a_copy_with_demucs_but_not_swiftf0_is_offered_the_rest(monkeypatch):
    monkeypatch.setattr(splitter.importlib.util, "find_spec", lambda name: name == "demucs" or None)
    assert not splitter.installed()


@linux_only
def test_install_adds_demucs_with_the_cpu_build_then_the_model(tmp_path, monkeypatch):
    app = fake_copy(tmp_path, monkeypatch)
    assert update.installed_by() == "linux" and splitter.cannot_install() is None
    seen = []
    splitter.install(seen.append)
    args, cache = (app / "uv-args").read_text().splitlines()
    assert args.split()[:6] == ["pip", "install", "--python", sys.executable, "--torch-backend", "cpu"]
    assert any(a.startswith("demucs") for a in args.split()[6:])
    assert cache == str(app / "cache")  # install.sh's cache, so updates don't download it again
    assert (app / "with-demucs").exists()  # so updates put it back
    assert (app / "python-args").read_text().split() == ["-m", "mabiscribe.splitter"]
    assert seen[-1] == 100


@linux_only
def test_a_failed_download_says_what_to_do_and_leaves_updates_alone(tmp_path, monkeypatch):
    app = fake_copy(tmp_path, monkeypatch, uv="echo 'error: Failed to fetch: https://example.invalid'; exit 2")
    with pytest.raises(RuntimeError, match="Check that this computer is online, then tick the box again") as e:
        splitter.install()
    assert "Failed to fetch" in str(e.value)  # the details, for someone helping
    assert not (app / "with-demucs").exists()

    monkeypatch.setattr(splitter.shutil, "disk_usage", lambda path: Usage(10**12, 0, 500 * 10**6))
    with pytest.raises(OSError, match="this computer has 500 MB. Make some room"):
        splitter.install()


@linux_only
def test_the_model_stays_in_install_shs_folder(tmp_path, monkeypatch):
    app = fake_copy(tmp_path, monkeypatch)
    for name in ("TORCH_HOME", "HF_HOME"):
        monkeypatch.delenv(name, raising=False)
    splitter.use_model_folder()
    assert os.environ["TORCH_HOME"] == str(app / "models" / "torch")
    assert os.environ["HF_HOME"] == str(app / "models" / "huggingface")


def test_other_copies_say_what_to_run_instead(monkeypatch):
    monkeypatch.setattr(sys, "prefix", "/nowhere/venv")
    said = splitter.cannot_install()
    assert f"pip install torch --index-url {splitter.CPU_INDEX}" in said and '"demucs' in said
    with pytest.raises(RuntimeError, match="installed with pip"):
        splitter.install()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert "Windows download can't follow the singer yet" in splitter.cannot_install()


def test_install_sh_uses_the_cpu_build_and_fetches_the_model():
    script = (Path(__file__).parent.parent / "install.sh").read_text()
    assert "--torch-backend cpu" in script and '"$PY" -m mabiscribe.splitter' in script
