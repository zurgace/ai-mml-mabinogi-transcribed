"""Spell parts as compact Mabinogi MML and write Musical Nexus Editor (.mne) files."""
from functools import lru_cache

from .midi import TPQN

WHOLE = TPQN * 4
LENGTHS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64)  # l-values that are whole numbers of ticks
TOKENS = [(n, dot) for n in LENGTHS for dot in (False, True)]
TICKS = {(n, dot): WHOLE // n * (3 if dot else 2) // 2 for n, dot in TOKENS}
NAMES = ("c", "c+", "d", "d+", "e", "f", "f+", "g", "g+", "a", "a+", "b")
GAME_DEFAULT = (4, False)  # l4, like o4 and t120, needs no command

# Characters per part (melody, chord 1, chord 2) by Composing rank, song part included.
# Community data from the Mabinogi World Wiki "Compose" page; rank 2 is from an older guide and
# rank 3 is unknown. Not checked in game: pass exact numbers as limits when in doubt.
RANK_LIMITS = {
    "F": (400, 200, 100), "E": (500, 200, 100), "D": (600, 250, 150), "C": (650, 250, 200),
    "B": (700, 300, 200), "A": (750, 300, 200), "9": (800, 350, 200), "8": (850, 400, 200),
    "7": (900, 400, 200), "6": (950, 450, 200), "5": (1050, 550, 300), "4": (1100, 600, 350),
    "2": (1150, 700, 400), "1": (1200, 800, 500),
}

_tables = {}


def suffix(tok, default):
    n, dot = tok
    if tok == default:
        return ""
    if dot and default == (n, False):
        return "."
    return f"{n}." if dot else str(n)


def split(ticks, default, per_token, unit):
    """Length tokens adding up to `ticks` in the fewest characters, longest first.

    per_token is what each token costs besides its length digits ('r', or a note name plus '&').
    Only tokens that are multiples of `unit` are used, which keeps the table small.
    """
    options = [(tok, TICKS[tok] // unit, per_token + len(suffix(tok, default)))
               for tok in TOKENS if TICKS[tok] % unit == 0]
    table = _tables.setdefault((default, per_token, unit), [(0, None)])
    n = ticks // unit
    while len(table) <= n:
        x = len(table)
        table.append(min((table[x - k][0] + c, tok) for tok, k, c in options if k <= x))
    toks = []
    while n:
        tok = table[n][1]
        toks.append(tok)
        n -= TICKS[tok] // unit
    return sorted(toks, key=TICKS.get, reverse=True)


@lru_cache(maxsize=None)
def note_text(ticks, name, default, unit):
    return "&".join(name + suffix(t, default) for t in split(ticks, default, len(name) + 1, unit))


@lru_cache(maxsize=None)
def rest_text(ticks, default, unit):
    return "".join("r" + suffix(t, default) for t in split(ticks, default, 1, unit))


def move_text(old, new):
    arrows = (">" if new > old else "<") * abs(new - old)
    return arrows if len(arrows) <= len(f"o{new}") else f"o{new}"


def spell(events, default, unit):
    """One part's MML for a given default length, choosing octave moves with the fewest characters."""
    cost, back = {4: 0}, []  # octave -> characters so far; per note, octave -> (previous octave, name)
    for e in events:
        if e[0] != "n":
            continue
        ticks, pitch = e[1], e[2]
        octave, pc = pitch // 12 - 1, pitch % 12
        choices = [(octave, NAMES[pc])]
        if pc == 0 and octave > 1:
            choices.append((octave - 1, "b+"))  # B sharp: the next C without an octave move
        if pc == 11 and octave < 8:
            choices.append((octave + 1, "c-"))  # C flat: the B below
        new, links = {}, {}
        for o, name in choices:
            body = len(note_text(ticks, name, default, unit))
            for prev, c in cost.items():
                total = c + len(move_text(prev, o)) + body
                if total < new.get(o, float("inf")):
                    new[o], links[o] = total, (prev, name)
        cost = new
        back.append(links)
    o, path = min(cost, key=cost.get), []
    for links in reversed(back):
        prev, name = links[o]
        path.append((o, name))
        o = prev
    path.reverse()

    out, octave, notes = [], 4, iter(path)
    if default != GAME_DEFAULT:
        out.append(f"l{default[0]}{'.' if default[1] else ''}")
    for e in events:
        if e[0] == "t":
            out.append(f"t{e[1]}")
        elif e[0] == "r":
            out.append(rest_text(e[1], default, unit))
        else:
            o, name = next(notes)
            out.append(move_text(octave, o) + note_text(e[1], name, default, unit))
            octave = o
    return "".join(out)


def timeline(notes, tempos=()):
    """Events for one part: ('t', bpm), ('r', ticks) or ('n', ticks, pitch).

    Tempo is global in game, so a change that falls inside a note moves to that note's start
    rather than splitting it; the parts stay together either way. Returns (events, moved).
    """
    events, now, moved, queue = [], 0, 0, list(tempos)

    def tempo(bpm):
        if events and events[-1][0] == "t":
            events.pop()  # two changes at one spot: the later wins
        events.append(("t", bpm))

    for n in notes + [None]:
        start = n.start if n else float("inf")
        while queue and queue[0][0] <= start:
            tick, bpm = queue.pop(0)
            if tick > now:
                events.append(("r", tick - now))
                now = tick
            tempo(bpm)
        if n is None:
            break
        if start > now:
            events.append(("r", start - now))
        while queue and queue[0][0] < n.end:
            tempo(queue.pop(0)[1])
            moved += 1
        events.append(("n", n.end - start, n.pitch))
        now = n.end
    return events, moved


def encode(parts, tempos=()):
    """MML text for each part, tempo commands in the melody. Returns (texts, tempos_moved)."""
    timelines = [timeline(p, tempos if i == 0 else ()) for i, p in enumerate(parts)]
    durations = [e[1] for events, _ in timelines for e in events if e[0] != "t"]
    units = [t for t in sorted(set(TICKS.values())) if all(d % t == 0 for d in durations)]
    if not units:
        raise ValueError("note lengths must sit on a grid of 1/64 notes or coarser")
    unit = units[-1]
    defaults = [GAME_DEFAULT] + [t for t in TOKENS if TICKS[t] % unit == 0 and t != GAME_DEFAULT]
    texts = [min((spell(events, d, unit) for d in defaults), key=len) for events, _ in timelines]
    return texts, timelines[0][1] if timelines else 0


def lowest_rank(chars):
    """The lowest Composing rank whose limits (song part included) fit these part lengths."""
    for rank, limits in RANK_LIMITS.items():
        if all(c <= lim for c, lim in zip(chars, limits)):
            return rank
    return None


def clipboard(texts):
    """The text the game's Compose skill reads with "Read from the Clipboard"."""
    return "MML@" + ",".join((list(texts) + ["", "", ""])[:3]) + ";"


def write_mne(path, texts, title="", beat=(4, 4)):
    """Write a one-part Musical Nexus Editor project (layout copied from files MNE saves)."""
    head = [
        ("FORMAT", "MNE"), ("MODE", "mabinogi"), ("TITLE", " ".join(title.split())),
        ("AUTHOR", ""), ("SOURCE", ""), ("MEMO", ""), ("TPQN", TPQN), ("BEAT", f"{beat[0]}/{beat[1]}"),
        ("PART 1 NAME", "Part 1"), ("PART 1 INSTRUMENT", 21), ("PART 1 MUTE", 0),  # 21 = Piano
        ("PART 1 PANPOT", 64), ("PART 1 VOLUME", 100), ("PART 1 VISIBLE", 1),
        ("PART 1 START_DELTA", 0), ("PART 1 START_SONG_DELTA", 0), ("PART 1 ATTACK_DELAY", 0),
        ("PART 1 ATTACK_SONG_DELAY", 0), ("PART 1 DISABLE_NOPT", 0),
        ("PART 1 TEMPO_ONLY_MELODY", 0), ("PART 1 SONG_ENABLED", 0), ("PART 1 SONG_VOICE", 120),
        ("PART 1 SONGBIRD_ENABLED", 0), ("PART 1 SONGBIRD", 14),
    ]
    fields = (list(texts) + ["", "", ""])[:3] + [""]  # melody, chord 1, chord 2, song (unused)
    wrapped = ["\n".join(t[i:i + 70] for i in range(0, len(t), 70)) for t in fields]
    lines = [f"// {k}: {v}" for k, v in head] + ["MML@" + ",".join(wrapped) + ";"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
