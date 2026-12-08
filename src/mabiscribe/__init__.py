"""mabiscribe: turn MIDI into Mabinogi MML, saved as a MabiIcco (.mmi) score."""
from pathlib import Path

from .midi import TPQN, Note, arrange, read_midi
from .mml import LENGTHS, RANK_LIMITS, clipboard, encode, lowest_rank, rank_limits, write_mmi, write_mne

__version__ = "0.1.0"
__all__ = ["convert"]


def convert(input_path, output_path=None, mode="melody", rank=None, limits=None, grid=16,
            melody_track=None, title=None, exclude_song=False):
    """Convert a MIDI file into a MabiIcco score (.mmi) and return a JSON-ready report.

    output_path: default is the input with .mmi; a path ending in .mne writes a Musical Nexus
    Editor file instead.
    mode: "melody" (one part) or "chords" (melody, inner voice, bass).
    rank or limits: optional. Cut the song at a bar line so each part fits a Composing rank's
    character limits, or explicit (melody, chord 1, chord 2) counts. Without them nothing is cut.
    grid: snap notes to 1/grid notes (16 = sixteenths; 48 keeps triplets).
    melody_track: the MIDI track to take the melody from (see "tracks" in the report).
    exclude_song: for a score without the song part, which the game gives a third of the melody
    limit more per part (MabiIcco's "exclude song part"). Changes rank limits and min_rank.
    """
    src = Path(input_path)
    out = Path(output_path) if output_path else src.with_suffix(".mmi")
    if src.suffix.lower() not in (".mid", ".midi"):
        raise ValueError("only MIDI input (.mid, .midi) is supported so far")
    if out.suffix.lower() not in (".mmi", ".mne"):
        raise ValueError("the output file must end in .mmi (MabiIcco) or .mne (Musical Nexus Editor)")
    if grid not in LENGTHS:
        raise ValueError(f"grid must be one of {', '.join(map(str, LENGTHS))}")
    if rank is not None and limits:
        raise ValueError("give rank or limits, not both")
    if limits:
        limits = [int(x) for x in limits]
        if len(limits) > 3 or min(limits) < 1:
            raise ValueError("limits are 1 to 3 positive character counts: melody, chord 1, chord 2")
    if rank is not None:
        key = next((k for k in RANK_LIMITS if k.upper() == str(rank).upper()), None)
        if not key:
            raise ValueError(f"rank must be one of {', '.join(RANK_LIMITS)}")
        limits = list(rank_limits(key, exclude_song))

    notes, tempos, beat, tracks = read_midi(src)
    parts, tempos, log = arrange(notes, tempos, mode, TPQN * 4 // grid, melody_track, beat)
    texts, splits = encode(parts, tempos)

    bar = TPQN * 4 * beat[0] // beat[1]
    bars = -(-max(n.end for p in parts for n in p) // bar)
    cut_note = None
    if limits and not fits(texts, limits):
        lo, hi = 0, bars - 1  # the whole song does not fit; find the most bars that do
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(encode(*cut(parts, tempos, mid * bar))[0], limits):
                lo = mid
            else:
                hi = mid - 1
        if not lo:
            raise ValueError("these limits are too small for even the first bar")
        parts, tempos = cut(parts, tempos, lo * bar)
        texts, splits = encode(parts, tempos)
        cut_note = (f"Cut the song after bar {lo} of {bars} ({clock(seconds(lo * bar, tempos))}) "
                    f"to fit {'/'.join(map(str, limits))} characters.")

    files, _ = encode(parts, tempos, game=False)
    name = src.stem if title is None else title
    if out.suffix.lower() == ".mne":
        write_mne(out, files, name, beat)
    else:
        write_mmi(out, files, tempos, name, beat, exclude_song)
    chars = [len(t) for t in texts]
    changes = [
        count(log["empty_bars"], "empty bar", "Removed {} at the start."),
        count(log["too_short"], "note", f"Dropped {{}} shorter than the 1/{grid}-note grid."),
        count(log["folded"], "note", "Moved {} by octaves into the playable range, o1c to o8c."),
        count(log["dropped"], "note", f"Left out {{}} that did not fit {len(parts)} "
                                      f"one-note-at-a-time part{'s' * (len(parts) > 1)}."),
        count(log["tempo_clamped"], "tempo", "Clamped {} to the game's 32-255 BPM."),
        count(splits, "melody note", "Shortened {} to end at a tempo change that every part "
                                     "holds a note across, as MabiIcco does."),
        cut_note,
    ]
    end = max((n.end for p in parts for n in p), default=0)
    return {
        "output_path": str(out),
        "mml": clipboard(texts),
        "chars": dict(zip(("melody", "chord1", "chord2"), chars)),
        "min_rank": lowest_rank(chars, exclude_song),
        "limits": limits or None,
        "duration_s": round(seconds(end, tempos), 1),
        "tempo_bpm": tempos[0][1] if tempos and tempos[0][0] == 0 else 120,
        "changes": [c for c in changes if c],
        "tracks": tracks,
    }


def fits(texts, limits):
    return all(len(t) <= lim for t, lim in zip(texts, limits))


def cut(parts, tempos, tick):
    """The song up to `tick`: later notes dropped, notes that cross it shortened."""
    parts = [[Note(n.start, min(n.end, tick), n.pitch, n.track) for n in p if n.start < tick] for p in parts]
    end = max((n.end for p in parts for n in p), default=0)
    return parts, [(t, b) for t, b in tempos if t < end]


def seconds(end, tempos):
    total, last, bpm = 0.0, 0, 120
    for tick, new in tempos:
        total += (tick - last) / TPQN * 60 / bpm
        last, bpm = tick, new
    return total + (end - last) / TPQN * 60 / bpm


def clock(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def count(n, word, template):
    return template.format(f"{n} {word}{'s' * (n != 1)}") if n else None
