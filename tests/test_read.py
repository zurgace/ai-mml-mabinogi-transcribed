"""Reading MML back into notes, by docs/editor-spec.md sections 3 and 5."""
import pytest

from mabiscribe import convert
from mabiscribe.cli import main
from mabiscribe.read import read_mml, read_part
from test_mabiscribe import write_midi


def notes(text):
    got, _, problems = read_part(text)
    assert not problems, problems
    return [(n.start, n.end, n.pitch, n.volume) for n in got]


@pytest.mark.parametrize("text, want", [
    ("cde", [(0, 96, 60, 8), (96, 192, 62, 8), (192, 288, 64, 8)]),
    ("C+8d-16.E#", [(0, 48, 61, 8), (48, 84, 61, 8), (84, 180, 65, 8)]),  # any case; + and # sharpen
    ("b+c-", [(0, 96, 72, 8), (96, 192, 59, 8)]),  # b+ is the next C up, c- the B below
    ("l8c4.d", [(0, 144, 60, 8), (144, 192, 62, 8)]),
    ("l8.cc4", [(0, 72, 60, 8), (72, 168, 60, 8)]),  # a dotted default length
    ("o5c<b>>c", [(0, 96, 72, 8), (96, 192, 71, 8), (192, 288, 84, 8)]),
    ("n0n48l8n96", [(0, 96, 12, 8), (96, 192, 60, 8), (192, 240, 108, 8)]),  # n is MIDI - 12
    ("c4&c8&c16", [(0, 168, 60, 8)]),  # a tie makes one note
    ("v15cv0c", [(0, 96, 60, 15), (96, 192, 60, 0)]),
    ("r4 c\nr2.c", [(96, 192, 60, 8), (480, 576, 60, 8)]),  # spaces and line breaks are ignored
    ("c v1\n5 d1\n6", [(0, 96, 60, 8), (96, 120, 62, 15)]),  # even inside a command, as .mne files wrap
])
def test_reads_notes(text, want):
    assert notes(text) == want


def test_tempo_inside_a_tie_keeps_one_note():
    got, tempos, problems = read_part("c4t90&c4")  # the t goes before the &, as saved files have it
    assert [(n.start, n.end) for n in got] == [(0, 192)] and tempos == [(96, 90)] and not problems


@pytest.mark.parametrize("text, at, message, want", [
    ("cxd", 1, "'x' is not MML, so it is skipped", [60, 62]),
    ("c \n x", 4, "'x' is not MML, so it is skipped", [60]),  # positions count the spaces
    ("c99", 0, "length 99 is outside 1 to 64, so 64 is used", [60]),
    ("l5c", 0, "a 1/5 note is not a whole number of ticks", [60]),
    ("v20c", 0, "volume 20 is above 15, so 15 is used", [60]),
    ("t20c", 0, "tempo 20 is outside 32 to 255, so the game plays 120", [60]),
    ("c&r", 1, "& is not followed by a note", [60]),
    ("c&", 1, "& is not followed by a note", [60]),
    ("c&d", 1, "& is followed by a different note, so the notes play separately", [60, 62]),
    ("&c", 0, "& does not follow a note", [60]),
    ("o0c", 0, "octave 0 may not play in game", [12]),
    ("o9c", 0, "octave 9 is outside 0 to 8, so 8 is used", [108]),
    ("o8d", 2, "'d' is outside n0 to n96, which the game does not play", [110]),
    ("o", 0, "'o' needs a number, so it is skipped", []),
    ("n48.", 3, "a dot only follows a length, so it is skipped", [60]),
    ("12c", 0, "'12' is not MML", [60]),
])
def test_problems_are_reported_and_reading_goes_on(text, at, message, want):
    got, tempos, problems = read_part(text)
    assert [(i, m) for i, m in problems if message in m] == [(at, problems[0][1])]
    assert [n.pitch for n in got] == want
    assert tempos == ([(0, 120)] if text.startswith("t") else [])


def test_reads_a_whole_clipboard_text():
    mml = read_mml("MML@t100c,r4t90e,;")
    assert mml.texts == ["t100c", "r4t90e", ""] and not mml.problems
    assert [[(n.start, n.pitch) for n in p] for p in mml.parts] == [[(0, 60)], [(96, 64)], []]
    assert mml.tempos == [(0, 100), (96, 90)]  # every part's, in time order


@pytest.mark.parametrize("text, message", [
    ("c,e;", "the text does not start with MML@"),
    ("MML@c,e", "the text does not end with ;"),
    ("MML@c;d", "text after ; is ignored"),
    ("MML@a,b,c,d,e,f,g;", "more than 6 parts; the rest are ignored"),
])
def test_clipboard_text_problems(text, message):
    mml = read_mml(text)
    assert [m for _, _, m in mml.problems] == [message] and len(mml.texts) <= 6


def test_check_reads_files_mabiscribe_writes(tmp_path, capsys):
    src = write_midi(tmp_path / "s.mid", [(0, 1, 60), (1, 1, 64)], tempos=[(0, 100)])
    for out in ("s.mmi", "s.mne"):
        r = convert(src, tmp_path / out)
        assert main(["check", str(tmp_path / out)]) == 0
        assert capsys.readouterr().out == (f"Characters: melody {r['chars']['melody']}, chord 1 0, chord 2 0, "
                                           f"fits rank {r['min_rank']}\nInstrument: Piano (number 21)\n"
                                           "No problems found.\n")


def test_check_lists_problems(tmp_path, capsys):
    bad = tmp_path / "bad.txt"
    bad.write_text("MML@cxd,,o9c;\n")
    assert main(["check", str(bad)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "Characters: melody 3, chord 1 0, chord 2 3, fits rank F",
        "- melody, character 2: 'x' is not MML, so it is skipped",
        "- chord 2, character 1: octave 9 is outside 0 to 8, so 8 is used",
    ]
    bad.write_text("no MML here")
    assert main(["check", str(bad)]) == 1


def test_spots_say_where_each_command_is_and_what_is_in_force_after_it():
    spots = []
    text = "t90 o1l8.d4\nv12r>c"
    read_part(text, spots)
    assert [(text[s.at:s.end], s.start, s.stop) for s in spots] == [
        ("t90", 0, 0), ("o1", 0, 0), ("l8.", 0, 0), ("d4", 0, 96), ("v12", 96, 96), ("r", 96, 168), (">", 168, 168),
        ("c", 168, 240)]
    assert spots[3][4:] == (1, "8.", 8) and spots[-1][4:] == (2, "8.", 12)
