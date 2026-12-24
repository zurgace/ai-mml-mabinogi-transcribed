"""Read a MIDI file and arrange it into one-note-at-a-time Mabinogi parts."""
import re
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field, replace
from statistics import median

import mido

from .passage import as_edits

TPQN = 96  # ticks per quarter note, as 3MLE, MabiIcco and Musical Nexus Editor use
MODES = ("melody", "chords", "six")
BACKING_VOLUME = 5  # of 15, for the two backing parts where the tune plays at 8, so it stands out (see softer)
EXTRA_VOLUME = 4  # for the extra parts of "six" and the rest of Full music, which stay under the backing
CLASH = 0.25  # a backing note is left out if it rubs against the tune or the bass for more of its length than this
SLIDE = 6  # ticks a quick slide into a note of the tune lasts, a 1/64 note
SLIDE_GAP = (0.02, 0.11)  # seconds a slide starts before its note; closer together, the two are a chord
SLIDE_LONG = 0.25  # seconds: a note this long is no slide
SLIDE_FAR = 3  # semitones: a slide is no further from its note than this
INNER_LOW = 36  # o2c: the higher backing part is not moved down past it, where notes turn to a rumble
STEP_DOWN = 7  # semitones a recording's tune may step down to a new note while its last one still rings
FAR_BELOW = 15  # semitones: a note this far under a recording's tune is backing that shows through a gap in it
LOW, HIGH = 24, 108  # o1c..o8c as MIDI numbers: the game plays nothing above n96 (o8c)


@dataclass
class Note:
    start: int
    end: int
    pitch: int
    track: int = 0
    volume: int = 8  # v0 to v15, as MML sets it
    moved: int = field(default=0, compare=False, repr=False)  # how far under() moved it down
    slide: int = field(default=0, compare=False, repr=False)  # semitones from here to the slide into it; 0 for none


def read_midi(path):
    """Return (notes, tempos, beat, tracks). Times are in TPQN ticks, not yet quantized."""
    mid = mido.MidiFile(path)
    scale = TPQN / mid.ticks_per_beat
    notes, tempos, beat, names = [], [], None, {}
    for i, track in enumerate(mid.tracks):
        now, held = 0, {}
        for msg in track:
            now += msg.time
            t = now * scale
            if msg.type == "set_tempo":
                tempos.append((t, mido.tempo2bpm(msg.tempo)))
            elif msg.type == "time_signature" and beat is None:
                beat = (msg.numerator, msg.denominator)
            elif msg.type in ("note_on", "note_off") and msg.channel != 9:  # channel 10 is GM drums
                src = i if len(mid.tracks) > 1 else msg.channel  # single-track files: split by channel
                names[src] = decode_name(track.name) if len(mid.tracks) > 1 else f"channel {msg.channel}"
                key = (msg.channel, msg.note)
                if key in held:  # a note_off, or the same note struck again
                    notes.append(Note(held.pop(key), t, msg.note, src))
                if msg.type == "note_on" and msg.velocity > 0:
                    held[key] = t
    counts = Counter(n.track for n in notes)
    tracks = [{"index": i, "name": names[i], "notes": c} for i, c in sorted(counts.items())]
    return notes, sorted(tempos, key=lambda x: x[0]), beat or (4, 4), tracks


def decode_name(text):
    """A track name as it was written. mido reads names as Latin-1, but most non-Latin ones are
    UTF-8, Shift-JIS (Japanese) or EUC-KR (Korean) bytes."""
    raw = text.encode("latin1", "replace")
    if raw.isascii():
        return text
    for codec in ("utf-8", "euc-kr", "cp932", "cp949"):
        try:
            name = raw.decode(codec)
        except UnicodeDecodeError:
            continue
        if codec == "cp932" and not re.search("[\u3040-\u30ff]", name) and all(
                c.isascii() or "\xc0" <= c <= "\xff" and c not in "\xd7\xf7" for c in text):
            break  # Latin letters such as "Mélodie" also read as Shift-JIS kanji; keep them as they are
        return name
    return text


