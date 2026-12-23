"""Scores: read and save .mmi and .mne files (docs/editor-spec.md, sections 4 and 6)."""
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import instruments
from .mml import EXTRA_TRACK, clipboard_six, encode, write_mmi, write_mne
from .read import SIX_NAMES, check, read_mml, report_lines

TYPES = (".mmi", ".mne")
MMI_KEYS = {"version", "title", "author", "time", "tempo", "mml-track", "name", "program", "songProgram",
            "panpot", "visible"}
NO_SONG_PART = "the song part is not read yet, so it is left out"


@dataclass
class Score:
    """One score scroll: the parts are melody, chord 1 and chord 2, each a list of Notes. In the window, more
    parts may follow: the three extra ones of Six parts, or Full music's other notes, which have no text."""
    title: str = ""
    author: str = ""
    beat: tuple = (4, 4)
    tempos: list = field(default_factory=list)  # (tick, bpm)
    parts: list = field(default_factory=lambda: [[], [], []])
    name: str = "Track1"
    program: int = 21  # the instrument; 21 is Piano in both .mmi and .mne
    exclude_song: bool = False  # the score leaves the song part out, which gives the parts more characters
    texts: list = None  # each part's MML as the window's typing boxes show it; None when nobody asked for it

    @property
    def named(self):
        """How many parts have a name and a text: 6 with Six parts, else 3."""
        return 6 if len(self.parts if self.texts is None else self.texts) == 6 else 3


