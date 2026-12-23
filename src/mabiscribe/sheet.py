"""Sheet music: a score as Humdrum **kern text, drawn by verovio (LGPL) as SVG. No Qt here."""
import re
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


def pages(score, width=1000):
    """The score as sheet music: its SVG pages, each one a drawing Qt can show, and when each note starts
    (see onsets()). ([], []) when it has no notes.

    width is the page's width in pixels. Raises ImportError when verovio is missing.
    """
    text = kern(score)
    if text is None:
        return [], []
    try:
        import verovio
    except ImportError:
        raise ImportError(INSTALL) from None
    verovio.enableLog(verovio.LOG_OFF)
    toolkit = verovio.toolkit(False)
    toolkit.setResourcePath(str(Path(verovio.__file__).parent / "data"))  # its default is lost in other threads
    toolkit.setOptions({"pageWidth": width * 100 // SCALE, "pageHeight": 60000, "adjustPageHeight": True, "scale": SCALE,
                        "header": "none", "footer": "none", "breaks": "auto"})
    toolkit.loadData(text)
    return ([flat(toolkit.renderToSVG(n)) for n in range(1, toolkit.getPageCount() + 1)],
            onsets(toolkit.renderToTimemap({"includeMeasures": True, "includeRests": True})))


def onsets(timemap):
    """When each note or rest starts, from verovio's timemap: [(quarter notes from the start, the ids of the
    notes and rests that start then, the id of their bar)]. The last one has no ids: it is the end."""
    found, bar = [], None
    for e in timemap:
        bar = e.get("measureOn", bar)
        ids = e.get("on", []) + e.get("restsOn", [])
        if ids or e is timemap[-1]:
            found.append((e["qstamp"], ids, bar))
    return found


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
