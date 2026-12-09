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
