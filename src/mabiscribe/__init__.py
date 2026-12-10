"""mabiscribe: turn MIDI or audio into Mabinogi MML, saved as a MabiIcco (.mmi) score."""
from dataclasses import replace
from pathlib import Path

from . import instruments
from .audio import EXTENSIONS, read_audio
from .midi import TPQN, arrange, read_midi
from .mml import LENGTHS, RANK_LIMITS, clipboard, encode, lowest_rank, rank_limits, write_mmi, write_mne

__version__ = "0.0.1"  # the same as pyproject.toml's; the window compares it with releases
__all__ = ["convert"]


def convert(input_path, output_path=None, mode="melody", rank=None, limits=None, grid=16,
            melody_track=None, title=None, exclude_song=False, separate=False, instrument=None,
            start=None, end=None):
    """Convert a MIDI or audio file into a MabiIcco score (.mmi) and return a JSON-ready report.

    Audio (.wav, .mp3, .flac, .ogg) needs the audio extra; see AUDIO_INSTALL in audio.py. Other
    audio and video files (.opus, .m4a, .webm, .mkv, .mp4) also need ffmpeg (see audio.to_wav).

    output_path: default is the input with .mmi; a path ending in .mne writes a Musical Nexus
    Editor file instead.
    mode: "melody" (one part) or "chords" (melody, inner voice, bass).
    rank or limits: optional. Cut the song at a bar line so each part fits a Composing rank's
    character limits, or explicit (melody, chord 1, chord 2) counts. Without them nothing is cut.
    grid: snap notes to 1/grid notes (16 = sixteenths; 48 keeps triplets).
    melody_track: the MIDI track, or stem with separate, to take the melody from (see "tracks" in
    the report).
    exclude_song: for a score without the song part, which the game gives a third of the melody
    limit more per part (MabiIcco's "exclude song part"). Changes rank limits and min_rank.
    separate: audio only. Split vocals, other and bass with Demucs first (drums are left out).
    When the singer sings for a tenth of the song or more, the melody comes from the vocals, and
    from the other stems wherever the singer is silent for a bar or more.
    instrument: the game instrument's number (21 is Piano; see instruments.py). The score saves it,
    and notes the instrument can't play move by octaves into its range. Default: Piano, with notes
    kept anywhere the game plays (o1c to o8c).
    start, end: audio only. Use only that part of the recording, in seconds from its start; either
    may be None (the very start or end).
    """
    src = Path(input_path)
    out = Path(output_path) if output_path else src.with_suffix(".mmi")
    audio = src.suffix.lower() in EXTENSIONS
    if not audio and src.suffix.lower() not in (".mid", ".midi"):
        raise ValueError(f"the input must be MIDI (.mid, .midi) or audio ({', '.join(EXTENSIONS)})")
    if separate and not audio:
        raise ValueError("separate works on audio input only")
    if (start is not None or end is not None) and not audio:
        raise ValueError("a start or end time works on recordings and videos only, not MIDI files")
    part = None  # said first in the report; worked out here, since `end` is reused below
    if start is not None or end is not None:
        part = (f"Used only the part of the recording from {clock(start or 0)} "
                f"{'to the end' if end is None else 'to ' + clock(end)}.")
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

    heard, fill = None, False
    if audio:
        notes, tempos, beat, tracks = read_audio(src, separate, start, end)
        how = "Split the stems with Demucs (drums left out) and transcribed" if separate else "Transcribed"
        why = "mostly overtones, or other instruments bleeding into a stem" if separate else "mostly overtones"
        faint = sum(t["faint"] for t in tracks)
        heard = count(len(notes), "note", f"{how} {{}} with Basic Pitch, on a beat of {round(tempos[0][1])} BPM"
                                          f", leaving out {faint} faint ones ({why}).")
        vocals = tracks[0]["index"]
        sung = sum(n.end - n.start for n in notes if n.track == vocals) if separate else 0
        if melody_track is None and sung and sung * 10 >= max(n.end for n in notes):
            melody_track, fill = vocals, True  # the singer carries the tune, unless they sing only a few notes
            heard += " Took the melody from the vocals."
    else:
        notes, tempos, beat, tracks = read_midi(src)
    parts, tempos, log = arrange(notes, tempos, mode, TPQN * 4 // grid, melody_track, beat, fill)
    inst = instruments.instrument(21 if instrument is None else instrument)
    parts, moved = instruments.fit(parts, inst) if instrument is not None else (parts, 0)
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
        write_mne(out, files, name, beat, instrument=inst.number)
    else:
        write_mmi(out, files, tempos, name, beat, exclude_song, program=inst.number)
    chars = [len(t) for t in texts]
    end = max((n.end for p in parts for n in p), default=0)
    silent = [span(s, min(e, end), bar, tempos) for s, e in log.get("filled", ()) if s < end]
    changes = [
        part,
        heard,
        f"No singing in {', '.join(silent)}, so the melody follows the instruments there." if silent else None,
        count(log["empty_bars"], "empty bar", "Removed {} at the start."),
        count(log["too_short"], "note", f"Dropped {{}} shorter than the 1/{grid}-note grid."),
        count(log["folded"], "note", "Moved {} by octaves into the playable range, o1c to o8c."),
        count(moved, "note", f"Moved {{}} by octaves into what the {inst.name} can play, "
                             f"{instruments.note_name(inst.low)} to {instruments.note_name(inst.high)}."),
        *(instruments.report(parts, inst) if instrument is not None else ()),
        count(log["dropped"], "note", f"Left out {{}} that did not fit {len(parts)} "
                                      f"one-note-at-a-time part{'s' * (len(parts) > 1)}."),
        count(log["tempo_clamped"], "tempo", "Clamped {} to the game's 32-255 BPM."),
        count(splits, "melody note", "Shortened {} to end at a tempo change that every part "
                                     "holds a note across, as MabiIcco does."),
        cut_note,
    ]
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
        "instrument": {"number": inst.number, "name": inst.name},
    }


def fits(texts, limits):
    return all(len(t) <= lim for t, lim in zip(texts, limits))


def cut(parts, tempos, tick):
    """The song up to `tick`: later notes dropped, notes that cross it shortened."""
    parts = [[replace(n, end=min(n.end, tick)) for n in p if n.start < tick] for p in parts]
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


def span(start, end, bar, tempos):
    """Ticks start to end as bars and times, such as "bars 3-4 (0:04-0:09)"."""
    first, last = start // bar + 1, (end - 1) // bar + 1
    where = f"bar {first}" if first == last else f"bars {first}-{last}"
    return f"{where} ({clock(seconds(start, tempos))}-{clock(seconds(end, tempos))})"


def count(n, word, template):
    return template.format(f"{n} {word}{'s' * (n != 1)}") if n else None
