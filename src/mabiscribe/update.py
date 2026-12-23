"""Updates: find a newer release (or change) on GitHub, and install it the way this copy was installed."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from importlib import metadata
from pathlib import Path

from . import __version__

REPO = "zurgace/ai-mml-mabinogi-transcribed"
RELEASES = f"https://github.com/{REPO}/releases"


def fetch(url, to=None):
    """The bytes at url, or with `to`, saved in that file (for a download too big to hold in memory)."""
    request = urllib.request.Request(url, headers={"User-Agent": "mabiscribe"})
    with urllib.request.urlopen(request, timeout=30) as response:
        if to is None:
            return response.read()
        with open(to, "wb") as f:
            shutil.copyfileobj(response, f)


def version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text))


def installed_commit():
    """The commit this copy was built from, if it was installed as one; else None."""
    source = json.loads(metadata.distribution("mabiscribe").read_text("direct_url.json") or "{}").get("url", "")
    commit = re.search(r"/archive/([0-9a-f]{40})\.tar\.gz$", source)
    return commit and commit[1]


def newer_release(current=__version__):
    """The newest release, as GitHub's API describes it, if its version is above `current`; else None.

    Pre-releases count: every v0.x release is one. A copy installed with install.sh --dev gets the newest
    commit on main instead, in the same shape, with its title as "change".
    """
    if installed_by() == "linux" and (Path(sys.prefix).parent / "follow-main").is_file():
        newest = json.loads(fetch(f"https://api.github.com/repos/{REPO}/commits/main"))
        if newest["sha"] == installed_commit():
            return None
        return {"tag_name": newest["sha"], "html_url": newest["html_url"],
                "change": newest["commit"]["message"].splitlines()[0]}
    releases = json.loads(fetch(f"https://api.github.com/repos/{REPO}/releases?per_page=1"))
    if releases and version(releases[0]["tag_name"]) > version(current):
        return releases[0]
    return None


def installed_by():
    """'windows' for a copy the Windows installer put in, 'linux' for one install.sh put in, else None."""
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        return "windows"
    if (Path(sys.prefix).parent / "uv" / "uv").is_file():  # install.sh keeps its uv beside the venv
        return "linux"
    return None


def install(release):
    """Install a release over this copy. Raises OSError or RuntimeError, with what went wrong.

    Windows: starts the release's installer, which runs silently and then opens the window again;
    the caller must quit right away, so the installer can replace this program's files.
    Linux: runs that release's install.sh, which rebuilds this copy; the caller should then restart.
    """
    tag = release["tag_name"]
    folder = Path(tempfile.mkdtemp(prefix="mabiscribe-update-"))
    if installed_by() == "windows":
        url = next((a["browser_download_url"] for a in release["assets"] if a["name"] == "mabiscribe-setup.exe"), None)
        if not url:
            raise RuntimeError(f"release {tag} has no mabiscribe-setup.exe")
        setup = folder / "mabiscribe-setup.exe"
        fetch(url, setup)
        # /STARTAFTER=1 is our own: packaging/mabiscribe.iss opens the window again after installing.
        subprocess.Popen([str(setup), "/SILENT", "/CLOSEAPPLICATIONS", "/STARTAFTER=1"])
        return
    script = folder / "install.sh"
    script.write_bytes(fetch(f"https://raw.githubusercontent.com/{REPO}/{tag}/install.sh"))
    app = Path(sys.prefix).parent  # install.sh's $XDG_DATA_HOME/mabiscribe: update this copy, wherever it is
    env = {**os.environ, "MABISCRIBE_SOURCE": f"https://github.com/{REPO}/archive/{tag}.tar.gz",
           "XDG_DATA_HOME": str(app.parent)}
    done = subprocess.run(["sh", str(script)], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    if done.returncode:
        raise RuntimeError("\n".join(done.stdout.strip().splitlines()[-15:]))
