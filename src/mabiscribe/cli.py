"""Command line: mabiscribe song.mid [options], or mabiscribe check song.mmi"""
import argparse
import json
import re
import sys
from pathlib import Path

from . import convert
from .mml import lowest_rank
from .read import PART_NAMES, read_mml


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["check"]:
        return check(argv[1:])
    p = argparse.ArgumentParser(
        prog="mabiscribe",
        description="Turn a MIDI or audio file into Mabinogi MML, saved as a MabiIcco (.mmi) score.")
    p.add_argument("input", help="MIDI file (.mid) or audio file (.wav, .mp3, .flac, .ogg)")
    p.add_argument("-o", "--output", help="where to write the .mmi file (default: next to the input); "
                                          "a name ending in .mne writes a Musical Nexus Editor file")
    p.add_argument("--mode", choices=("melody", "chords"), default="melody",
                   help="melody only (default), or melody plus two chord parts (inner voice and bass)")
    fit = p.add_mutually_exclusive_group()
    fit.add_argument("--rank", help="cut the song to fit this Composing rank's limits (Practice, F..A, 9..1)")
    fit.add_argument("--limits", help="cut the song to fit these character limits: MELODY,CHORD1,CHORD2")
    p.add_argument("--exclude-song", action="store_true",
                   help="for a score without the song part: each part gets a third of the melody limit more")
    p.add_argument("--separate", action="store_true",
                   help="audio only: split the stems with Demucs first; a singer gets the melody")
    p.add_argument("--grid", type=int, default=16, help="snap notes to 1/N notes (default 16; 48 keeps triplets)")
    p.add_argument("--melody-track", type=int, help="take the melody from this MIDI track, or with --separate "
                                                    "this stem: 1 vocals, 2 other, 3 bass (listed by --json)")
    p.add_argument("--title", help="song title to store in the file (default: the file name)")
    p.add_argument("--json", action="store_true", help="print the report as JSON, including the MML@ text")
    a = p.parse_args(argv)
    try:
        limits = a.limits.split(",") if a.limits else None
        report = convert(a.input, a.output, a.mode, a.rank, limits, a.grid, a.melody_track, a.title,
                         a.exclude_song, a.separate)
    except (OSError, EOFError, ValueError, ImportError) as e:  # mido raises the first three for bad MIDI
        if a.json:
            print(json.dumps({"error": str(e)}))
            return 1
        print(f"mabiscribe: error: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    c = report["chars"]
    rank = f", fits rank {report['min_rank']}" if report["min_rank"] else ", over rank 1 limits"
    print(f"Wrote {report['output_path']} ({report['duration_s']} s)")
    print(f"Characters: melody {c['melody']}, chord 1 {c['chord1']}, chord 2 {c['chord2']}{rank}")
    for line in report["changes"]:
        print(f"- {line}")
    return 0



def check(argv):
    p = argparse.ArgumentParser(
        prog="mabiscribe check",
        description="Read the MML in a file (.mmi, .mne, or any text holding MML@...;) and list its problems, "
                    "each part's characters and the lowest rank it fits. Exits with 1 if it finds problems.")
    p.add_argument("file")
    p.add_argument("--exclude-song", action="store_true",
                   help="for a score without the song part: each part gets a third of the melody limit more")
    a = p.parse_args(argv)
    try:
        text = Path(a.file).read_text(encoding="utf-8", errors="replace")  # the MML itself is plain ASCII
    except OSError as e:
        print(f"mabiscribe check: error: {e}", file=sys.stderr)
        return 1
    blocks = re.findall(r"MML@[^;]*;?", text, re.I)
    if not blocks:
        print(f"mabiscribe check: error: no MML@ text in {a.file}", file=sys.stderr)
        return 1
    found = False
    for i, block in enumerate(blocks, 1):
        mml = read_mml(block)
        chars = [len("".join(t.split())) for t in mml.texts[:3]] + [0] * (3 - len(mml.texts))  # .mne wraps lines
        rank = lowest_rank(chars, a.exclude_song)
        print(f"{f'Track {i}: ' if len(blocks) > 1 else ''}Characters: melody {chars[0]}, chord 1 {chars[1]}, "
              f"chord 2 {chars[2]}, {f'fits rank {rank}' if rank else 'over rank 1 limits'}")
        for part, at, message in mml.problems:
            where = "MML@...;" if part is None else f"{PART_NAMES[part]}, character {at + 1}"
            print(f"- {where}: {message}")
        found = found or bool(mml.problems)
    if not found:
        print("No problems found.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
