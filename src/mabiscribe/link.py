"""Songs from a link, such as a YouTube video: downloaded with yt-dlp, which uses Deno for YouTube.

Neither program ships with mabiscribe. The first time a link is pasted, get_tools() fetches their
official builds from GitHub into tools_dir(), in mabiscribe's own folder but outside its Python
(`venv`), which every update rebuilds. yt-dlp then keeps itself up to date (`yt-dlp -U`), apart
from mabiscribe's releases, since YouTube breaks it every few weeks.
"""
import hashlib
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from .update import fetch, installed_by

YT_DLP = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
DENO = "https://github.com/denoland/deno/releases/latest/download/"
STALE = 7 * 24 * 3600  # check for a newer yt-dlp before a download when the last check is this old (s)


def tools_dir():
    """Where yt-dlp and Deno live: beside the Python install.sh made, so an update keeps them and
    install.sh --uninstall removes them; else in the user's own data folder."""
    if installed_by() == "linux":
        return Path(sys.prefix).parent / "tools"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "mabiscribe" / "tools"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "mabiscribe" / "tools"


def assets():
    """The release files for this computer: (yt-dlp's, Deno's zip), and about how many MB each is."""
    arm = platform.machine().lower() in ("aarch64", "arm64")
    if sys.platform == "win32":
        return ("yt-dlp.exe", 24), ("deno-x86_64-pc-windows-msvc.zip", 45)
    if arm:
        return ("yt-dlp_linux_aarch64", 40), ("deno-aarch64-unknown-linux-gnu.zip", 42)
    return ("yt-dlp_linux", 41), ("deno-x86_64-unknown-linux-gnu.zip", 43)


def exe(name):
    return name + ".exe" if sys.platform == "win32" else name


def tool(name, folder=None):
    """The path of yt-dlp or deno in the tools folder, or None when it isn't there yet."""
    path = Path(folder or tools_dir()) / exe(name)
    return path if path.is_file() else None


def missing(folder=None):
    """The tools still to download, as [(name, about this many MB)]."""
    (_, ytdlp_mb), (_, deno_mb) = assets()
    return [(n, mb) for n, mb in (("yt-dlp", ytdlp_mb), ("Deno", deno_mb)) if not tool(n.lower(), folder)]


def offer(folder=None):
    """What the window asks before the first download, or None when both tools are there."""
    need = missing(folder)
    if not need:
        return None
    total = sum(mb for _, mb in need)
    what = {"yt-dlp": "yt-dlp, which downloads the video's sound",
            "Deno": "Deno, which yt-dlp needs to read YouTube's pages"}
    names = " and ".join(what[n] for n, _ in need)
    return (f"To get a song from a link, mabiscribe needs {'two free programs' if len(need) > 1 else 'a free program'}"
            f" that don't come with it: {names}.\n\n"
            f"That is a download of about {total} MB, only this once. They go into mabiscribe's own folder and "
            f"stay there when mabiscribe updates.\n\nDownload {'them' if len(need) > 1 else 'it'} now?")


def checksum(text, name=None):
    """The SHA-256 in a checksum file: the line for `name` in yt-dlp's SHA2-256SUMS, or the only hash in
    one of Deno's .sha256sum files (on Windows those are PowerShell's "Hash : ..." output)."""
    for line in text.splitlines():
        found = re.search(r"\b[0-9a-fA-F]{64}\b", line)
        if found and (name is None or line.split()[-1].lstrip("*") == name):
            return found.group().lower()
    raise ValueError(f"no checksum for {name or 'the download'}")


def download(url, to, want):
    """Save url at `to`, and check that its SHA-256 is `want`."""
    fetch(url, to)
    got = hashlib.sha256(Path(to).read_bytes()).hexdigest()
    if got != want:
        Path(to).unlink()
        raise OSError("the download came out damaged. Try again")


