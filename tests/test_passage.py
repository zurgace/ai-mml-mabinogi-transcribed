"""Passage edits: the data, arranging with them, arranging again without hearing again, and the window."""
import json
import os
import time

import pytest

from mabiscribe import Song, convert
from mabiscribe.cli import main
from mabiscribe.midi import TPQN, Note, arrange
from mabiscribe.passage import Edit, around, as_edits, longer, parse, shorter
from mabiscribe.tool import REPORT_SCHEMA, check, run
from test_mabiscribe import write_midi

BAR = TPQN * 4
CHORD = (72, 67, 64, 48)  # four notes at once: the tune takes 72, the low part 48, the higher backing 67


def chords(bars=4):
    return [Note(b * BAR, (b + 1) * BAR, p) for b in range(bars) for p in CHORD]


def pitches(edits, mode="chords", notes=None):
    """Each part's pitch in each bar, and how many notes were left out."""
    parts, _, log = arrange(notes or chords(), [(0, 120)], mode, 24, edits=edits)
    return [[n.pitch for n in p] for p in parts], log["dropped"]


def edit(first, last, part, choice):
    return {"first": first, "last": last, "part": part, "choice": choice}


def test_edits_are_plain_data():
    e = parse("12-16:chord1:next_note")
    assert e == Edit(12, 16, "chord1", "next_note") and parse("3:melody:leave_out") == Edit(3, 3, "melody", "leave_out")
    assert as_edits([e.as_dict()]) == [e] and e.with_bars(11, 16) == Edit(11, 16, "chord1", "next_note")
    for bad, said in (("12-16:alto:next_note", "part must be one of"), ("bars:melody:x", "is not an edit"),
                      ("5-2:melody:leave_out", "not before the first")):
        with pytest.raises(ValueError, match=said):
            parse(bad)
    with pytest.raises(ValueError, match="unknown key 'bar'"):
        as_edits([{"bar": 1}])
    with pytest.raises(ValueError, match="needs chords mode"):
        as_edits([edit(1, 2, "chord2", "leave_out")], "melody")
    # The passage around "here": the bar paused in and the one before; a bar more or less
    assert around(1) == (1, 1) and around(5) == (4, 5)
    assert longer((4, 5), 6) == (3, 6) and longer((1, 6), 6) == (1, 6)
    assert shorter((3, 6), 5) == (4, 6) and shorter((3, 6), 4) == (3, 5) and shorter((4, 4), 4) == (4, 4)


def test_each_choice_changes_one_part_for_its_bars():
    assert pitches([]) == ([[72] * 4, [67] * 4, [48] * 4], 4)
    # The higher backing part takes the next note down in bars 2 and 3; a second try finds no other note
    once = pitches([edit(2, 3, "chord1", "next_note")])
    assert once == ([[72] * 4, [67, 64, 64, 67], [48] * 4], 4)
    assert pitches([edit(2, 3, "chord1", "next_note")] * 2) == once
    # The tune steps down; the high note it gave up is left out, not moved to a backing part
    assert pitches([edit(2, 2, "melody", "next_note")]) == ([[72, 67, 72, 72], [67, 64, 67, 67], [48] * 4], 4)
    # The low part takes the next note up
    assert pitches([edit(2, 2, "chord2", "next_note")])[0][2] == [48, 64, 48, 48]
    # Leaving the low part out: silent there, and the other parts keep their notes
    assert pitches([edit(2, 3, "chord2", "leave_out")]) == ([[72] * 4, [67] * 4, [48, 48]], 6)
    # A note from before the passage stops where it starts
    held = [Note(0, 3 * BAR, 60), Note(0, BAR, 55)]
    parts, _, _ = arrange(held, [(0, 120)], "melody", 24, edits=[edit(2, 3, "melody", "leave_out")])
    assert [(n.start, n.end, n.pitch) for n in parts[0]] == [(0, BAR, 60)]