def read_text(path):
    """A file's text. Japanese editors may save Shift_JIS; the MML itself is plain ASCII either way."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp932", errors="replace")


def read_score(path):
    """Read a .mmi or .mne file: (score, each part's MML as written, problems).

    Problems are (part, index, message) as read_mml gives them; (None, None, message) is about the file.
    """
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in TYPES:
        raise ValueError(f"a score must be a .mmi or .mne file, not {path.name}")
    text = read_text(path)
    score, problems = Score(), []
    if kind == ".mmi":
        mml, tempo_line = _read_mmi(text, score, problems)
    else:
        mml, tempo_line = _read_mne(text, score, problems), None
    if mml is None:
        problems.append((None, None, "there is no MML@ text in it"))
        return score, ["", "", ""], problems

    read = read_mml(mml)
    problems += read.problems
    n = 6 if len(read.texts) == len(SIX_NAMES) else 3
    if n == 3 and any(read.parts[3:]):
        problems.append((None, None, NO_SONG_PART))
    score.parts = (read.parts + [[], [], []])[:n]
    score.tempos = list(dict.fromkeys(read.tempos))  # files that repeat each change in every part
    if len({t for t, _ in score.tempos}) < len(score.tempos):
        problems.append((None, None, "two parts set different tempos at the same time"))
    if tempo_line is not None and tempo_line != score.tempos:
        problems.append((None, None, "the tempo line disagrees with the MML's tempo changes; the MML's are used"))
    return score, (read.texts + ["", "", ""])[:n], problems


def _read_mmi(text, score, problems):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or lines[0] != "[mml-score]":
        problems.append((None, None, "the file does not start with [mml-score]"))
    tracks, header, unknown = [], {}, []
    for line in lines[1:] if lines and lines[0] == "[mml-score]" else lines:
        key, _, value = line.partition("=")
        if key == "mml-track":
            tracks.append({})
        if key not in MMI_KEYS:
            unknown.append(key)
        elif key in ("version", "title", "author", "time", "tempo"):
            header[key] = value
        elif tracks:
            tracks[-1][key] = value
    if unknown:
        problems.append((None, None, f"ignored what it does not know: {', '.join(dict.fromkeys(unknown))}"))
    six = len(tracks) == 2 and tracks[1].get("name") == EXTRA_TRACK  # as write_mmi() saves six parts
    if len(tracks) > 1 and not six:
        problems.append((None, None, f"only the first of its {len(tracks)} tracks is read"))
    score.title, score.author = header.get("title", ""), header.get("author", "")
    score.beat = _beat(header.get("time", "4/4"), problems)
    tempo_line = None
    if header.get("tempo"):
        try:
            tempo_line = [tuple(map(int, t.split("T"))) for t in header["tempo"].split(",")]
        except ValueError:
            problems.append((None, None, f"tempo={header['tempo']} is not a list of tickTbpm"))
    if not tracks:
        return None, tempo_line
    track = tracks[0]
    score.name = track.get("name", score.name)
    score.program = _number(track, "program", score.program, problems)
    score.exclude_song = _number(track, "songProgram", -1, problems) == -2
    if six:
        halves = [read_mml(t["mml-track"]) for t in tracks]
        problems += [p for half in halves for p in half.problems if p[0] is None]
        if any(any(half.parts[3:]) for half in halves):  # added in another editor
            problems.append((None, None, NO_SONG_PART))
        return clipboard_six([t for half in halves for t in (half.texts + ["", "", ""])[:3]]), tempo_line
    return track["mml-track"], tempo_line


def _read_mne(text, score, problems):
    header = dict(re.findall(r"^//\s*([^:\n]+?)\s*:[ \t]*(.*?)\s*$", text, re.M))
    if header.get("MODE", "mabinogi").lower() != "mabinogi":
        problems.append((None, None, f"the file is made for {header['MODE']}, not Mabinogi"))
    score.title, score.author = header.get("TITLE", ""), header.get("AUTHOR", "")
    score.beat = _beat(header.get("BEAT", "4/4"), problems)
    score.program = _number(header, "PART 1 INSTRUMENT", score.program, problems)
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
    blocks = re.findall(r"MML@[^;]*;?", body, re.I)
    if len(blocks) > 1:
        problems.append((None, None, f"only the first of its {len(blocks)} parts' MML is read"))
    return blocks[0] if blocks else None


def _beat(text, problems):
    top, _, bottom = text.partition("/")
    if top.isdigit() and bottom.isdigit() and int(top) and int(bottom):
        return int(top), int(bottom)
    problems.append((None, None, f"the time signature {text!r} is not like 3/4, so 4/4 is used"))
    return 4, 4


def _number(fields, key, default, problems):
    try:
        return int(fields.get(key, default))
    except ValueError:
        problems.append((None, None, f"{key} is not a number, so {default} is used"))
        return default


def save_score(score, path, texts=None):
    """Save as .mmi or .mne, by the file name. Raises ValueError if a note length has no MML spelling, or for six
    parts in a .mne file, which holds three.

    texts: each part's MML as the player typed it, saved as it is instead of spelled again.
    """
    path = Path(path)
    texts = texts or encode(score.parts, score.tempos, game=False)[0]
    if path.suffix.lower() == ".mne":
        write_mne(path, texts, score.title, score.beat, score.author, score.program)
    elif path.suffix.lower() == ".mmi":
        write_mmi(path, texts, score.tempos, score.title, score.beat, score.exclude_song, score.author,
                  score.name, score.program)
    else:
        raise ValueError(f"a score must be saved as .mmi or .mne, not {path.name}")


def save_mml(text, path):
    """Save the one MML@...; in a text, such as a part copied from Musical Nexus, as a .mmi or .mne score.

    The parts are kept as written, minus spaces and line breaks, so the score plays as the game would.
    """
    path = Path(path)
    if path.suffix.lower() not in TYPES:
        raise ValueError(f"a score must be saved as .mmi or .mne, not {path.name}")
    blocks = re.findall(r"MML@[^;]*;?", text, re.I)
    if len(blocks) != 1:
        raise ValueError("there is no MML@ text in it" if not blocks else
                         f"it holds {len(blocks)} MML@ texts; save one part at a time")
    read = read_mml(blocks[0])
    texts = ["".join(t.split()) for t in read.texts]
    if path.suffix.lower() == ".mne":
        write_mne(path, texts, path.stem)
    else:
        write_mmi(path, texts, list(dict.fromkeys(read.tempos)), path.stem)


def score_from(text, title=""):
    """The first MML@...; in a text as a Score, with each part's text as written."""
    block = re.search(r"MML@[^;]*;?", text, re.I)
    if not block:
        raise ValueError("there is no MML@ text in it")
    read = read_mml(block.group())
    n = len(SIX_NAMES) if len(read.texts) == len(SIX_NAMES) else 3
    return Score(title, tempos=list(dict.fromkeys(read.tempos)), parts=(read.parts + [[], [], []])[:n],
                 texts=(read.texts + ["", "", ""])[:n])


def check_file(path, exclude_song=False):
    """mabiscribe check: (report lines, whether there were problems), for a score or any text with MML@...;."""
    if Path(path).suffix.lower() not in TYPES:
        return check(read_text(path), exclude_song)
    score, texts, problems = read_score(path)
    lines = report_lines(texts, problems, exclude_song or score.exclude_song)
    inst = instruments.instrument(score.program)
    lines += [f"Instrument: {inst.name} (number {inst.number})", *instruments.report(score.parts, inst)]
    return lines + ([] if problems else ["No problems found."]), bool(problems)
