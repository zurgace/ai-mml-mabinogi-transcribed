"""Read a MIDI file and arrange it into one-note-at-a-time Mabinogi parts."""
import re
from collections import Counter
from dataclasses import dataclass, replace

import mido

from .passage import MODE_PARTS, as_edits

TPQN = 96  # ticks per quarter note, as 3MLE, MabiIcco and Musical Nexus Editor use
# The parts in the order they pick their notes: the tune, then the lowest note left, the highest left, and so on.
PICK_ORDER = {"melody": ("melody",), "chords": ("melody", "chord2", "chord1"),
              "six": ("melody", "bass1", "treble2", "bass2", "treble3", "bass3")}
LOW_PARTS = ("chord2", "bass1", "bass2", "bass3")
LOW, HIGH = 24, 108  # o1c..o8c as MIDI numbers: the game plays nothing above n96 (o8c)


@dataclass
class Note:
    start: int
    end: int
    pitch: int
    track: int = 0
    volume: int = 8  # v0 to v15, as MML sets it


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


def skyline(notes, top=True):
    """Keep one note at a time, the highest (or lowest) winning. Returns (line, leftover).

    The line holds copies, since a note can be cut short there; the notes given are not changed.
    """
    line, rest = [], []
    for n in sorted(notes, key=lambda n: (n.start, -n.pitch if top else n.pitch)):
        last = line[-1] if line else None
        if last and last.end > n.start:
            wins = n.pitch >= last.pitch if top else n.pitch <= last.pitch
            if wins and last.start < n.start:
                last.end = n.start  # the new note cuts the one it interrupts
                line.append(replace(n))
            else:
                rest.append(n)
        else:
            line.append(replace(n))
    return line, rest


def pick(notes, top, edits, bar):
    """One part's line, as skyline() picks it, changed by this part's passage edits (see passage.py).

    Returns (line, leftover, left_out): leftover goes on to the next part; left_out are the notes the
    edits took away from this part, which no part takes.
    """
    key = lambda n: (n.start, n.pitch)  # noqa: E731  arrange() keeps one note per start and pitch
    banned, silent = set(), []
    for e in edits:
        a, b = e.ticks(bar)
        if e.choice == "leave_out":
            silent.append((a, b))
            continue
        usable = [n for n in notes if key(n) not in banned]
        taken = {key(n) for n in skyline(usable, top)[0] if a <= n.start < b}
        if any(a <= n.start < b and key(n) not in taken for n in usable):  # else there is no other note
            banned |= taken
    line, rest = skyline([n for n in notes if key(n) not in banned], top)
    left_out = [n for n in notes if key(n) in banned]  # the notes it gave up: no other part takes them
    for a, b in silent:
        left_out += [n for n in line if a <= n.start < b]
        line = [n for n in line if not a <= n.start < b]
        for n in line:
            if n.start < a < n.end:
                n.end = a  # a note from before the passage stops where it starts
    return line, rest, left_out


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


def arrange(notes, tempos, mode="melody", grid=24, melody_track=None, beat=(4, 4), fill=False, edits=()):
    """Snap to the grid, fold into range and split into parts.

    Returns (parts, tempos, log): parts is [melody], [melody, chord1, chord2] or, in six mode, [melody,
    treble2, treble3, bass1, bass2, bass3], each a list of non-overlapping Notes; chord1 is the inner voice
    and chord2 the bass. tempos is
    [(tick, bpm)] with game-legal values; log counts what had to change, and log["left_out"] holds the
    notes no part took, without those an edit took away.
    With fill, wherever melody_track is silent for a bar or more the melody comes from the other
    tracks, and log["filled"] lists those (start, end) ticks.
    edits: passage edits (passage.Edit or dicts), each changing one part's notes for some bars.
    """
    if mode not in MODE_PARTS:
        raise ValueError("mode must be 'melody', 'chords' or 'six'")
    edits = as_edits(edits, mode)
    log, seen, pool = Counter(), set(), []
    for n in sorted(notes, key=lambda n: n.track != melody_track):  # melody track wins doublings
        start, end = round(n.start / grid) * grid, round(n.end / grid) * grid
        if end <= start:
            log["too_short"] += 1
            continue
        pitch = n.pitch
        while pitch < LOW:
            pitch += 12
        while pitch > HIGH:
            pitch -= 12
        log["folded"] += pitch != n.pitch
        if (start, pitch) not in seen:  # the same note doubled on several tracks
            seen.add((start, pitch))
            pool.append(Note(start, end, pitch, n.track))
    if not pool:
        raise ValueError("no playable notes found")

    bar = TPQN * 4 * beat[0] // beat[1]
    shift = min(n.start for n in pool) // bar * bar  # drop whole empty bars only, keeping bar lines
    log["empty_bars"] = shift // bar
    for n in pool:
        n.start -= shift
        n.end -= shift
    end = max(n.end for n in pool)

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
    lines, rest, left_out = {}, lead, []
    for part in PICK_ORDER[mode]:
        lines[part], rest, gone = pick(rest, part not in LOW_PARTS, [e for e in edits if e.part == part], bar)
        left_out += gone
        if part == "melody":
            rest += other
    parts = [lines[part] for part in MODE_PARTS[mode]]
    log["dropped"] = len(rest) + len(left_out)
    log["left_out"] = rest  # for the window's Full music; what an edit took away stays out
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