def get_tools(folder=None, say=print):
    """Download the official yt-dlp and Deno into the tools folder, each checked against its release's
    checksum. Only the missing ones are fetched. `say` is told what is happening."""
    folder = Path(folder or tools_dir())
    folder.mkdir(parents=True, exist_ok=True)
    (ytdlp, _), (deno, _) = assets()
    try:
        if not tool("yt-dlp", folder):
            say("Downloading yt-dlp…")
            sums = fetch(YT_DLP + "SHA2-256SUMS").decode("utf-8", "replace")
            part = folder / (exe("yt-dlp") + ".part")
            download(YT_DLP + ytdlp, part, checksum(sums, ytdlp))
            part.chmod(part.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            part.replace(folder / exe("yt-dlp"))
            (folder / "yt-dlp.checked").touch()
        if not tool("deno", folder):
            say("Downloading Deno…")
            want = checksum(fetch(DENO + deno + ".sha256sum").decode("utf-8", "replace"))
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                archive = Path(tmp, deno)
                download(DENO + deno, archive, want)
                with zipfile.ZipFile(archive) as z:
                    z.extract(exe("deno"), tmp)
                unpacked = Path(tmp, exe("deno"))
                unpacked.chmod(unpacked.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                unpacked.replace(folder / exe("deno"))
    except OSError as e:  # urllib's errors are OSErrors too
        raise OSError(f"Could not download the programs for links: {plain_network(e)}") from e
    except (ValueError, KeyError, zipfile.BadZipFile) as e:
        raise OSError(f"Could not download the programs for links: GitHub sent something unexpected ({e}). "
                      "Try again later.") from e


def plain_network(e):
    text = str(e)
    if any(s in text for s in ("Name or service not known", "getaddrinfo", "Temporary failure", "timed out",
                               "Network is unreachable", "No address", "nodename nor servname")):
        return "this computer seems to be offline. Check that it's connected to the internet, then try again."
    return f"{text}. Check the internet connection, then try again."


def as_link(text):
    """The link in what the player pasted, with https:// added when it was left off; else ValueError."""
    text = text.strip()
    if not text:
        raise ValueError("Paste a link first: copy the video's address from your browser's address bar "
                         "(it starts with https://), then paste it into the box.")
    if re.match(r"(?i)^(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/", text):
        text = "https://" + text
    if not re.match(r"(?i)^https?://[^\s/]+\.[^\s/]+", text) or re.search(r"\s", text):
        raise ValueError("That isn't a link to a video. Copy the video's address from your browser's address "
                         "bar (it starts with https://), then paste it into the box.")
    return text


def songs_dir():
    """Where downloaded songs go, with the scores made from them: a mabiscribe folder in Music."""
    music = Path.home() / "Music"
    return (music if music.is_dir() else Path.home()) / "mabiscribe"


def run(args, folder):
    env = {**os.environ, "PATH": str(folder) + os.pathsep + os.environ.get("PATH", "")}
    return subprocess.run(args, capture_output=True, text=True, errors="replace", env=env,
                          stdin=subprocess.DEVNULL, timeout=3600)


def update_ytdlp(folder=None):
    """yt-dlp -U: yt-dlp replaces itself with its newest release. Returns what it said."""
    folder = Path(folder or tools_dir())
    done = run([str(folder / exe("yt-dlp")), "-U"], folder)
    (folder / "yt-dlp.checked").touch()
    return (done.stdout + done.stderr).strip()


def stale(folder):
    try:
        return time.time() - (Path(folder) / "yt-dlp.checked").stat().st_mtime > STALE
    except OSError:
        return True


def get_song(link, out=None, folder=None, say=print):
    """Download the sound of the video at `link` into `out` (songs_dir()), with yt-dlp, and return its
    path. The file is named after the video's title. Raises OSError or ValueError in plain words.

    yt-dlp checks for its own update when it hasn't for a week, and when a download fails it
    updates and tries once more, unless the computer is offline or the link isn't a video.
    """
    folder = Path(folder or tools_dir())
    if not tool("yt-dlp", folder) or not tool("deno", folder):
        raise FileNotFoundError("the programs for links are not downloaded yet")
    out = Path(out or songs_dir())
    out.mkdir(parents=True, exist_ok=True)
    if stale(folder):
        say("Checking for a newer yt-dlp…")
        update_ytdlp(folder)
    args = [str(folder / exe("yt-dlp")), "--js-runtimes", f"deno:{folder / exe('deno')}",
            "--format", "bestaudio/best", "--no-playlist", "--playlist-items", "1", "--no-mtime",
            "--no-simulate", "--print", "after_move:filepath", "--windows-filenames", "--no-part",
            "--output", str(out / "%(title).80B.%(ext)s"), "--", link]
    say("Downloading the song…")
    done = run(args, folder)
    if done.returncode:
        reason, retry = why(done.stderr)
        if retry:
            say("The download failed, so mabiscribe is updating yt-dlp and trying once more…")
            update_ytdlp(folder)
            done = run(args, folder)
            if done.returncode:
                reason, _ = why(done.stderr)
        if done.returncode:
            raise OSError(reason)
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    path = Path(lines[-1].strip()) if lines else None
    if not path or not path.is_file():
        raise OSError("yt-dlp said it finished but left no song. Try again, or try another link.")
    return path


def why(said):
    """yt-dlp's error, in plain words, and whether an update of yt-dlp might fix it."""
    s = said.lower()
    last = next((line for line in reversed(said.splitlines()) if "ERROR" in line), said.strip()[-300:])
    if any(k in s for k in ("unsupported url", "is not a valid url", "incomplete youtube id")):
        return ("That link isn't to a video mabiscribe can download. Open the video in your browser, then "
                "copy the address from the address bar.", False)
    if any(k in s for k in ("getaddrinfo", "name or service not known", "temporary failure in name resolution",
                            "network is unreachable", "no route to host", "nodename nor servname",
                            "failed to resolve", "connection refused", "timed out")):
        return ("Could not reach the website: this computer seems to be offline. Check that it's connected to "
                "the internet, then try again.", False)
    if "private video" in s:
        return ("That video is private: only the people its owner chose can watch it. Try another video "
                "of the song.", True)
    if "confirm your age" in s or "age-restricted" in s or "inappropriate for some users" in s:
        return ("That video is only for signed-in adults, so mabiscribe can't download it. Try another video "
                "of the song.", True)
    if "members-only" in s or "join this channel" in s:
        return "That video is only for the channel's paying members. Try another video of the song.", True
    if "not a bot" in s or "http error 429" in s:
        return ("YouTube is refusing downloads from this computer for now. Wait an hour or so, then try "
                "again.", True)
    if any(k in s for k in ("video unavailable", "has been removed", "no longer available", "account associated",
                            "has been terminated", "not available in your country", "does not exist",
                            "http error 404")):
        return ("That video can't be watched any more: it was removed, or it isn't available where you live. "
                "Try another video of the song.", True)
    if "live event" in s or "is live" in s or "premieres in" in s:
        return "That video is a live stream that hasn't ended. Try it again once it has finished.", True
    return (f"The download failed. Try again later, or try another video of the song. yt-dlp said: "
            f"{last.replace('ERROR:', '').strip()}", True)
