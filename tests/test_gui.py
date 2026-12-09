"""The window converts a song, checks a score and reports failures. Runs without a screen."""
import os
import time

import pytest

pytest.importorskip("PySide6", reason="needs the gui extra")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from mabiscribe.gui import Window  # noqa: E402
from test_mabiscribe import write_midi  # noqa: E402

app = QApplication.instance() or QApplication([])


def run(window, path):
    window.run(path)
    deadline = time.monotonic() + 30
    while not window.open.isEnabled() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    return window.report.toPlainText()


def test_window_converts_checks_and_reports_failures(tmp_path):
    window = Window()
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 64)])
    assert run(window, song).startswith(f"Wrote {tmp_path / 'song.mmi'}")
    assert window.copy.isEnabled() and window.mml == "MML@ce,,;"
    window.copy.click()
    assert QApplication.clipboard().text() in ("MML@ce,,;", "")  # some offscreen setups have no clipboard

    assert run(window, tmp_path / "song.mmi").endswith("No problems found.")
    assert not window.copy.isEnabled()  # a saved score's MML is spelled for editors, not the game

    (tmp_path / "bad.mid").write_text("not a midi file")
    assert run(window, tmp_path / "bad.mid").startswith("Could not read bad.mid:")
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
    assert window.report.toPlainText() == "pasted.mmi already exists; paste again and pick another name."

    QApplication.clipboard().setText("no mml here")
    window.paste.click()
    assert window.report.toPlainText().startswith("The clipboard holds no MML@")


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

    def scan(found):
        said.clear()
        monkeypatch.setattr(update, "newer_release", found)
        window.upgrade.click()
        deadline = time.monotonic() + 10
        while not said and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window.open.isEnabled()
        return said

    assert scan(lambda: None) == [f"No newer mabiscribe is out: you have {__version__}."]

    def offline():
        raise OSError("no network")
    assert scan(offline) == ["Could not check for updates:\nno network"]

    assert scan(lambda: release) == [f"mabiscribe v9.9.9 is out; you have {__version__}. Update now?"]
    assert window.upgrade.text() == "Update to v9.9.9" and not opened  # said no: nothing installed
    answer[0] = QMessageBox.Yes  # this test's copy was not installed by an installer, so it opens the release page
    scan(lambda: release)
    assert [u.toString() for u in opened] == ["https://example.invalid/v9.9.9"]

    window.restart("no network")  # an update that failed leaves the window usable and says why
    assert window.report.toPlainText().startswith("Could not update mabiscribe:\nno network")
    assert window.open.isEnabled()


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
    assert "Moved 1 note by octaves into what the Lute can play" in run(window, song)
    assert "program=0" in (tmp_path / "song.mmi").read_text()

    (tmp_path / "bad.dls").write_text("not a sound bank")
    monkeypatch.setattr("mabiscribe.gui.QFileDialog.getOpenFileName", lambda *a: (str(tmp_path / "bad.dls"), ""))
    window.sounds.click()
    assert window.report.toPlainText().startswith("That file can't be used")
