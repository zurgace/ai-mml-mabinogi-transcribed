"""The mabiscribe window: open a song (MIDI or audio) to turn it into MML, or a score to check it."""
import importlib.util
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QMainWindow,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from . import convert
from .audio import EXTENSIONS
from .cli import summary
from .mml import RANK_LIMITS
from .read import check

SONGS = (".mid", ".midi", *EXTENSIONS)
SCORES = (".mmi", ".mne", ".txt")
HAS_DEMUCS = importlib.util.find_spec("demucs") is not None


class Window(QMainWindow):
    finished = Signal(object, object)  # the report's lines, and the game's MML (None for a checked score)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("mabiscribe")
        self.path = self.mml = None
        self.open = QPushButton("Open a song or score…")
        self.again = QPushButton("Run again")
        self.mode = QComboBox()
        self.mode.addItems(["Melody only", "Melody and chords"])
        self.rank = QComboBox()
        self.rank.addItems(["Any length"] + [f"Fit rank {r}" for r in RANK_LIMITS])
        self.split = QCheckBox("Split instruments first (audio only)")
        self.split.setToolTip("Uses Demucs; slow" if HAS_DEMUCS else
                              "Demucs is not installed: run the installer again with --demucs")
        self.report = QPlainTextEdit(readOnly=True)
        self.report.setPlaceholderText("Open a MIDI or audio file to turn it into Mabinogi MML, "
                                       "or a .mmi or .mne score to check its MML.")
        self.copy = QPushButton("Copy MML for the game")
        self.folder = QPushButton("Open folder")

        options, actions, layout = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        for w in (self.open, self.again):
            actions.addWidget(w)
        for w in (self.mode, self.rank, self.split):
            options.addWidget(w)
        bottom = QHBoxLayout()
        for w in (self.copy, self.folder):
            bottom.addWidget(w)
        for row in (actions, options):
            layout.addLayout(row)
        layout.addWidget(self.report)
        layout.addLayout(bottom)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.open.clicked.connect(self.choose)
        self.again.clicked.connect(lambda: self.run(self.path))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.mml))
        self.folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))))
        self.finished.connect(self.show_report)
        self.busy(False)

    def choose(self):
        patterns = " ".join(f"*{e}" for e in SONGS + SCORES)
        start = str(self.path.parent if self.path else Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Open a song or score", start,
                                              f"Songs and scores ({patterns});;All files (*)")
        if path:
            self.run(Path(path))

    def run(self, path):
        self.path, self.mml = path, None
        self.busy(True)
        self.report.setPlainText(f"Working on {path.name}…")
        options = dict(mode=("melody", "chords")[self.mode.currentIndex()],
                       rank=list(RANK_LIMITS)[self.rank.currentIndex() - 1] if self.rank.currentIndex() else None,
                       separate=self.split.isChecked() and path.suffix.lower() in EXTENSIONS)
        threading.Thread(target=self.work, args=(path, options), daemon=True).start()

    def work(self, path, options):
        """Runs off the window's thread, so the window stays responsive; `finished` hands the result back."""
        try:
            if path.suffix.lower() in SONGS:
                report = convert(path, **options)
                self.finished.emit(summary(report), report["mml"])
            else:
                self.finished.emit(check(path.read_text(encoding="utf-8", errors="replace"))[0], None)
        except Exception as e:  # any failure is shown in the window rather than lost
            self.finished.emit([f"Could not read {path.name}: {e}"], None)

    def show_report(self, lines, mml):
        self.mml = mml
        self.report.setPlainText("\n".join(lines))
        self.busy(False)

    def busy(self, busy):
        for w in (self.open, self.mode, self.rank):
            w.setEnabled(not busy)
        self.split.setEnabled(not busy and HAS_DEMUCS)
        self.again.setEnabled(not busy and self.path is not None)
        self.folder.setEnabled(not busy and self.path is not None)
        self.copy.setEnabled(not busy and self.mml is not None)


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("mabiscribe")  # matches the app menu entry, so the taskbar shows its icon
    window = Window()
    window.resize(720, 460)
    window.show()
    if len(sys.argv) > 1:  # opened with a file, e.g. "Open with mabiscribe" in the file manager
        window.run(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