def test_another_note_reaches_a_recordings_tune_far_under_a_high_instrument():
    notes = [Note(b * TPQN, (b + 1) * TPQN, p) for b in range(12) for p in (100, 72)]  # more than FAR_BELOW apart
    parts, _, _ = arrange(notes, [], "chords", edits=[edit(2, 2, "melody", "next_note")], recording=True)
    assert [n.pitch for n in parts[0]] == [100] * 4 + [72] * 4 + [100] * 4


def test_a_song_is_arranged_again_without_reading_it_again(tmp_path, monkeypatch):
    import mabiscribe
    heard = []

    def fake_audio(path, separate, start, end, timing):  # Basic Pitch is slow: it must run once only
        heard.append(path)
        return chords(4), [(0, 120)], (4, 4), [{"index": 0, "name": "all", "notes": 16, "faint": 0}]
    monkeypatch.setattr(mabiscribe, "read_audio", fake_audio)
    song = Song(tmp_path / "song.wav")
    first = song.arrange(mode="chords")
    edited = song.arrange(mode="chords", edits=[edit(2, 3, "chord1", "next_note")])
    assert len(heard) == 1 and first["mml"] != edited["mml"] and check(edited, REPORT_SCHEMA) is None
    assert edited["edits"] == [edit(2, 3, "chord1", "next_note")] and first["edits"] == []
    assert ("Changed by hand: the higher backing part takes another note from 0:02 to 0:06 (bars 2-3)."
            in edited["changes"])
    assert song.notes == chords(4)  # the kept notes are never changed by arranging

    # An edit that shortens the song splits it into scrolls again
    whole = song.arrange(mode="melody", limits=[6])
    cut = song.arrange(mode="melody", limits=[6], edits=[edit(3, 4, "melody", "leave_out")])
    assert len(whole["scrolls"]) > len(cut["scrolls"]) and cut["duration_s"] == 4.0


