"""Command line: mabiscribe song.mid [options], mabiscribe check|play|export song.mmi, or mabiscribe instruments"""
import argparse
import json
import sys
from pathlib import Path

from . import clock, convert, seconds
from .midi import MODES
from .read import extras_line
from .score import check_file, read_score


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):
        # On Windows, output piped or saved to a file uses a code page that may lack the Korean or
        # Japanese in a file name, and printing it would fail.
        if stream and stream.encoding.lower() != "utf-8":
            stream.reconfigure(encoding="utf-8")
    if argv[:1] == ["check"]:
        return check(argv[1:])
    if argv[:1] in (["play"], ["export"]):
        return play(argv[0], argv[1:])
    if argv[:1] == ["instruments"]:
        return list_instruments(argv[1:])
    p = argparse.ArgumentParser(
        prog="mabiscribe",
        description="Turn a MIDI or audio file into Mabinogi MML, saved as a MabiIcco (.mmi) score.")
    p.add_argument("input", help="MIDI file (.mid), or audio or video file (.wav, .mp3, .flac, .ogg; with ffmpeg also .opus, .m4a, .webm, .mkv, .mp4)")
    p.add_argument("-o", "--output", help="where to write the .mmi file (default: next to the input); "
                                          "a name ending in .mne writes a Musical Nexus Editor file")
    p.add_argument("--mode", choices=MODES, default="melody",
                   help="melody only (default); chords: melody plus two chord parts (inner voice and bass); six: those "
                        "three and three softer parts, for a game that takes six (Mabinogi can't). --json gives the "
                        "text with all six")
    fit = p.add_mutually_exclusive_group()
    fit.add_argument("--rank", help="split the song into scrolls that each fit this Composing rank (Practice, F..A, 9..1)")
    fit.add_argument("--limits", help="split the song into scrolls that each fit these character limits: MELODY,CHORD1,CHORD2")
    p.add_argument("--exclude-song", action="store_true",
                   help="for a score without the song part: each part gets a third of the melody limit more")
    p.add_argument("--separate", action="store_true",
                   help="audio only: split the stems with Demucs first; a singer gets the melody")
    p.add_argument("--start", help="audio only: use the recording from this time on, such as 0:45")
    p.add_argument("--end", help="audio only: use the recording up to this time, such as 1:30")
    p.add_argument("--grid", type=int, help="snap notes to 1/N notes (default 16, or 32 for a recording with fast "
                                            "notes over a slow beat; 48 keeps triplets)")
    p.add_argument("--melody-track", type=int, help="take the melody from this MIDI track, or with --separate "
                                                    "this stem: 1 vocals, 2 other, 3 bass (listed by --json)")
    p.add_argument("--title", help="song title to store in the file (default: the file name)")
    p.add_argument("--instrument", help="the game instrument it is for, by name or number, such as Lute or 0 "
                                        "(listed by mabiscribe instruments); notes it can't play move by octaves")
    p.add_argument("--edit", action="append", metavar="BARS:PART:CHOICE",
                   help="change which notes one part takes for some bars, such as 12-16:chord1:next_note. "
                        "PART is melody, chord1 or chord2 (the low part); CHOICE is next_note (the next note "
                        "down, or up for chord2) or leave_out. Give it again for more edits, applied in order")
    p.add_argument("--json", action="store_true", help="print the report as JSON, including the MML@ text")
    a = p.parse_args(argv)
    try:
        limits = a.limits.split(",") if a.limits else None
        number = None
        if a.instrument is not None:
            from . import instruments
            found = instruments.find(a.instrument, _game_list())
            if not found:
                raise ValueError(f"there is no instrument {a.instrument!r}; mabiscribe instruments lists them")
            number = found.number
        from .audio import parse_time
        start, end = parse_time(a.start or ""), parse_time(a.end or "")
        from .passage import parse
        edits = [parse(text) for text in a.edit or ()]
        report = convert(a.input, a.output, a.mode, a.rank, limits, a.grid, a.melody_track, a.title,
                         a.exclude_song, a.separate, number, start, end, edits)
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
    rank = (f"Fits on a score scroll at Composing rank {report['min_rank']} or higher." if report["min_rank"] else
            "Too long for a score scroll at any Composing rank.")
    return [f"Wrote {report['output_path']} (the score, {clock(report['duration_s'])} long)",
            f"Length in characters: melody {c['melody']}, chord 1 {c['chord1']}, chord 2 {c['chord2']}. {rank}",
            *([extras_line(list(c.values()))] if "extra1" in c else ()),
            *melody_lines(report.get("melody")),
            *(f"- {line}" for line in report["changes"]),
            *scroll_lines(report)]


def scroll_lines(report):
    """One line per scroll when the song was split, saying what to play in turn."""
    scrolls = report.get("scrolls", ())
    if len(scrolls) < 2:
        return []
    lines = ["Play the scrolls in game one after another:"]
    for i, s in enumerate(scrolls, 1):
        c, (first, last) = s["chars"], s["bars"]
        lines.append(f"  Scroll {i} of {len(scrolls)}: {clock(s['start_s'])} to {clock(s['end_s'])} "
                     f"(bars {first}-{last}), {Path(s['path']).name}, "
                     f"characters: melody {c['melody']}, chord 1 {c['chord1']}, chord 2 {c['chord2']}")
    return lines


