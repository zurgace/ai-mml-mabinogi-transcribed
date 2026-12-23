"""The instrument splitter (Demucs), which lets the melody follow the singer: installed from the window.

install.sh's copy keeps its own Python in a `venv` folder, with its `uv` beside it. The window adds
Demucs to that Python, with PyTorch's CPU-only build, and creates `with-demucs` beside the `venv`:
every update rebuilds the `venv`, and install.sh puts Demucs back only when that file is there.
Run as `python -m mabiscribe.splitter` to fetch Demucs' model, as install.sh does.
"""
import importlib.metadata
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import update

# Measured on 2026-12-09 with install.sh's Python 3.14, on top of a normal install: PyTorch's
# CPU-only build and Demucs' other packages download 250 MB and take 930 MB once unpacked; the
# model downloads 80 MB. PyPI's PyTorch would bring NVIDIA's libraries too, about 5 GB in all.
DOWNLOAD_MB = 330
PACKAGES_MB, MODEL_MB = 930, 80
DISK_MB = PACKAGES_MB + MODEL_MB
CPU_INDEX = "https://download.pytorch.org/whl/cpu"
MODEL = "htdemucs"  # what demucs.api.Separator() loads by default
OFFLINE = ("failed to fetch", "error sending request", "dns error", "connect", "timed out", "urlopen error")

process = None  # the install step running now, so the window can stop it when it closes


def size(mb):
    return f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb} MB"


def installed():
    """Whether Demucs and SwiftF0 can be imported now, including just after install() added them to this Python."""
    importlib.invalidate_caches()
    return all(importlib.util.find_spec(m) for m in ("demucs", "swift_f0"))


def folder():
    """install.sh's folder for this copy (holding `venv`, `uv` and `with-demucs`), or None for other copies."""
    return Path(sys.prefix).parent if update.installed_by() == "linux" else None


def use_model_folder():
    """Keep Demucs' model inside install.sh's folder, so --uninstall removes it and updates keep it.

    Demucs 4.1 looks on Hugging Face first, then on Meta's server through PyTorch, so both caches move.
    Other copies keep the usual places (~/.cache). A folder the user set already is left alone.
    """
    if folder():
        models = folder() / "models"
        os.environ.setdefault("HF_HOME", str(models / "huggingface"))
        os.environ.setdefault("TORCH_HOME", str(models / "torch"))


def fetch_model():
    use_model_folder()
    from demucs.pretrained import get_model
    get_model(MODEL)


def requirements():
    """The `separate` extra's packages, read from mabiscribe's own metadata so pyproject.toml holds the list."""
    try:
        listed = importlib.metadata.requires("mabiscribe") or []
    except importlib.metadata.PackageNotFoundError:
        listed = []
    found = [r.split(";")[0].strip() for r in listed if re.search(r"""extra\s*==\s*["']separate["']""", r)]
    return found or ["demucs>=4.1", "swift-f0==0.3.0"]


def cannot_install():
    """None when this copy can add the splitter itself; else, in plain words, what to do instead."""
    how = update.installed_by()
    if how == "linux":
        return None
    if how == "windows":
        return ("The Windows download can't follow the singer yet. It will come in a later version. "
                "Until then, mabiscribe takes the highest notes as the melody.")
    packages = " ".join(f'"{r}"' for r in requirements())
    return ("This copy of mabiscribe was installed with pip, so it can't add this part by itself. "
            "To add it, run these two commands in a terminal, with the same Python that runs mabiscribe:\n\n"
            f"pip install torch --index-url {CPU_INDEX}\n"
            f"pip install {packages}\n\n"
            "Then start mabiscribe again.")


def install(progress=lambda percent: None):
    """Install Demucs and PyTorch's CPU-only build into this copy's Python, then fetch the model.

    Only for install.sh's copy (see cannot_install). Calls progress(percent) about twice a second,
    from the calling thread; the window calls this off its own thread. Raises OSError or RuntimeError
    with what went wrong, in plain words.
    """
    root = folder()
    if root is None:
        raise RuntimeError(cannot_install())
    free = shutil.disk_usage(root).free // 10**6
    if free < DISK_MB + DOWNLOAD_MB:  # room for the download while it unpacks, too
        raise OSError(f"It needs about {size(DISK_MB + DOWNLOAD_MB)} of free space, and this computer has "
                      f"{size(free)}. Make some room, then tick the box again.")
    start = shutil.disk_usage(root).free

    def written():  # how far it has got: unpacked packages and the model fill the disk as they come in
        return min(99, max(0, (start - shutil.disk_usage(root).free) * 100 // (DISK_MB * 10**6)))

    # The same cache install.sh uses, so an update finds these packages there and doesn't download them again.
    env = {**os.environ, "UV_CACHE_DIR": str(root / "cache")}
    run([str(root / "uv" / "uv"), "pip", "install", "--python", sys.executable, "--torch-backend", "cpu",
         *requirements()], env, written, progress, "Could not download the part that follows the singer.")
    (root / "with-demucs").touch()  # from now on, updates put it back
    run([sys.executable, "-m", "mabiscribe.splitter"], env, written, progress,
        "The part that follows the singer is installed, but its model (80 MB) did not download. "
        "It downloads by itself the first time you use it.")
    progress(100)


def run(command, env, written, progress, failed):
    """Run one step, reporting progress until it ends; on failure, raise RuntimeError(failed + what to do)."""
    global process
    with tempfile.TemporaryFile("w+", errors="replace") as out:  # a file, not a pipe: a full pipe would stall it
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                   text=True)
        while process.poll() is None:
            progress(written())
            time.sleep(0.5)
        code, process = process.returncode, None
        out.seek(0)
        said = out.read().strip()
    if code < 0:  # stopped, because the window closed
        raise RuntimeError("Stopped before it was done. Tick the box to start again.")
    if code:
        offline = any(word in said.lower() for word in OFFLINE)
        then = ("Check that this computer is online, then tick the box again." if offline else
                "Tick the box to try again. If it fails again, run the install command again, then try once more.")
        details = "\n".join(said.splitlines()[-8:])
        raise RuntimeError(f"{failed} {then}\n\nDetails, for someone helping you:\n{details}")


def stop():
    """Stop an install step that is running (the window is closing). The next try starts it again."""
    if process is not None:
        process.terminate()


if __name__ == "__main__":
    fetch_model()