# Words in track names, in any letter case. A backing word rules a track out.
SINGING = re.compile(r"vocal|voice|vox|\bsing(?!le)|ボーカル|ヴォーカル|ボイス|歌|うた|보컬|노래|보이스", re.I)
TUNE = re.compile(r"melod(?!ica)|メロ|主旋律|멜로디|주선율", re.I)
MAIN = re.compile(r"\blead|\bmain|メイン|リード|메인|리드", re.I)
BACKING = re.compile(r"back|\bbg|\bbv|chor|choir|harm(?!onica)|\b2nd|second|\bsub|ad.?lib|\bo+hs?\b|\ba+hs?\b"
                     r"|コーラス|ハモ|ハーモニー|合唱|バック|サブ|코러스|화음|하모니|합창|백|서브", re.I)


def name_rank(name):
    """How surely a track's name marks the melody, and why: 3 the tune or the lead singer, 2 a
    singer, 1 a lead instrument, 0 not at all."""
    if BACKING.search(name):
        return 0, None
    if TUNE.search(name):
        return 3, "its name says it carries the tune"
    if SINGING.search(name):
        return (3, "its name says it is the lead singer") if MAIN.search(name) else \
            (2, "its name says it is the singer")
    return (1, "its name says it leads the song") if MAIN.search(name) else (0, None)


def pick_melody(notes, tracks):
    """The track whose name marks it as the melody, as {"track", "name", "why"}, or None.

    None when no name matches, when two tracks match equally well, or when the track plays for less
    than a tenth of the song.
    """
    ranked = sorted(((*name_rank(t["name"]), t) for t in tracks), key=lambda x: -x[0])
    if not ranked or not ranked[0][0] or len(ranked) > 1 and ranked[1][0] == ranked[0][0]:
        return None
    _, why, track = ranked[0]
    played = sum(n.end - n.start for n in notes if n.track == track["index"])
    if played * 10 < max(n.end for n in notes) - min(n.start for n in notes):
        return None
    return {"track": track["index"], "name": track["name"], "why": why}


def skyline(notes, top=True, step=0):
    """Keep one note at a time, the highest (or lowest) winning. Returns (line, leftover).

    The line holds copies, since a note can be cut short there; the notes given are not changed.
    step: how many semitones lower than a note still sounding a new one may be and win all the same.
    """
    line, rest = [], []
    for n in sorted(notes, key=lambda n: (n.start, -n.pitch if top else n.pitch)):
        last = line[-1] if line else None
        if last and last.end > n.start:
            wins = n.pitch >= last.pitch - step if top else n.pitch <= last.pitch
            if wins and last.start < n.start:
                last.end = n.start  # the new note cuts the one it interrupts
                line.append(replace(n))
            else:
                rest.append(n)
        else:
            line.append(replace(n))
    return line, rest


def uncovered(notes, *lines):
    """What the lines leave unplayed of these notes: the notes, or the pieces of them, at times when no line
    sounds that pitch."""
    busy = {}
    for n in sorted((n for line in lines for n in line), key=lambda n: n.start):
        busy.setdefault(n.pitch, []).append(n)
    out = []
    for n in notes:
        at = n.start
        for m in busy.get(n.pitch, []):
            if m.start >= n.end:
                break
            if at < m.start:
                out.append(replace(n, start=at, end=m.start))
            at = max(at, m.end)
        if at < n.end:
            out.append(replace(n, start=at))
    return out


def beside(n, line, starts):
    """The notes of a line that sound while n does. starts: when each note of the line starts."""
    near = line[max(0, bisect_right(starts, n.start) - 1):bisect_left(starts, n.end)]
    return [m for m in near if m.end > n.start]


def apart(notes, line):
    """Split notes into (those that go with a line, those that clash with it): a semitone apart, or that and whole
    octaves, for more than CLASH of their length. A semitone less than an octave, a major seventh, is no clash."""
    fits, harsh, starts = [], [], [m.start for m in line]
    for n in notes:
        rubs = sum(min(n.end, m.end) - max(n.start, m.start) for m in beside(n, line, starts)
                   if abs(n.pitch - m.pitch) % 12 == 1)
        (harsh if rubs > CLASH * (n.end - n.start) else fits).append(n)
    return fits, harsh


def under(n, line, starts):
    """The note moved down by octaves until it is below the notes of the line it sounds with."""
    top, pitch = min((m.pitch for m in beside(n, line, starts)), default=HIGH + 1), n.pitch
    while pitch >= top and pitch - 12 >= INNER_LOW:
        pitch -= 12
    return replace(n, pitch=pitch, moved=n.pitch - pitch)