def test_convert_the_command_line_and_the_tool_take_edits(tmp_path, capsys):
    song = write_midi(tmp_path / "song.mid", [(b * 4, 4, p) for b in range(4) for p in CHORD])
    report = convert(song, mode="chords", edits=[edit(2, 3, "chord2", "leave_out")])
    assert report["edits"] == [edit(2, 3, "chord2", "leave_out")]
    assert main([str(song), "--mode", "chords", "--edit", "2-3:chord2:leave_out", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mml"] == report["mml"]
    assert main([str(song), "--edit", "2-3:chord2:leave_out"]) == 1  # melody mode has no chord 2
    assert "needs chords mode" in capsys.readouterr().err
    done = run({"input_path": str(song), "mode": "chords", "edits": [edit(2, 3, "chord2", "leave_out")]})
    assert done["mml"] == report["mml"]
    assert "error" in run({"input_path": str(song), "edits": [{"first": 1}]})
    with pytest.raises(ValueError, match="needs chords mode"):  # checked before the song is read
        convert(tmp_path / "missing.mid", edits=[edit(1, 1, "chord1", "leave_out")])


# ---- The window ------------------------------------------------------------------------------------

def window_with_song(tmp_path, monkeypatch):
    pytest.importorskip("PySide6", reason="needs the gui extra")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr("mabiscribe.gui.QInputDialog.getItem", lambda *a: (a[3][0], True))
    from test_gui import FakePlayer, app, run as run_window
    from mabiscribe.gui import Window

    class Player(FakePlayer):
        def __init__(self):
            super().__init__()
            self.sought = None

        def seek(self, tick):
            self.sought = tick
    monkeypatch.setattr("mabiscribe.play.Player", Player)
    window = Window()
    window.mode.setCurrentIndex(1)  # Mabi parts
    song = write_midi(tmp_path / "song.mid", [(b * 4, 4, p) for b in range(6) for p in CHORD])
    run_window(window, song)
    return window, app


def click(button, app):
    """Click, and wait while the window works (an edit arranges the song again off the window's thread)."""
    button.click()
    settle(button.window(), app)


def settle(window, app):
    deadline = time.monotonic() + 30
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def test_the_window_changes_a_passage_plays_it_again_and_undoes(tmp_path, monkeypatch):
    window, app = window_with_song(tmp_path, monkeypatch)
    assert window.passage_box.isVisibleTo(window) and not window.another.isEnabled()
    assert window.passage_where.text().startswith("Sounds wrong somewhere?")
    assert [window.which.itemText(i) for i in range(3)] == [
        "the tune", "the higher backing part", "the low backing part"]
    first_mml, first_heard = window.mml, window.heard

    window.play.click()
    window.player.time = 4.5  # two bars a 2 seconds: in bar 3
    window.play.click()  # Pause: here is bar 3, so the passage is bars 2 and 3
    assert window.passage == (2, 3) and window.another.isEnabled() and not window.undo.isEnabled()
    assert window.passage_where.text() == "Sounds wrong? The passage from 0:02 to 0:06:"

    window.which.setCurrentIndex(1)
    click(window.another, app)
    player = window.player
    assert window.edits == [Edit(2, 3, "chord1", "next_note")] and window.mml != first_mml
    assert player.score is window.heard and player.playing and player.sought == 0  # from a bar before
    assert "the higher backing part takes another note" in window.report.toPlainText()
    assert window.undo.isEnabled() and window.passage_note.text().startswith("Changed:")

    click(window.another, app)  # no other note left for that part here
    assert len(window.edits) == 1 and window.passage_note.text().startswith("That changed nothing")

    click(window.longer, app)  # right after a change, the change grows with the passage
    assert window.passage == (1, 4) and window.edits == [Edit(1, 4, "chord1", "next_note")]
    assert window.passage_where.text() == "Sounds wrong? The passage from 0:00 to 0:08:"
    click(window.shorter, app)  # from the end farther from where the player paused (bar 3)
    assert window.passage == (2, 4) and window.edits == [Edit(2, 4, "chord1", "next_note")]

    window.which.setCurrentIndex(2)
    click(window.leave, app)
    assert window.edits[-1] == Edit(2, 4, "chord2", "leave_out") and len(window.history) == 4

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    QTest.keyClick(window.windowHandle(), Qt.Key_Z, Qt.ControlModifier)  # Ctrl+Z undoes
    QTest.qWait(250)
    settle(window, app)
    assert window.edits == [Edit(2, 4, "chord1", "next_note")]
    for _ in range(3):
        click(window.undo, app)
    assert window.edits == [] and window.mml == first_mml and window.heard.parts == first_heard.parts
    assert not window.undo.isEnabled() and window.passage_note.text() == "Back to the first version."
    window.close()


def test_run_again_keeps_the_edits_and_a_new_song_forgets_them(tmp_path, monkeypatch):
    window, app = window_with_song(tmp_path, monkeypatch)
    window.play.click()
    window.player.time = 1.0
    window.play.click()
    assert window.passage == (1, 1)
    click(window.leave, app)  # the tune
    window.which.setCurrentIndex(2)
    click(window.leave, app)  # and the low backing part
    click(window.again, app)  # the same song, read the same way: the edits stay, and Undo takes them back
    assert len(window.edits) == 2 and window.undo.isEnabled() and "Changed by hand" in window.report.toPlainText()
    assert window.version_list.currentText() == "3. Mabi parts, Piano, changed by hand"
    window.mode.setCurrentIndex(3)
    click(window.again, app)  # Main tune only has no backing parts: only the tune's edit stays
    assert window.edits == [Edit(1, 1, "melody", "leave_out")]
    click(window.undo, app)  # no changes left: the version is named as a plain run
    assert window.edits == [] and window.version_list.currentText() == "4. Main tune only, Piano"
    click(window.leave, app)
    window.run(write_midi(tmp_path / "other.mid", [(0, 4, 60)]))
    settle(window, app)
    assert window.edits == [] and window.passage is None and not window.undo.isEnabled()
    assert not window.another.isEnabled()
    window.close()


def test_changes_are_kept_as_one_version(tmp_path, monkeypatch):
    window, app = window_with_song(tmp_path, monkeypatch)
    titles = lambda: [window.version_list.itemText(i) for i in range(window.version_list.count())]  # noqa: E731
    window.play.click()
    window.player.time = 4.5
    window.play.click()  # the passage is bars 2 and 3
    window.which.setCurrentIndex(1)
    click(window.another, app)
    assert titles() == ["1. Mabi parts, Piano", "2. Mabi parts, Piano, changed by hand"]
    window.which.setCurrentIndex(0)
    click(window.leave, app)  # the next change changes that version, rather than making another
    assert len(titles()) == 2 and window.shown.edits == window.edits and len(window.edits) == 2
    edited = window.mml

    window.version_list.activated.emit(0)  # hear the version before the changes
    assert window.edits == [] and not window.undo.isEnabled() and window.mml != edited
    window.version_list.activated.emit(1)  # and back: Undo takes its changes back one by one
    assert len(window.edits) == 2 and window.undo.isEnabled() and window.mml == edited
    click(window.undo, app)
    assert len(titles()) == 2 and len(window.shown.edits) == 1
    click(window.undo, app)  # no changes left: that version goes, and the one it came from shows
    assert titles() == ["1. Mabi parts, Piano"] and window.shown is window.versions.items[0]
    window.close()


def test_run_again_reuses_the_kept_notes(tmp_path, monkeypatch):
    import mabiscribe.gui
    window, app = window_with_song(tmp_path, monkeypatch)
    song_path = window.path
    made = []
    real = mabiscribe.gui.Song
    monkeypatch.setattr(mabiscribe.gui, "Song", lambda *a, **k: made.append(a) or real(*a, **k))

    window.mode.setCurrentIndex(3)  # Main tune only: arranged again from the kept notes
    window.again.clicked.emit()
    assert window.report.toPlainText().startswith("Arranging song.mid again, without listening to it again")
    settle(window, app)
    assert made == [] and window.mml == "MML@l1>cccccc,,;"
    window.mode.setCurrentIndex(1)
    click(window.again, app)
    assert made == [] and window.mml.count(",") == 2 and window.mml != "MML@l1>cccccc,,;"

    window.start.setText("0:01")  # a reading choice changed: read again (here an error: MIDI is used whole)
    click(window.again, app)
    assert made == [] and window.report.toPlainText().startswith("The From and To times work on recordings")
    window.start.setText("")

    os.utime(song_path, ns=(1, 1))  # the file changed: read it again
    click(window.again, app)
    assert len(made) == 1 and window.report.toPlainText().startswith("Wrote")
    click(window.again, app)
    assert len(made) == 1
    window.close()


def test_hear_only_one_part(tmp_path, monkeypatch):
    from test_gui import FakeSong
    monkeypatch.setattr("mabiscribe.compare.song_player", FakeSong)
    window, app = window_with_song(tmp_path, monkeypatch)
    assert window.alone.isVisibleTo(window) and window.alone.isEnabled() and window.which.isEnabled()
    window.which.setCurrentIndex(1)
    window.alone.click()  # before the first Play: the player is made with it
    window.play.click()
    player = window.player
    assert player.alone == 1 and player.playing
    assert window.where.text().endswith("Only the higher backing part is playing. The other parts are still there.")
    window.which.setCurrentIndex(2)  # another part in the list plays that one instead
    assert player.alone == 2 and "Only the low backing part" in window.where.text()
    window.player.time = 4.5
    window.play.click()  # Pause; a change then plays the passage again, still alone
    click(window.leave, app)
    assert player.playing and player.alone == 2 and player.score is window.heard
    assert all(window.heard.parts[:2])  # Copy and the score keep every part
    window.alone.click()
    assert player.alone is None and "Only" not in window.where.text()
    window.alone.click()
    assert player.alone == 2

    window.hear_song.setChecked(True)  # the song you opened: nothing to hear alone
    assert not window.alone.isEnabled() and window.alone.toolTip().startswith("Pick The score")
    window.hear_score.setChecked(True)
    assert window.alone.isEnabled() and player.alone == 2

    window.mode.setCurrentIndex(3)  # Main tune only: one part, nothing to choose
    click(window.again, app)
    assert not window.alone.isVisibleTo(window) and not window.alone.isChecked() and player.alone is None
    window.close()
