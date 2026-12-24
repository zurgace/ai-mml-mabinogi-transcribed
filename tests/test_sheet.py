"""Sheet music: a score as **kern text, and verovio's drawing made into SVG that Qt can show."""
import os
import re
import signal
import subprocess
import sys
import threading
import time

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
    assert sheet.OUT.encode() in sheet.pages(text, 600)[0][0][0]


def test_the_extra_parts_have_their_own_names():
    six = Score(parts=[[Note(0, 96, 60 + i)] for i in range(6)], texts=["c"] * 6)
    assert re.search(r'^\*I"Extra 3\t\*I"Extra 2\t\*I"Extra 1\t\*I"Chord 2\t', sheet.kern(six), re.M)


def test_pages_are_svg_qt_can_draw():
    pytest.importorskip("verovio")
    song = sheet.kern(score("MML@t120l8cdefgab>c4,o3l2ceg1,;"))
    drawn = []  # the window draws off its thread, where verovio forgets where its fonts are
    thread = threading.Thread(target=lambda: drawn.append(sheet.pages(song, 600)))
    thread.start()
    thread.join()
    lines, marks, end = sheet.pages(song, 600)
    assert len(lines) == 1 and drawn[0][1:] == (marks, end)
    assert [t for t, _, _ in marks] == [48 * i for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 15)] and end == 96 * 8
    (svg, height, right), = lines
    places = [x for _, x, _ in marks]
    assert places == sorted(places) and 0 < places[0] < places[-1] < right <= 600 and height > 80
    svg = svg.decode()
    assert svg.count("<svg") == 1 and "<tspan" not in svg  # Qt skips both when nested
    assert re.search(r">\s*Melody\s*<", svg)
    QtSvg = pytest.importorskip("PySide6.QtSvg")
    from PySide6.QtCore import QByteArray
    assert QtSvg.QSvgRenderer(QByteArray(svg.encode())).isValid()


def test_another_width_has_the_same_notes_on_other_lines():
    pytest.importorskip("verovio")
    text = sheet.kern(score("MML@l8" + "cdefgab>c<" * 24 + ",,;"))
    (narrow, few, end), (wide, many, same) = sheet.pages(text, 500), sheet.pages(text, 1500)
    assert len(narrow) > len(wide) > 1 and end == same
    assert [m[0] for m in few] == [m[0] for m in many] == [48 * i for i in range(24 * 8)]
    for lines, marks in ((narrow, few), (wide, many)):
        assert {m[2] for m in marks} == set(range(len(lines)))  # each line of music has its notes
        assert all(0 < x < lines[line][2] for _, x, line in marks)
    assert sheet.pages(text, 500)[1] == few  # and back again


def test_the_drawing_process_starts_again_after_it_was_stopped():
    assert sheet.elsewhere(sheet.recip, 96) == "4"
    here = sheet.elsewhere(os.getpid)
    assert here != os.getpid() and here == sheet.elsewhere(os.getpid)  # another process, the same one each time
    os.kill(here, signal.SIGTERM)
    assert sheet.elsewhere(sheet.recip, 96) == "4" and sheet.elsewhere(os.getpid) != here


@pytest.mark.skipif(sys.platform == "win32", reason="os.kill(pid, 0) only asks on Linux")
def test_the_drawing_process_ends_when_the_window_crashes():
    crash = "import os; from mabiscribe import sheet; print(sheet.elsewhere(os.getpid), flush=True); os._exit(1)"
    helper = int(subprocess.run([sys.executable, "-c", crash], stdout=subprocess.PIPE, timeout=60).stdout)
    deadline = time.monotonic() + 10
    with pytest.raises(ProcessLookupError):
        while time.monotonic() < deadline:
            os.kill(helper, 0)  # still there
            time.sleep(0.05)
