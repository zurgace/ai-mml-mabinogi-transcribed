"""Six parts, for a game that takes them: arranging, the text, files, the command line and the window."""
import os
import random

import pytest

from mabiscribe import convert
from mabiscribe.cli import main
from mabiscribe.midi import Note, arrange, read_midi
from mabiscribe.mml import clipboard, encode
from mabiscribe.passage import SIX
from mabiscribe.read import read_mml
from mabiscribe.score import read_score, save_mml
from mabiscribe.tool import REPORT_SCHEMA, check, run
from test_mabiscribe import write_midi

CHORD = (36, 43, 48, 55, 60, 64, 67)  # seven notes at once, one more than six parts hold


def plain(parts):
    return [[(n.start, n.end, n.pitch) for n in p] for p in parts]


def busy_song(path, seed):
    """Seven random tracks and eight speed changes, some of them inside notes."""
    rnd = random.Random(seed)
    tracks = [[(rnd.randrange(64) / 4, rnd.choice([0.25, 0.5, 1.5, 4]), rnd.randrange(30, 100)) for _ in range(30)]
              for _ in range(7)]
    return write_midi(path, *tracks, tempos=[(0, 90), *sorted((rnd.randrange(64) / 4, rnd.randrange(40, 250))
                                                              for _ in range(7))])


def test_the_most_important_note_of_each_half_comes_first():
    notes = [Note(0, 384, p) for p in CHORD]
    parts, _, log = arrange(notes, [], "six")
    assert [[n.pitch for n in p] for p in parts] == [[67], [64], [60], [36], [43], [48]] and log["dropped"] == 1
    # An edit changes one part, and each part takes them, by its own name.
    parts = arrange(notes, [], "six", edits=[{"first": 1, "last": 1, "part": "bass1", "choice": "next_note"}])[0]
    assert [[n.pitch for n in p] for p in parts] == [[67], [64], [60], [43], [48], [55]]
    with pytest.raises(ValueError, match="needs six mode"):
        arrange(notes, [], "chords", edits=[{"first": 1, "last": 1, "part": "bass1", "choice": "leave_out"}])
    with pytest.raises(ValueError, match="needs chords mode"):
        arrange(notes, [], "six", edits=[{"first": 1, "last": 1, "part": "chord1", "choice": "leave_out"}])


@pytest.mark.parametrize("seed", range(4))
def test_six_parts_read_back_as_written_and_hold_the_mabi_parts(tmp_path, seed):
    song = busy_song(tmp_path / "song.mid", seed)
    notes, tempos, beat, _ = read_midi(song)
    parts, changes, _ = arrange(notes, tempos, "six", 24)
    mabi = arrange(notes, tempos, "chords", 24)[0]
    assert plain([parts[0], parts[1], parts[3]]) == plain(mabi)  # the tune, the higher part and the low part

    text = clipboard(encode(parts, changes)[0])
    read = read_mml(text)
    assert text.count(",") == 5 and "v0" not in text and not read.problems
    assert plain(read.parts) == plain(parts) and read.tempos == changes  # each change once, notes held across it

    report = convert(song, mode="six")
    assert check(report, REPORT_SCHEMA) is None
    assert tuple(report["chars"]) == SIX and report["min_rank"] is None
    score, _, problems = read_score(report["output_path"])
    assert score.six and not problems and score.tempos == read_mml(report["mml"]).tempos
    assert plain(score.parts) == plain(read_mml(report["mml"]).parts)


def test_empty_parts_keep_their_places(tmp_path):
    report = convert(write_midi(tmp_path / "song.mid", [(0, 4, 72), (0, 4, 48)]), mode="six")
    assert report["mml"] == "MML@>c1,,,<c1,,;"
    assert read_mml("MML@a,b,c,d,e;").texts == ["a", "b", "c", "d", "e", ""]
    assert not read_mml("MML@a,b,c,d;").six  # Mabinogi's three, and the song part


