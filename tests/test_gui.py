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


def test_a_newer_release_shows_an_update_button(monkeypatch):
    from mabiscribe import update
    release = {"tag_name": "v9.9.9", "html_url": "https://example.invalid/v9.9.9", "assets": []}
    monkeypatch.setattr(update, "newer_release", lambda: release)
    window = Window()
    assert window.upgrade.isHidden()
    window.check_for_update()
    deadline = time.monotonic() + 10
    while window.upgrade.isHidden() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.upgrade.text() == "mabiscribe v9.9.9 is out. Update now"

    opened = []  # this test's copy was not installed by an installer, so the button opens the release page
    monkeypatch.setattr("mabiscribe.gui.QDesktopServices.openUrl", opened.append)
    window.upgrade.click()
    assert [u.toString() for u in opened] == ["https://example.invalid/v9.9.9"]

    window.restart("no network")  # an update that failed leaves the window usable and says why
    assert window.report.toPlainText().startswith("Could not update mabiscribe:\nno network")
    assert window.open.isEnabled()
