"""Sheet music: a score as **kern text, and verovio's drawing made into SVG that Qt can show."""
import re
import threading

import pytest

from mabiscribe import sheet
from mabiscribe.midi import Note
from mabiscribe.read import read_mml
from mabiscribe.score import Score


def score(mml):
    read = read_mml(mml)
    return Score(parts=(read.parts + [[], [], []])[:3], tempos=list(dict.fromkeys(read.tempos)))


def data(text):
    """The kern text's note lines, as lists of tokens, without the bar lines and the rest."""
    return [line.split("\t") for line in text.splitlines() if line and line[0] not in "!*="]


def test_note_values_and_names():
    assert [sheet.recip(t) for t in (384, 96, 144, 32, 64, 6)] == ["1", "4", "4.", "12", "6", "64"]
    assert sheet.pieces(240) == [192, 48]  # a half note tied to an eighth
    assert sheet.pieces(160) == [128, 32]  # triplets
    assert sum(sheet.pieces(381)) == 381
    assert [sheet.pitch(m) for m in (60, 61, 72, 84, 48, 36, 59)] == ["c", "c#", "cc", "ccc", "C", "CC", "B"]


def test_kern_ties_notes_across_bar_lines_and_fills_rests():
    text = sheet.kern(score("MML@t90l8cdefgab>c4.d8&d2r4,o3l1c,;"))
    assert "!!!OMD: ♩ = 90" in text
    assert re.search(r'^\*I"Chord 1\t\*I"Melody$', text, re.M)  # kern lists staves bottom up
    assert "*clefF4\t*clefG2" in text
    assert data(text)[7:12] == [[".", "[8cc"],          # the C held over the bar line...
                                ["1r", "4cc]"],         # ...ends in the next bar, where chord 1 rests
                                [".", "[2dd"], [".", "8dd]"], [".", "8r"]]
    assert re.findall(r"^=\d+", text, re.M) == ["=1", "=2"]  # the last bar is filled with a rest


def test_kern_leaves_out_empty_and_silent_parts():
    assert sheet.kern(Score()) is None
    silent = Score(parts=[[Note(0, 96, 60, volume=0)], [], []])
    assert sheet.kern(silent) is None
    assert data(sheet.kern(score("MML@l12cde,,;"))) == [["12c"], ["12d"], ["12e"], ["2.r"]]


def test_notes_the_instrument_cant_play_are_red_and_other_notes_get_a_staff():
    violin = Score(parts=[[Note(0, 96, 84)], [], [], [Note(0, 96, 40)]], program=22)  # it plays o1e to o4b
    text = sheet.kern(violin)
    assert f'!!!RDF**kern: @ = marked note, color="{sheet.OUT}"' in text
    assert re.search(r'^\*I"Other notes\t\*I"Melody$', text, re.M)
    assert data(text)[0] == ["4EE", "4ccc@"]  # only the high C is past what the violin plays
    pytest.importorskip("verovio")
    assert sheet.OUT in sheet.pages(violin, 600)[0][0]


def test_the_extra_parts_have_their_own_names():
    six = Score(parts=[[Note(0, 96, 60 + i)] for i in range(6)], texts=["c"] * 6)
    assert re.search(r'^\*I"Extra 3\t\*I"Extra 2\t\*I"Extra 1\t\*I"Chord 2\t', sheet.kern(six), re.M)


def test_pages_are_svg_qt_can_draw():
    pytest.importorskip("verovio")
    song = score("MML@t120l8cdefgab>c4,o3l2ceg1,;")
    drawn = []  # the window draws off its thread, where verovio forgets where its fonts are
    thread = threading.Thread(target=lambda: drawn.append(sheet.pages(song, 600)))
    thread.start()
    thread.join()
    pages, times = sheet.pages(song, 600)
    assert len(pages) == 1 and len(drawn[0][0]) == 1  # (the ids in each drawing differ)
    assert [t[0] for t in times] == [0, .5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 7.5, 8]  # in quarter notes
    assert len(times[0][1]) == 2 and times[-1][1] == []  # both parts start; the end
    assert all(id in pages[0] for _, ids, bar in times for id in ids + [bar])
    svg = pages[0]
    assert svg.count("<svg") == 1 and "<tspan" not in svg  # Qt skips both when nested
    assert re.search(r">\s*Melody\s*<", svg)
    QtSvg = pytest.importorskip("PySide6.QtSvg")
    from PySide6.QtCore import QByteArray
    assert QtSvg.QSvgRenderer(QByteArray(svg.encode())).isValid()
