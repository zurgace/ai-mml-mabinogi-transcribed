"""mabiscribe: turn MIDI or audio into Mabinogi MML, saved as a MabiIcco (.mmi) score."""
from bisect import bisect_left
from dataclasses import replace
from pathlib import Path

from . import compare, instruments
from .audio import EXTENSIONS, read_audio
from .midi import MODES, TPQN, arrange, crowded, read_midi
from .midi import pick_melody
from .passage import CHOICE_WORDS, PART_WORDS, as_edits
from .mml import LENGTHS, RANK_LIMITS, clipboard, clipboard_six, encode, lowest_rank, rank_limits, write_mmi, write_mne

__version__ = "0.0.1"  # the same as pyproject.toml's; the window compares it with releases
__all__ = ["convert", "Song"]


def convert(input_path, output_path=None, mode="melody", rank=None, limits=None, grid=None,
            melody_track=None, title=None, exclude_song=False, separate=False, instrument=None,
            start=None, end=None, edits=None):
    """Convert a MIDI or audio file into a MabiIcco score (.mmi) and return a JSON-ready report.

    The same as Song(input_path, ...).arrange(output_path, ...): to arrange a song again, such as
    after a passage edit, without hearing it again, keep the Song.

    Audio (.wav, .mp3, .flac, .ogg) needs the audio extra; see AUDIO_INSTALL in audio.py. Other
    audio and video files (.opus, .m4a, .webm, .mkv, .mp4) also need ffmpeg (see audio.to_wav).

    output_path: default is the input with .mmi; a path ending in .mne writes a Musical Nexus
    Editor file instead.
    mode: "melody" (one part), "chords" (melody, inner voice, bass), or "six" (those three and three softer
    ones, for a game that takes six parts; Mabinogi can't). With "six" the output, a .mmi file, holds the extra
    parts as a second track, and the report's "mml_six" is all six as one text. "mml", rank, limits and scrolls
    stay about the first three, which are the same as with "chords".
    rank or limits: optional. A Composing rank, whose character limits each part must fit, or
    explicit (melody, chord 1, chord 2) counts. A song over them is cut at bar lines into several
    scrolls that each fit, to play one after another, saved beside the output as name-1.mmi,
    name-2.mmi and so on. The output itself always holds the whole song. Without them nothing is cut.

    The report's "scrolls" lists each scroll's file, game MML, characters, bars and time span; a song
    that fits has one, the output itself. "mml" is the first scroll's MML, so it always fits the
    limits; "chars" and "min_rank" are the whole song's. "song_times" pairs the score's ticks with
    seconds into the input file, to hear it at the same spot (see compare.song_times).
    grid: snap notes to 1/grid notes (16 = sixteenths; 48 keeps triplets). Default: 16, or 32 for a
    recording with a beat slower than 120 where sixteenths would lose more than 1 in 30 of the notes its
    melody is picked from (see midi.crowded).
    melody_track: the MIDI track, or stem with separate, to take the melody from (see "tracks" in
    the report). Without it, a MIDI track named as the singer or the tune, such as "Vocal" or
    "Melody", is taken, and the other tracks fill in where it is silent for a bar or more (see
    "melody" in the report).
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
    edits: passage edits, each a dict {"first", "last", "part", "choice"} that changes which notes
    one part takes for some bars (see passage.py). The report's "edits" lists them.
    """
    src = Path(input_path)
    check_options(output_path or src.with_suffix(".mmi"), mode, grid, rank, limits, edits)  # before the slow part
    song = Song(src, melody_track, separate, start, end)
    return song.arrange(output_path, mode, rank, limits, grid, title, exclude_song, instrument, edits)


