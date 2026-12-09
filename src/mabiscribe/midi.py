"""Read a MIDI file and arrange it into one-note-at-a-time Mabinogi parts."""
from collections import Counter
from dataclasses import dataclass

import mido

TPQN = 96  # ticks per quarter note, as 3MLE, MabiIcco and Musical Nexus Editor use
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
                names[src] = track.name if len(mid.tracks) > 1 else f"channel {msg.channel}"
                key = (msg.channel, msg.note)
                if key in held:  # a note_off, or the same note struck again
                    notes.append(Note(held.pop(key), t, msg.note, src))
                if msg.type == "note_on" and msg.velocity > 0:
                    held[key] = t
    counts = Counter(n.track for n in notes)
    tracks = [{"index": i, "name": names[i], "notes": c} for i, c in sorted(counts.items())]
    return notes, sorted(tempos, key=lambda x: x[0]), beat or (4, 4), tracks


def skyline(notes, top=True):
    """Keep one note at a time, the highest (or lowest) winning. Returns (line, leftover)."""
    line, rest = [], []
    for n in sorted(notes, key=lambda n: (n.start, -n.pitch if top else n.pitch)):
        last = line[-1] if line else None
        if last and last.end > n.start:
            wins = n.pitch >= last.pitch if top else n.pitch <= last.pitch
            if wins and last.start < n.start:
                last.end = n.start  # the new note cuts the one it interrupts
                line.append(n)
            else:
                rest.append(n)
        else:
            line.append(n)
    return line, rest


def arrange(notes, tempos, mode="melody", grid=24, melody_track=None, beat=(4, 4)):
    """Snap to the grid, fold into range and split into parts.

    Returns (parts, tempos, log): parts is [melody] or [melody, chord1, chord2], each a list of
    non-overlapping Notes; chord1 is the inner voice and chord2 the bass. tempos is
    [(tick, bpm)] with game-legal values; log counts what had to change.
    """
    if mode not in ("melody", "chords"):
        raise ValueError("mode must be 'melody' or 'chords'")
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
    melody, rest = skyline(lead)
    parts = [melody]
    if mode == "chords":
        bass, rest = skyline(rest + other, top=False)
        inner, rest = skyline(rest)
        parts += [inner, bass]
    else:
        rest += other
    log["dropped"] = len(rest)
    return parts, tempo_out, log
