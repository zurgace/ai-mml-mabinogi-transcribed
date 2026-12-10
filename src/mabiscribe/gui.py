"""The mabiscribe window: open a song (MIDI or audio) to turn it into MML, or a score to check it."""
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QStyle,
                               QVBoxLayout, QWidget)

from . import __version__, clock, convert, instruments, seconds, splitter, update
from .audio import EXTENSIONS
from .cli import summary
from .mml import RANK_LIMITS
from .score import TYPES, check_file, read_score, save_mml

SONGS = (".mid", ".midi", *EXTENSIONS)
SCORES = (".mmi", ".mne", ".txt")
NO_RANK = "Don't split into scrolls"
RANK_HELP = ("Your Composing skill's rank in Mabinogi sets how long one score scroll can be. A song too "
             "long for one scroll is split into several, to play one after another. Your rank is in the "
             "game's Skills window.")


class Window(QMainWindow):
    finished = Signal(object, object)  # the report's lines, and the game's MML (None for a checked score)
    found = Signal(object, bool)  # a newer release as GitHub describes it, None, or the error; and if asked for
    installed = Signal(object)  # None once an update is installed, or what went wrong
    split_progress = Signal(int)  # how far the splitter's download has got, in percent
    split_added = Signal(object)  # None once the splitter is installed, or what went wrong

    def __init__(self):
        super().__init__()
        self.setWindowTitle("mabiscribe")
        self.path = self.mml = self.release = None
        self.heard = self.player = None  # the score Play plays, and what plays it (made at the first Play)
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
        self.rank.addItems([NO_RANK] + [f"Composing rank: {r}" for r in RANK_LIMITS])
        self.rank.setToolTip(RANK_HELP)
        saved = instruments.load_settings().get("rank")
        self.rank.setCurrentIndex(list(RANK_LIMITS).index(saved) + 1 if saved in RANK_LIMITS else 0)
        self.rank.activated.connect(self.save_rank)
        self.scrolls, self.next_scroll = [], 0  # each scroll's game MML, and the one Copy copies next
        self.split = QCheckBox("Melody follows the singer (recordings)")
        self.split.setToolTip("Picks the singer's voice out of a recording first, so the melody follows the voice "
                              "and not a higher instrument. A 3-minute song takes about a minute longer.")
        self.adding_split = False  # downloading the part that follows the singer
        self.split_bar = QProgressBar(maximum=100, visible=False)
        self.split_note = QLabel(visible=False, wordWrap=True)
        self.instrument = QComboBox()
        self.instrument.setToolTip("The instrument you will play the song on in game. Notes it can't reach "
                                   "move up or down to ones it can.")
        self.sounds = QPushButton("Game sounds…")
        self.sounds.setToolTip("Find your game's MSXSpirits.DLS (in its MP3 folder), so songs sound as in game")
        self.load_instruments()
        self.report = QPlainTextEdit(readOnly=True)
        self.report.setPlaceholderText("Open a MIDI, audio or video file, or drop one here, to turn it into "
                                       "Mabinogi MML, or a .mmi or .mne score to check its MML. Copied MML, such as "
                                       "a part from Musical Nexus? Paste it to save it as a score.")
        self.copy = QPushButton("Copy MML for the game")
        self.copied = QLabel()  # which scroll is on the clipboard
        self.folder = QPushButton("Open folder")
        self.play = QPushButton()
        # Space plays and pauses. Not the button's own shortcut: each setText() clears that.
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=lambda: self.play.animateClick())
        self.stop = QPushButton(self.style().standardIcon(QStyle.SP_MediaStop), "Stop")
        self.stop.setToolTip("Stop the music and go back to the start")
        self.where = QLabel()
        self.where.setToolTip("How far the music has played, and how long the song is")
        self.ticker = QTimer(self, interval=200)  # moves the time along while music plays
        self.show_playing(False)

        options, actions, layout = QHBoxLayout(), QHBoxLayout(), QVBoxLayout()
        for w in (self.upgrade, self.open, self.paste, self.again):
            actions.addWidget(w)
        for w in (self.mode, self.rank, self.split, self.instrument, self.sounds):
            options.addWidget(w)
        bottom = QHBoxLayout()
        for w in (self.copy, self.copied, self.folder):
            bottom.addWidget(w)
        listen = QHBoxLayout()
        for w in (self.play, self.stop, self.where):
            listen.addWidget(w)
        listen.addStretch()
        splitting = QHBoxLayout()
        for w in (self.split_note, self.split_bar):
            splitting.addWidget(w)
        for row in (actions, options, splitting, listen):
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
        self.copy.clicked.connect(self.copy_scroll)
        self.folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))))
        self.finished.connect(self.show_report)
        self.upgrade.clicked.connect(lambda: self.check_for_update(asked=True))
        self.found.connect(self.show_update)
        self.installed.connect(self.restart)
        self.split.clicked.connect(self.split_clicked)
        self.split_progress.connect(self.split_bar.setValue)
        self.split_added.connect(self.split_ready)
        self.play.clicked.connect(self.play_or_pause)
        self.stop.clicked.connect(self.stop_playing)
        self.ticker.timeout.connect(self.show_where)
        self.setAcceptDrops(True)  # a file dropped on the window opens like Open a song or score…
        self.busy(False)

    def choose(self):
        patterns = " ".join(f"*{e}" for e in SONGS + SCORES)
        start = str(self.path.parent if self.path else Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "Open a song or score", start,
                                              f"Songs and scores ({patterns});;All files (*)")
        if path:
            self.run(Path(path))

    def dropped(self, event):
        """The file being dragged onto the window, if it's one the window opens and it isn't busy."""
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        path = Path(urls[0].toLocalFile()) if len(urls) == 1 and urls[0].isLocalFile() else None
        if path and path.suffix.lower() in SONGS + SCORES and self.open.isEnabled():
            return path

    def dragEnterEvent(self, event):
        if self.dropped(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self.dropped(event)
        if path:
            event.acceptProposedAction()
            self.run(path)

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

    def save_rank(self):
        i = self.rank.currentIndex()
        instruments.save_setting("rank", list(RANK_LIMITS)[i - 1] if i else "")

    def ask_rank(self):
        """The first time a song is opened, ask for the player's Composing rank, and remember it."""
        items = ["I don't know (don't split)"] + [self.rank.itemText(i) for i in range(1, self.rank.count())]
        item, ok = QInputDialog.getItem(self, "Your Composing rank", RANK_HELP + "\n\nWhat is your rank? "
                                        "You can change it later in the list next to the instrument.",
                                        items, self.rank.currentIndex(), False)
        if ok:
            self.rank.setCurrentIndex(items.index(item))
        self.save_rank()  # asked once, even when the player closes the question

    def copy_scroll(self):
        """Copy the next scroll's MML for the game; with one scroll, the song's MML."""
        n, i = len(self.scrolls), self.next_scroll
        QApplication.clipboard().setText(self.scrolls[i] if self.scrolls else self.mml)
        if n > 1:
            self.copied.setText(f"Scroll {i + 1} of {n} is on the clipboard.")
            self.copied.setToolTip("Paste it into a score scroll in game, then come back for the next one.")
            self.next_scroll = (i + 1) % n
        else:
            self.copied.setText("The MML is on the clipboard.")
        self.show_copy()

    def show_copy(self):
        n = len(self.scrolls)
        self.copy.setText(f"Copy scroll {self.next_scroll + 1} of {n}" if n > 1 else "Copy MML for the game")
        self.copy.setToolTip("The song is too long for one scroll at your rank. Copy each scroll in turn, "
                             "and paste it into its own score scroll in game." if n > 1 else
                             "Copy the MML, to paste into a score scroll in game")

    def run(self, path):
        self.stop_playing()
        if path.suffix.lower() in SONGS and "rank" not in instruments.load_settings():
            self.ask_rank()
        self.path, self.mml, self.heard = path, None, None
        self.scrolls, self.next_scroll = [], 0
        self.copied.setText("")
        self.show_copy()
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
                self.heard = read_score(report["output_path"])[0]  # the whole song, however many scrolls
                self.scrolls = [scroll["mml"] for scroll in report["scrolls"]]
                self.finished.emit(summary(report), report["mml"])
            else:
                if path.suffix.lower() in TYPES:
                    self.heard = read_score(path)[0]
                self.finished.emit(check_file(path)[0], None)
        except Exception as e:  # any failure is shown in the window rather than lost
            self.finished.emit([f"Could not read {path.name}: {e}"], None)

    def show_report(self, lines, mml):
        self.mml = mml
        self.show_copy()
        self.report.setPlainText("\n".join(lines))
        if self.player and self.heard:
            self.player.load(self.heard)
        self.show_where()
        self.busy(False)

    def play_or_pause(self):
        """Play the score the window made or opened; while it plays, pause it."""
        if self.player is None:
            try:
                from .play import Player
                self.player = Player()
            except (ImportError, OSError, ValueError) as e:  # FluidSynth, its sounds or a sound output missing
                QMessageBox.warning(self, "mabiscribe", f"mabiscribe can't play music on this computer yet.\n\n{e}")
                return
            self.player.load(self.heard)
        if self.player.playing:
            self.player.pause()
        else:
            try:
                self.player.play()
            except OSError as e:
                QMessageBox.warning(self, "mabiscribe", f"Could not play the song: {e}")
        self.show_where()

    def stop_playing(self):
        if self.player:
            self.player.stop()
        self.show_where()

    def show_where(self):
        """The time played and the song's length, such as 0:12 / 0:45, and Play or Pause to match."""
        ready = self.heard is not None and self.player is not None and self.player.score is self.heard
        if self.heard is None:
            self.where.setText("")
        else:
            end = max((n.end for part in self.heard.parts for n in part), default=0)
            played = self.player.time if ready else 0
            self.where.setText(f"{clock(played)} / {clock(seconds(end, self.heard.tempos))}")
        self.show_playing(ready and self.player.playing)

    def show_playing(self, playing):
        icon = QStyle.SP_MediaPause if playing else QStyle.SP_MediaPlay
        self.play.setIcon(self.style().standardIcon(icon))
        self.play.setText("Pause" if playing else "Play")
        self.play.setToolTip("Pause the music (Space)" if playing else "Listen to the song (Space)")
        if playing:
            self.ticker.start()
        else:
            self.ticker.stop()

    def closeEvent(self, event):
        splitter.stop()  # a download of the splitter starts again at the next tick
        if self.player:  # stops the music and frees the sound output
            self.player.close()
            self.player = None
        super().closeEvent(event)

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

    def split_clicked(self, checked):
        """The first tick asks to download the part that follows the singer, then installs it."""
        if not checked or splitter.installed():
            return
        self.split.setChecked(False)  # ticked once it is installed
        why = splitter.cannot_install()
        if why:
            QMessageBox.information(self, "mabiscribe", why)
            return
        if QMessageBox.question(
                self, "mabiscribe",
                "To make the melody follow the singer, mabiscribe needs one more part. It picks the singer's voice "
                f"out of a recording. It downloads about {splitter.size(splitter.DOWNLOAD_MB)} and takes about "
                f"{splitter.size(splitter.DISK_MB)} on this computer. Updates keep it.\n\n"
                "You can go on using mabiscribe while it downloads. Download it now?") != QMessageBox.Yes:
            return
        self.adding_split = True
        self.split.setEnabled(False)
        self.split_bar.setValue(0)
        self.split_bar.show()
        self.split_note.setText("Downloading the part that makes the melody follow the singer…")
        self.split_note.setToolTip("")
        self.split_note.show()

        def work():
            try:
                splitter.install(self.split_progress.emit)
                self.split_added.emit(None)
            except Exception as e:  # shown in the window rather than lost
                self.split_added.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def split_ready(self, error):
        self.adding_split = False
        self.split_bar.hide()
        self.split.setEnabled(self.open.isEnabled())  # unless a song is being worked on
        ready = splitter.installed()
        if ready:
            self.split.setChecked(True)
        if error and not ready:
            self.split_note.setText(error.split("\n")[0])
            self.split_note.setToolTip(error)  # the details, for someone helping
        elif error:  # only the model failed: it downloads by itself at the first use
            self.split_note.setText(error.split("\n")[0])
        else:
            self.split_note.setText("Done: the melody now follows the singer. Open a recording, or click Run again.")

    def busy(self, busy):
        for w in (self.open, self.paste, self.upgrade, self.mode, self.rank, self.instrument, self.sounds):
            w.setEnabled(not busy)
        self.split.setEnabled(not busy and not self.adding_split)
        self.again.setEnabled(not busy and self.path is not None)
        self.folder.setEnabled(not busy and self.path is not None)
        self.copy.setEnabled(not busy and self.mml is not None)
        self.play.setEnabled(not busy and self.heard is not None)
        self.stop.setEnabled(not busy and self.heard is not None)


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