def check_options(out, mode, grid, rank, limits, edits):
    """The arranging options, checked; ValueError says what is wrong."""
    if Path(out).suffix.lower() not in (".mmi", ".mne"):
        raise ValueError("the output file must end in .mmi (MabiIcco) or .mne (Musical Nexus Editor)")
    if mode not in MODES:
        raise ValueError("mode must be 'melody', 'chords' or 'six'")
    if mode == "six" and Path(out).suffix.lower() == ".mne":
        raise ValueError("a .mne file holds only three parts, so six mode needs a .mmi file")
    if grid is not None and grid not in LENGTHS:
        raise ValueError(f"grid must be one of {', '.join(map(str, LENGTHS))}")
    if rank is not None and limits:
        raise ValueError("give rank or limits, not both")
    if limits:
        limits = [int(x) for x in limits]
        if len(limits) > 3 or min(limits) < 1:
            raise ValueError("limits are 1 to 3 positive character counts: melody, chord 1, chord 2")
    if rank is not None and not next((k for k in RANK_LIMITS if k.upper() == str(rank).upper()), None):
        raise ValueError(f"rank must be one of {', '.join(RANK_LIMITS)}")
    as_edits(edits, mode)


class Song:
    """The notes read from a MIDI file or heard in a recording, kept so the song can be arranged
    again (another mode, rank, instrument or passage edit) without hearing it again.

    notes, tempos, beat and tracks are what read_midi() or read_audio() returned. See convert() for
    the arguments. left_out holds the notes the last arrange() gave no part, for the window's Full music,
    without the notes a passage edit took away. unsure holds a recording's notes heard less surely, for the
    extra parts of six mode.
    """

    def __init__(self, input_path, melody_track=None, separate=False, start=None, end=None):
        src = self.path = Path(input_path)
        audio = src.suffix.lower() in EXTENSIONS
        if not audio and src.suffix.lower() not in (".mid", ".midi"):
            raise ValueError(f"the input must be MIDI (.mid, .midi) or audio ({', '.join(EXTENSIONS)})")
        if separate and not audio:
            raise ValueError("separate works on audio input only")
        if (start is not None or end is not None) and not audio:
            raise ValueError("a start or end time works on recordings and videos only, not MIDI files")
        self.part = None  # said first in the report
        if start is not None or end is not None:
            self.part = (f"Used only the part of the recording from {clock(start or 0)} "
                         f"{'to the end' if end is None else 'to ' + clock(end)}.")
        self.heard, self.fill, self.melody = None, False, None
        self.timing = {}  # what read_audio() measured, to find the same spot in the song
        if audio:
            notes, tempos, beat, tracks = read_audio(src, separate, start, end, self.timing)
            how = "Split the stems with Demucs (drums left out) and transcribed" if separate else "Transcribed"
            ears = "Basic Pitch and SwiftF0" if separate else "Basic Pitch"
            why = "mostly overtones, or other instruments bleeding into a stem" if separate else "mostly overtones"
            faint = sum(t["faint"] for t in tracks)
            self.heard = count(len(notes), "note", f"{how} {{}} with {ears}, at a speed of "
                                                   f"{round(tempos[0][1])} beats a minute, leaving out {faint} "
                                                   f"faint ones ({why}).")
            vocals = tracks[0]["index"]
            sung = sum(n.end - n.start for n in notes if n.track == vocals) if separate else 0
            if melody_track is None and sung and sung * 10 >= max(n.end for n in notes):
                melody_track, self.fill = vocals, True  # the singer carries the tune, unless they sing only a few notes
                self.heard += " Took the melody from the vocals."
        else:
            notes, tempos, beat, tracks = read_midi(src)
            self.melody = pick_melody(notes, tracks) if melody_track is None else None
            if self.melody:
                melody_track, self.fill = self.melody["track"], True
        self.notes, self.tempos, self.beat, self.tracks = notes, tempos, beat, tracks
        self.unsure = self.timing.pop("unsure", [])
        self.melody_track = melody_track

    def arrange(self, output_path=None, mode="melody", rank=None, limits=None, grid=None, title=None,
                exclude_song=False, instrument=None, edits=None, fit=True):
        """Arrange, fit the instrument, split into scrolls and write; returns convert()'s report.

        Fast: nothing is heard again. Each call writes the output (and its scrolls) afresh.
        fit: False keeps the notes the instrument can't play where they are; the report counts them.
        """
        src = self.path
        out = Path(output_path) if output_path else src.with_suffix(".mmi")
        check_options(out, mode, grid, rank, limits, edits)
        edits = as_edits(edits, mode)
        if limits:
            limits = [int(x) for x in limits]
        if rank is not None:
            key = next(k for k in RANK_LIMITS if k.upper() == str(rank).upper())
            limits = list(rank_limits(key, exclude_song))
        if grid is None:
            grid = 16
            if self.timing and self.tempos[0][1] < 120:  # a recording: a fast song's beat may be heard at half speed
                lead = [n for n in self.notes if self.melody_track in (None, n.track)]
                grid = 32 if len(crowded(lead, TPQN // 4)) * 30 > len(lead) else 16  # lost at sixteenths
        part, heard, beat, tempos, tracks = self.part, self.heard, self.beat, self.tempos, self.tracks
        melody = dict(self.melody) if self.melody else None  # the report's copy: "silent" is added below

        parts, tempos, log = arrange(self.notes, tempos, mode, TPQN * 4 // grid, self.melody_track, beat,
                                     self.fill, edits, self.unsure, recording=bool(self.timing))
        self.left_out = log.pop("left_out")
        inst = instruments.instrument(21 if instrument is None else instrument)
        parts, moved = instruments.fit(parts, inst) if instrument is not None and fit else (parts, 0)
        texts, splits = encode(parts, tempos)
        mabi = parts[:3]  # what a score scroll holds; six mode has three more

        bar = TPQN * 4 * beat[0] // beat[1]
        bars = -(-max(n.end for p in mabi for n in p) // bar)
        name = src.stem if title is None else title
        pieces = scrolls(mabi, tempos, bar, bars, limits) if limits and not fits(texts, limits) else []
        write(out, parts, tempos, name, beat, exclude_song, inst)
        end = max((n.end for p in parts for n in p), default=0)
        if melody:  # the report's melody line says where the track is silent, in place of "No singing"
            melody["silent"] = [span(s, min(e, end), bar, tempos) for s, e in log.pop("filled", ()) if s < end]
        report_scrolls, split_note = [], None
        for i, (first, last, scroll_texts) in enumerate(pieces, 1):
            path = out.with_name(f"{out.stem}-{i}{out.suffix}")
            write(path, *window(mabi, tempos, first * bar, last * bar), f"{name} ({i} of {len(pieces)})",
                  beat, exclude_song, inst)
            start_s, end_s = seconds(first * bar, tempos), seconds(min(last * bar, end), tempos)
            report_scrolls.append({
                "path": str(path), "mml": clipboard(scroll_texts),
                "chars": dict(zip(("melody", "chord1", "chord2"), map(len, scroll_texts))),
                "bars": [first + 1, last], "start_s": round(start_s, 1), "end_s": round(end_s, 1)})
        if pieces:
            split_note = (f"Split the song into {len(pieces)} scrolls of up to {'/'.join(map(str, limits))} "
                          "characters, to play one after another.")
        else:
            report_scrolls.append({
                "path": str(out), "mml": clipboard(texts),
                "chars": dict(zip(("melody", "chord1", "chord2"), map(len, texts))),
                "bars": [1, bars], "start_s": 0.0, "end_s": round(seconds(end, tempos), 1)})

        chars = [len(t) for t in texts]
        six = {"mml_six": clipboard_six(encode(parts, tempos, game=False)[0])} if mode == "six" else {}
        silent = [span(s, min(e, end), bar, tempos) for s, e in log.get("filled", ()) if s < end]
        changes = [
            part,
            heard,
            f"No singing in {', '.join(silent)}, so the melody follows the instruments there." if silent else None,
            count(log["empty_bars"], "empty bar", "Removed {} at the start."),
            count(log["too_short"], "note", f"Dropped {{}} too short to write down (shorter than a 1/{grid} note)."),
            count(log["folded"], "note", "Moved {} too high or too low for the game up or down by octaves (the same "
                                         "note, higher or lower), so the game can play them."),
            count(moved, "note", f"Moved {{}} up or down by octaves (the same note, higher or lower) into what the "
                                 f"{inst.name} can play, {instruments.note_name(inst.low)} to "
                                 f"{instruments.note_name(inst.high)}."),
            *(instruments.report(parts, inst) if instrument is not None else ()),
            *(f"Changed by hand: {PART_WORDS[e.part]} {CHOICE_WORDS[e.choice]} from "
              f"{clock(seconds(e.ticks(bar)[0], tempos))} to {clock(seconds(e.ticks(bar)[1], tempos))} "
              f"(bar{f's {e.first}-{e.last}' if e.last > e.first else f' {e.first}'})." for e in edits),
            count(log["dropped"], "note", f"Left out {{}} played at the same time as others: each part plays one "
                                          f"note at a time, and this score has {len(parts)} part{'s' * (len(parts) > 1)}."
                                          + (" Mabi parts keeps more of them." if len(parts) == 1 else
                                             " Notes that clash with the tune or the low part are left out too.")),
            count(log["tempo_clamped"], "speed change", "Changed {} to fit the game's speeds, 32 to 255 beats a "
                                                         "minute."),
            count(splits, "melody note", "Shortened {} where the song changes speed: the game changes "
                                         "speed only between notes."),
            split_note,
        ]
        return {
            "output_path": str(out),
            "mml": report_scrolls[0]["mml"],
            **six,
            "chars": dict(zip(("melody", "chord1", "chord2", "extra1", "extra2", "extra3"), chars)),
            "min_rank": lowest_rank(chars, exclude_song),
            "limits": limits or None,
            "duration_s": round(seconds(end, tempos), 1),
            "tempo_bpm": tempos[0][1] if tempos and tempos[0][0] == 0 else 120,
            "changes": [c for c in changes if c],
            "tracks": tracks,
            "melody": melody,
            "instrument": {"number": inst.number, "name": inst.name},
            "scrolls": report_scrolls,
            "edits": [e.as_dict() for e in edits],
            "song_times": compare.song_times(src, self.timing, log["empty_bars"] * bar, end, bar),
        }


def write(out, parts, tempos, name, beat, exclude_song, inst):
    files, _ = encode(parts, tempos, game=False)
    if out.suffix.lower() == ".mne":
        write_mne(out, files, name, beat, instrument=inst.number)
    else:
        write_mmi(out, files, tempos, name, beat, exclude_song, program=inst.number)


def scrolls(parts, tempos, bar, bars, limits):
    """Cut the song at bar lines into pieces that each fit `limits`, in order.

    Returns (first bar, last bar, game MML) per piece, bars counted from 0 and the last one excluded.
    Each piece takes as many bars as fit, found by halving the range.
    """
    pieces, first = [], 0
    starts = [[n.start for n in p] for p in parts]

    def crowded(last):  # a note takes a character at least, so this is over the limits without spelling it
        return any(bisect_left(s, last * bar) - bisect_left(s, first * bar) > limit for s, limit in zip(starts, limits))
    while first < bars:
        lo, hi, best = first + 1, bars, None
        while lo <= hi:
            mid = (lo + hi) // 2
            texts = None if crowded(mid) else encode(*window(parts, tempos, first * bar, mid * bar))[0]
            if texts and fits(texts, limits):
                lo, best = mid + 1, (mid, texts)
            else:
                hi = mid - 1
        if best is None:
            raise ValueError(f"bar {first + 1} alone is over these limits "
                             f"({'/'.join(map(str, limits))} characters); choose a higher rank")
        pieces.append((first, *best))
        first = best[0]
    return pieces


def window(parts, tempos, start, end):
    """The song from tick `start` to `end`, moved to start at 0, as a scroll of its own plays it.

    The game starts each scroll at tempo 120, so the tempo in force at `start` goes first. A note
    that crosses `end` is shortened; one that began before `start` was played in the scroll before.
    """
    last = max((min(n.end, end) for p in parts for n in p if n.start < end), default=0)
    tempos = [(t, b) for t, b in tempos if t < last]
    parts = [[replace(n, start=n.start - start, end=min(n.end, end) - start) for n in p if start <= n.start < end]
             for p in parts]
    if not start:
        return parts, tempos
    bpm = next((b for t, b in reversed(tempos) if t <= start), 120)
    return parts, [(0, bpm)] * (bpm != 120) + [(t - start, b) for t, b in tempos if t > start]


def fits(texts, limits):
    return all(len(t) <= lim for t, lim in zip(texts, limits))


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