def unmoved(notes):
    """The notes where the song has them, before under() moved them."""
    return [replace(n, pitch=n.pitch + n.moved, moved=0) for n in notes]


def softer(n, volume):
    """The note at this volume where the tune plays at 8, and in the same proportion where the tune is louder or
    softer: taking off the same number of steps would all but silence the backing of a soft tune."""
    return replace(n, volume=round(n.volume * volume / 8))


def join_slides(notes, grid, bpm):
    """A recording's notes with its quick slides (grace notes) joined to the notes they lead into, as Note.slide.

    Only where both would start on the same grid step, which would play them together or lose the slide."""
    notes, second = sorted(notes, key=lambda n: n.start), TPQN * bpm / 60
    starts, joined = [n.start for n in notes], {}
    first, last = (s * second for s in SLIDE_GAP)
    for i, a in enumerate(notes):
        if a.end - a.start < SLIDE_LONG * second:
            for j in range(bisect_left(starts, a.start + first), bisect_right(starts, a.start + last)):
                b = notes[j]
                if (a.track == b.track and 1 <= abs(a.pitch - b.pitch) <= SLIDE_FAR
                        and round(a.start / grid) == round(b.start / grid)):
                    joined[j] = a.pitch - b.pitch
                    notes[i] = None
                    break
    return [replace(n, slide=joined.get(i, 0)) for i, n in enumerate(notes) if n]


def write_slides(line, slid, grid):
    """The line with each slide as a short note just before its own note, cutting the note before; and the slides
    into the notes of `slid` that the line has no room for, or whose own note it does not play."""
    out, written = [], set()
    for n in line:
        at = n.start - SLIDE
        if n.slide and at >= 0 and LOW <= n.pitch + n.slide <= HIGH and not (out and out[-1].start >= at):
            if out:
                out[-1].end = min(out[-1].end, at)
            out.append(Note(at, n.start, n.pitch + n.slide, n.track, n.volume))
            written.add((n.start, n.pitch))
        out.append(n)
    return out, [replace(n, end=n.start + grid, pitch=n.pitch + n.slide, slide=0) for n in slid
                 if (n.start, n.pitch) not in written]


def crowded(notes, grid):
    """The notes too short for the grid that another note of their track follows within the same step: only one of
    the two can start there."""
    step = lambda n: (n.track, round(n.start / grid))  # noqa: E731
    last = {step(n): n.start for n in sorted(notes, key=lambda n: n.start)}  # when the last note of each step starts
    return [n for n in notes if round(n.end / grid) <= round(n.start / grid) and last[step(n)] >= n.end]


def without_backing(notes, step, around, melody_track):
    """Split a recording's notes into (those its tune is picked from, the low backing notes that show through gaps
    in it): those FAR_BELOW the middle one of the tune's notes within `around` ticks. The singer's own notes stay."""
    line = skyline(notes, True, step)[0]
    starts, backing = [n.start for n in line], []

    def low(n):
        near = line[bisect_left(starts, n.start - around):bisect_right(starts, n.start + around)]
        return n.track != melody_track and near and n.pitch < median(m.pitch for m in near) - FAR_BELOW
    showing = line
    while gone := {(n.start, n.pitch) for n in showing if low(n)}:  # with these gone, lower ones can show through
        backing += [n for n in notes if (n.start, n.pitch) in gone]
        notes = [n for n in notes if (n.start, n.pitch) not in gone]
        showing = skyline(notes, True, step)[0]
    return notes, backing


def pick(notes, top, edits, bar, step=0):
    """One part's line, as skyline() picks it, changed by this part's passage edits (see passage.py).

    Returns (line, leftover, left_out, ends): leftover goes on to the next part; left_out are the notes the
    edits took away from this part, which no part takes; ends are what they cut off notes that go on into a
    passage where this part is left out.
    """
    key = lambda n: (n.start, n.pitch)  # noqa: E731  arrange() keeps one note per start and pitch
    banned, silent = set(), []
    for e in edits:
        a, b = e.ticks(bar)
        if e.choice == "leave_out":
            silent.append((a, b))
            continue
        usable = [n for n in notes if key(n) not in banned]
        taken = {key(n) for n in skyline(usable, top, step)[0] if a <= n.start < b}
        if any(a <= n.start < b and key(n) not in taken for n in usable):  # else there is no other note
            banned |= taken
    line, rest = skyline([n for n in notes if key(n) not in banned], top, step)
    left_out = [n for n in notes if key(n) in banned]  # the notes it gave up: no other part takes them
    ends = []
    for a, b in silent:
        left_out += [n for n in line if a <= n.start < b]
        line = [n for n in line if not a <= n.start < b]
        for n in line:
            if n.start < a < n.end:
                ends.append(replace(n, start=a))
                n.end = a  # a note from before the passage stops where it starts
    return line, rest, left_out, ends


