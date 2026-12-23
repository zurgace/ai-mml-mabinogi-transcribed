"""Read Mabinogi MML back into notes, the way the game plays it (docs/editor-spec.md, sections 3 and 5)."""
import re
from typing import NamedTuple

from .midi import TPQN, Note
from .mml import lowest_rank

WHOLE = TPQN * 4
LOWEST, HIGHEST = 12, 108  # n0 and n96 as MIDI notes: the game plays nothing outside them
STEPS = dict(c=0, d=2, e=4, f=5, g=7, a=9, b=11)
SHIFT = {"+": 1, "#": 1, "-": -1, "": 0}
PART_NAMES = ("melody", "chord 1", "chord 2", "song")
SIX_NAMES = ("melody", "treble 2", "treble 3", "bass 1", "bass 2", "bass 3")  # not Mabinogi's: see section 3.1
SIX_FITS = "six parts, which Mabinogi can't read: its score scrolls hold three"
# One token: a note, a command and its number, a tie, an octave step, or anything else.
TOKEN = re.compile(r"([a-g])([+#-]?)(\d*)(\.?)|([nrlotv])(\d*)(\.?)|(&)|([<>])|(\d+|.)", re.I | re.S)


class Spot(NamedTuple):
    """One command of a part's text: where it is, when it plays, and what is in force after it."""
    at: int  # its first character's index in the text
    end: int  # the index after its last character
    start: int  # the tick it starts at
    stop: int  # the tick after it; the same as start for a command that takes no time
    octave: int
    length: str  # the default length as typed, such as "8."
    volume: int


class MML(NamedTuple):
    texts: list  # each part's text, as written
    parts: list  # each part's notes
    tempos: list  # (tick, bpm) from every part, in time order
    problems: list  # (part index, or None for the MML@...; around the parts; index in that text; message)

    @property
    def six(self):
        """Whether it has six parts, for a game that takes them, and not Mabinogi's three and a song."""
        return len(self.texts) > 4


def read_part(text, spots=None):
    """One part's MML: (notes, tempos, problems).

    Notes are Note(start, end, MIDI note, volume=...) in ticks; a tied note is one long note.
    Tempos are (tick, bpm), problems (index in text, message). A problem never stops the reading.
    spots: a list to fill with a Spot for each command, to go between the text and the music.
    """
    notes, tempos, problems = [], [], []
    now, octave, default, volume, length = 0, 4, WHOLE // 4, 8, "4"
    tie = None  # (index of the '&', the note it holds)
    # Spaces and line breaks are dropped before reading, since .mne files wrap lines anywhere, even
    # inside a command; `keep` maps each remaining character back to its index in `text`.
    keep = [i for i, ch in enumerate(text) if not ch.isspace()]

    def ticks(digits, dot, at):
        n = default
        if digits:
            k = int(digits)
            if not 1 <= k <= 64:
                problems.append((at, f"length {k} is outside 1 to 64, so {min(max(k, 1), 64)} is used"))
                k = min(max(k, 1), 64)
            if WHOLE % k:
                problems.append((at, f"a 1/{k} note is not a whole number of ticks, so it is rounded down"))
            n = WHOLE // k
        return n * 3 // 2 if dot else n

    def octave_to(new, at):
        if not 0 <= new <= 8:
            problems.append((at, f"octave {new} is outside 0 to 8, so {min(max(new, 0), 8)} is used"))
            return min(max(new, 0), 8)
        if new == 0:
            problems.append((at, "octave 0 may not play in game"))
        return new

    for m in TOKEN.finditer("".join(text[i] for i in keep)):
        at, token = keep[m.start()], m.group()
        name, acc, digits, dot, cmd, value, cdot, amp, step, other = m.groups()
        cmd = cmd and cmd.lower()
        began = now
        if other:
            problems.append((at, f"{other!r} is not MML, so it is skipped"))
        elif amp:
            if tie or not notes or notes[-1].end != now:
                problems.append((at, "& does not follow a note, so it is skipped"))
            else:
                tie = (at, notes[-1])
        elif step:
            octave = octave_to(octave + (1 if step == ">" else -1), at)
        elif cmd in ("n", "l", "o", "t", "v") and not value:
            problems.append((at, f"{token!r} needs a number, so it is skipped"))
        elif cmd == "l":
            default, length = ticks(value, cdot, at), value + cdot
        elif cmd == "o":
            octave = octave_to(int(value), at)
        elif cmd == "v":
            volume = int(value)
            if volume > 15:
                problems.append((at, f"volume {volume} is above 15, so 15 is used"))
                volume = 15
        elif cmd == "t":
            bpm = int(value)
            if not 32 <= bpm <= 255:
                problems.append((at, f"tempo {bpm} is outside 32 to 255, so the game plays 120"))
                bpm = 120
            tempos.append((now, bpm))
        elif cmd == "r":
            if tie:
                problems.append((tie[0], "& is not followed by a note, so it is skipped"))
                tie = None
            now += ticks(value, cdot, at)
        else:  # a note: a letter, or n and a number at the default length
            if name:
                pitch, lasts = 12 * (octave + 1) + STEPS[name.lower()] + SHIFT[acc], ticks(digits, dot, at)
            else:
                pitch, lasts = int(value) + 12, default
            if not LOWEST <= pitch <= HIGHEST:
                problems.append((at, f"{token!r} is outside n0 to n96, which the game does not play"))
            if tie and tie[1].pitch == pitch:
                tie[1].end += lasts
            else:
                if tie:
                    problems.append((tie[0], "& is followed by a different note, so the notes play separately"))
                notes.append(Note(now, now + lasts, pitch, volume=volume))
            tie = None
            now += lasts
        if cmd in ("n", "o", "t", "v") and cdot:
            problems.append((keep[m.end() - 1], "a dot only follows a length, so it is skipped"))
        if spots is not None:
            spots.append(Spot(at, keep[m.end() - 1] + 1, began, now, octave, length, volume))
    if tie:
        problems.append((tie[0], "& is not followed by a note, so it is skipped"))
    return notes, tempos, problems


