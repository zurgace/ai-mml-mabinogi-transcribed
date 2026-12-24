"""The window converts a song, checks a score and reports failures. Runs without a screen."""
import os
import threading
import time

import pytest

pytest.importorskip("PySide6", reason="needs the gui extra")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from mabiscribe.gui import MODES, Window  # noqa: E402
from mabiscribe.mml import clipboard_six  # noqa: E402
from mabiscribe.score import save_mml  # noqa: E402
from test_mabiscribe import write_midi  # noqa: E402

app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    """Each test starts with no saved choices, and the rank question is answered "I don't know"."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    asked = []
    monkeypatch.setattr("mabiscribe.gui.QInputDialog.getItem",
                        lambda parent, title, text, items, current, editable: asked.append(items) or (items[0], True))
    return asked


def run(window, path):
    window.run(path)
    return wait(window)


def wait(window):
    """Wait while the window works, off its thread; then the report."""
    deadline = time.monotonic() + 30
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()  # `finished` may still be reaching the last of its slots, which would end the next wait early
    return window.report.toPlainText()


def test_window_converts_checks_and_reports_failures(tmp_path):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64)])
    assert run(window, song).startswith(f"Wrote {tmp_path / 'song.mmi'}")
    assert window.copy.isEnabled() and window.mml == "MML@ce,,;"
    window.copy.click()
    assert QApplication.clipboard().text() in ("MML@ce,,;", "")  # some offscreen setups have no clipboard

    assert run(window, tmp_path / "song.mmi").endswith("No problems found.")
    window.copy.click()  # an opened score can be copied too
    assert window.scrolls == ["MML@ce,,;"]

    (tmp_path / "bad.mid").write_text("not a midi file")
    assert run(window, tmp_path / "bad.mid").splitlines() == [
        "Could not make a score from bad.mid.",
        "bad.mid isn't a MIDI file mabiscribe can read. It may be damaged, or not really a MIDI file. "
        "Try another copy of the song."]
    assert window.again.isEnabled() and window.open.isEnabled()


def test_paste_saves_the_clipboard_as_a_score(tmp_path, monkeypatch):
    window = Window()
    QApplication.clipboard().setText("MML@t120l8cdef,,;")
    if QApplication.clipboard().text() != "MML@t120l8cdef,,;":
        pytest.skip("this offscreen setup has no clipboard")
    chosen = tmp_path / "pasted"  # as a dialog that leaves the extension off returns it
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getSaveFileName", lambda *a: (str(chosen), "*.mmi"))
    window.paste.click()
    deadline = time.monotonic() + 30
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert (tmp_path / "pasted.mmi").read_text().count("mml-track=MML@t120l8cdef,,,;") == 1
    assert window.report.toPlainText().endswith("No problems found.")

    window.paste.click()  # pasted.mmi exists now, and the dialog never asked about it
    assert window.report.toPlainText() == "pasted.mmi already exists; try again and pick another name."

    QApplication.clipboard().setText("no mml here")
    window.paste.click()
    assert window.report.toPlainText().startswith("What you copied isn't MML")


def test_scan_for_updates_says_what_it_found_and_asks_before_updating(monkeypatch):
    from mabiscribe import __version__, update
    from mabiscribe.gui import QMessageBox
    release = {"tag_name": "v9.9.9", "html_url": "https://example.invalid/v9.9.9", "assets": []}
    said, answer, opened = [], [QMessageBox.No], []
    for box in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, box, lambda parent, title, text: said.append(text))
    monkeypatch.setattr(QMessageBox, "question", lambda parent, title, text: said.append(text) or answer[0])
    monkeypatch.setattr("mabiscribe.gui.QDesktopServices.openUrl", opened.append)
    window = Window()
    assert window.upgrade.text() == "Scan for updates" and window.upgrade.isEnabled()

    def scan(found, busy_after=False):
        said.clear()
        monkeypatch.setattr(update, "newer_release", found)
        window.upgrade.click()
        assert not window.updating.isHidden()
        deadline = time.monotonic() + 10
        while not said and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window.open.isEnabled() != busy_after and window.updating.isHidden() != busy_after
        return said

    assert scan(lambda: None) == [f"No newer mabiscribe is out: you have {__version__}."]

    def offline():
        raise OSError("no network")
    assert scan(offline) == ["Could not check for updates. Check that this computer is online, then click "
                             "Scan for updates again."]

    assert scan(lambda: release) == [f"mabiscribe v9.9.9 is out; you have {__version__}. Update now?"]
    assert window.upgrade.text() == "Update to v9.9.9" and not opened  # said no: nothing installed
    answer[0] = QMessageBox.Yes  # this test's copy was not installed by an installer, so it opens the release page
    scan(lambda: release)
    assert [u.toString() for u in opened] == ["https://example.invalid/v9.9.9"]

    answer[0] = QMessageBox.No
    assert scan(lambda: {**release, "tag_name": "b" * 40, "change": "Fix a note"}) == [
        "mabiscribe has changed. The newest change is:\n\nFix a note\n\nUpdate now?"]
    assert window.upgrade.text() == "Update to the newest change"

    going_on = threading.Event()

    def install(release):
        going_on.wait(10)
        raise OSError("no network")
    monkeypatch.setattr(update, "installed_by", lambda: "linux")
    monkeypatch.setattr(update, "install", install)
    answer[0] = QMessageBox.Yes
    scan(lambda: release, busy_after=True)
    assert window.upgrade.text() == "Updating mabiscribe…" and not window.updating.isHidden()
    going_on.set()  # an update that failed leaves the window usable and says why
    deadline = time.monotonic() + 10
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.report.toPlainText().startswith("Could not update mabiscribe, so this version stays.")
    assert window.report.toPlainText().endswith("(What went wrong: no network)")
    assert window.open.isEnabled()
    assert window.upgrade.text() == "Update to v9.9.9" and window.updating.isHidden()


def test_the_start_up_check_names_a_newer_release_quietly(monkeypatch):
    from mabiscribe import update
    monkeypatch.setattr(update, "newer_release", lambda: {"tag_name": "v9.9.9"})
    window = Window()
    window.check_for_update()  # no box opens: an unpatched one would hang this test
    deadline = time.monotonic() + 10
    while window.upgrade.text() == "Scan for updates" and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.upgrade.text() == "Update to v9.9.9"


def test_instrument_list_comes_from_the_game_file(tmp_path, monkeypatch):
    from test_instruments import make_dls
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("WINEPREFIX", raising=False)
    window = Window()
    assert window.instrument.currentText() == "Piano" and window.sounds.text() == "Game sounds…"
    dls = make_dls(tmp_path / "copy/MSXSpirits.DLS", [(0, 0, "Lute"), (0, 21, "Piano")])
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getOpenFileName", lambda *a: (str(dls), ""))
    window.sounds.click()
    assert [window.instrument.itemText(i) for i in range(window.instrument.count())] == ["Lute", "Piano"]
    assert window.sounds.text() == "Game sounds ✓"
    window.instrument.setCurrentIndex(0)
    song = write_midi(tmp_path / "song.mid", [(0, 1, 24)])  # o1c: below what the lute plays
    report = run(window, song)  # kept where it is, and shown in red
    assert "1 note is outside what the Lute can play (o1e to o7e)." in report
    assert "The red notes are too high or too low for the Lute." in report and window.heard.parts[0][0].pitch == 24
    window.mode.setCurrentIndex(2)  # Mabi parts, notes moved to fit
    assert "Moved 1 note up or down by octaves (the same note, higher or lower) into what the Lute" in run(window, song)
    assert window.heard.parts[0][0].pitch == 36 and "red notes" not in window.report.toPlainText()
    assert "program=0" in (tmp_path / "song.mmi").read_text()

    (tmp_path / "bad.dls").write_text("not a sound bank")
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getOpenFileName", lambda *a: (str(tmp_path / "bad.dls"), ""))
    window.sounds.click()
    assert window.report.toPlainText().startswith("That file can't be used")


class FakePlayer:
    """Stands in for mabiscribe.play.Player: no sound, and time moves only when the test says."""
    made = 0

    def __init__(self):
        FakePlayer.made += 1
        self.score, self.playing, self.time, self.tick, self.closed = None, False, 0.0, 0, False
        self.alone = None

    def load(self, score):
        self.score, self.playing, self.time, self.tick = score, False, 0.0, 0

    def change(self, score):
        self.score, self.playing = score, False

    def play(self):
        self.playing = True

    def pause(self):
        self.playing = False

    def stop(self):
        self.playing, self.time, self.tick = False, 0.0, 0

    def seek(self, tick):
        self.tick = tick

    def play_alone(self, part):
        self.alone = part

    def close(self):
        self.closed = True


def test_play_pause_and_stop(tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    monkeypatch.setattr(FakePlayer, "made", 0)  # other test files make players too
    window = Window()
    assert not window.play.isEnabled() and window.where.text() == ""  # nothing to play yet
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64), (2, 4, 67)])
    run(window, song)
    assert window.play.isEnabled() and window.play.text() == "Play" and window.where.text() == "0:00 / 0:03"

    window.play.click()
    player = window.player
    assert player.playing and player.score.parts[0][0].pitch == 60
    assert window.play.text() == "Pause" and window.ticker.isActive()
    player.time = 1.6
    window.show_where()  # as the timer does while music plays
    assert window.where.text() == "0:01 / 0:03"

    window.play.click()
    assert not player.playing and window.play.text() == "Play" and window.where.text() == "0:01 / 0:03"
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    window.open.setFocus()  # Space plays and pauses, even when another button has the focus
    QTest.keyClick(window.windowHandle(), Qt.Key_Space)
    QTest.qWait(250)  # a shortcut presses the button on screen for a moment first
    assert player.playing
    window.stop.click()
    assert not player.playing and window.play.text() == "Play" and window.where.text() == "0:00 / 0:03"

    window.play.click()
    player.playing = False  # the song reached its end
    window.show_where()
    assert window.play.text() == "Play" and not window.ticker.isActive()

    window.play.click()
    run(window, tmp_path / "song.mmi")  # opening another score stops the music, and Play plays the new one
    assert not player.playing and player.score is window.heard and FakePlayer.made == 1
    window.close()
    assert player.closed and window.player is None


def test_the_notes_show_as_bars_or_sheet_music_and_the_line_follows_the_music(tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from mabiscribe import instruments
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    window.resize(860, 660)
    window.show()
    roll = window.roll
    assert roll.isVisible() and roll.score is None and window.sheet.isHidden()  # empty, ready to type
    run(window, write_midi(tmp_path / "song.mid", [(i, 1, 60 + i % 12) for i in range(40)]))
    assert window.view.currentData() == "roll" and roll.isVisible() and roll.score is window.heard

    window.play.click()
    window.player.tick = 96 * 39  # the last note: far past the first page
    window.show_where()  # as the timer does while music plays
    assert roll.tick == 96 * 39 and roll.horizontalScrollBar().value() > 0  # the page turned...
    assert roll.KEYS <= roll.x(roll.tick) < roll.viewport().width()  # ...so the line is in sight
    window.stop.click()
    assert roll.tick == 0 and roll.horizontalScrollBar().value() == 0
    QTest.mouseClick(roll.viewport(), Qt.LeftButton, pos=QPoint(roll.KEYS + roll.BEAT * 3, 20))
    assert window.player.tick == 96 * 3 and roll.tick == 96 * 3 and not window.player.playing
    window.play.click()
    QTest.mouseClick(roll.viewport(), Qt.LeftButton, pos=QPoint(roll.KEYS + roll.BEAT, 20))
    assert window.player.tick == 96 and window.player.playing  # it plays on from there
    window.stop.click()

    window.view.setCurrentIndex(window.view.findData("sheet"))
    window.view.activated.emit(window.view.currentIndex())
    assert window.sheet.isVisible() and roll.isHidden()
    deadline = time.monotonic() + 20
    while not window.sheet.page.lines and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.sheet.page.lines, window.sheet.page.text()
    line = window.sheet.line
    assert line.isVisible() and line.height() > 0
    start = line.geometry()
    window.play.click()
    window.player.tick = 96  # the second note
    window.show_where()
    assert line.x() > start.x() and line.y() == start.y()
    window.player.tick = 96 * 39
    window.show_where()
    assert line.y() > start.y()  # on a lower line of music
    window.stop.click()
    assert line.geometry() == start
    sheet = window.sheet  # a click on the music moves it there: place_line() the other way round
    assert all(sheet.tick_at(x, sheet.rows[row].center().y()) == tick for tick, x, row in sheet.marks)
    window.player.tick = 96 * 20
    window.show_where()
    spot = line.geometry().center()
    window.stop.click()
    QTest.mouseClick(sheet.page, Qt.LeftButton, pos=spot)
    assert abs(window.player.tick - 96 * 20) < 10 and abs(line.x() - (spot.x() - 1)) <= 1
    assert instruments.load_settings()["view"] == "sheet" and Window().view.currentData() == "sheet"

    window.view.setCurrentIndex(window.view.findData("none"))
    window.view.activated.emit(window.view.currentIndex())
    assert roll.isHidden() and window.sheet.isHidden()


def test_the_sheet_music_fills_the_window_again_when_it_is_resized(tmp_path, monkeypatch):
    pytest.importorskip("verovio")
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    sheet, bar = window.sheet, window.sheet.verticalScrollBar()

    def rows_at(width):
        """The lines of music once the drawing fills the window at this width."""
        window.resize(width, 660)
        deadline = time.monotonic() + 20
        unused = 999
        while not 0 <= unused < 60 and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
            unused = sheet.viewport().width() - sheet.page.minimumWidth() if sheet.page.lines else 999
        assert 0 <= unused < 60, sheet.page.text()
        return len(sheet.rows)

    def line_in_sight():
        return bar.value() <= sheet.line.y() < bar.value() + sheet.viewport().height()

    window.show()
    window.view.setCurrentIndex(window.view.findData("sheet"))
    window.view.activated.emit(window.view.currentIndex())
    run(window, write_midi(tmp_path / "song.mid", [(i, 1, 60 + i % 12) for i in range(400)]))
    rows = rows_at(1000)
    window.go_to(96 * 380)
    for width in (1800, 1000):
        assert (rows_at(width) < rows) == (width == 1800)  # wider: more bars on each line of music
        assert sheet.tick == window.player.tick == 96 * 380 and line_in_sight()

    bar.setValue(round(sheet.rows[4].top()))  # scrolled away from the green line: the resize leaves it there
    seen = sheet.tick_at(0, bar.value())
    for width in (1800, 1000, 1800, 1000):
        rows_at(width)
        top = sheet.marks[sheet.mark_at(seen)][2]  # the line of music with the note that was at the top
        assert abs(bar.value() - sheet.rows[top].top()) <= 1 and not line_in_sight()
    assert len(sheet.rows) == rows and sheet.tick == 96 * 380


def test_the_next_sheet_music_is_drawn_ahead_and_shows_at_once(tmp_path, monkeypatch):
    pytest.importorskip("verovio")
    from mabiscribe import sheet as drawing
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    sheet = window.sheet
    window.resize(1000, 660)
    window.show()
    window.view.setCurrentIndex(window.view.findData("sheet"))
    window.view.activated.emit(window.view.currentIndex())
    chords = [(i, 1, note) for i in range(60) for note in (50 + i % 7, 64, 67, 71 + i % 5, 76)]
    run(window, write_midi(tmp_path / "song.mid", chords))
    saved = {p.name: p.read_bytes() for p in tmp_path.glob("song*")}
    deadline = time.monotonic() + 40
    while (window.ahead is None or window.ahead.is_alive()) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    # Its own size and the screen's, for each way that has other notes.
    texts = {text for text, _ in sheet.kept}
    assert len(texts) >= 3 and {p.name: p.read_bytes() for p in tmp_path.glob("song*")} == saved  # nothing saved
    assert len(sheet.kept) == len(texts) * len({width for _, width in sheet.kept})

    def never(*args, **kwargs):
        raise AssertionError("drawn again")
    monkeypatch.setattr(drawing, "elsewhere", never)
    shown = sheet.page.lines
    window.mode.setCurrentIndex([m[2:] for m in MODES].index((False, "six")))
    window.mode.activated.emit(window.mode.currentIndex())
    wait(window)
    assert sheet.page.lines is not shown and sheet.shown[0] is window.heard and sheet.page.text() == ""
    window.close()


def test_another_rank_splits_the_song_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    run(window, write_midi(tmp_path / "song.mid", [(i / 2, 0.5, 60 + i * 7 % 12) for i in range(400)]))
    assert len(window.scrolls) == 1
    window.rank.setCurrentIndex(1)  # Practice
    window.rank.activated.emit(1)
    wait(window)
    assert len(window.scrolls) > 1 and window.copy.text().startswith("Copy scroll 1 of")
    assert [v.title for v in window.versions.items] == ["2. Full music, Piano"]  # it sounds the same: one version
    assert window.version_list.count() == 1 and window.shown is window.versions.items[0]


def test_full_music_plays_every_note_and_copy_gives_the_mabi_parts(tmp_path):
    window = Window()
    assert window.mode.currentText() == "Full music"  # the first way, unless the player picks another
    song = write_midi(tmp_path / "song.mid", [(0, 4, p) for p in (48, 55, 60, 64, 67)])
    assert "- Full music: you hear every note of the song." in run(window, song)
    pitches = lambda: [[n.pitch for n in part] for part in window.heard.parts]  # noqa: E731
    assert pitches() == [[67], [64], [48], [60], [55]]
    full = window.mml
    window.passage = (1, 1)
    window.show_passage()
    for button, heard in ((window.leave, [[], [64], [48], [60], [55]]), (window.another, [[64], [60], [48], [55]])):
        button.click()  # the note taken away is not heard as a grey one either
        wait(window)
        assert pitches() == heard
        window.undo.click()
        wait(window)
        assert pitches() == [[67], [64], [48], [60], [55]] and window.mml == full
    window.mode.setCurrentIndex(1)  # Mabi parts: what the game plays, and what Copy copies either way
    assert "Full music" not in run(window, song)
    assert len(window.heard.parts) == 3 and window.mml == full and full.count(",") == 2


def shown_tabs(window):
    return [window.tabs.tabText(i) for i in range(window.tabs.count()) if window.tabs.isTabVisible(i)]


def test_six_parts_gets_six_tabs_and_copy_gives_the_mabi_parts(tmp_path):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(b, 1, p) for b in range(8) for p in (36, 48, 52, 55, 60, 64, 67)])
    window.mode.setCurrentIndex(1)  # Mabi parts
    run(window, song)
    three, mml = window.heard.parts, window.mml
    assert shown_tabs(window) == ["Melody", "Chord 1", "Chord 2"]
    window.mode.setCurrentIndex(window.mode.findText("Six parts (not for Mabinogi)"))
    assert "- Six parts: Extra 1, 2 and 3 play" in run(window, song)
    assert shown_tabs(window) == ["Melody", "Chord 1", "Chord 2", "Extra 1", "Extra 2", "Extra 3"]
    assert window.heard.parts[:3] == three and window.mml == mml and mml.count(",") == 2
    assert [{n.pitch for n in part} for part in window.heard.parts] == [{67}, {64}, {36}, {48}, {52}, {55}]  # not 60
    assert not window.copy_six.isHidden() and window.copy_six.isEnabled()
    assert [row.text() for row in window.part_rows if row.isVisible()] == shown_tabs(window)  # in the Track menu
    window.copy_six.click()
    assert QApplication.clipboard().text() in (clipboard_six(window.heard.texts), "")
    assert window.copied.text().startswith("All six parts")
    window.copy.click()
    assert QApplication.clipboard().text() in (mml, "") and window.copied.text().startswith("The MML")
    assert {n.volume for part in window.heard.parts[3:] for n in part} == {4}  # softer than the game's three
    assert [len(read[0]) for read in window.reads] == [8] * 6  # each has its own text, which says the same
    window.tabs.setCurrentIndex(5)
    assert window.code.toPlainText().startswith("v4") and window.chars.text().endswith("not for Mabinogi)")
    window.tabs.setCurrentIndex(0)
    window.move_tab(-1)  # round to the last part in sight
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Extra 3"

    window.passage = (1, 2)
    window.show_passage()
    window.leave.click()  # the tune, left out here: no other part may play it instead
    wait(window)
    assert not window.heard.parts[0] and all(n.pitch != 67 for part in window.heard.parts for n in part)
    assert len(window.heard.parts) == 6

    slows = write_midi(tmp_path / "slows.mid", [(0, 4, p) for p in (48, 67, 76)], tempos=[(0, 100), (2, 60)])
    run(window, slows)
    assert window.heard.texts[0] == "t100>e2t60&e2" and window.mml == "MML@t100>e2t60v0e2,v5g1,v5<c1;"

    small = write_midi(tmp_path / "small.mid", [(0, 1, p) for p in (60, 64, 67)])
    assert "so the extra parts are empty." in run(window, small)
    assert not any(window.heard.parts[3:])
    save_mml(mml, tmp_path / "three.mmi")
    said = run(window, tmp_path / "three.mmi")  # a finished score has no other notes to add, and says so
    assert "To hear six parts, open the song itself" in said and len(shown_tabs(window)) == 3
    assert window.tabs.currentIndex() == 0 and window.copy_six.isHidden()
    assert [row.text() for row in window.part_rows if row.isVisible()] == shown_tabs(window)


def test_typing_in_an_extra_part_is_saved_and_opens_again(tmp_path, monkeypatch):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(b, 1, p) for b in range(4) for p in (36, 48, 52, 55, 64, 67)])
    window.mode.setCurrentIndex(window.mode.findText("Six parts (not for Mabinogi)"))
    run(window, song)
    mml = window.mml
    window.codes[4].setPlainText("v6o3cdef")
    assert [n.pitch for n in window.heard.parts[4]] == [48, 50, 52, 53] and len(window.heard.parts) == 6
    assert window.mml == mml and window.for_game() == [mml]  # Copy still gives the game's three
    asked = []
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getSaveFileName",
                        lambda parent, title, start, kinds: asked.append((start, kinds)) or (str(tmp_path / "six"), kinds))
    assert window.save_typed() and asked[0][0].endswith("song-edited.mmi") and "*.mne" not in asked[0][1]
    texts, parts = window.heard.texts, [[(n.start, n.pitch) for n in p] for p in window.heard.parts]
    other = Window()
    assert run(other, tmp_path / "six.mmi").endswith("No problems found.")
    assert other.file == tmp_path / "six.mmi"  # Save writes it there again
    assert other.heard.texts == texts and len(shown_tabs(other)) == 6
    assert [[(n.start, n.pitch) for n in p] for p in other.heard.parts] == parts


def test_another_way_is_heard_at_once_from_the_same_spot(tmp_path, monkeypatch):
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    run(window, write_midi(tmp_path / "song.mid", [(b, 1, p) for b in range(8) for p in (48, 55, 60, 64, 67)]))
    full = window.heard
    window.play.click()
    window.player.tick = 96 * 3
    window.mode.setCurrentIndex(1)
    window.mode.activated.emit(1)  # as when the player picks Mabi parts
    assert window.player.playing and window.player.score is full  # the music plays on while it is made
    wait(window)
    assert window.version_list.currentText() == "2. Mabi parts, Piano" and len(window.heard.parts) == 3
    assert window.player.score is window.heard and window.player.playing and window.player.tick == 96 * 3

    window.player.tick = 96 * 5
    window.mode.setCurrentIndex(0)
    window.mode.activated.emit(0)  # back to Full music: the version made already, at once
    assert window.version_list.count() == 2 and window.heard is full and window.player.score is full
    assert window.player.playing and window.player.tick == 96 * 5

    window.play.click()  # paused: the next way starts from the paused spot, still paused
    window.mode.setCurrentIndex(3)
    window.mode.activated.emit(3)
    wait(window)
    assert window.version_list.currentText() == "3. Main tune only, Piano" and window.player.score is window.heard
    assert not window.player.playing and window.player.tick == 96 * 5

    window.play.click()
    window.instrument.setCurrentIndex(window.instrument.findText("Violin"))
    window.instrument.activated.emit(window.instrument.currentIndex())  # another instrument: heard at once too
    wait(window)
    assert window.version_list.currentText() == "4. Main tune only, Violin" and window.heard.program == 22
    assert window.player.score is window.heard and window.player.playing and window.player.tick == 96 * 5


def test_play_without_fluidsynth_says_what_to_install(tmp_path, monkeypatch):
    from mabiscribe.gui import QMessageBox
    from mabiscribe.play import PLAY_INSTALL
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: said.append(text))
    monkeypatch.setitem(__import__("sys").modules, "fluidsynth", None)
    window = Window()
    run(window, write_midi(tmp_path / "song.mid", [(0, 1, 60)]))
    window.play.click()
    assert len(said) == 1 and said[0].startswith("mabiscribe can't play music on this computer yet.")
    assert PLAY_INSTALL in said[0] and window.play.text() == "Play" and window.player is None


def test_a_file_dropped_on_the_window_opens(tmp_path):
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent

    def mime(*paths):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
        return data

    def enter(data):
        # QDragEnterEvent's constructor is deprecated; the window reads only what the two share
        event = QDropEvent(QPointF(10, 10), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        event.ignore()
        window.dragEnterEvent(event)
        return event.isAccepted()

    window = Window()
    assert window.acceptDrops()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64)])
    assert enter(mime(song)) and enter(mime(tmp_path / "clip.webm"))
    assert not enter(mime(tmp_path / "notes.pdf"))  # not a song or score
    assert not enter(mime(song, song))  # one at a time

    data = mime(song)  # kept: the event doesn't own it
    window.dropEvent(QDropEvent(QPointF(10, 10), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    assert not window.open.isEnabled()  # working on it
    assert not enter(mime(song))  # nothing more is taken while it works
    deadline = time.monotonic() + 30
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.report.toPlainText().startswith(f"Wrote {tmp_path / 'song.mmi'}")
    assert window.mml == "MML@ce,,;"


def test_ticking_follow_the_singer_asks_then_installs_the_splitter(monkeypatch):
    from mabiscribe import splitter
    from mabiscribe.gui import QMessageBox
    said, answer, have = [], [QMessageBox.No], [False]
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: said.append(text))
    monkeypatch.setattr(QMessageBox, "question", lambda parent, title, text: said.append(text) or answer[0])
    monkeypatch.setattr(splitter, "installed", lambda: have[0])
    window = Window()
    assert "follows the singer" in window.split.text() and window.split.isEnabled()

    monkeypatch.setattr(splitter, "cannot_install", lambda: "installed with pip: run this")
    window.split.click()  # a copy that can't add it says what to run instead
    assert said == ["installed with pip: run this"] and not window.split.isChecked()

    monkeypatch.setattr(splitter, "cannot_install", lambda: None)
    said.clear()
    window.split.click()  # asks first, with the sizes, and does nothing on No
    assert "downloads about 330 MB" in said[0] and "about 1.0 GB" in said[0]
    assert not window.split.isChecked() and window.split_bar.isHidden()

    def install(progress):
        progress(40)
        have[0] = True
    monkeypatch.setattr(splitter, "install", install)
    answer[0] = QMessageBox.Yes
    window.split.click()
    assert window.split_note.text().startswith("Downloading") and not window.split.isEnabled()
    assert window.open.isEnabled()  # the window stays usable meanwhile
    deadline = time.monotonic() + 10
    while not window.split.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.split.isChecked() and window.split_note.text().startswith("Done")
    assert window.split_bar.isHidden()

    window.split.click()  # installed now: unticking and ticking again just works
    window.split.click()
    assert window.split.isChecked()

    have[0] = False
    window.split_ready("Could not download the part that follows the singer. Check that this computer is "
                       "online, then tick the box again.\n\nDetails, for someone helping you:\nFailed to fetch")
    assert window.split_note.text().endswith("tick the box again.") and "Failed to fetch" in window.split_note.toolTip()


def test_the_rank_is_asked_once_and_remembered(tmp_path, monkeypatch, settings):
    from mabiscribe import instruments
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    window = Window()
    assert window.rank.currentText() == "Don't split into scrolls"
    monkeypatch.setattr("mabiscribe.gui.QInputDialog.getItem", lambda *a: settings.append(a[3]) or (a[3][3], True))
    run(window, song)
    assert len(settings) == 1 and settings[0][0] == "I don't know (don't split)"
    assert window.rank.currentText() == "Composing rank: E" and instruments.load_settings()["rank"] == "E"
    run(window, song)
    assert len(settings) == 1  # not asked again
    assert Window().rank.currentText() == "Composing rank: E"


def test_copy_gives_each_scroll_in_turn(tmp_path):
    from mabiscribe import instruments
    instruments.save_setting("rank", "Practice")  # 200 characters of melody per scroll
    song = write_midi(tmp_path / "long.mid", [(i / 2, 0.5, 60 + i * 7 % 12) for i in range(32 * 8)])
    window = Window()
    report = run(window, song)
    n = len(window.scrolls)
    assert n > 1 and f"Split the song into {n} scrolls" in report
    assert window.copy.text() == f"Copy scroll 1 of {n}" and window.mml == window.scrolls[0]
    assert window.heard.parts[0][-1].end == 32 * 4 * 96  # Play still plays the whole song
    window.copy.click()
    assert window.copied.text().startswith(f"Scroll 1 of {n} is on the clipboard")
    assert QApplication.clipboard().text() in (window.scrolls[0], "")
    assert window.copy.text() == f"Copy scroll 2 of {n}"
    for _ in range(n - 1):
        window.copy.click()
    assert window.copied.text().startswith(f"Scroll {n} of {n}") and window.copy.text() == f"Copy scroll 1 of {n}"


def test_find_on_musical_nexus_searches_for_the_song_in_the_browser(tmp_path, monkeypatch):
    from mabiscribe.gui import search_title
    assert search_title(None) == ""
    assert search_title(tmp_path / "01 - Mabinogi_Theme (Official Video) [HD].mp3") == "Mabinogi Theme"
    assert search_title(tmp_path / "Tir Chonaill.mid") == "Tir Chonaill"
    opened, asked = [], []
    monkeypatch.setattr("mabiscribe.gui.QDesktopServices.openUrl", opened.append)
    answer = ["Tir Chonaill & more", True]
    monkeypatch.setattr("mabiscribe.gui.QInputDialog.getText",
                        lambda parent, title, label, text: asked.append(text) or tuple(answer))
    window = Window()
    run(window, write_midi(tmp_path / "02. Tir_Chonaill (live).mid", [(0, 1, 60)]))
    window.nexus.click()
    assert asked == ["Tir Chonaill"]  # the guess from the file name, for the player to change
    assert [u.toString() for u in opened] == ["https://musicalnexus.net/search?q=Tir+Chonaill+%26+more"]
    assert "Paste MML…" in window.report.toPlainText()
    answer[1] = False  # Cancel opens nothing
    window.nexus.click()
    assert len(opened) == 1


def test_steps_to_the_game_show_after_a_score_is_made(tmp_path):
    window = Window()
    window.show()
    assert not window.steps.isVisible()
    run(window, write_midi(tmp_path / "song.mid", [(0, 1, 60)]))
    assert window.steps.isVisible() and "Read from the Clipboard" in window.steps.text()
    run(window, tmp_path / "song.mmi")  # a score opened to listen to: the Copy button is off, so no steps
    assert not window.steps.isVisible()
    window.close()


def test_errors_say_what_to_do_next_in_plain_words(tmp_path):
    from pathlib import Path

    from mabiscribe.gui import plain_error

    def raised(e, song="song.mp3"):
        try:
            raise e
        except Exception as caught:
            return plain_error(Path(tmp_path / song), caught)

    gone = raised(FileNotFoundError(2, "No such file", str(tmp_path / "song.mp3")))
    assert gone == ["Could not make a score from song.mp3.", "song.mp3 isn't there any more. It may have been "
                    "moved, renamed or deleted. Open it again from where it is now."]
    assert "allowed to save" in raised(PermissionError(13, "Permission denied", str(tmp_path / "song.mmi")))[1]
    assert "disk is full" in raised(OSError(28, "No space left on device"))[1]
    assert raised(ValueError("no playable notes found"), "drums.mid")[1].startswith("There are no notes in drums.mid")
    assert "higher rank" in raised(ValueError("these limits are too small for even the first bar"))[1]
    assert "can't listen to recordings" in raised(ImportError("audio input needs Basic Pitch (x)"))[1]
    assert raised(ValueError("there is no MML@ text in it"), "notes.txt") == [
        "Could not open notes.txt.",
        "There is no MML in notes.txt. MML is the text the game reads a song from, and it starts with MML@."]
    odd = raised(KeyError("tempo"))  # from nowhere mabiscribe knows: say so, with a detail to report
    assert odd[1].startswith("Something went wrong") and odd[1].endswith("KeyError: 'tempo'")
    assert "Traceback" not in "\n".join(odd)


def test_mabiscribes_own_messages_are_shown_as_they_are(tmp_path, monkeypatch):
    from mabiscribe import audio
    from mabiscribe.gui import plain_error
    monkeypatch.setattr(audio, "ffmpeg", lambda: None)
    song = tmp_path / "clip.webm"
    song.write_bytes(b"not a video")
    try:
        audio.to_wav(song, tmp_path / "clip.wav")
    except FileNotFoundError as e:  # no file name in it: mabiscribe's own words, which say what to install
        lines = plain_error(song, e)
    assert lines[0] == "Could not make a score from clip.webm."
    assert lines[1].startswith("To read webm files, mabiscribe needs a program called ffmpeg")


def test_the_window_checks_the_times_before_it_starts(tmp_path):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    window.start.setText("1m30")
    assert "such as 1:30" in run(window, song) and window.open.isEnabled()
    window.start.setText("0:45")
    window.end.setText("0:30")
    assert run(window, tmp_path / "song.wav") == "The end (0:30) must come after the start (0:45)."
    assert "recordings and videos only" in run(window, song)
    window.start.clear(), window.end.clear()
    assert run(window, song).startswith("Wrote")


class FakeSong:
    """Stands in for the song you opened (compare.song_player): no sound, 30 seconds long."""
    made = []

    def __init__(self, path, on_error=None):
        FakeSong.made.append(self)
        self.path, self.on_error = path, on_error
        self.playing, self.time, self.length, self.closed = False, 0.0, 30.0, False

    def play(self):
        self.playing = True

    def pause(self):
        self.playing = False

    def stop(self):
        self.playing, self.time = False, 0.0

    def seek(self, secs):
        self.time = secs

    def close(self):
        self.closed = True


def test_each_run_is_kept_as_a_version_to_pick(tmp_path, monkeypatch):
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64), (2, 2, 67)], [(0, 4, 48)])
    window.mode.setCurrentIndex(3)  # Main tune only
    run(window, song)
    assert not window.compare_row.isHidden() and window.version_list.count() == 1
    assert not window.version_list.isEnabled()  # nothing to choose between yet
    tune, saved = window.mml, (tmp_path / "song.mmi").read_bytes()

    window.mode.setCurrentIndex(1)
    run(window, song)
    assert window.version_list.count() == 2 and window.version_list.isEnabled()
    assert window.version_list.currentText() == "2. Mabi parts, Piano"
    assert window.mml != tune and (tmp_path / "song.mmi").read_bytes() != saved

    window.play.click()
    player = window.player
    player.tick = 150
    window.version_list.setCurrentIndex(0)
    window.version_list.activated.emit(0)  # as when the player picks the first version
    assert window.mml == tune and (tmp_path / "song.mmi").read_bytes() == saved  # what Copy copies, and saved
    assert player.score is window.heard and player.score.parts[1:] in ([], [[], []])
    assert player.playing and player.tick == 150  # the same spot, still playing
    assert window.report.toPlainText().startswith(f"Wrote {tmp_path / 'song.mmi'}")

    for n in range(3, 8):
        run(window, song)
    assert window.version_list.count() == 5 and window.version_list.itemText(0).startswith("3. ")

    run(window, tmp_path / "song.mmi")  # a score, not a song: nothing to compare
    assert window.compare_row.isHidden() and window.version_list.count() == 0


def test_hear_the_song_you_opened_at_the_same_spot(tmp_path, monkeypatch):
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    monkeypatch.setattr("mabiscribe.compare.song_player", FakeSong)
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64), (2, 4, 67)], tempos=((0, 60),))
    run(window, song)  # a beat a second
    window.play.click()
    player = window.player
    player.tick = 2 * 96

    window.hear_song.click()
    heard = FakeSong.made[-1]
    assert heard.path == song and heard.playing and heard.time == 2.0 and not player.playing
    assert window.play.text() == "Pause" and window.where.text() == "0:02 / 0:30"
    window.play.click()  # Play and Pause now work on the song
    assert not heard.playing and window.play.text() == "Play"

    heard.time = 3.5
    window.hear_score.click()
    assert player.tick == 336 and not player.playing  # 3.5 beats in, paused as the song was
    window.play.click()
    assert player.playing
    window.hear_song.click()
    assert heard.time == 3.5 and heard.playing and not player.playing and len(FakeSong.made) == 1
    window.stop.click()
    assert not heard.playing and heard.time == 0.0 and player.tick == 0

    from mabiscribe.gui import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: said.append(text))
    window.hear_song.click()
    heard.on_error("unsupported format")  # Qt could not play the file
    assert window.hear_score.isChecked() and said[0].startswith("mabiscribe can't play song.mid, the song you")
    other = write_midi(tmp_path / "other.mid", [(0, 1, 60)])
    run(window, other)  # another song: its own versions and player
    assert heard.closed and window.version_list.count() == 1 and window.hear_score.isChecked()


# ---- Typing notes ----------------------------------------------------------------------------------

def type_keys(window, text):
    from PySide6.QtTest import QTest
    QTest.keyClicks(window.code, text)


def answer_unsaved(monkeypatch, *answers):
    """Answer "Save them first?" with these, in turn; returns the answers left."""
    from mabiscribe.gui import QMessageBox
    left = [getattr(QMessageBox, a) for a in answers]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: left.pop(0))
    return left


def test_type_notes_hear_them_and_save_them(tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    monkeypatch.setattr("mabiscribe.play.Player", FakePlayer)
    window = Window()
    window.show()
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    assert window.code.hasFocus() and not window.play.isEnabled() and not window.save.isEnabled()
    type_keys(window, "o1d4")  # octave 1's d, a quarter note
    note = window.heard.parts[0][0]
    assert (note.start, note.end, note.pitch) == (0, 96, 26) and window.roll.score is window.heard
    assert "o1" in window.at_cursor.text() and window.chars.text() == "Characters: 4, the score fits rank Practice"
    window.tabs.setCurrentIndex(1)
    type_keys(window, "l8t90cx")
    assert window.heard.texts == ["o1d4", "l8t90cx", ""] and window.heard.tempos == [(0, 90)]
    assert [n.pitch for n in window.heard.parts[1]] == [60] and window.roll.active == 1
    assert window.wrong.text() == "Character 7: 'x' is not MML, so it is skipped"
    QTest.keyClick(window.code, Qt.Key_Backspace)
    assert window.wrong.text() == "" and window.mml == "MML@o1d4,l8t90c,;"

    QTest.keyClick(window.windowHandle(), Qt.Key_Space)  # plays, and types no space
    QTest.qWait(250)
    assert window.player.playing and window.heard.texts[1] == "l8t90c"
    window.player.tick = 40
    window.show_where()
    assert window.code.playing.at == 5  # the c sounding is marked
    type_keys(window, "d")  # typing pauses, and the spot stays
    assert not window.player.playing and window.player.score is window.heard and window.player.tick == 40
    window.play_from_cursor()
    assert window.player.playing and window.player.tick == 96
    window.stop.click()

    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getSaveFileName", lambda *a: (str(tmp_path / "mine.mmi"), ""))
    assert window.isWindowModified()
    window.save.click()
    assert not window.isWindowModified() and "MML@o1d4,l8t90cd,,;" in (tmp_path / "mine.mmi").read_text()
    type_keys(window, "e")
    window.save.click()  # the same file, without asking
    assert "MML@o1d4,l8t90cde,,;" in (tmp_path / "mine.mmi").read_text()
    window.close()


def test_typing_that_is_not_saved_is_never_dropped_without_asking(tmp_path, monkeypatch):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    type_keys(window, "cde")
    left = answer_unsaved(monkeypatch, "Cancel", "Cancel", "Cancel", "Discard")
    window.run(song)
    window.new.click()
    assert not window.close() and window.heard.texts[0] == "cde" and len(left) == 1
    run(window, song)
    assert not left and window.heard.texts[0] == "c" and not window.isWindowModified()


def test_typing_over_a_song_keeps_its_version_and_its_file(tmp_path, monkeypatch):
    from mabiscribe.gui import QMessageBox
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(b, 1, p) for b in range(4) for p in (48, 60, 67, 72)])
    run(window, song)
    made, mml, saved = window.heard, window.mml, (tmp_path / "song.mmi").read_text()
    assert window.mml == "MML@" + ",".join(made.texts) + ";" and not window.version_list.isEnabled()
    type_keys(window, "o5e")
    assert window.mml.startswith("MML@o5e") and len(window.heard.parts) == 4  # Full music's other notes stay
    assert not window.another.isEnabled() and window.passage_where.text().startswith("You changed the notes by typing")
    window.mode.activated.emit(1)  # another way would take its place, so it waits for Run again
    assert window.open.isEnabled() and window.isWindowModified()

    names, said = [tmp_path / "song.mmi", tmp_path / "song-edited.mmi"], []
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getSaveFileName", lambda *a: (str(names.pop(0)), ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: said.append(text))
    window.save.click()  # mabiscribe writes song.mmi itself, so the typing would be lost there
    assert "pick another name" in said[0] and (tmp_path / "song.mmi").read_text() == saved
    window.save.click()
    assert "mml-track=MML@o5e" in (tmp_path / "song-edited.mmi").read_text() and not window.isWindowModified()

    window.version_list.activated.emit(0)  # back to the version as it was made
    assert window.heard is made and window.mml == mml and window.code.toPlainText() == made.texts[0]


def test_an_opened_score_keeps_its_text_and_copies_as_the_game_reads_it(tmp_path):
    window = Window()
    score = tmp_path / "held.mmi"
    score.write_text("[mml-score]\nversion=1\ntitle=Held\ntime=4/4\nmml-track=MML@c4t90&c4d,l8ee,,;\nprogram=0\n")
    run(window, score)
    assert window.code.toPlainText() == "c4t90&c4d" and window.instrument.currentText() == "Lute"
    window.copy.click()  # the game's own spelling of a note held across a change of speed
    assert window.scrolls == ["MML@c2d,e8e8t90,;"]
    assert window.file == score and not window.isWindowModified()

    window.rank.setCurrentIndex(1)  # Practice: 200 characters
    window.code.setPlainText("o5c16o3d+16" * 60)
    assert window.chars.text().startswith("Characters: 660 of 200")
    window.rank.activated.emit(1)
    window.copy.click()
    assert len(window.scrolls) > 1 and window.copy.text() == f"Copy scroll 2 of {len(window.scrolls)}"

    two = tmp_path / "two.mmi"  # saving over it would lose its second track, so Save asks for a name
    two.write_text("[mml-score]\nmml-track=MML@c,,,;\nmml-track=MML@d,,,;\n")
    window.unsaved = False
    run(window, two)
    assert window.heard.texts[0] == "c" and window.file is None
    run(window, write_midi(tmp_path / "song.mid", [(0, 1, 60)]))
    assert window.instrument.currentText() == "Piano"  # the player's own choice, not the last score's


def test_a_whole_mml_text_fills_all_three_parts(tmp_path):
    window = Window()
    window.code.pasted.emit("MML@cde,l8g,o3c;")
    assert [b.toPlainText() for b in window.codes[:3]] == ["cde", "l8g", "o3c"] and window.isWindowModified()
    (tmp_path / "song.txt").write_text("my song MML@ab,,;")
    window.unsaved = False
    run(window, tmp_path / "song.txt")
    assert window.heard.texts == ["ab", "", ""] and window.file is None and window.play.isEnabled()
