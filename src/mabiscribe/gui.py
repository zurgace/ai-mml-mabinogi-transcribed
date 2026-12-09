"""The mabiscribe window: open a song (MIDI or audio) to turn it into MML, or a score to check it."""
import importlib.util
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QProcess, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QStyle, QVBoxLayout, QWidget)

from . import __version__, convert, instruments, update
from .audio import EXTENSIONS
from .cli import summary
from .mml import RANK_LIMITS
from .score import TYPES, check_file, save_mml

SONGS = (".mid", ".midi", *EXTENSIONS)
SCORES = (".mmi", ".mne", ".txt")
HAS_DEMUCS = importlib.util.find_spec("demucs") is not None


class Window(QMainWindow):
    finished = Signal(object, object)  # the report's lines, and the game's MML (None for a checked score)
    found = Signal(object, bool)  # a newer release as GitHub describes it, None, or the error; and if asked for
    installed = Signal(object)  # None once an update is installed, or what went wrong

    def __init__(self):
        super().__init__()
        self.setWindowTitle("mabiscribe")
        self.path = self.mml = self.release = None
        self.upgrade = QPushButton(self.style().standardIcon(QStyle.SP_ArrowUp), "Scan for updates")
        self.upgrade.setToolTip("See whether a newer mabiscribe is out, and install it if you agree")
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
        self.instrument = QComboBox()
        self.instrument.setToolTip("The instrument you will play the song on in game. Notes it can't reach "
                                   "move up or down to ones it can.")
        self.sounds = QPushButton("Game sounds…")
        self.sounds.setToolTip("Find your game's MSXSpirits.DLS (in its MP3 folder), so songs sound as in game")
        self.load_instruments()
        self.report = QPlainTextEdit(readOnly=True)
        self.report.setPlaceholderText("Open a MIDI or audio file to turn it into Mabinogi MML, "
                                       "or a .mmi or .mne score to check its MML. Copied MML, such as "
                                       "a part from Musical Nexus? Paste it to save it as a score.")
        self.copy = QPushButton("Copy MML for the game")
        self.folder = QPushButton("Open folder")

        options, actions, layout = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        for w in (self.upgrade, self.open, self.paste, self.again):
            actions.addWidget(w)
        for w in (self.mode, self.rank, self.split, self.instrument, self.sounds):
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
        self.paste.clicked.connect(self.paste_mml)
        self.sounds.clicked.connect(self.choose_sounds)
        self.instrument.activated.connect(
            lambda: instruments.save_setting("instrument", self.instrument.currentData()))
        self.again.clicked.connect(lambda: self.run(self.path))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.mml))
        self.folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))))
        self.finished.connect(self.show_report)
        self.upgrade.clicked.connect(lambda: self.check_for_update(asked=True))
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

    def load_instruments(self):
        """Fill the instrument list: from the game's own file when it is found, else mabiscribe's list."""
        game = instruments.game_sounds()
        try:
            found = instruments.read_dls(game) if game else None
        except (OSError, ValueError):
            found = None
        chosen = self.instrument.currentData()
        if chosen is None:
            chosen = instruments.load_settings().get("instrument", 21)
        self.instrument.clear()
        for i in instruments.choices(found):
            self.instrument.addItem(i.name, i.number)
        self.instrument.setCurrentIndex(max(self.instrument.findData(chosen), 0))
        self.sounds.setText("Game sounds ✓" if found else "Game sounds…")
        self.sounds.setToolTip(f"Songs play with your game's own sounds, from {game}" if found else
                               "Your game's sounds were not found, so songs play with stand-in sounds. "
                               "Click to find MSXSpirits.DLS, in the game's MP3 folder.")

    def choose_sounds(self):
        game = instruments.game_sounds()
        path, _ = QFileDialog.getOpenFileName(self, "Find your game's MSXSpirits.DLS (in its MP3 folder)",
                                              str(game.parent if game else Path.home()),
                                              "Game sounds (*.dls *.DLS);;All files (*)")
        if not path:
            return
        try:
            count = len(instruments.read_dls(path))
        except (OSError, ValueError) as e:
            self.report.setPlainText(f"That file can't be used: {e}. Choose MSXSpirits.DLS, in the MP3 folder "
                                     "of the folder Mabinogi is installed in.")
            return
        instruments.save_setting("game_sounds", path)  # only where it is: the file is never copied
        self.load_instruments()
        self.report.setPlainText(f"Found {count} instruments in your game's sounds. Songs now play with them.")

    def run(self, path):
        self.path, self.mml = path, None
        self.busy(True)
        self.report.setPlainText(f"Working on {path.name}…")
        options = dict(mode=("melody", "chords")[self.mode.currentIndex()],
                       rank=list(RANK_LIMITS)[self.rank.currentIndex() - 1] if self.rank.currentIndex() else None,
                       separate=self.split.isChecked() and path.suffix.lower() in EXTENSIONS,
                       instrument=self.instrument.currentData())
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

    def check_for_update(self, asked=False):
        """Asks GitHub for a newer release, off the window's thread: at start-up, or when the user clicks."""
        if asked:
            self.busy(True)
            self.upgrade.setText("Scanning for updates…")

        def check():
            try:
                self.found.emit(update.newer_release(), asked)
            except Exception as e:  # offline, or GitHub unreachable or refusing
                self.found.emit(e, asked)
        threading.Thread(target=check, daemon=True).start()

    def show_update(self, release, asked):
        """The button names a newer release; when the user asked, a box says what was found."""
        failed = isinstance(release, Exception)
        if not failed:
            self.release = release
        self.upgrade.setText(f"Update to {self.release['tag_name']}" if self.release else "Scan for updates")
        self.upgrade.setStyleSheet("font-weight: bold" if self.release else "")
        if not asked:  # the start-up check stays quiet, even when it failed
            return
        self.busy(False)
        if failed:
            QMessageBox.warning(self, "mabiscribe", f"Could not check for updates:\n{release}")
        elif not release:
            QMessageBox.information(self, "mabiscribe", f"No newer mabiscribe is out: you have {__version__}.")
        elif QMessageBox.question(self, "mabiscribe", f"mabiscribe {release['tag_name']} is out; you have "
                                  f"{__version__}. Update now?") == QMessageBox.Yes:
            self.install_update()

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
        for w in (self.open, self.paste, self.upgrade, self.mode, self.rank, self.instrument, self.sounds):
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
