"""Command line: mabiscribe song.mid [options], or mabiscribe check song.mmi"""
import argparse
import json
import sys
from pathlib import Path

from . import convert
from .read import check as check_text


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
    print("\n".join(summary(report)))
    return 0


def summary(report):
    """What a conversion did, as lines of text."""
    c = report["chars"]
    rank = f", fits rank {report['min_rank']}" if report["min_rank"] else ", over rank 1 limits"
    return [f"Wrote {report['output_path']} ({report['duration_s']} s)",
            f"Characters: melody {c['melody']}, chord 1 {c['chord1']}, chord 2 {c['chord2']}{rank}",
            *(f"- {line}" for line in report["changes"])]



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
        lines, found = check_text(Path(a.file).read_text(encoding="utf-8", errors="replace"), a.exclude_song)
    except (OSError, ValueError) as e:  # the MML itself is plain ASCII, so other text may be garbled
        print(f"mabiscribe check: error: {a.file}: {e}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