def read_mml(text):
    """A whole MML@melody,chord1,chord2; text, as the game's clipboard holds it (up to 4 parts, as in .mmi).
    With a fifth part it is a six-part text (SIX_NAMES), and any part missing from it is empty."""
    problems = []
    start = len(text) - len(text.lstrip())
    if text[start:start + 4].upper() == "MML@":
        start += 4
    else:
        problems.append((None, start, "the text does not start with MML@"))
    end = text.find(";", start)
    if end < 0:
        problems.append((None, len(text), "the text does not end with ;"))
        end = len(text)
    elif text[end + 1:].strip():
        problems.append((None, end + 1, "text after ; is ignored"))
    texts = text[start:end].split(",")
    if len(texts) > 6:
        problems.append((None, start + len(",".join(texts[:6])), "more than 6 parts; the rest are ignored"))
        texts = texts[:6]
    if len(texts) == 5:
        texts.append("")
    parts, tempos = [], []
    for i, part in enumerate(texts):
        notes, changes, found = read_part(part)
        parts.append(notes)
        tempos += changes
        problems += [(i, at, message) for at, message in found]
    return MML(texts, parts, sorted(tempos, key=lambda t: t[0]), problems)


def lengths(chars):
    """Each part's characters in words, such as "melody 20, chord 1 8, chord 2 4"."""
    return ", ".join(f"{name} {n}" for name, n in zip(SIX_NAMES if len(chars) > 3 else PART_NAMES, chars))


def report_lines(texts, problems, exclude_song=False, label=""):
    """Each part's characters, the lowest rank they fit, and the problems, as lines of text."""
    six = len(texts) > 4
    names = SIX_NAMES if six else PART_NAMES
    chars = [len("".join(t.split())) for t in texts[:6 if six else 3]] + [0] * (3 - len(texts))  # .mne wraps lines
    rank = lowest_rank(chars, exclude_song)
    lines = [f"{label}Characters: {lengths(chars)}, "
             + (f"fits rank {rank}" if rank else SIX_FITS if six else "over rank 1 limits")]
    for part, at, message in problems:
        where = (f"{names[part]}, character {at + 1}: " if part is not None
                 else "MML@...;: " if at is not None else "")
        lines.append(f"- {where}{message}")
    return lines


def check(text, exclude_song=False):
    """Check every MML@...; in a text: (report lines, whether there were problems)."""
    blocks = re.findall(r"MML@[^;]*;?", text, re.I)
    if not blocks:
        raise ValueError("there is no MML@ text in it")
    lines, found = [], False
    for i, block in enumerate(blocks, 1):
        mml = read_mml(block)
        lines += report_lines(mml.texts, mml.problems, exclude_song, f"Track {i}: " if len(blocks) > 1 else "")
        found = found or bool(mml.problems)
    return lines + ([] if found else ["No problems found."]), found
