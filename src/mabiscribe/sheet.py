"""Sheet music: a score as Humdrum **kern text, drawn by verovio (LGPL) as SVG. No Qt here."""
import os
import re
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import lru_cache
from multiprocessing import get_context, parent_process
from pathlib import Path

from . import instruments
from .midi import TPQN

NAMES = ("c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b")
# As the game's score scroll names its parts, then the three that Six parts adds.
TITLES = ("Melody", "Chord 1", "Chord 2", "Extra 1", "Extra 2", "Extra 3")
BAR = TPQN * 4
# Lengths that have a note value: whole to 1/128, dotted too (all multiples of 3 ticks), then triplets.
PLAIN = sorted({BAR // n * k // 2 for n in (1, 2, 4, 8, 16, 32, 64) for k in (2, 3)} | {3}, reverse=True)
TRIPLETS = (128, 64, 32, 16, 8, 4)
SCALE = 40  # verovio's size, in percent: a staff about 40 pixels high
INSTALL = "If you installed it from source: pip install verovio"
OUT = "#d00000"  # the colour of notes the instrument can't play
# Where a note, a rest and a bar line are in verovio's SVG, in its units: SCALE / 1000 of a pixel each.
NOTE = re.compile(r'<g id="([^"]+)" class="(?:note|rest|mRest)"[^>]*>.*?translate\((-?\d+)')
BAR_LINE = re.compile(r'class="barLine"[^>]*><path d="M(\d+)')
HEAD = 108  # half as wide as a note's head


def recip(ticks):
    """A length in ticks as kern writes it: 4 is a quarter note, 4. a dotted one, 12 an eighth-note triplet."""
    return str(BAR // ticks) if BAR % ticks == 0 else f"{BAR * 3 // 2 // ticks}."


def pieces(ticks):
    """Split a length into ones that have a note value, longest first, to be tied together."""
    out = []
    while ticks % 3 and ticks >= TRIPLETS[-1]:
        out.append(next(t for t in TRIPLETS if t <= ticks))
        ticks -= out[-1]
    while ticks >= 3:  # shortcut: a leftover under a 1/128 note is left out of the drawing; MML never makes one
        out.append(next(t for t in PLAIN if t <= ticks))
        ticks -= out[-1]
    return sorted(out, reverse=True)


def pitch(midi):
    """A MIDI note as kern writes it: c is middle C (60), cc the C above, C the C below."""
    octave, name = divmod(midi, 12)
    letters = NAMES[name]
    return letters[0] * (octave - 5) + letters if octave >= 5 else letters[0].upper() * (5 - octave) + letters[1:]


def tokens(notes, bar, bars, inst):
    """One part's notes and rests as {tick: token}, cut at bar lines and into note values, and tied.
    Notes the instrument can't play are marked (@), to be drawn red."""
    out, now = {}, 0
    for start, end, midi in [(n.start, n.end, n.pitch) for n in notes if n.volume] + [(bars * bar, 0, None)]:
        for a, b, m in ((now, start, None), (max(start, now), end, midi)):
            held = list(split(a, b, bar))
            for i, (tick, length) in enumerate(held):
                text = recip(length) + ("r" if m is None else pitch(m) + "@" * (not inst.low <= m <= inst.high))
                if m is not None and len(held) > 1:
                    text = "[" + text if i == 0 else text + ("]" if i == len(held) - 1 else "_")
                out[tick] = text
        now = max(now, end)
    return out


def split(a, b, bar):
    """(tick, length) pieces from tick a to b, cut at bar lines and into lengths that have a note value."""
    while a < b:
        cut = min(b, (a // bar + 1) * bar)
        for t in pieces(cut - a):
            yield a, t
            a += t
        a = cut


def kern(score):
    """The score as **kern text: a staff for each part that has notes, the melody on top, and the window's
    Full music's other notes under the game's three. Notes the instrument can't play are red. None if no notes."""
    parts = [(i, p) for i, p in enumerate(score.parts) if any(n.volume for n in p)][::-1]  # kern lists bottom up
    if not parts:
        return None
    bar = TPQN * 4 * score.beat[0] // score.beat[1]
    end = max(n.end for _, p in parts for n in p)
    bars = -(-end // bar)
    inst = instruments.instrument(score.program)
    columns = [tokens(p, bar, bars, inst) for _, p in parts]

    def every(text):
        return "\t".join([text] * len(parts))
    lines = ["!!!filter: autobeam", f'!!!RDF**kern: @ = marked note, color="{OUT}"', every("**kern"),
             "\t".join(f'*I"{TITLES[i] if i < score.named else "Other notes"}' for i, _ in parts),
             "\t".join("*clefG2" if sorted(n.pitch for n in p)[len(p) // 2] >= 60 else "*clefF4" for _, p in parts),
             every(f"*M{score.beat[0]}/{score.beat[1]}")]
    tempos = dict(score.tempos)
    for tick in sorted(set().union(*columns) | set(range(0, bars * bar, bar)) | set(tempos)):
        if tick % bar == 0:
            lines.append(every(f"={tick // bar + 1}"))
        if tick in tempos:
            lines.append(f"!!!OMD: \u2669 = {tempos[tick]}")  # a tempo mark: quarter notes a minute
        if any(tick in c for c in columns):
            lines.append("\t".join(c.get(tick, ".") for c in columns))
    return "\n".join(lines + [every("=="), every("*-")]) + "\n"


_held = {}  # in the process that draws: see hold()


def hold(text, width):
    """Lay out kern() text this many pixels wide. verovio keeps the last text, as another width of it needs only
    a new layout, which takes half as long. Raises ImportError when verovio is missing."""
    try:
        import verovio
    except ImportError:
        raise ImportError(INSTALL) from None
    if _held.get("drawn") == (text, width):
        return
    known = _held.get("drawn", (None,))[0] == text
    if not known:
        verovio.enableLog(verovio.LOG_OFF)
        _held["toolkit"] = verovio.toolkit(False)
    _held.pop("drawn", None)  # until it is done
    toolkit = _held["toolkit"]
    toolkit.setResourcePath(str(Path(verovio.__file__).parent / "data"))  # its default is lost in other threads
    # A page too low for two lines of music, so each line gets a page of its own.
    toolkit.setOptions({"pageWidth": width * 100 // SCALE, "pageHeight": 100, "adjustPageHeight": True, "scale": SCALE,
                        "pageMarginTop": 0, "pageMarginBottom": 35, "header": "none", "footer": "none",
                        "breaks": "auto", "svgFormatRaw": True})
    if known:
        toolkit.redoLayout()
    else:
        toolkit.loadData(text)
        _held["times"] = toolkit.renderToTimemap({"includeMeasures": True, "includeRests": True})
    _held["drawn"] = text, width


def pages(text, width=1000):
    """kern() text as sheet music this many pixels wide: (lines, marks, the tick it ends at).

    lines has each line of music from the top: (its SVG, a drawing Qt can show; its height; where its last bar
    ends), in pixels. marks has where each note and rest starts, in time order: (tick, x, index of its line).
    It stops the whole program while it works: see elsewhere().
    """
    hold(text, width)
    toolkit = _held["toolkit"]
    lines, found = [], {}
    for i in range(toolkit.getPageCount()):
        svg = flat(toolkit.renderToSVG(i + 1))
        left = int(re.search(r'class="page-margin" transform="translate\((\d+)', svg).group(1))
        found.update((id, ((left + int(x) + HEAD) * SCALE / 1000, i)) for id, x in NOTE.findall(svg))
        right = max((left + int(x)) * SCALE / 1000 for x in BAR_LINE.findall(svg))
        lines.append((svg.encode(), int(re.search(r'height="(\d+)', svg).group(1)), right))
    marks = []
    for quarter, ids in onsets(_held["times"]):
        spots = [found[id] for id in ids if id in found]
        if spots:
            x, line = min(spots)  # where the parts' notes line up
            marks.append((round(quarter * TPQN), x, line))
    return lines, marks, round(_held["times"][-1]["qstamp"] * TPQN)


def onsets(timemap):
    """When notes and rests start, from verovio's timemap: [(quarter notes from the start, their ids)]."""
    starts = [(e["qstamp"], e.get("on", []) + e.get("restsOn", [])) for e in timemap]
    return [(quarter, ids) for quarter, ids in starts if ids]


@lru_cache(maxsize=None)
def process(ahead):
    """A process of its own to draw in. ahead: the one for what the player may pick next, which gives way."""
    return ProcessPoolExecutor(1, get_context("spawn"), begin, (ahead,))


def begin(ahead):
    """The first thing such a process does: make sure it ends with the window, also when that crashed."""
    def end():
        parent_process().join()
        os._exit(1)
    threading.Thread(target=end, daemon=True).start()
    if ahead and hasattr(os, "nice"):  # not on Windows
        os.nice(10)


def elsewhere(work, *args, ahead=False):
    """work(*args), done in another process: verovio stops every thread of the program it runs in while it
    works, so the window would freeze. Waits for the result, so call it off the window's thread."""
    try:
        return process(ahead).submit(work, *args).result()
    except BrokenProcessPool:  # it was stopped, such as when the memory ran out: start it again, once
        process.cache_clear()
        return process(ahead).submit(work, *args).result()


def flat(svg):
    """verovio's SVG as Qt can draw it. Qt's SVG Tiny skips an <svg> inside another and a <tspan> inside
    another, so the inner <svg> becomes a group, and each text's words move into the <text> itself."""
    head, found, body = svg.partition('<svg class="definition-scale"')
    if found:
        head = head.replace("<svg ", f"<svg {re.search(r'viewBox=\"[^\"]+\"', body).group(0)} ", 1)
        inner, between, after = ("<g" + body).rsplit("</svg>", 2)
        svg = f"{head}{inner}</g>{between}</svg>{after}"

    def text(m):
        size = re.findall(r'font-size="([^"]+)"', m.group(2))[-1:] or ["0px"]
        attributes = m.group(1).replace('font-size="0px"', f'font-size="{size[0]}"')
        return f"<text{attributes}>{' '.join(re.sub(r'<[^>]+>', ' ', m.group(2)).split())}</text>"
    return re.sub(r"<text([^>]*)>(.*?)</text>", text, svg, flags=re.S)