def test_six_parts_are_two_tracks_in_a_file_so_other_editors_can_open_it(tmp_path):
    save_mml("MML@t90a,b,c,d,e,f;", tmp_path / "song.mmi")
    text = (tmp_path / "song.mmi").read_text()
    assert [line for line in text.splitlines() if line.startswith(("mml-track", "name"))] == [
        "mml-track=MML@t90a,b,c,;", "name=Treble", "mml-track=MML@d,e,f,;", "name=Bass"]
    (tmp_path / "song.mmi").write_text(text.replace("t90a,b,c,;", "t90a,b,c,gg;"))  # a song part added elsewhere
    assert read_score(tmp_path / "song.mmi")[1] == ["t90a", "b", "c", "d", "e", "f"]
    with pytest.raises(ValueError, match="save it as .mmi"):
        save_mml("MML@a,b,c,d,e,f;", tmp_path / "song.mne")


def test_limits_split_six_parts_and_a_rank_is_refused(tmp_path):
    song = str(write_midi(tmp_path / "song.mid", [(b, 1, p + b % 5) for b in range(32) for p in CHORD]))
    report = run({"input_path": song, "mode": "six", "limits": [40] * 6})
    assert len(report["scrolls"]) > 1
    for scroll in report["scrolls"]:
        assert scroll["mml"].count(",") == 5 and tuple(scroll["chars"]) == SIX and max(scroll["chars"].values()) <= 40
    assert "three parts" in run({"input_path": song, "mode": "six", "rank": "1"})["error"]
    assert ".mmi" in run({"input_path": song, "mode": "six", "output_path": str(tmp_path / "a.mne")})["error"]
    with pytest.raises(ValueError, match="1 to 6 positive"):
        convert(song, mode="six", limits=[40] * 7)


def test_the_command_line_says_six_parts_are_not_for_mabinogi(tmp_path, capsys):
    song = write_midi(tmp_path / "song.mid", [(0, 4, p) for p in CHORD])
    assert main([str(song), "--mode", "six"]) == 0
    said = capsys.readouterr().out
    assert "melody 2, treble 2 2, treble 3 2, bass 1 4, bass 2 4, bass 3 3" in said and "Mabinogi can't read" in said
    assert main(["check", str(tmp_path / "song.mmi")]) == 0
    assert "Mabinogi can't read" in capsys.readouterr().out


def test_the_window_shows_six_tabs_copies_six_parts_and_goes_back_to_three(tmp_path, monkeypatch):
    pytest.importorskip("PySide6", reason="needs the gui extra")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr("mabiscribe.gui.QInputDialog.getItem", lambda *a: (a[3][5], True))  # a rank: Mabinogi's only
    from test_gui import run as run_window, wait
    from mabiscribe.gui import Window

    def tabs():
        return [window.tabs.tabText(i) for i in range(window.tabs.count()) if window.tabs.isTabVisible(i)]

    def way(words):
        window.mode.setCurrentText(words)
        window.mode.activated.emit(window.mode.currentIndex())
        wait(window)

    window = Window()
    assert tabs() == ["Melody", "Chord 1", "Chord 2"]
    run_window(window, write_midi(tmp_path / "song.mid", [(0, 4, p) for p in CHORD]))
    mabi = window.mml
    way("Six parts (not for Mabinogi)")
    assert tabs() == ["Melody", "Treble 2", "Treble 3", "Bass 1", "Bass 2", "Bass 3"]
    assert [p[0].pitch for p in window.heard.parts] == [67, 64, 60, 36, 43, 48]
    assert window.scrolls == [window.mml] and window.mml.count(",") == 5
    assert "six parts, not for Mabinogi" in window.chars.text() and window.steps.isHidden()
    assert [window.which.itemText(i) for i in range(6)][3] == "the lowest part"

    window.tabs.setCurrentIndex(5)
    window.move_tab(1)
    assert window.tabs.currentIndex() == 0
    window.tabs.setCurrentIndex(5)
    window.code.setPlainText("o3e1")  # typing in the last part
    assert window.heard.parts[5][0].pitch == 52
    window.copy.click()
    assert window.scrolls[0].endswith(",o3e1;") and window.scrolls[0].count(",") == 5

    window.unsaved = False
    way("Full music")
    window.version_list.setCurrentIndex(0)
    window.pick_version(window.versions.items[0])
    assert tabs() == ["Melody", "Chord 1", "Chord 2"] and window.tabs.currentIndex() == 0
    assert window.mml == mabi and mabi.count(",") == 2 and not window.steps.isHidden()

    window.code.pasted.emit("MML@c,d,e,f,g,a;")  # a six-part text, such as one copied from the other game
    assert len(tabs()) == 6 and window.heard.texts == list("cdefga")
    window.unsaved = False
