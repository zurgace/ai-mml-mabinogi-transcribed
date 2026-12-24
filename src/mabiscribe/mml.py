"""Spell parts as compact Mabinogi MML and write MabiIcco (.mmi) or Musical Nexus Editor (.mne) files."""
from bisect import bisect_right
from collections import Counter
from functools import lru_cache

from .midi import TPQN

WHOLE = TPQN * 4
LENGTHS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64)  # l-values that are whole numbers of ticks
TOKENS = [(n, dot) for n in LENGTHS for dot in (False, True)]
TICKS = {(n, dot): WHOLE // n * (3 if dot else 2) // 2 for n, dot in TOKENS}
NAMES = ("c", "c+", "d", "d+", "e", "f", "f+", "g", "g+", "a", "a+", "b")
GAME_DEFAULT = (4, False)  # l4, like o4 and t120, needs no command

# Characters per part (melody, chord 1, chord 2) by Composing rank, song part included:
# the game's limits as the MabiIcco editor uses them (its properties/rank.properties).
RANK_LIMITS = {
    "Practice": (200, 100, 0), "F": (400, 200, 100), "E": (500, 200, 100), "D": (600, 250, 150),
    "C": (650, 250, 200), "B": (700, 300, 200), "A": (750, 300, 200), "9": (800, 350, 200),
    "8": (850, 400, 200), "7": (900, 400, 200), "6": (950, 450, 200), "5": (1000, 500, 250),
    "4": (1050, 550, 300), "3": (1100, 600, 350), "2": (1150, 700, 400), "1": (1200, 800, 500),
}

# A text with six parts, for a game that takes six: the three high ones (melody, chord 1, extra 3), then the three
# low ones (chord 2, extra 1, extra 2), so that game can tell them apart. The numbers count the window's tabs.
SIX_ORDER = (0, 1, 5, 2, 3, 4)
EXTRA_TRACK = "Extra parts"  # the second track of a .mmi file with six parts; the first is the Mabi parts

_tables = {}


def rank_limits(rank, exclude_song=False):
    """A rank's limits. Leaving out the song part gives each part a third of the melody limit more."""
    limits = RANK_LIMITS[rank]
    return tuple(x + limits[0] // 3 * exclude_song for x in limits)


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


@lru_cache(maxsize=None)
def move_text(old, new):
    arrows = (">" if new > old else "<") * abs(new - old)
    return arrows if len(arrows) <= len(f"o{new}") else f"o{new}"


@lru_cache(maxsize=64)  # the ways to arrange a song share most of their parts
def shortest(events, unit):
    """One part's MML, with the default length that takes the fewest characters (the first one, on a tie).

    Spelling a part is slow, so first count the least each default could take: its lengths, and the octave moves
    as if lengths were free. Then spell only the defaults that could still win: one or two, not all 24.
    """
    defaults = [GAME_DEFAULT] + [t for t in TOKENS if TICKS[t] % unit == 0 and t != GAME_DEFAULT]
    held, rests = (Counter(e[1] for e in events if e[0] == kind) for kind in "nr")
    fixed = sum(len(f"{e[0]}{e[1]}") if e[0] in "tv" else e[0] == "&" for e in events)
    fixed += octaves(events, lambda ticks, name: len(name) - 1)[0]

    def least(d):
        return (fixed + (d != GAME_DEFAULT) * len(f"l{d[0]}{'.' * d[1]}")
                + sum(k * len(note_text(ticks, "c", d, unit)) for ticks, k in held.items())
                + sum(k * len(rest_text(ticks, d, unit)) for ticks, k in rests.items()))
    best = None
    for chars, i in sorted((least(d), i) for i, d in enumerate(defaults)):
        if best and chars > best[0]:
            break
        text = spell(events, defaults[i], unit)
        best = min(best or (len(text), i, text), (len(text), i, text))
    return best[2]


def octaves(events, chars):
    """The octave and name to write each note with, so that the octave moves and the notes take the fewest
    characters: (how many, [(octave, name)]). chars(ticks, name) is what a note takes without its move."""
    # octave -> characters so far; per note, octave -> (previous octave, name)
    cost, back, tied = {4: 0}, [], False
    for e in events:
        if e[0] == "&":
            tied = True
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
            body = chars(ticks, name)
            for prev, c in cost.items():
                if tied and prev != o:
                    continue  # no octave move between a tie and its note
                total = c + len(move_text(prev, o)) + body
                if total < new.get(o, float("inf")):
                    new[o], links[o] = total, (prev, name)
        cost, tied = new, False
        back.append(links)
    o, path = min(cost, key=cost.get), []
    total = cost[o]
    for links in reversed(back):
        prev, name = links[o]
        path.append((o, name))
        o = prev
    return total, path[::-1]


def spell(events, default, unit):
    """One part's MML for a given default length."""
    path = octaves(events, lambda ticks, name: len(note_text(ticks, name, default, unit)))[1]
    out, octave, notes = [], 4, iter(path)
    if default != GAME_DEFAULT:
        out.append(f"l{default[0]}{'.' if default[1] else ''}")
    for e in events:
        if e[0] in ("t", "v"):
            out.append(f"{e[0]}{e[1]}")
        elif e[0] == "&":
            out.append("&")
        elif e[0] == "r":
            out.append(rest_text(e[1], default, unit))
        else:
            o, name = next(notes)
            out.append(move_text(octave, o) + note_text(e[1], name, default, unit))
            octave = o
    return "".join(out)


def place(parts, tempos):
    """Which part carries each tempo change in game MML.

    A 't' in any part sets the tempo for all three (MabiIcco's MusicQ rule), so each change goes in
    one part: where it needs the fewest extra rests, melody first on a tie. Only when every part holds
    a note across it is the melody note split there. Returns (tempos for each part, notes split).
    """
    carried, split = [[] for _ in parts], set()
    starts = [[n.start for n in p] for p in parts]
    tails = [0] * len(parts)  # the last trailing tempo placed in each part
    for tick, bpm in tempos:
        options = []
        for i, p in enumerate(parts):
            k = bisect_right(starts[i], tick)
            before = p[k - 1] if k else None
            if before and before.start < tick < before.end:
                continue  # a note sounds across the change here
            if before and before.start == tick:
                edge = tick  # the change goes right before this note
            else:
                edge = before.end if before else 0  # where the rest it falls in starts
            if k < len(p) or edge == tick:
                options.append((edge != tick, 0, i))  # before a note: splits a rest, or nothing
            else:
                options.append((2, tick - max(edge, tails[i]), i))  # after the last note: rests to it
        if options:
            cost, _, i = min(options)
            tails[i] = tick if cost == 2 else tails[i]
        else:
            i = 0
            split.add(bisect_right(starts[0], tick))  # the melody note it falls in
        carried[i].append((tick, bpm))
    return carried, len(split)


def timeline(notes, tempos=(), game=True):
    """Events for one part: ('t', bpm), ('r', ticks), ('n', ticks, pitch), ('v', volume) or ('&',).

    Every tempo change lands on its tick. One that falls inside a note splits it: in files the
    pieces are tied ('&'), the way MabiIcco saves them; for the game the rest of the note is
    silent (v0) and the volume comes back before the next note, the way MabiIcco exports it.
    A 'v' goes before each note whose volume differs from the one before (the game starts at v8).
    """
    events, now, queue, volume = [], 0, list(tempos), 8
    for n in notes + [None]:
        start = n.start if n else float("inf")
        while queue and queue[0][0] <= start:
            tick, bpm = queue.pop(0)
            if tick > now:
                events.append(("r", tick - now))
                now = tick
            events.append(("t", bpm))
        if n is None:
            break
        if start > now:
            events.append(("r", start - now))
        if n.volume != volume:
            events.append(("v", n.volume))
            volume = n.volume
        at = start
        while queue and queue[0][0] < n.end:
            tick, bpm = queue.pop(0)
            events += [("n", tick - at, n.pitch), ("t", bpm)]
            if not game:
                events.append(("&",))
            elif volume:
                events.append(("v", 0))
                volume = 0
            at = tick
        events.append(("n", n.end - at, n.pitch))
        now = n.end
    return events


def encode(parts, tempos=(), game=True):
    """MML for melody, chord 1 and chord 2, and how many melody notes a tempo change split. Extra parts after
    them are spelled apart, without the tempo changes, so the first three stay the same, letter for letter.

    game=True: what the game reads, each tempo change in one part (see place).
    game=False: what editors save, every tempo change in the melody. Also for a game that takes six parts,
    where a note held across a change goes on sounding.
    """
    if len(parts) > 3:
        texts, splits = encode(parts[:3], tempos, game)
        return texts + encode(parts[3:])[0], splits
    parts = list(parts) + [[] for _ in range(3 - len(parts))]
    carried, splits = place(parts, tempos) if game else ([list(tempos), [], []], 0)
    timelines = [timeline(p, t, game) for p, t in zip(parts, carried)]
    durations = [e[1] for events in timelines for e in events if e[0] in ("r", "n")]
    units = [t for t in sorted(set(TICKS.values())) if all(d % t == 0 for d in durations)]
    if not units:
        raise ValueError("note lengths must sit on a grid of 1/64 notes or coarser")
    unit = units[-1]
    return [shortest(tuple(events), unit) for events in timelines], splits


def lowest_rank(chars, exclude_song=False):
    """The lowest Composing rank whose limits fit these part lengths."""
    for rank in RANK_LIMITS:
        if all(c <= lim for c, lim in zip(chars, rank_limits(rank, exclude_song))):
            return rank
    return None


def clipboard(texts):
    """The text the game's Compose skill reads with "Read from the Clipboard"."""
    return "MML@" + ",".join((list(texts) + ["", "", ""])[:3]) + ";"


def clipboard_six(texts):
    """All six parts as one text, for a game that takes six. Mabinogi can't read it."""
    return "MML@" + ",".join(texts[i] for i in SIX_ORDER) + ";"


def write_mne(path, texts, title="", beat=(4, 4), author="", instrument=21):
    """Write a one-part Musical Nexus Editor project (layout copied from files MNE saves)."""
    if len(texts) > 4:
        raise ValueError("a .mne file holds only three parts, so save a score with six as .mmi")
    head = [
        ("FORMAT", "MNE"), ("MODE", "mabinogi"), ("TITLE", " ".join(title.split())),
        ("AUTHOR", " ".join(author.split())), ("SOURCE", ""), ("MEMO", ""), ("TPQN", TPQN), ("BEAT", f"{beat[0]}/{beat[1]}"),
        ("PART 1 NAME", "Part 1"), ("PART 1 INSTRUMENT", instrument), ("PART 1 MUTE", 0),
        ("PART 1 PANPOT", 64), ("PART 1 VOLUME", 100), ("PART 1 VISIBLE", 1),
        ("PART 1 START_DELTA", 0), ("PART 1 START_SONG_DELTA", 0), ("PART 1 ATTACK_DELAY", 0),
        ("PART 1 ATTACK_SONG_DELAY", 0), ("PART 1 DISABLE_NOPT", 0),
        ("PART 1 TEMPO_ONLY_MELODY", 0), ("PART 1 SONG_ENABLED", 0), ("PART 1 SONG_VOICE", 120),
        ("PART 1 SONGBIRD_ENABLED", 0), ("PART 1 SONGBIRD", 14),
    ]
    fields = (list(texts) + ["", "", "", ""])[:4]  # melody, chord 1, chord 2, song
    wrapped = ["\n".join(t[i:i + 70] for i in range(0, len(t), 70)) for t in fields]
    lines = [f"// {k}: {v}" for k, v in head] + ["MML@" + ",".join(wrapped) + ";"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def write_mmi(path, texts, tempos=(), title="", beat=(4, 4), exclude_song=False, author="", name="Track1",
              program=21):
    """Write a one-track MabiIcco score (.mmi), laid out the way MabiIcco saves one. Six parts take two tracks,
    as a track holds three and the song part."""
    tracks = [(name, texts)] if len(texts) <= 4 else [(name, texts[:3]), (EXTRA_TRACK, texts[3:])]
    lines = [
        "[mml-score]", "version=1", f"title={' '.join(title.split())}", f"author={' '.join(author.split())}",
        f"time={beat[0]}/{beat[1]}", "tempo=" + ",".join(f"{t}T{b}" for t, b in tempos),
    ]
    for name, texts in tracks:
        fields = (list(texts) + ["", "", "", ""])[:4]  # melody, chord 1, chord 2, song
        lines += [
            "mml-track=MML@" + ",".join(fields) + ";", f"name={' '.join(name.split())}", f"program={program}",
            f"songProgram={-2 if exclude_song else -1}", "panpot=64", "visible=true",  # -2: song part left out
        ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