def melody_lines(melody):
    """Which MIDI track became the melody by its name, and how to choose another."""
    if not melody:
        return []
    silent = melody.get("silent")
    return [f"- The melody is track {melody['track']}, \"{melody['name']}\", because {melody['why']}."
            + (f" Where it is silent for a bar or more ({', '.join(silent)}), the melody follows the "
               "other tracks." if silent else ""),
            "- To take the melody from another track, use --melody-track and the track's number. "
            "--json lists the tracks."]


def check(argv):
    p = argparse.ArgumentParser(
        prog="mabiscribe check",
        description="Read the MML in a file (.mmi, .mne, or any text holding MML@...;) and list its problems, "
                    "each part's characters and the lowest rank it fits. Exits with 1 if it finds problems.")
    p.add_argument("file")
    p.add_argument("--exclude-song", action="store_true",
                   help="for a score without the song part: each part gets a third of the melody limit more "
                        "(a .mmi file says so itself)")
    a = p.parse_args(argv)
    try:
        lines, found = check_file(a.file, a.exclude_song)
    except (OSError, ValueError) as e:
        print(f"mabiscribe check: error: {a.file}: {e}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 1 if found else 0


def play(command, argv):
    p = argparse.ArgumentParser(
        prog=f"mabiscribe {command}",
        description="Play a score (.mmi or .mne) through FluidSynth." if command == "play" else
                    "Save a score (.mmi or .mne) as MIDI, or as sound rendered with FluidSynth.")
    p.add_argument("file")
    if command == "export":
        p.add_argument("-o", "--output", help="a .mid or .wav file (default: the score's name, ending in .mid)")
    p.add_argument("--sounds", help="a sound bank to play with (SF2, SF3 or DLS), such as one made from your own "
                                    "game; by default a General MIDI SoundFont that your system has")
    a = p.parse_args(argv)
    from .play import export, play as play_score  # needs FluidSynth only when it plays

    try:
        score, _, problems = read_score(a.file)
        if problems:
            print(f"{a.file} has problems; mabiscribe check {a.file} lists them.", file=sys.stderr)
        if command == "export":
            output = a.output or str(Path(a.file).with_suffix(".mid"))
            export(score, output, a.sounds)
            print(f"Wrote {output}")
            return 0
        end = max((n.end for part in score.parts for n in part), default=0)
        print(f"Playing {score.title or a.file} ({clock(seconds(end, score.tempos))}); Ctrl+C stops it.")
        play_score(score, a.sounds)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, ImportError) as e:
        print(f"mabiscribe {command}: error: {e}", file=sys.stderr)
        return 1
    return 0


def _game_list(sounds=None):
    """{number: name} from the game's sound file, or None when it is not found or can't be read."""
    from . import instruments
    sounds = sounds or instruments.game_sounds()
    try:
        return instruments.read_dls(sounds) if sounds else None
    except (OSError, ValueError):
        return None


def list_instruments(argv):
    from . import instruments
    p = argparse.ArgumentParser(
        prog="mabiscribe instruments",
        description="List the game's instruments, with the numbers .mmi and .mne files use and the notes each "
                    "plays. Reads the game's own sound file (MSXSpirits.DLS in its MP3 folder) when it finds one.")
    p.add_argument("--sounds", help="the game's MSXSpirits.DLS, if mabiscribe does not find it by itself")
    p.add_argument("--remember", action="store_true", help="use this file from now on, in the window too")
    a = p.parse_args(argv)
    sounds = Path(a.sounds) if a.sounds else instruments.game_sounds()
    try:
        found = instruments.read_dls(sounds) if sounds else None
    except (OSError, ValueError) as e:
        print(f"mabiscribe instruments: error: {e}", file=sys.stderr)
        return 1
    if a.remember and sounds:
        instruments.save_setting("game_sounds", str(Path(sounds).resolve()))
    if found:
        print(f"The game's sounds: {sounds} (read where it is; never copied)")
    else:
        print("The game's sound file was not found, so songs play with stand-in General MIDI sounds. "
              "Give its place with --sounds FILE --remember: MSXSpirits.DLS, in the game's MP3 folder.")
    for i in instruments.choices(found):
        known = instruments.BY_NUMBER.get(i.number)
        notes = f"{instruments.note_name(i.low)} to {instruments.note_name(i.high)}"
        extra = [] if not found or known else ["not in mabiscribe's list yet"]
        if found and known and known.name.lower() != i.name.lower():
            extra.append(f"mabiscribe calls it {known.name}")
        if not i.confirmed:
            extra.append("number not yet checked")
        print(f"{i.number:4}  {i.name:24} {notes:12} {'; '.join(extra)}".rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
