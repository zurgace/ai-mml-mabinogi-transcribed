"""The mabiscribe window: open a song (MIDI or audio) to turn it into MML, or a score to check it."""
import importlib.util
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QProcess, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QMainWindow,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from . import convert, update
from .audio import EXTENSIONS
from .cli import summary
from .mml import RANK_LIMITS
from .score import TYPES, check_file, save_mml

SONGS = (".mid", ".midi", *EXTENSIONS)
SCORES = (".mmi", ".mne", ".txt")
HAS_DEMUCS = importlib.util.find_spec("demucs") is not None


class Window(QMainWindow):
    finished = Signal(object, object)  # the report's lines, and the game's MML (None for a checked score)
    found = Signal(object)  # a newer release, as GitHub describes it
    installed = Signal(object)  # None once an update is installed, or what went wrong

    def __init__(self):
        super().__init__()
        self.setWindowTitle("mabiscribe")
        self.path = self.mml = self.release = None
        self.upgrade = QPushButton()  # shown when a newer release is out
        self.upgrade.setStyleSheet("font-weight: bold")
        self.upgrade.hide()
        self.open = QPushButton("Open a song or score…")
        self.paste = QPushButton("Paste MML…")
        self.paste.setShortcut(QKeySequence.Paste)
        self.paste.setToolTip("Save the MML@...; on the clipboard as a score, "
                              "such as a part copied from Musical Nexus (Ctrl+V)")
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
                                       "or a .mmi or .mne score to check its MML. Copied MML, such as "
                                       "a part from Musical Nexus? Paste it to save it as a score.")
        self.copy = QPushButton("Copy MML for the game")
        self.folder = QPushButton("Open folder")

        options, actions, layout = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        for w in (self.open, self.paste, self.again):
            actions.addWidget(w)
        for w in (self.mode, self.rank, self.split):
            options.addWidget(w)
        bottom = QHBoxLayout()
        for w in (self.copy, self.folder):
            bottom.addWidget(w)
        layout.addWidget(self.upgrade)
        for row in (actions, options):
            layout.addLayout(row)
        layout.addWidget(self.report)
        layout.addLayout(bottom)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.open.clicked.connect(self.choose)
        self.paste.clicked.connect(self.paste_mml)
        self.again.clicked.connect(lambda: self.run(self.path))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.mml))
        self.folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))))
        self.finished.connect(self.show_report)
        self.upgrade.clicked.connect(self.install_update)
        self.found.connect(self.show_update)
        self.installed.connect(self.restart)
        self.busy(False)

    def choose(self):
        patterns = " ".join(f"*{e}" for e in SONGS + SCORES)
        start = str(self.path.parent if self.path else Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Open a song or score", start,
                                              f"Songs and scores ({patterns});;All files (*)")
        if path:
            self.run(Path(path))

    def paste_mml(self):
        text = QApplication.clipboard().text()
        if "MML@" not in text.upper():
            self.report.setPlainText("The clipboard holds no MML@...; text. Copy a part's MML first, "
                                     "such as with a song's copy button on Musical Nexus.")
            return
        start = self.path.parent if self.path else Path.home()
        path, kind = QFileDialog.getSaveFileName(self, "Save the pasted MML as", str(start / "song.mmi"),
                                                 "MabiIcco score (*.mmi);;Musical Nexus Editor file (*.mne)")
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() not in TYPES:  # some file dialogs leave the extension off
            path = path.with_name(path.name + (".mne" if "mne" in kind else ".mmi"))
            if path.exists():  # the dialog asked about overwriting the name without it, not this one
                self.report.setPlainText(f"{path.name} already exists; paste again and pick another name.")
                return
        try:
            save_mml(text, path)
        except (OSError, ValueError) as e:
            self.report.setPlainText(f"Could not save {path.name}: {e}")
            return
        self.run(path)  # checks the new score, so its problems and rank show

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
                self.finished.emit(check_file(path)[0], None)
        except Exception as e:  # any failure is shown in the window rather than lost
            self.finished.emit([f"Could not read {path.name}: {e}"], None)

    def show_report(self, lines, mml):
        self.mml = mml
        self.report.setPlainText("\n".join(lines))
        self.busy(False)

    def check_for_update(self):
        def check():
            try:
                release = update.newer_release()
            except Exception:  # offline, or GitHub unreachable or refusing: no notice, nothing else to do
                return
            if release:
                self.found.emit(release)
        threading.Thread(target=check, daemon=True).start()

    def show_update(self, release):
        self.release = release
        self.upgrade.setText(f"mabiscribe {release['tag_name']} is out. Update now")
        self.upgrade.setToolTip(release["html_url"])
        self.upgrade.show()

    def install_update(self):
        if not update.installed_by():  # such as a copy installed from source: it updates its own way
            QDesktopServices.openUrl(QUrl(self.release["html_url"]))
            return
        self.busy(True)
        self.report.setPlainText(f"Downloading and installing mabiscribe {self.release['tag_name']}… "
                                 "It opens again when it is done.")

        def work():
            try:
                update.install(self.release)
                self.installed.emit(None)
            except Exception as e:  # shown in the window rather than lost
                self.installed.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def restart(self, error):
        if error:
            self.report.setPlainText(f"Could not update mabiscribe:\n{error}\n\n"
                                     f"To update by hand, see {update.RELEASES}")
            self.busy(False)
            return
        if update.installed_by() == "linux":  # Windows: the installer opens the new window itself
            QProcess.startDetached(sys.executable, ["-m", "mabiscribe.gui"])
        QApplication.quit()

    def busy(self, busy):
        for w in (self.open, self.paste, self.upgrade, self.mode, self.rank):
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
    window.check_for_update()
    if len(sys.argv) > 1:  # opened with a file, e.g. "Open with mabiscribe" in the file manager
        window.run(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
