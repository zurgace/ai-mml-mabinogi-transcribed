"""Passage edits: change which notes the parts take for a few bars, where the song sounds wrong.

`arrange()` in midi.py picks the notes with one rule for the whole song (the highest note is the
tune, and so on). An edit changes that rule for a range of bars. It is plain data, so the window,
the command line, an LLM agent or a small local model can all make one:

    {"first": 12, "last": 16, "part": "chord1", "choice": "next_note"}

- first, last: the bars it covers, counted from 1 in the score mabiscribe writes (after the empty
  bars at the start are removed), both included. A note belongs to the bar it starts in.
- part: "melody" (the tune), "chord1" (the higher backing part) or "chord2" (the low backing part).
  "chord1" and "chord2" are only there in chords mode ("Full music" and "Mabi parts" in the window).
  Six mode has "melody", "treble2" and "treble3" (high parts), and "bass1" to "bass3" (low parts).
- choice:
  - "next_note": the part takes the next note in line instead. For the tune and chord 1 that is
    the next note down; for chord 2, which takes the lowest note, the next note up. The note it
    gave up is left out, so a high instrument that covered the tune is gone, not moved to a
    backing part. The parts chosen after it (chord 2, then chord 1) lose the note it now takes.
    The same edit twice goes one more note along. Where there is no other note, nothing changes.
  - "leave_out": the part is silent there. The other parts keep the notes they had.

Edits apply in the order given. Nothing here depends on Qt; the window's buttons are in gui.py.
"""
from dataclasses import asdict, dataclass

PARTS = ("melody", "chord1", "chord2")
SIX = ("melody", "treble2", "treble3", "bass1", "bass2", "bass3")  # for games with six lines, not Mabinogi
MODE_PARTS = {"melody": PARTS[:1], "chords": PARTS, "six": SIX}  # the parts each way of arranging makes, in order
CHOICES = ("next_note", "leave_out")
# Plain words for the window and the report: the player knows no music.
PART_WORDS = {"melody": "the tune", "chord1": "the higher backing part", "chord2": "the low backing part",
              "treble2": "the 2nd high part", "treble3": "the 3rd high part", "bass1": "the lowest part",
              "bass2": "the 2nd low part", "bass3": "the 3rd low part"}
CHOICE_WORDS = {"next_note": "takes another note", "leave_out": "is left out"}


@dataclass(frozen=True)
class Edit:
    first: int
    last: int
    part: str
    choice: str

    def __post_init__(self):
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in (self.first, self.last)):
            raise ValueError("an edit's first and last bars must be whole numbers")
        if self.first < 1 or self.last < self.first:
            raise ValueError(f"an edit's bars must count from 1, with the last ({self.last}) not before the "
                             f"first ({self.first})")
        if self.part not in PART_WORDS:
            raise ValueError(f"an edit's part must be one of {', '.join(PART_WORDS)}, not {self.part!r}")
        if self.choice not in CHOICES:
            raise ValueError(f"an edit's choice must be one of {', '.join(CHOICES)}, not {self.choice!r}")

    def ticks(self, bar):
        """The ticks it covers, as (start, end), end excluded; bar is a bar's length in ticks."""
        return (self.first - 1) * bar, self.last * bar

    def as_dict(self):
        return asdict(self)

    def with_bars(self, first, last):
        return Edit(first, last, self.part, self.choice)


def as_edits(edits, mode="chords"):
    """Edit objects from Edits or dicts, checked; ValueError says what is wrong."""
    out = []
    for e in edits or ():
        if isinstance(e, dict):
            unknown = set(e) - {"first", "last", "part", "choice"}
            if unknown:
                raise ValueError(f"an edit has an unknown key {sorted(unknown)[0]!r}; "
                                 "its keys are first, last, part and choice")
            try:
                e = Edit(**e)
            except TypeError:
                raise ValueError("an edit needs first, last, part and choice") from None
        elif not isinstance(e, Edit):
            raise ValueError(f"an edit must be a dict with first, last, part and choice, not {e!r}")
        if e.part not in MODE_PARTS[mode]:
            needs = "chords" if e.part in PARTS else "six"
            raise ValueError(f"an edit of {e.part} needs {needs} mode: {mode} mode has only "
                             + ("the melody part" if mode == "melody" else ", ".join(MODE_PARTS[mode])))
        out.append(e)
    return out


def parse(text):
    """An edit from the command line's FIRST-LAST:PART:CHOICE, such as 12-16:chord1:next_note (or 12:...)."""
    try:
        bars, part, choice = text.split(":")
        first, _, last = bars.partition("-")
        return Edit(int(first), int(last or first), part.strip(), choice.strip())
    except ValueError as e:
        if "edit's" in str(e):
            raise
        raise ValueError(f"{text!r} is not an edit; write BARS:PART:CHOICE, such as 12-16:chord1:next_note") from None


# ---- The passage around "here", for the window ---------------------------------------------------

def around(bar):
    """The passage to change when the player paused in this bar (from 1): it and the bar before it,
    since people pause a moment after they hear something wrong."""
    return max(1, bar - 1), bar


def longer(passage, bars):
    """One bar more at each end, within the song's bars."""
    first, last = passage
    return max(1, first - 1), min(bars, last + 1) if bars else last + 1


def shorter(passage, here=None):
    """One bar less, from the end farther from `here` (the bar the player paused in); at least one bar."""
    first, last = passage
    if first == last:
        return passage
    here = first if here is None else here
    return (first, last - 1) if last - here >= here - first else (first + 1, last)