def fill_gaps(lead, other, bar, end):
    """Move the other notes that start where lead is silent for a bar or more into lead.

    end is the song's end, so a silence at the end counts too. A moved note stops where lead comes
    back in. Returns (lead, other, filled), filled being the (start, end) ticks of each silence
    that got notes.
    """
    silences, last = [], 0
    for start, stop in sorted((n.start, n.end) for n in lead) + [(end, end)]:
        if start - last >= bar:
            silences.append((last, start))
        last = max(last, stop)
    moved, kept, filled = [], [], set()
    for n in other:
        gap = next((g for g in silences if g[0] <= n.start < g[1]), None)
        if gap:
            n.end = min(n.end, gap[1])
            moved.append(n)
            filled.add(gap)
        else:
            kept.append(n)
    return lead + moved, kept, sorted(filled)


def arrange(notes, tempos, mode="melody", grid=24, melody_track=None, beat=(4, 4), fill=False, edits=(),
            unsure=(), recording=False):
    """Snap to the grid, fold into range and split into parts.

    Returns (parts, tempos, log): parts is [melody] or [melody, chord1, chord2], each a list of
    non-overlapping Notes; chord1 is the inner voice and chord2 the bass. Both play softer than the melody and leave
    out notes that clash with it, and chord1 stays below it. A note's volume is the tune's there. tempos is
    [(tick, bpm)] with game-legal values; log counts what had to change, and log["left_out"] holds the
    notes the melody and chords leave out, without those an edit took away.
    mode "six" adds three softer parts, for a game that takes six: each plays the lowest note left at each moment,
    also what is left of notes the parts before it cut short. Why so: docs/editor-spec.md, section 7, Six parts.
    With fill, wherever melody_track is silent for a bar or more the melody comes from the other
    tracks, and log["filled"] lists those (start, end) ticks.
    edits: passage edits (passage.Edit or dicts), each changing one part's notes for some bars.
    unsure: notes heard less surely, which only the three softer parts of "six" take.
    recording: the notes were heard, not read. Notes ring on there, so the tune may step down while its last note
    sounds (STEP_DOWN), low backing stays out of its gaps (without_backing), short notes last a grid step, and
    quick slides go just before their note (join_slides).
    """
    if mode not in MODES:
        raise ValueError("mode must be 'melody', 'chords' or 'six'")
    edits = as_edits(edits, mode)
    log = Counter()

    def snap(notes, log):
        seen, pool = set(), []
        lost = {id(n) for n in crowded(notes, grid)} if recording else ()
        for n in notes:
            start, end = round(n.start / grid) * grid, round(n.end / grid) * grid
            if end <= start:
                if not recording or id(n) in lost:
                    log["too_short"] += 1 + bool(n.slide)
                    continue
                end = start + grid
            pitch = n.pitch
            while pitch < LOW:
                pitch += 12
            while pitch > HIGH:
                pitch -= 12
            log["folded"] += pitch != n.pitch
            if (start, pitch) not in seen:  # the same note doubled on several tracks
                seen.add((start, pitch))
                pool.append(Note(start, end, pitch, n.track, n.volume, slide=n.slide))
        return pool
    if recording:
        notes = join_slides(notes, grid, tempos[0][1] if tempos else 120)
    pool = snap(sorted(notes, key=lambda n: n.track != melody_track), log)  # melody track wins doublings
    unsure = snap(unsure, Counter())
    if not pool:
        raise ValueError("no playable notes found")

    bar = TPQN * 4 * beat[0] // beat[1]
    shift = min(n.start for n in pool) // bar * bar  # drop whole empty bars only, keeping bar lines
    log["empty_bars"] = shift // bar
    for n in pool + unsure:
        n.start -= shift
        n.end -= shift
    end = max(n.end for n in pool)
    unsure = [replace(n, end=min(n.end, end)) for n in unsure if 0 <= n.start < end]  # the song stays as long

    by_tick = {}
    for t, bpm in tempos:
        bpm = round(bpm)
        legal = min(255, max(32, bpm))
        log["tempo_clamped"] += legal != bpm
        by_tick[max(0, round(t / grid) * grid - shift)] = legal  # the later of two at one tick wins
    tempo_out, current = [], 120  # the game starts at t120
    for tick in sorted(by_tick):
        if tick < end and by_tick[tick] != current:
            tempo_out.append((tick, by_tick[tick]))
            current = by_tick[tick]

    if melody_track is None:
        lead, other = pool, []
    else:
        lead = [n for n in pool if n.track == melody_track]
        other = [n for n in pool if n.track != melody_track]
        if not lead:
            raise ValueError(f"track {melody_track} has no notes")
        if fill:
            lead, other, log["filled"] = fill_gaps(lead, other, bar, end)
    step = STEP_DOWN if recording else 0
    if recording:
        lead, backing = without_backing(lead, step, 2 * bar, melody_track)
        other = other + backing

    def edits_of(part):
        return [e for e in edits if e.part == part]

    def whole_line(notes, top, part, step=0):  # also where an edit leaves the part out: others keep their notes there
        return pick(notes, top, [e for e in edits_of(part) if e.choice != "leave_out"], bar, step)[0]
    melody, rest, left_out, ends = pick(lead, True, edits_of("melody"), bar, step)
    parts = [melody]
    if mode != "melody":
        tune = whole_line(lead, True, "melody", step)
        fits, harsh = apart(rest + other, tune)
        bass, rest, gone, cut = pick(fits, False, edits_of("chord2"), bar)
        low = whole_line(fits, False, "chord2")
        starts = [m.start for m in tune]
        fits, harsh = apart([under(n, tune, starts) for n in rest + harsh], tune)  # as they sound once moved
        fits, harsher = apart(fits, low)
        inner, rest, more, off = pick(fits, True, edits_of("chord1"), bar)
        rest = unmoved(rest + harsh + harsher)
        parts += [[softer(n, BACKING_VOLUME) for n in line] for line in (inner, bass)]
        left_out += gone + unmoved(more)
        ends += cut + unmoved(off)
    else:
        rest += other
    log["dropped"] = len(rest) + len(left_out)
    # For the window's Full music; what an edit took away stays out.
    log["left_out"] = [softer(n, EXTRA_VOLUME) for n in rest]
    if mode == "six":
        gone = {(n.start, n.pitch) for n in left_out}  # whole notes, also where the part had cut them short
        left = uncovered(uncovered([n for n in pool if (n.start, n.pitch) not in gone], left_out, ends)
                         + uncovered(unsure, pool), *parts, unmoved(inner))
        left, harsh = apart(left, tune)
        left, harsher = apart(left, low)
        for _ in range(3):
            line, _ = skyline(left, top=False)
            left = uncovered(left, line)
            parts.append([softer(n, EXTRA_VOLUME) for n in line])
        whole = {(n.start, n.end, n.pitch) for n in rest}
        log["dropped"] = len(left_out) + sum((n.start, n.end, n.pitch) in whole
                                               for n in left + harsh + harsher)
    if recording:
        gone = {(n.start, n.pitch) for n in left_out}  # last, so that nothing fills in for what the slides cut
        parts[0], unplayed = write_slides(melody, [n for n in pool if n.slide and (n.start, n.pitch) not in gone], grid)
        log["dropped"] += len(unplayed)
        log["left_out"] += [softer(n, EXTRA_VOLUME) for n in unplayed]
    return parts, tempo_out, log


def voices(notes):
    """Notes as lines that each play one note at a time, as many as it takes; each note goes, whole, to the
    first line that is silent when it starts."""
    lines = []
    for n in sorted(notes, key=lambda n: (n.start, -n.pitch)):
        line = next((line for line in lines if line[-1].end <= n.start), None)
        if line is None:
            lines.append([n])
        else:
            line.append(n)
    return lines
