"""The mabiscribe window: open a song (MIDI or audio) to turn it into MML, or a score to check it."""
import errno
import re
import sys
import tempfile
import threading
import traceback
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from PySide6.QtCore import QProcess, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QScrollArea, QSplitter, QStackedWidget,
                               QStyle, QTabBar, QTabWidget, QVBoxLayout, QWidget)

from . import (Song, __version__, clock, compare, editor, fits, instruments, passage, scrolls, seconds, sheet,
               splitter, update)
from .audio import AUDIO_INSTALL, EXTENSIONS, parse_time
from .cli import summary
from .midi import TPQN, voices
from .mml import RANK_LIMITS, clipboard, clipboard_six, encode, lowest_rank, rank_limits
from .read import read_part
from .score import TYPES, Score, check_file, read_score, read_text, save_mml, save_score, score_from
from .sheet import TITLES
from .views import COLOURS, PianoRoll, SheetMusic

SONGS = (".mid", ".midi", *EXTENSIONS)
SCORES = (".mmi", ".mne", ".txt")
NO_RANK = "Don't split into scrolls"
RANK_HELP = ("Your Composing skill's rank in Mabinogi sets how long one score scroll can be. A song too "
             "long for one scroll is split into several, to play one after another. Your rank is in the "
             "game's Skills window.")
NEXUS = "https://musicalnexus.net/search?"  # only opened in the browser: the site's terms forbid scraping
NEXT_STEPS = ("<b>Next, to play it in Mabinogi:</b><ol style='margin: 0'>"
              "<li>Listen with Play. To compare, pick <b>The song you opened</b> and hear the same spot of the "
              "song. Not right? Choose another way to arrange it in the first list above: you hear it at once, from "
              "the same spot. Each try is kept in the Version list, so you can hear them in turn and pick the "
              "best.</li>"
              "<li>Click the Copy button, at the top right. It copies the score for the game.</li>"
              "<li>In the game, compose a score scroll (with the Composing skill), and click "
              "<b>Read from the Clipboard</b>.</li></ol>")


# The first list: its words, then how Song.arrange makes it (mode, fit), and which of the notes the score's
# three parts leave out the window also plays and shows: "full" is all of them, "six" the three extra parts of
# six mode, each with its own tab.
MODES = (("Full music", "chords", False, "full"),
         ("Mabi parts", "chords", False, None),
         ("Mabi parts, notes moved to fit", "chords", True, None),
         ("Main tune only", "melody", False, None),
         ("Main tune only, notes moved to fit", "melody", True, None),
         ("Six parts (not for Mabinogi)", "six", False, "six"))
MODE_HELP = ("How to arrange the song. Full music: every note of the song, to hear and see here. A score scroll "
             "plays at most three notes at once, so Copy copies only the Mabi parts, and the other notes are grey. "
             "Mabi parts: the three parts a score scroll holds, the tune and two parts under it, as the game "
             "plays them. Main tune only: one part, the tune you would hum. Notes moved to fit: the instrument "
             "can't play every note (those are red), so those move up or down to the same note higher or lower, "
             "which it can play. Six parts: the Mabi parts and three softer ones that fill in the harmony, each in its "
             "own tab. Mabinogi can't play six, so Copy MML for the game copies only the Mabi parts, and Copy all six "
             "parts is for a game that takes six. Try a few, and listen to which sounds best.")
EXTRA_NOTES = {
    "full": ("- Full music: you hear every note of the song. A score scroll plays at most three at once, so the "
             "grey notes are left out of what Copy copies. Pick Mabi parts to hear only what the game plays."),
    "six": ("- Six parts: Extra 1, 2 and 3 play up to three more notes at once, a little softer. Mabinogi plays at "
            "most three, so Copy MML for the game leaves the extra parts out. Pick Mabi parts to hear only what it "
            "plays. Copy all six parts is for a game that takes six.")}
NO_EXTRAS = "- Six parts: this song has no more notes that fit, so the extra parts are empty."
SIX_NEEDS_THE_SONG = ("- This is a finished score, so there are no other notes to make six parts from. To hear six "
                      "parts, open the song itself: the recording, video or MIDI file.")
VIEWS = {"roll": "as bars beside a piano keyboard", "sheet": "as sheet music", "none": "no"}
VIEW_HELP = ("Show the notes as bars beside a piano keyboard: each bar is a note, and a green line moves across "
             "as the music plays. Or as sheet music, for players who read music. Or not at all. Click the notes "
             "to move the music there.")
ALONE_HELP = ("Play only the part chosen here, to hear whether it is the one that sounds wrong. Pick another "
              "part to hear that one. Untick to hear all the parts again. This changes only what you hear: "
              "Copy and the saved score keep every part.")


class Window(QMainWindow):
    finished = Signal(object, object)  # the report's lines, and the game's MML (None for a checked score)
    found = Signal(object, bool)  # a newer release as GitHub describes it, None, or the error; and if asked for
    installed = Signal(object)  # None once an update is installed, or what went wrong
    split_progress = Signal(int)  # how far the splitter's download has got, in percent
    split_added = Signal(object)  # None once the splitter is installed, or what went wrong
    rearranged = Signal(object, object, object)  # a passage edit: what was asked, the report or error, the score

    def __init__(self):
        super().__init__()
        self.setWindowTitle("mabiscribe[*]")  # Qt shows the * while there are changes not saved
        self.path = self.mml = self.release = None
        self.heard = self.player = None  # the score Play plays, and what plays it (made at the first Play)
        self.kept = None  # (song_key(), Song): the last song's notes, for Run again (see work())
        self.upgrade = QPushButton(self.style().standardIcon(QStyle.SP_ArrowUp), "Scan for updates")
        self.upgrade.setToolTip("See whether a newer mabiscribe is out, and install it if you agree")
        self.updating = QProgressBar(maximum=0, maximumWidth=120, visible=False)  # 0: moves without a percentage
        self.open = QPushButton("Open a song or score…")
        self.paste = QPushButton("Paste MML…")
        self.paste.setShortcut(QKeySequence.Paste)
        self.paste.setToolTip("MML is the text the game reads a song from. It starts with MML@. Copied a "
                              "song's MML, such as from Musical Nexus? Click here to save it as a score you "
                              "can play and check here (Ctrl+V)")
        self.again = QPushButton("Run again")
        self.mode = QComboBox()
        self.mode.addItems([m[0] for m in MODES])
        self.mode.setToolTip(MODE_HELP)
        self.mode.activated.connect(self.switch_way)
        self.rank = QComboBox()
        self.rank.addItems([NO_RANK] + [f"Composing rank: {r}" for r in RANK_LIMITS])
        self.rank.setToolTip(RANK_HELP)
        saved = instruments.load_settings().get("rank")
        self.rank.setCurrentIndex(list(RANK_LIMITS).index(saved) + 1 if saved in RANK_LIMITS else 0)
        self.rank.activated.connect(self.save_rank)
        self.rank.activated.connect(self.switch_way)  # after the save: split for it at once, like a way
        self.scrolls, self.next_scroll = [], 0  # each scroll's game MML, and the one Copy copies next
        self.split = QCheckBox("Melody follows the singer (recordings)")
        self.split.setToolTip("Picks the singer's voice out of a recording first, so the melody follows the voice "
                              "and not a higher instrument. A 3-minute song takes about a minute longer.")
        self.adding_split = False  # downloading the part that follows the singer
        self.split_bar = QProgressBar(maximum=100, visible=False)
        self.split_note = QLabel(visible=False, wordWrap=True)
        self.instrument = QComboBox()
        self.instrument.setToolTip("The instrument you will play the song on in game. Notes it can't play show "
                                   "in red. To move them up or down to ones it can, pick a way ending in "
                                   "\"notes moved to fit\" in the first list.")
        self.sounds = QPushButton("Game sounds…")
        self.sounds.setToolTip("Find your game's MSXSpirits.DLS (in its MP3 folder), so songs sound as in game")
        self.load_instruments()
        self.report = QPlainTextEdit(readOnly=True)
        self.report.setPlaceholderText("Open a song to turn it into a score for Mabinogi: a recording, a video "
                                       "or a MIDI file. You can also drop one here.\n\n"
                                       "Someone may already have made this song for the game. Click Find on "
                                       "Musical Nexus to look. If it's there, copy its MML (the text the game "
                                       "reads a song from), then click Paste MML… to save it.\n\n"
                                       "To listen to a score you saved before (.mmi or .mne), open it too.")
        self.copy = QPushButton("Copy MML for the game")
        self.copy_six = QPushButton("Copy all six parts")
        self.copy_six.setToolTip("Copy the text with all six parts, for a game that takes six. Mabinogi can't read it.")
        self.copied = QLabel()  # which scroll is on the clipboard
        self.folder = QPushButton("Open folder")
        self.play = QPushButton()
        # Space plays and pauses. Not the button's own shortcut: each setText() clears that.
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=lambda: self.play.animateClick())
        self.stop = QPushButton(self.style().standardIcon(QStyle.SP_MediaStop), "Stop")
        self.stop.setToolTip("Stop the music and go back to the start")
        self.where = QLabel()
        self.where.setToolTip("How far the music has played, and how long the song is")
        self.ticker = QTimer(self, interval=40)  # moves the time and the green line along while music plays
        self.view = QComboBox()
        for key, words in VIEWS.items():
            self.view.addItem(words, key)
        self.view.setToolTip(VIEW_HELP)
        self.view.setCurrentIndex(max(0, self.view.findData(instruments.load_settings().get("view"))))
        self.roll, self.sheet = PianoRoll(), SheetMusic()
        self.roll.clicked.connect(self.go_to)
        self.sheet.clicked.connect(self.go_to)
        self.ahead = None  # the thread of the last draw_ahead(): any other one stops
        self.sheet.ready.connect(self.draw_ahead)
        self.show_playing(False)

        # The left side: how a song becomes a score. The rest of the window is add_editor()'s.
        actions, layout = QHBoxLayout(), QVBoxLayout()
        for w in (self.open, self.paste):
            actions.addWidget(w)
        for w in (self.mode, self.rank, self.split, self.split_note, self.split_bar):
            layout.addWidget(w)
        again = QHBoxLayout()
        for w in (self.again, self.folder):
            again.addWidget(w)
        layout.addLayout(again)
        self.add_compare(layout)
        self.add_time_row(layout)
        layout.addWidget(self.report, 1)
        self.report.setMinimumHeight(150)
        self.add_guide(actions, layout)
        self.add_passage_row(layout)
        self.add_editor(actions, layout)
        self.add_menus()

        self.open.clicked.connect(self.choose)
        self.paste.clicked.connect(self.paste_mml)
        self.sounds.clicked.connect(self.choose_sounds)
        self.instrument.activated.connect(
            lambda: instruments.save_setting("instrument", self.instrument.currentData()))
        self.instrument.activated.connect(self.switch_instrument)  # after the save: heard at once, like a way
        self.again.clicked.connect(lambda: self.run(self.path))
        self.copy.clicked.connect(self.copy_scroll)
        self.copy_six.clicked.connect(self.copy_all_six)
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
        self.view.activated.connect(self.view_chosen)
        self.setAcceptDrops(True)  # a file dropped on the window opens like Open a song or score…
        self.show_code()
        self.busy(False)
        self.show_where()
        self.code.setFocus()  # ready to type

    def add_guide(self, actions, layout):
        """Find on Musical Nexus, beside Paste MML…, and the steps to get a score into the game, under the report."""
        self.nexus = QPushButton("Find on Musical Nexus")
        self.nexus.setToolTip("Look for this song on Musical Nexus, a website where players share songs they made "
                              "for the game. A song someone made by hand often sounds better than one made here.")
        self.nexus.clicked.connect(self.find_on_nexus)
        actions.insertWidget(actions.indexOf(self.paste) + 1, self.nexus)
        self.steps = QLabel(NEXT_STEPS, wordWrap=True, visible=False)
        layout.insertWidget(layout.indexOf(self.report) + 1, self.steps)
        self.finished.connect(lambda lines, mml: self.steps.setVisible(mml is not None))
        self.open.setToolTip("Choose a song (a recording, a video or a MIDI file) to make a score from, "
                             "or a score you saved before, to listen to it")
        self.again.setToolTip("Make the score again from the same song, after changing the choices above")
        self.folder.setToolTip("Show the folder the score was saved in")

    def find_on_nexus(self):
        """Ask which song, with a guess from the file's name, and search Musical Nexus for it in the browser."""
        title, ok = QInputDialog.getText(self, "Find on Musical Nexus",
                                         "Which song? Type its name, as it is usually written:",
                                         text=search_title(self.path))
        if ok and title.strip():
            QDesktopServices.openUrl(QUrl(NEXUS + urlencode({"q": " ".join(title.split())})))
            self.report.setPlainText(
                "Musical Nexus opens in your web browser. If the song is there, open it, copy its MML with its "
                "copy button (one part at a time), then come back and click Paste MML… to save it. Not there? "
                "Open the song here to make a score from it.")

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
            self.report.setPlainText("What you copied isn't MML, the text the game reads a song from. It starts "
                                     "with MML@. On Musical Nexus, click a song's copy button, then click "
                                     "Paste MML… again.")
            return
        path = self.ask_where("Save the pasted MML as", "song.mmi", six=score_from(text).named > 3)
        if path is None:
            return
        try:
            save_mml(text, path)
        except (OSError, ValueError) as e:
            self.report.setPlainText("\n".join(plain_error(path, e, "save")))
            return
        self.run(path)  # checks the new score, so its problems and rank show

    def ask_where(self, title, name, six=False):
        """Ask where to save a score: a path ending in .mmi or .mne, or None. A .mne file can't hold six parts."""
        start = self.path.parent if self.path else Path.home()
        path, kind = QFileDialog.getSaveFileName(self, title, str(start / name), "MabiIcco score (*.mmi)" + (
                                                 "" if six else ";;Musical Nexus Editor file (*.mne)"))
        if not path:
            return None
        path = Path(path)
        if path.suffix.lower() not in (TYPES[:1] if six else TYPES):  # some file dialogs leave the extension off
            path = path.with_name(path.name + (".mne" if "mne" in kind else ".mmi"))
            if path.exists():  # the dialog asked about overwriting the name without it, not this one
                self.report.setPlainText(f"{path.name} already exists; try again and pick another name.")
                return None
        return path

    # ---- Type the notes --------------------------------------------------------------------------

    def add_editor(self, actions, layout):
        """The rest of the window, laid out as 3MLE's is: the buttons on top, a tab for each part, the note
        list (beside what makes a score from a song), the notes, and under them the box to type a part in.

        The score heard keeps each part's text (Score.texts). Typing reads that part again (typed()).
        """
        self.reads = [([], [], [], [])] * 3  # each part's notes, tempos, problems and Spots, from its text
        self.file, self.unsaved = None, False  # where Save saves, and whether typing changed anything since
        self.borrowed = None  # the instrument chosen before a score brought its own (see show_instrument())
        self.new, self.save = QPushButton("New"), QPushButton("Save")
        self.new.setToolTip("Start an empty score, to type notes in (Ctrl+N)")
        self.save.setToolTip("Save the score as a file, to open again later (Ctrl+S)")
        self.new.clicked.connect(self.new_score)
        self.save.clicked.connect(lambda: self.save_typed())
        style = self.style()
        for button, icon in ((self.new, QStyle.SP_FileIcon), (self.open, QStyle.SP_DialogOpenButton),
                             (self.save, QStyle.SP_DialogSaveButton)):
            button.setIcon(style.standardIcon(icon))
        self.top, self.back, self.forward = QPushButton(), QPushButton(), QPushButton()
        for button, icon, word, help_, does in (
                (self.top, QStyle.SP_MediaSkipBackward, "Start", "Go to the start", lambda: self.go_to(0)),
                (self.back, QStyle.SP_MediaSeekBackward, "Back", "Go back one bar (Ctrl+Left)",
                 lambda: self.move_bar(-1)),
                (self.forward, QStyle.SP_MediaSeekForward, "Forward", "Go on one bar (Ctrl+Right)",
                 lambda: self.move_bar(1))):
            button.setIcon(style.standardIcon(icon))
            button.setText(word)
            button.setToolTip(help_)
            button.clicked.connect(does)
        self.bar_shown = QLabel()
        self.bar_shown.setToolTip("Which bar the music is in (a bar is a few beats, usually 4), and the speed there, "
                                  "in beats a minute")
        for label in (self.bar_shown, self.where):
            label.setStyleSheet("background: #101418; color: #35a7ff; font-weight: bold; padding: 4px 8px")
        actions.insertWidget(0, self.new)
        actions.insertWidget(2, self.save)
        actions.addStretch()
        listen = QHBoxLayout()
        for w in (self.top, self.back, self.play, self.stop, self.forward, self.bar_shown, self.where):
            listen.addWidget(w)
        listen.addStretch()
        for w in (QLabel("Show the notes:"), self.view):
            listen.addWidget(w)

        self.tabs, self.codes, boxes = QTabBar(expanding=False), [editor.CodeBox() for _ in TITLES], QStackedWidget()
        for i, (name, words) in enumerate(zip(TITLES, (
                "The tune: the part you would hum", "A part that plays under the tune: the higher one",
                "A part that plays under the tune: the low one",
                *["More notes under the tune, a little softer. Not for Mabinogi, and Copy leaves it out"] * 3))):
            colour = QPixmap(12, 12)
            colour.fill(QColor(COLOURS[i]))
            self.tabs.addTab(QIcon(colour), name)
            self.tabs.setTabVisible(i, i < 3)  # the extra ones show with Six parts (show_code)
            self.tabs.setTabToolTip(i, words + f". Its notes are this colour. (Alt+Left and Alt+Right change part)")
            box = self.codes[i]
            box.setAccessibleName(f"{name}, as MML")
            boxes.addWidget(box)
            box.textChanged.connect(lambda i=i: self.typed(i))
            box.cursorPositionChanged.connect(self.show_cursor)
            box.pasted.connect(self.paste_whole)
        self.tabs.currentChanged.connect(boxes.setCurrentIndex)
        self.tabs.currentChanged.connect(self.part_chosen)
        plays_on = QHBoxLayout()
        for w in (self.instrument, self.sounds):
            plays_on.addWidget(w)
        plays_on.addStretch()
        for w in (self.copied, self.copy_six, self.copy):
            plays_on.addWidget(w)

        song, scroll = QWidget(), QScrollArea(widgetResizable=True)
        song.setLayout(layout)
        scroll.setWidget(song)
        scroll.setMinimumWidth(song.minimumSizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
        self.notes, self.left = editor.NoteList(), QTabWidget()
        self.left.addTab(scroll, "Song")
        self.left.addTab(self.notes, "Note list")
        self.left.setTabToolTip(0, "Make a score from a song: a recording, a video or a MIDI file")
        self.left.setTabToolTip(1, "Every note of the part chosen above, in order")
        self.left.currentChanged.connect(self.show_note_list)
        right, across = QSplitter(Qt.Vertical), QSplitter()
        for w in (self.roll, self.sheet, boxes):
            right.addWidget(w)
        for w in (self.left, right):
            across.addWidget(w)
        right.setSizes([340, 340, 170])
        across.setSizes([400, 780])
        across.setStretchFactor(1, 1)
        rows, central = QVBoxLayout(), QWidget()
        for row in (actions, listen):
            rows.addLayout(row)
        rows.addWidget(self.tabs)
        rows.addLayout(plays_on)
        rows.addWidget(across, 1)
        central.setLayout(rows)
        self.setCentralWidget(central)

        self.chars, self.at_cursor, self.line, self.wrong = QLabel(), QLabel(), QLabel(), QLabel()
        self.chars.setToolTip("How long this part's text is. Your Composing rank sets how much one score scroll holds.")
        self.at_cursor.setToolTip("What is in force where you type: the speed (t), how high the notes are (o), how "
                                  "loud (v), and the length of a note without a number (l)")
        self.wrong.setStyleSheet("color: #d00000")
        for w in (self.chars, self.at_cursor, self.line):
            w.setContentsMargins(6, 0, 12, 0)
            self.statusBar().addWidget(w)
        self.statusBar().addWidget(self.wrong, 1)
        self.statusBar().addPermanentWidget(self.updating)
        self.statusBar().addPermanentWidget(self.upgrade)

    def add_menus(self):
        """The menu bar, with 3MLE's keys. A row is (words, keys, what it does); a button there is clicked."""
        def edit(name):
            return lambda: getattr(self.code, name)()
        for title, rows in (
                ("&File", (("New", "Ctrl+N", self.new), ("Open a song or score…", "Ctrl+O", self.open),
                           ("Save", "Ctrl+S", self.save),
                           ("Save as…", "Ctrl+Shift+S", lambda: self.save_typed(ask=True)), None,
                           ("Paste MML…", None, self.paste), ("Copy MML for the game", None, self.copy),
                           ("Copy all six parts (not for Mabinogi)", None, self.copy_six), None,
                           ("Open folder", None, self.folder), ("Close mabiscribe", None, self.close))),
                ("&Edit", (("Undo typing\tCtrl+Z", None, edit("undo")),
                           ("Type it again\tCtrl+Shift+Z", None, edit("redo")), None, ("Cut\tCtrl+X", None, edit("cut")), ("Copy\tCtrl+C", None, edit("copy")),
                           ("Paste\tCtrl+V", None, edit("paste")), None,
                           ("Select all\tCtrl+A", None, edit("selectAll")))),
                ("&Track", (*((self.tabs.tabText(i), None, lambda i=i: self.tabs.setCurrentIndex(i)) for i in range(len(TITLES))),
                            None, ("Part to the left", "Alt+Left", lambda: self.move_tab(-1)),
                            ("Part to the right", "Alt+Right", lambda: self.move_tab(1)))),
                ("&Control", (("Play or pause\tSpace", None, self.play), ("Stop", None, self.stop),
                              ("Play from the cursor", "Ctrl+Space", self.play_from_cursor), None,
                              ("Go to the start", None, self.top), ("Go back one bar", "Ctrl+Left", self.back),
                              ("Go on one bar", "Ctrl+Right", self.forward))),
                ("&Settings", (("Game sounds…", None, self.sounds),)),
                ("&Help", (("How to type notes", "F1", self.show_help),
                           ("Find on Musical Nexus", None, self.nexus), ("Scan for updates", None, self.upgrade)))):
            menu, buttons = self.menuBar().addMenu(title), []
            for row in rows:
                if row is None:
                    menu.addSeparator()
                    continue
                words, keys, does = row
                action = menu.addAction(words)
                if keys:
                    action.setShortcut(QKeySequence(keys))
                if isinstance(does, QPushButton):
                    buttons.append((action, does))
                    does = does.click
                action.triggered.connect(lambda checked=False, does=does: does())
            if title == "&Track":
                self.part_rows = menu.actions()[:len(TITLES)]
                for action in self.part_rows[3:]:  # the extra ones show with their tabs (show_code)
                    action.setVisible(False)
            menu.aboutToShow.connect(lambda buttons=buttons: [a.setEnabled(b.isEnabled()) for a, b in buttons])
            menu.aboutToHide.connect(lambda buttons=buttons: [a.setEnabled(True) for a, _ in buttons])  # for its keys

    @property
    def code(self):
        """The box of the part chosen in the tabs."""
        return self.codes[self.tabs.currentIndex()]

    @property
    def by_hand(self):
        """Whether the score heard is typed, or opened as a score, and not as mabiscribe made it from a song."""
        return self.heard is not None and (self.shown is None or self.heard is not self.shown.score)

    def show_help(self):
        QMessageBox.information(self, "How to type notes", editor.HELP)

    def show_code(self):
        """Put the text of the score heard in the boxes: it was just made, opened, picked or taken away."""
        texts = self.heard.texts if self.heard is not None else ["", "", ""]
        self.unsaved = False
        self.reads = [read_code(text) for text in texts]
        if self.tabs.currentIndex() >= len(texts):  # an extra part's tab, about to be hidden
            self.tabs.setCurrentIndex(0)
        for i in range(3, len(TITLES)):
            self.tabs.setTabVisible(i, i < len(texts))
            self.part_rows[i].setVisible(i < len(texts))
        self.copy_six.setVisible(len(texts) > 3)
        self.copy_six.setEnabled(len(texts) > 3)
        for box, text in zip(self.codes, texts + [""] * (len(self.codes) - len(texts))):
            if box.toPlainText() == text and not box.document().isUndoAvailable():
                continue  # colouring a long part takes a moment
            box.blockSignals(True)  # typed() is for the player's own changes
            box.setPlainText(text)
            box.blockSignals(False)
        self.show_typed()

    def typed(self, i):
        """The player changed part i's text: read its notes again, show them, and pause the music."""
        text = self.codes[i].toPlainText()
        old = self.heard or Score(program=self.instrument.currentData(), texts=["", "", ""])
        if text == old.texts[i]:
            return  # only the colours changed
        self.reads[i] = read_code(text)
        tempos = sorted((t for read in self.reads for t in read[1]), key=lambda t: t[0])
        self.set_typed(replace(old, texts=[text if j == i else t for j, t in enumerate(old.texts)],
                               parts=[read[0] for read in self.reads] + old.parts[len(self.reads):],
                               tempos=list(dict.fromkeys(tempos))))
        spot = editor.spot_before(self.reads[i][3], self.codes[i].textCursor().position())
        self.roll.see(spot.start if spot else 0)

    def set_typed(self, score):
        """This score, changed by the player, is the one heard and copied now. Save saves it."""
        first, self.heard, self.unsaved = not self.by_hand, score, True
        self.mml = clipboard([editor.clean(t) for t in score.texts])
        self.scrolls, self.next_scroll = None, 0  # for_game() works them out when Copy is clicked
        self.copied.setText("")
        self.show_copy()
        if self.player is not None:
            self.player.change(score)
        self.roll.set_score(score, stay=True)
        self.show_typed()
        if first:  # there was no score, or it was as mabiscribe made it
            self.busy(False)
            self.show_passage()
        self.show_where()

    def show_typed(self):
        """What goes with the text: the problems, the note list, the line under the box, and the title."""
        for box, read in zip(self.codes, self.reads):
            box.show_marks(read[2])
        self.show_note_list()
        self.show_cursor()
        name = self.file.name if self.file else self.path.name if self.path and self.heard else ""
        self.setWindowTitle(f"{name}[*] - mabiscribe" if name else "mabiscribe[*]")
        self.setWindowModified(self.unsaved)

    def show_note_list(self, *_):
        if self.notes.isVisibleTo(self.left):
            self.notes.set_notes(self.reads[self.tabs.currentIndex()][0], self.bar_ticks())
            self.notes.set_tick(self.roll.tick)

    def show_cursor(self):
        """The line at the bottom: the part's length, and what is in force where the cursor is."""
        i, cursor = self.tabs.currentIndex(), self.code.textCursor()
        lengths = [len(editor.clean(box.toPlainText())) for box in self.codes]
        rank, without_song = self.chosen_rank(), bool(self.heard and self.heard.exclude_song)
        if i < 3:
            limit = rank_limits(rank, without_song)[i] if rank else None
            lowest = lowest_rank(lengths, without_song)
            self.chars.setText(f"Characters: {lengths[i]}{f' of {limit}' if rank else ''}, "
                               + (f"the score fits rank {lowest}" if lowest else "too long for one scroll at any rank"))
            self.chars.setStyleSheet("color: #d00000" if (rank and lengths[i] > limit) or not lowest else "")
        else:
            self.chars.setText(f"Characters: {lengths[i]} (an extra part, not for Mabinogi)")
            self.chars.setStyleSheet("")
        spot = editor.spot_before(self.reads[i][3], cursor.position())
        speed = next((bpm for t, bpm in reversed(self.heard.tempos if self.heard else [])
                      if t <= (spot.stop if spot else 0)), 120)
        self.at_cursor.setText(f"At the cursor: t{speed}  o{spot.octave if spot else 4}  "
                               f"v{spot.volume if spot else 8}  l{spot.length if spot else 4}")
        self.line.setText(f"Line {cursor.blockNumber() + 1}, character {cursor.positionInBlock() + 1}")
        problems = self.reads[i][2]
        self.wrong.setText(f"Character {problems[0][0] + 1}: {problems[0][1]}"
                           + (f" (and {len(problems) - 1} more)" if len(problems) > 1 else "") if problems else "")

    def part_chosen(self, i):
        self.roll.set_active(i)
        self.show_note_list()
        self.show_cursor()
        self.code.setFocus()

    def move_tab(self, by):
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + by) % len(self.reads))

    def move_bar(self, by):
        """Move the music to the bar line before or after."""
        bar, tick = self.bar_ticks(), self.roll.tick
        self.go_to(max(0, (tick // bar + 1 if by > 0 else -(-tick // bar) - 1) * bar))

    def cursor_to(self, tick):
        """Put the cursor in the text at the note playing at this tick, so the player can change it."""
        spot = editor.spot_at(self.reads[self.tabs.currentIndex()][3], tick)
        cursor = self.code.textCursor()
        cursor.setPosition(spot.at if spot else len(self.code.toPlainText()))
        self.code.setTextCursor(cursor)

    def play_from_cursor(self):
        if self.heard is None or not self.play.isEnabled() or not self.make_player():
            return
        spot = editor.spot_before(self.reads[self.tabs.currentIndex()][3], self.code.textCursor().position())
        self.hear_score.setChecked(True)
        self.player.seek(spot.stop if spot else 0)
        if not self.player.playing:
            self.play_score()
        self.show_where()

    def chosen_rank(self):
        return list(RANK_LIMITS)[self.rank.currentIndex() - 1] if self.rank.currentIndex() else None

    def for_game(self):
        """The game's MML for a typed or opened score, as a list: one text, or one for each scroll when it is
        too long for the player's rank. The text is as typed, unless a shorter spelling makes it fit."""
        score, rank = self.heard, self.chosen_rank()
        texts, parts = [editor.clean(t) for t in score.texts[:3]], score.parts[:3]
        limits = rank_limits(rank, score.exclude_song) if rank else None
        tied = any(re.search(r"t\d+&", t, re.I) for t in texts)  # how files keep a note across a change of speed
        if not tied and (not limits or fits(texts, limits)):
            return [clipboard(texts)]
        try:
            texts = encode(parts, score.tempos)[0]
            if not limits or fits(texts, limits):
                return [clipboard(texts)]
            bar, end = self.bar_ticks(), max(n.end for p in parts for n in p)
            return [clipboard(t) for _, _, t in scrolls(parts, score.tempos, bar, -(-end // bar), limits)]
        except ValueError as e:  # a length the game has no exact number for, or a bar too long on its own
            if limits:
                QMessageBox.warning(self, "mabiscribe", "This score is too long for one score scroll at your Composing "
                                    f"rank, and it could not be split ({e}). It is copied whole.")
            return [clipboard(texts)]

    def switch_instrument(self):
        """Another instrument: a typed or opened score plays on it at once; see switch_way() for the others."""
        self.borrowed = None  # the player's own choice now
        if not self.by_hand:
            return self.switch_way()
        playing = self.player is not None and self.player.playing
        self.set_typed(replace(self.heard, program=self.instrument.currentData()))
        if playing:
            self.play_score()
            self.show_where()

    def show_instrument(self):
        """The list shows the instrument of the score just opened. The player's own choice comes back when
        they open a song (see run())."""
        i = self.instrument.findData(self.heard.program)
        if i >= 0:
            if self.borrowed is None:
                self.borrowed = self.instrument.currentIndex()
            self.instrument.setCurrentIndex(i)

    def new_score(self):
        """An empty score, to type in."""
        if not self.may_replace():
            return
        self.stop_playing()
        self.forget_versions()
        self.heard = self.mml = self.path = self.file = None
        self.forget_passage()
        self.scrolls, self.next_scroll = [], 0
        self.copied.setText("")
        self.show_copy()
        self.report.clear()
        self.steps.hide()
        self.show_code()
        self.busy(False)
        self.show_where()
        self.code.setFocus()

    def paste_whole(self, text):
        """A whole MML@...; pasted in a box: a new score with all its parts, not saved yet."""
        score = score_from(text)
        if not self.may_replace():
            return
        self.new_score()
        self.heard = replace(score, program=self.instrument.currentData())
        self.show_code()
        self.set_typed(self.heard)
        self.busy(False)

    def may_replace(self):
        """Before something takes the place of typing that isn't saved, ask. False: the player wants to stay."""
        if not self.unsaved:
            return True
        answer = QMessageBox.question(self, "mabiscribe", "You changed this score, and the changes are not saved yet. "
                                      "Save them first?", QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                                      QMessageBox.Save)
        if answer == QMessageBox.Save:
            return self.save_typed()
        self.unsaved = answer != QMessageBox.Discard
        return not self.unsaved

    def save_typed(self, ask=False):
        """Save the score with its text as typed, in its own file or one the player picks. True once saved."""
        if self.heard is None:
            return False
        path = self.file
        if ask or path is None:
            name = f"{self.path.stem}-edited.mmi" if self.path else "song.mmi"
            path = self.ask_where("Save the score as", name, six=self.heard.named > 3)
            if path is None:
                return False
        song = song_beside(path)
        if song:
            QMessageBox.warning(self, "mabiscribe", f"mabiscribe writes {path.name} again each time you open "
                                f"{song.name}, so your changes would be lost there. Save again, and pick another name.")
            self.file = None
            return False
        try:
            save_score(replace(self.heard, title=self.heard.title or path.stem), path,
                       [editor.clean(t) for t in self.heard.texts])
        except (OSError, ValueError) as e:
            self.report.setPlainText("\n".join(plain_error(path, e, "save")))
            QMessageBox.warning(self, "mabiscribe", "\n".join(plain_error(path, e, "save")))
            return False
        self.file, self.unsaved = path, False
        if self.shown is None:
            self.path = path
        self.show_typed()
        self.busy(False)
        return True

    # ---- The part of a recording to use ----------------------------------------------------------

    def add_time_row(self, layout):
        """From and To times, as a row below the buttons."""
        self.start, self.end = QLineEdit(), QLineEdit()
        for box, hint in ((self.start, "the start"), (self.end, "the end")):
            box.setPlaceholderText(hint)
            box.setMaximumWidth(90)
            box.setToolTip("A time in minutes and seconds, such as 1:30. Leave it empty for " + hint + ".")
        part = QLabel("Use only part of a recording or video, from", wordWrap=True)
        part.setToolTip("A video often runs 3 to 4 minutes, and a low Composing rank holds far less. "
                        "Listen to the video, note where the part you want starts and ends, and type the times.")
        times = QHBoxLayout()
        for w in (part, self.start, QLabel("to"), self.end):
            times.addWidget(w)
        layout.insertLayout(2, times)  # under the two lists

    def times(self, path):
        """The start and end the player typed, as convert's options; ValueError, in plain words, if wrong."""
        try:
            start, end = parse_time(self.start.text()), parse_time(self.end.text())
        except ValueError as e:
            raise ValueError(f"{e}. Or leave the box empty to use the whole song.") from None
        if start is None and end is None or path.suffix.lower() not in SONGS:  # a score is checked whole
            return {}
        if path.suffix.lower() not in EXTENSIONS:
            raise ValueError("The From and To times work on recordings and videos only. Empty both boxes "
                             f"to open {path.name}.")
        if start is not None and end is not None and end <= start:
            raise ValueError(f"The end ({self.end.text().strip()}) must come after the start "
                             f"({self.start.text().strip()}).")
        return {"start": start, "end": end}

    # ---- Compare by ear: the song you opened, and the last few versions --------------------------

    def add_compare(self, layout):
        """A row under Play and Stop: hear the score or the song you opened, and pick a version."""
        self.opened = self.song_path = self.shown = self.made = None  # its player, file, and the version shown
        self.version_folder = tempfile.TemporaryDirectory(prefix="mabiscribe-versions-")
        self.versions = compare.Versions(self.version_folder.name)
        self.hear_score = QRadioButton("The score", checked=True)
        self.hear_score.setToolTip("Play, Pause and Stop play the score mabiscribe made (Space plays and pauses)")
        self.hear_song = QRadioButton("The song you opened")
        self.hear_song.setToolTip("Play, Pause and Stop play the song you opened, at the same spot as the score, "
                                  "to compare them. Switch back, and the score goes on from where the song was.")
        group = QButtonGroup(self)
        group.addButton(self.hear_score)
        group.addButton(self.hear_song)
        self.version_list = QComboBox(sizeAdjustPolicy=QComboBox.AdjustToContents)
        self.version_list.setToolTip(f"Each time you click Run, the new score is kept here, up to {compare.KEEP}. "
                                     "Pick one to hear it from the same spot. The one you pick is the one Copy "
                                     "copies, and the one saved in the song's folder.")
        self.compare_row = QWidget(visible=False)  # shown once there is a score made from a song
        rows = QVBoxLayout(self.compare_row)
        rows.setContentsMargins(0, 0, 0, 0)
        for widgets in ((QLabel("Hear:"), self.hear_score, self.hear_song), (QLabel("Version:"), self.version_list)):
            row = QHBoxLayout()
            for w in widgets:
                row.addWidget(w)
            row.addStretch()
            rows.addLayout(row)
        layout.addWidget(self.compare_row)
        self.hear_song.toggled.connect(self.hear_changed)
        self.version_list.activated.connect(lambda i: self.pick_version(self.versions.items[i]))
        self.finished.connect(self.keep_version)

    def keep_version(self, lines, mml):
        """After a run: a score made from a song is kept as a version. Another song starts a new list."""
        path = self.path
        if path is None or path.suffix.lower() not in SONGS or path != self.song_path:
            self.forget_versions()
            self.song_path = path if path is not None and path.suffix.lower() in SONGS else None
        if mml is None or self.song_path is None or self.made is None:
            return  # it failed, or a score was opened: nothing new to keep
        try:
            times = self.times(path)
        except ValueError:
            times = {}
        label = compare.describe(self.mode.currentText(), self.instrument.currentText(),
                                 self.split.isChecked() and path.suffix.lower() in EXTENSIONS, **times)
        if self.edits:  # Run again kept the passage edits
            label += compare.EDITED
        report, self.made, before = self.made, None, self.shown
        try:
            version = self.add_version(label, report, self.heard, lines)
        except OSError as e:  # the copy kept for later could not be written: this run is still shown
            self.report.appendPlainText("\n" + "\n".join(plain_error(path, e, "save")))
            return
        version.song, version.arranging, version.edits = self.song, self.arranging, list(self.edits)
        if (before in self.versions.items and before.arranging["rank"] != self.arranging["rank"]
                and (before.song, {**before.arranging, "rank": self.arranging["rank"]}, before.edits)
                == (version.song, version.arranging, version.edits)):  # only the rank changed: it sounds the same
            version.base = before.base
            self.version_list.removeItem(self.versions.items.index(before))
            self.versions.drop(before)

    def add_version(self, label, report, score, lines):
        """Keep a new version of the song's score and show it, at the same spot if music was playing.

        report is convert()'s, and its files must be the ones just saved; score is what Play plays;
        lines are what the report box shows. The oldest version goes once there are more than KEEP.
        Returns the version.
        """
        version = self.versions.add(label, report, score, lines)
        self.version_list.clear()
        self.version_list.addItems([v.title for v in self.versions.items])
        self.show_version(version)
        return version

    def pick_version(self, version):
        """The player picked a version in the list: save it again, and play it from the same spot."""
        if not self.may_replace():
            self.version_list.setCurrentIndex(self.versions.items.index(self.shown))
            return
        try:
            self.versions.pick(version)
        except OSError as e:
            self.report.setPlainText("\n".join(plain_error(version.files[0][1], e, "save")))
            return
        self.show_version(version)

    def keep_edit(self, report):
        """After a passage edit, keep it in the Version list. The version shown changes in place if it was
        changed by hand already; else the edit makes one new version from it, "..., changed by hand", which
        the next edits change. Undo back to no changes drops that version, and shows the one it came from."""
        version, lines = self.shown, self.lines(report)
        if version is None:
            return
        try:
            if not version.edits and version.base is None:
                base, version = version, self.add_version(version.label + compare.EDITED, report, self.heard, lines)
                version.base = base
            elif not self.edits and version.base in self.versions.items:
                self.version_list.removeItem(self.versions.items.index(version))
                self.versions.drop(version)
                return self.pick_version(version.base)
            else:
                self.versions.update(version, report, self.heard, lines)
                version.label = version.label.removesuffix(compare.EDITED) + (compare.EDITED if self.edits else "")
                self.version_list.setItemText(self.versions.items.index(version), version.title)
        except OSError as e:  # the copy kept for later could not be written: the change is still shown
            self.report.appendPlainText("\n" + "\n".join(plain_error(self.path, e, "save")))
            return
        version.song, version.arranging, version.edits = self.song, self.arranging, list(self.edits)

    def show_version(self, version):
        """Make this version the one shown, played and copied. Music playing goes on at the same spot."""
        spot, playing = None, False
        if self.player is not None and self.shown is not None and self.player.score is self.shown.score:
            if self.player.playing or self.player.tick:
                spot = compare.song_second(self.shown.report["song_times"], self.player.tick)
                playing = self.player.playing
        self.shown, self.heard = version, version.score
        self.file = None  # its own file is written again whenever a version is picked: typing goes in another
        self.show_code()
        self.mml = version.report["mml"]
        self.scrolls, self.next_scroll = [s["mml"] for s in version.report["scrolls"]], 0
        self.copied.setText("")
        self.show_copy()
        self.report.setPlainText("\n".join(version.lines))
        self.version_list.setCurrentIndex(self.versions.items.index(version))
        if self.player is not None:
            self.player.load(self.heard)
            if spot is not None:
                self.player.seek(compare.score_tick(version.report["song_times"], spot))
                if playing:
                    self.play_score()
        if version.song is not None and (version.song, version.arranging, version.edits) != (
                self.song, self.arranging, self.edits):  # passage edits now change this version
            self.song, self.arranging, self.edits = version.song, version.arranging, list(version.edits)
            self.history = [self.edits[:i] for i in range(len(self.edits))]  # Undo takes them back one by one
            self.passage = self.here = None
            self.edited_here = False
            self.passage_note.setText("")
        self.busy(False)
        self.show_where()
        self.show_passage()

    def forget_versions(self):
        """Another song was opened, or the window closes: the song's player and versions go."""
        if self.opened is not None:
            self.opened.close()
            self.opened = None
        self.shown = self.song_path = None
        self.versions.clear()
        self.version_list.clear()
        self.hear_score.setChecked(True)
        self.compare_row.hide()

    def enable_compare(self, on):
        ready = on and self.shown is not None
        self.compare_row.setVisible(self.shown is not None)
        self.hear_score.setEnabled(ready)
        self.hear_song.setEnabled(ready and self.song_path is not None and self.song_path.exists())
        # With one version too, after typing: picking it goes back to it.
        self.version_list.setEnabled(ready and (len(self.versions.items) > 1 or self.by_hand))

    def hear_changed(self, to_song):
        """Switch between the score and the song you opened, at the same spot; music playing goes on."""
        points = self.shown.report["song_times"] if self.shown else [[0, 0.0]]
        if to_song:
            song = self.song_ready()
            if song is None:
                self.hear_score.setChecked(True)
                return
            here = self.player is not None and self.player.score is self.heard
            playing = here and self.player.playing
            if playing:
                self.player.pause()
            song.seek(compare.song_second(points, self.player.tick if here else 0))
            if playing:
                self.start_playing(song)
        elif self.opened is not None:
            playing, secs = self.opened.playing, self.opened.time
            self.opened.pause()
            if self.heard is not None and self.make_player():
                self.player.seek(compare.score_tick(points, secs))
                if playing:
                    self.play_score()
        self.show_where()
        self.show_passage()  # Hear only this part has nothing to do while the song you opened is picked

    def song_ready(self):
        """The player for the song you opened, made the first time; None, once the player is told why, if not."""
        if self.opened is None and self.song_path is not None:
            try:
                self.opened = compare.song_player(self.song_path, self.song_failed)
            except (ImportError, OSError, ValueError, EOFError) as e:  # no sound output, or no Qt sound
                QMessageBox.warning(self, "mabiscribe", f"mabiscribe can't play the song you opened.\n\n{e}")
        return self.opened

    def song_failed(self, said):
        if self.song_path is None:  # the song was already closed
            return
        QMessageBox.warning(self, "mabiscribe", f"mabiscribe can't play {self.song_path.name}, the song you "
                            "opened. It may be damaged, or this computer can't play its kind of sound. The score "
                            f"still plays: pick The score.\n\n(What went wrong: {said})")
        self.hear_score.setChecked(True)

    def play_or_pause_song(self):
        song = self.song_ready()
        if song is None:
            return
        if song.playing:
            song.pause()
        else:
            self.start_playing(song)
        self.show_where()

    def play_score(self):
        self.start_playing(self.player)

    def start_playing(self, player):
        try:
            player.play()
        except OSError:
            QMessageBox.warning(self, "mabiscribe", "Could not play the song: no sound comes out. Check that "
                                "your speakers or headphones are plugged in and turned up, close other "
                                "programs that play sound, and click Play again.")

    def stop_song(self):
        """Stop the song you opened, and go back to where the score starts in it."""
        if self.opened is not None:
            self.opened.pause()
            self.opened.seek(compare.song_second(self.shown.report["song_times"], 0) if self.shown else 0)

    def show_song_where(self):
        """How far into the song you opened, and how long it is; Play or Pause to match."""
        self.where.setText(f"{clock(self.opened.time)} / {clock(self.opened.length)}")
        self.show_playing(self.opened.playing)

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
        instruments.save_setting("rank", self.chosen_rank() or "")
        if self.by_hand:
            self.scrolls, self.next_scroll = None, 0  # split for the new rank at the next Copy
            self.show_copy()
        self.show_cursor()

    def ask_rank(self):
        """The first time a song is opened, ask for the player's Composing rank, and remember it."""
        items = ["I don't know (don't split)"] + [self.rank.itemText(i) for i in range(1, self.rank.count())]
        item, ok = QInputDialog.getItem(self, "Your Composing rank", RANK_HELP + "\n\nWhat is your rank? "
                                        "You can change it later in the second list of the Song tab.",
                                        items, self.rank.currentIndex(), False)
        if ok:
            self.rank.setCurrentIndex(items.index(item))
        self.save_rank()  # asked once, even when the player closes the question

    def copy_scroll(self):
        """Copy the next scroll's MML for the game; with one scroll, the song's MML."""
        if self.scrolls is None:  # typed, or opened as a score
            self.scrolls = self.for_game()
        n, i = len(self.scrolls), self.next_scroll
        QApplication.clipboard().setText(self.scrolls[i] if self.scrolls else self.mml)
        if n > 1:
            self.copied.setText(f"Scroll {i + 1} of {n} is on the clipboard.")
            self.copied.setToolTip("Paste it into a score scroll in game, then come back for the next one.")
            self.next_scroll = (i + 1) % n
        else:
            self.copied.setText("The MML is on the clipboard.")
            self.copied.setToolTip("")
        self.show_copy()

    def copy_all_six(self):
        QApplication.clipboard().setText(clipboard_six([editor.clean(t) for t in self.heard.texts]))
        self.copied.setText("All six parts are on the clipboard.")
        self.copied.setToolTip("Paste them into a game that takes six parts. Mabinogi can't read them.")

    def show_copy(self):
        n = len(self.scrolls or ())
        self.copy.setText(f"Copy scroll {self.next_scroll + 1} of {n}" if n > 1 else "Copy MML for the game")
        self.copy.setToolTip("The song is too long for one scroll at your rank. Copy each scroll in turn, "
                             "and paste it into its own score scroll in game." if n > 1 else
                             "Copy the MML, to paste into a score scroll in game")

    def run(self, path, going_on=False):
        """Make a score from the file, or check a score. going_on: the music plays on while it is made, and
        the new version goes on from the same spot (see switch_way())."""
        try:
            self.times(path)
        except ValueError as e:
            self.report.setPlainText(str(e))
            return
        if not self.may_replace():
            return
        if not going_on:
            self.left.setCurrentIndex(0)  # where the report is
            self.stop_playing()
        if path.suffix.lower() in SONGS and self.borrowed is not None:
            self.instrument.setCurrentIndex(self.borrowed)
            self.borrowed = None
        if path.suffix.lower() in SONGS and "rank" not in instruments.load_settings():
            self.ask_rank()
        reading, arranging, key, kept, edits = self.choices(path)
        self.path, self.mml, self.file = path, None, None
        if not going_on:
            self.heard = None
            self.show_code()
        self.forget_passage()
        self.scrolls, self.next_scroll = [], 0
        self.copied.setText("")
        self.show_copy()
        self.busy(True)
        self.report.setPlainText(f"Arranging {path.name} again, without listening to it again…" if kept else
                                 f"Working on {path.name}…")
        threading.Thread(target=self.work, args=(path, reading, arranging, key, kept, edits), daemon=True).start()

    def choices(self, path):
        """What Run does with this file, from the choices in the window: (reading, arranging, key, kept, edits).
        kept is the song's notes when they can be arranged again without hearing the song again, else None;
        edits are the passage edits that still fit. ValueError, in plain words, when the times are wrong."""
        reading = dict(separate=self.split.isChecked() and path.suffix.lower() in EXTENSIONS, **self.times(path))
        _, mode, fit, extra = MODES[self.mode.currentIndex()]
        arranging = dict(mode=mode, fit=fit, extra=extra,
                         rank=self.chosen_rank(),
                         instrument=self.instrument.currentData())
        key = song_key(path, reading)
        kept = self.kept[1] if key and self.kept and self.kept[0] == key else None
        # The same song, read the same way, has the same bars, so its passage edits still fit.
        edits = fitting(self.edits, arranging) if kept and kept is self.song else []
        return reading, arranging, key, kept, edits

    def switch_way(self):
        """Another way picked in the first list, or another instrument: hear it at once, from the same spot.
        A way made already is picked from the Version list; else the kept notes are arranged again while the
        music plays on. When the song would have to be heard again (its file or reading choices changed), it
        waits for Run again. So does a score changed by typing, which a new way would take the place of."""
        if self.shown is None or self.by_hand:  # no score made from a song yet
            return
        try:
            _, arranging, _, kept, edits = self.choices(self.path)
        except ValueError:
            return  # Run again says what is wrong with the times
        if kept is None:
            return
        made = next((v for v in self.versions.items if v.song is kept and (v.arranging, v.edits) == (arranging, edits)),
                    None)
        if made is not None:
            self.pick_version(made)
        else:
            self.run(self.path, going_on=True)

    def work(self, path, reading, arranging, key=None, kept=None, edits=()):
        """Runs off the window's thread, so the window stays responsive; `finished` hands the result back.

        A song's notes are kept (self.song), so a passage edit arranges them again without hearing them again.
        They are also kept in self.kept with the file and the reading choices they came from (song_key()),
        so Run again with other arranging choices (mode, rank, instrument) reuses them: kept is that Song.
        edits: the passage edits Run again keeps.
        """
        try:
            if path.suffix.lower() in SONGS:
                song = kept or Song(path, **reading)
                self.kept = (key, song) if key else None
                report, self.heard = arrange(song, arranging, edits)
                self.song, self.arranging = song, arranging
                self.edits = list(edits)
                self.history = [self.edits[:i] for i in range(len(self.edits))]  # Undo takes them back one by one
                self.scrolls = [scroll["mml"] for scroll in report["scrolls"]]
                self.made = report  # kept as a version (keep_version)
                self.finished.emit(self.lines(report), report["mml"])
            else:
                lines = check_file(path)[0]
                if path.suffix.lower() in TYPES:
                    score, texts, problems = read_score(path)
                    self.heard = replace(score, texts=texts)
                    # Save asks for another name when something in the file was left out, or would be lost there.
                    whole = all(part is not None or at is not None for part, at, _ in problems)
                    self.file = path if whole and not song_beside(path) else None
                else:
                    self.heard = score_from(read_text(path), path.stem)
                if arranging["extra"] == "six" and self.heard.named == 3:
                    lines = lines + [SIX_NEEDS_THE_SONG]
                self.finished.emit(lines, None)
        except Exception as e:  # any failure is shown in the window, in plain words, rather than lost
            self.finished.emit(plain_error(path, e), None)

    def lines(self, report):
        """The report's lines for the score heard, with what the window adds: the notes past the three parts,
        and the red ones."""
        lines = summary(report)
        if any(self.heard.parts[3:]):  # Full music or Six parts, with notes the three parts leave out
            lines.append(EXTRA_NOTES[self.arranging["extra"]])
        elif self.arranging["extra"] == "six":
            lines.append(NO_EXTRAS)
        inst = instruments.instrument(self.heard.program)
        if not self.arranging["fit"] and any(not inst.low <= n.pitch <= inst.high
                                             for part in self.heard.parts[:3] for n in part if n.volume):
            lines.append(f"- The red notes are too high or too low for the {inst.name}. To move them up or down "
                         "to the same note higher or lower, which it can play, pick a way ending in \"notes moved "
                         "to fit\" in the first list, and click Run again.")
        return lines

    def show_report(self, lines, mml):
        self.mml = mml
        if self.by_hand and mml is None:  # a score was opened
            self.mml, self.scrolls = clipboard([editor.clean(t) for t in self.heard.texts]), None
            self.show_instrument()
        self.show_code()
        self.show_copy()
        self.report.setPlainText("\n".join(lines))
        if self.player and self.heard and self.player.score is not self.heard:  # show_version may have loaded it
            self.player.load(self.heard)
        self.show_where()
        self.busy(False)

    def play_or_pause(self):
        """Play the score the window made or opened; while it plays, pause it."""
        if self.hear_song.isChecked():
            return self.play_or_pause_song()
        if not self.make_player():
            return
        if self.player.playing:
            self.player.pause()
            self.mark_here()
            self.cursor_to(self.player.tick)
        else:
            try:
                self.player.play()
            except OSError:
                QMessageBox.warning(self, "mabiscribe", "Could not play the song: no sound comes out. Check that "
                                    "your speakers or headphones are plugged in and turned up, close other "
                                    "programs that play sound, and click Play again.")
        self.show_where()

    def go_to(self, tick):
        """The player clicked the notes: the music moves there, and plays on from there if it was playing."""
        if self.hear_song.isChecked() and self.opened is not None and self.shown is not None:
            self.opened.seek(compare.song_second(self.shown.report["song_times"], tick))
        elif self.heard is not None and self.make_player():
            self.player.seek(tick)
            if not self.player.playing:
                self.mark_here()  # the passage to change is where the music now waits
                self.cursor_to(tick)
        self.show_where()

    def make_player(self):
        """The score's player, made at the first Play; False, once the player has been told why, if it can't be."""
        if self.player is None:
            try:
                from .play import Player
                self.player = Player()
            except (ImportError, OSError, ValueError) as e:  # FluidSynth, its sounds or a sound output missing
                QMessageBox.warning(self, "mabiscribe", f"mabiscribe can't play music on this computer yet.\n\n{e}")
                return False
            self.player.load(self.heard)
            self.hear_alone()
        return True

    def stop_playing(self):
        if self.player:
            self.player.stop()
        self.stop_song()
        self.show_where()

    def show_where(self):
        """The time played and the song's length, such as 0:12 / 0:45, Play or Pause to match, and the notes
        with the green line where the music is."""
        song = self.hear_song.isChecked() and self.opened is not None
        ready = self.heard is not None and self.player is not None and self.player.score is self.heard
        if song and self.shown is not None:  # the line follows the song you opened too
            self.show_notes(compare.score_tick(self.shown.report["song_times"], self.opened.time), self.opened.playing)
        else:
            self.show_notes(self.player.tick if ready else 0, ready and self.player.playing)
        self.where.setVisible(self.heard is not None)
        if song:
            return self.show_song_where()
        if self.heard is None:
            self.where.setText("")
        else:
            end = max((n.end for part in self.heard.parts for n in part), default=0)
            played = self.player.time if ready else 0
            alone = self.alone_words()
            self.where.setText(f"{clock(played)} / {clock(seconds(end, self.heard.tempos))}"
                               + (f"   Only {alone} is playing. The other parts are still there." if alone else ""))
        self.show_playing(ready and self.player.playing)

    def show_notes(self, tick, playing):
        """Show the notes of the score heard, the way the player chose, with the green line at this tick, and
        mark the note there in the text and the note list while music plays."""
        speed = next((bpm for t, bpm in reversed(self.heard.tempos if self.heard else []) if t <= tick), 120)
        self.bar_shown.setText(f"Bar {tick // self.bar_ticks() + 1}   Speed {speed}")
        _, _, problems, spots = self.reads[self.tabs.currentIndex()]
        self.code.show_marks(problems, editor.spot_at(spots, tick) if playing else None)
        if self.notes.isVisibleTo(self.left):
            self.notes.set_tick(tick)
        view = self.view.currentData()
        self.roll.setVisible(view == "roll")
        self.sheet.setVisible(view == "sheet")
        if self.roll.score is not self.heard:
            self.roll.set_score(self.heard)
        self.roll.set_tick(tick)
        self.sheet.set_tick(tick)
        self.sheet.set_score(self.heard)  # writes it only when shown, and only when the score changed

    def draw_ahead(self):
        """The sheet music shows, so now draw what the player may pick next, for it to show at once: the size the
        window has when it is made as large as the screen (or put back), and the other ways in the first list."""
        self.ahead = None
        if self.unsaved:  # the player is typing: the next letter changes it all
            return
        window, view = self.window(), self.sheet
        other = window.normalGeometry() if window.isMaximized() else window.screen().availableGeometry()
        shown, widths = view.text, (view.width_in(), view.width_in(other.width()))
        song, edits, ways = self.song, list(self.edits), []
        if song is not None and not self.by_hand:
            ways = [dict(self.arranging, mode=mode, fit=fit, extra=extra, rank=None) for _, mode, fit, extra in MODES]

        def work():
            me, texts = threading.current_thread(), []
            try:
                view.drawing(shown, widths[1], ahead=True)
                for way in ways:
                    if me is not self.ahead:
                        return
                    score = sheet.elsewhere(arrange_ahead, song, way, fitting(edits, way), ahead=True)
                    texts.append(sheet.kern(score))
                for text, width in ((text, width) for width in widths for text in texts):
                    if me is not self.ahead:  # something else shows now, or the window closed
                        return
                    view.drawing(text, width, ahead=True)
            except Exception:  # not needed yet: it is drawn when the player picks it, and says then what is wrong
                pass
        self.ahead = threading.Thread(target=work, daemon=True)
        self.ahead.start()

    def view_chosen(self):
        instruments.save_setting("view", self.view.currentData())
        self.show_where()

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
        if not self.may_replace():
            return event.ignore()
        self.ahead = None  # nothing more to draw ahead
        splitter.stop()  # a download of the splitter starts again at the next tick
        self.forget_versions()  # stops the song you opened, and deletes the versions' copies
        if self.player:  # stops the music and frees the sound output
            self.player.close()
            self.player = None
        super().closeEvent(event)

    # ---- Change the notes of one passage -------------------------------------------------------

    def add_passage_row(self, layout):
        """Buttons that change the notes where the player paused, with Undo; above the report.

        The player hears something wrong and presses Pause: that spot is "here". The passage is that
        bar and the one before it, shown as times. Each change arranges the kept notes again
        (Song.arrange with self.edits) and plays the passage again from a little before it.
        """
        self.song = self.arranging = self.passage = self.here = None
        self.edits, self.history = [], []  # the edits in force, and the lists before each change (for Undo)
        self.edited_here = False  # the last edit was made on the passage shown, so Longer and Shorter move it
        self.passage_where = QLabel()
        self.longer = QPushButton("Longer")
        self.longer.setToolTip("Make the passage a bit longer: one more bar at each end")
        self.shorter = QPushButton("Shorter")
        self.shorter.setToolTip("Make the passage a bit shorter")
        self.which = QComboBox()
        self.which.setToolTip("Which sound to change. The tune is the part you would hum. The backing parts "
                              "play under it: the higher one, and the low one (the deepest notes).")
        self.alone = QCheckBox("Hear only this part")
        self.alone.setToolTip(ALONE_HELP)
        self.another = QPushButton("Try another note")
        self.another.setToolTip("This part plays a different note here: the next one down (for the low backing "
                                "part, the next one up). Click again to go one note further.")
        self.leave = QPushButton("Leave it out here")
        self.leave.setToolTip("This part plays nothing in this passage; the others play as before")
        self.undo = QPushButton(self.style().standardIcon(QStyle.SP_ArrowBack), "Undo")
        self.undo.setToolTip("Take back the last change (Ctrl+Z). Undo again to go back to the first version.")
        QShortcut(QKeySequence.Undo, self, activated=lambda: self.undo.isEnabled() and self.undo.animateClick())
        self.passage_note = QLabel(wordWrap=True)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        self.passage_where.setWordWrap(True)
        box.addWidget(self.passage_where)
        for widgets in ((QLabel("Change"), self.which, self.alone), (self.another, self.leave),
                        (self.longer, self.shorter, self.undo)):
            row = QHBoxLayout()
            for w in widgets:
                row.addWidget(w)
            box.addLayout(row)
        box.addWidget(self.passage_note)
        self.passage_box = QWidget(visible=False)
        self.passage_box.setLayout(box)
        layout.insertWidget(layout.indexOf(self.report), self.passage_box)
        self.another.clicked.connect(lambda: self.edit_passage("next_note"))
        self.leave.clicked.connect(lambda: self.edit_passage("leave_out"))
        self.longer.clicked.connect(lambda: self.resize_passage(True))
        self.shorter.clicked.connect(lambda: self.resize_passage(False))
        self.undo.clicked.connect(self.undo_edit)
        self.alone.toggled.connect(self.hear_alone)
        self.which.currentIndexChanged.connect(self.hear_alone)
        self.finished.connect(lambda lines, mml: self.show_passage())
        self.rearranged.connect(self.show_rearranged)

    def hear_alone(self, *_):
        """Hear only this part, the one chosen to change, or all parts again. Music playing goes on."""
        if self.player is not None:
            index = self.which.currentIndex()
            self.player.play_alone(index if self.alone.isChecked() and index >= 0 else None)
        self.show_where()

    def alone_words(self):
        """The part heard alone, as words such as "the tune"; None when every part plays."""
        if self.alone.isChecked() and self.which.currentIndex() >= 0:
            return self.which.currentText()
        return None

    def forget_passage(self):
        """A new song or score: no notes kept, no passage, nothing to undo."""
        self.song = self.arranging = self.passage = self.here = None
        self.edits, self.history, self.edited_here = [], [], False
        self.passage_note.setText("")
        self.show_passage()

    def song_bars(self):
        bar = self.bar_ticks()
        return -(-max((n.end for p in self.heard.parts for n in p), default=0) // bar)

    def bar_ticks(self):
        beat = self.heard.beat if self.heard else (4, 4)
        return TPQN * 4 * beat[0] // beat[1]

    def bar_time(self, bar):
        """The time the bar (counted from 1) starts at, as 0:32."""
        return clock(seconds((bar - 1) * self.bar_ticks(), self.heard.tempos))

    def mark_here(self):
        """The player paused: the passage is the bar they paused in and the one before, unless it is in the
        passage already shown."""
        if self.song is None or self.player is None or self.heard is None:
            return
        from .play import tick_at  # the paused time as a bar, counted from 1
        bar = tick_at(self.player.time, self.heard.tempos) // self.bar_ticks() + 1
        self.here = min(max(1, bar), self.song_bars())
        if not (self.passage and self.passage[0] <= self.here <= self.passage[1]):
            self.passage, self.edited_here = passage.around(self.here), False
            self.passage_note.setText("")
        self.show_passage()

    def show_passage(self):
        """Show the row once the window has made a score; enable the buttons once there is a passage."""
        ready = self.song is not None and self.heard is not None
        self.passage_box.setVisible(ready)
        typed = ready and self.by_hand and self.shown is not None  # these buttons would undo the typing
        ready = ready and not typed
        if ready:
            parts = passage.PARTS if self.arranging["mode"] != "melody" else passage.PARTS[:1]
            words = [passage.PART_WORDS[p] for p in parts]
            if [self.which.itemText(i) for i in range(self.which.count())] != words:
                self.which.clear()
                self.which.addItems(words)
        if ready and self.passage:
            first, last = self.passage
            end = self.bar_time(last + 1) if last < self.song_bars() else clock(
                seconds(max(n.end for p in self.heard.parts for n in p), self.heard.tempos))
            self.passage_where.setText(f"Sounds wrong? The passage from {self.bar_time(first)} to {end}:")
        else:
            self.passage_where.setText("You changed the notes by typing, so go on typing to change them. To use the "
                                       "buttons here again, pick the version again in the Version list." if typed else
                                       "Sounds wrong somewhere? Play the song, and press Pause right after it. "
                                       "Then you can change the notes there.")
        for w in (self.longer, self.shorter, self.another, self.leave):
            w.setEnabled(bool(ready and self.passage))
        self.which.setEnabled(ready)
        # Main tune only has one part, so there is nothing to hear alone. The song you opened has no parts.
        backing = ready and self.arranging["mode"] != "melody"
        if not backing and self.alone.isChecked():
            self.alone.setChecked(False)
        self.alone.setVisible(backing)
        self.alone.setEnabled(backing and not self.hear_song.isChecked())
        self.alone.setToolTip(ALONE_HELP if not self.hear_song.isChecked() else
                              "Pick The score next to Hear to use this. The song you opened plays as it is.")
        self.shorter.setEnabled(bool(ready and self.passage and self.passage[0] < self.passage[1]))
        self.undo.setEnabled(bool(ready and self.history))

    def edit_passage(self, choice):
        """Try another note, or leave the chosen part out, in the passage; then play it again."""
        part = passage.PARTS[self.which.currentIndex()]
        words = passage.PART_WORDS[part]

        def done(changed):
            if not changed:
                self.passage_note.setText(
                    f"That changed nothing: {words} has no other note to play here. Try another part, or Undo."
                    if choice == "next_note" else f"That changed nothing: {words} plays nothing here already.")
                return
            self.edited_here = True
            self.passage_note.setText(f"Changed: {words} {passage.CHOICE_WORDS[choice]} here. "
                                      "Listen. Not better? Click Undo.")
        self.rearrange(self.edits + [passage.Edit(*self.passage, part, choice)], done)

    def resize_passage(self, grow):
        """A bit longer or shorter. Right after a change here, the change follows, and plays again."""
        new = passage.longer(self.passage, self.song_bars()) if grow else passage.shorter(self.passage, self.here)
        if new == self.passage:
            return
        last = self.edits[-1] if self.edits else None
        if not (self.edited_here and last and (last.first, last.last) == self.passage):
            self.passage = new
            self.show_passage()
            return

        def done(changed):
            self.passage = new  # when it sounds the same, the change covers the new passage too
            self.show_passage()
        self.rearrange(self.edits[:-1] + [last.with_bars(*new)], done)

    def undo_edit(self):
        """Back to the version before the last change; Undo again goes on back to the first version."""
        if not self.history:
            return

        def done(changed):
            self.edited_here = False
            self.passage_note.setText("Took back the last change." if self.history else "Back to the first version.")
        self.rearrange(self.history[-1], done, undoing=True)

    def rearrange(self, edits, done, undoing=False):
        """Arrange the kept notes again with these edits, off the window's thread (splitting a long song into
        scrolls takes a few seconds); `rearranged` hands the result to show_rearranged().

        done(changed) is called after: changed is False when the new version sounds the same as the one
        playing, and then nothing else changes. undoing: these are the edits before the last change, so the
        change is dropped from the history instead of added to it.
        """
        self.busy(True)
        self.passage_note.setText("Changing it…")
        asked = (edits, done, undoing)

        def work():
            try:
                self.rearranged.emit(asked, *arrange(self.song, self.arranging, edits))
            except Exception as e:  # shown in plain words, like any other failure
                self.rearranged.emit(asked, e, None)
        threading.Thread(target=work, daemon=True).start()

    def show_rearranged(self, asked, report, heard):
        edits, done, undoing = asked
        self.busy(False)
        if isinstance(report, Exception):
            self.passage_note.setText("")
            self.report.setPlainText("\n".join(plain_error(self.path, report)))
            return
        if not undoing and heard.parts == self.heard.parts and heard.tempos == self.heard.tempos:
            done(False)
            return
        if undoing:
            self.history.pop()
        else:
            self.history.append(self.edits)
        self.edits = edits
        self.heard, self.mml = heard, report["mml"]
        self.show_code()
        self.scrolls, self.next_scroll = [scroll["mml"] for scroll in report["scrolls"]], 0
        self.copied.setText("")
        self.show_copy()
        self.report.setPlainText("\n".join(self.lines(report)))
        self.keep_edit(report)
        self.replay_passage()
        done(True)
        self.show_passage()

    def replay_passage(self):
        """Play the new version from a bar before the passage, so the player hears the change."""
        if self.player is None:
            return
        self.player.load(self.heard)
        if self.passage:
            self.player.seek(max(0, self.passage[0] - 2) * self.bar_ticks())
        try:
            self.player.play()
        except OSError:
            pass  # Play says what to do about the sound output
        self.show_where()

    def check_for_update(self, asked=False):
        """Asks GitHub for a newer release, off the window's thread: at start-up, or when the user clicks."""
        if asked:
            self.busy(True)
            self.updating.show()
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
        change = self.release and self.release.get("change")  # install.sh --dev: a change in the repo, not a release
        self.upgrade.setText("Update to the newest change" if change else
                             f"Update to {self.release['tag_name']}" if self.release else "Scan for updates")
        self.upgrade.setStyleSheet("font-weight: bold" if self.release else "")
        if not asked:  # the start-up check stays quiet, even when it failed
            return
        self.updating.hide()
        self.busy(False)
        if failed:
            QMessageBox.warning(self, "mabiscribe", "Could not check for updates. Check that this computer is "
                                "online, then click Scan for updates again.")
        elif not release:
            QMessageBox.information(self, "mabiscribe", f"No newer mabiscribe is out: you have {__version__}.")
        elif QMessageBox.question(self, "mabiscribe", f"mabiscribe has changed. The newest change is:\n\n{change}\n\n"
                                  "Update now?" if change else f"mabiscribe {release['tag_name']} is out; you have "
                                  f"{__version__}. Update now?") == QMessageBox.Yes:
            self.install_update()

    def install_update(self):
        if not self.may_replace():  # the window closes and opens again
            return
        if not update.installed_by():  # such as a copy installed from source: it updates its own way
            QDesktopServices.openUrl(QUrl(self.release["html_url"]))
            return
        self.busy(True)
        self.updating.show()
        self.upgrade.setText("Updating mabiscribe…")
        self.report.setPlainText("Downloading and installing the newest mabiscribe… It opens again when it is done.")

        def work():
            try:
                update.install(self.release)
                self.installed.emit(None)
            except Exception as e:  # shown in the window rather than lost
                self.installed.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def restart(self, error):
        if error:
            self.report.setPlainText(f"Could not update mabiscribe, so this version stays. Check that this "
                                     f"computer is online, and click the update button again. Or download the "
                                     f"newest version yourself from {update.RELEASES}\n\n(What went wrong: {error})")
            self.updating.hide()
            self.show_update(self.release, asked=False)  # the button offers the update again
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
        for w in (self.open, self.paste, self.upgrade, self.mode, self.rank, self.instrument, self.sounds,
                  self.start, self.end, self.new):
            w.setEnabled(not busy)
        for box in self.codes:
            box.setReadOnly(busy)
        for w in (self.save, self.top, self.back, self.forward):
            w.setEnabled(not busy and self.heard is not None)
        self.split.setEnabled(not busy and not self.adding_split)
        self.again.setEnabled(not busy and self.path is not None)
        self.folder.setEnabled(not busy and self.path is not None)
        self.copy.setEnabled(not busy and self.mml is not None)
        self.copy_six.setEnabled(not busy and self.heard is not None and self.heard.named > 3)
        self.play.setEnabled(not busy and self.heard is not None)
        self.passage_box.setEnabled(not busy)
        self.stop.setEnabled(not busy and self.heard is not None)
        self.enable_compare(not busy)


def arrange(song, arranging, edits):
    """Arrange the song with the window's choices: (report, the score Play plays). Full music adds the notes
    the score's three parts leave out, as more parts that only the window plays and shows."""
    options = dict(arranging)
    extra = options.pop("extra")
    report = song.arrange(**options, edits=list(edits))
    score = read_score(report["output_path"])[0]  # the whole song, however many scrolls
    # as the game reads it, however many scrolls; a game that takes six holds a note across a change of speed
    score.texts = encode(score.parts, score.tempos, game=extra != "six")[0]
    if extra == "full":
        score.parts += voices(song.left_out)
    return report, score


def fitting(edits, arranging):
    """The passage edits that fit this way: Main tune only has no backing parts to change."""
    return [e for e in edits if arranging["mode"] != "melody" or e.part == "melody"]


def arrange_ahead(song, arranging, edits):
    """The score arrange() makes, without saving it in the song's folder (see Window.draw_ahead())."""
    with tempfile.TemporaryDirectory(prefix="mabiscribe-ahead-") as folder:
        return arrange(song, {**arranging, "output_path": Path(folder) / "ahead.mmi"}, edits)[1]


@lru_cache(maxsize=32)  # the parts of a few versions: picking one again reads nothing
def read_code(text):
    """A part's text, read: its notes, tempos, problems and Spots."""
    spots = []
    return *read_part(text, spots), spots


def song_beside(path):
    """The song in the same folder that mabiscribe makes this score file from, such as song.mid for song.mmi,
    or None. Opening that song again writes the file again."""
    try:
        return next((p for p in path.parent.iterdir() if p.stem == path.stem and p.suffix.lower() in SONGS), None)
    except OSError:
        return None


def song_key(path, reading):
    """What a song's kept notes depend on: the file as it is now (its size and when it last changed) and
    the reading choices (Melody follows the singer, From and To). None when the file can't be looked at."""
    try:
        info = path.stat()
        return str(path.resolve()), info.st_size, info.st_mtime_ns, tuple(sorted(reading.items()))
    except OSError:
        return None


def search_title(path):
    """A guess at a song's title from its file name, for a search: "01 - Song (Official Video)" -> "Song"."""
    if not path:
        return ""
    name = re.sub(r"[\(\[][^)\]]*[\)\]]", " ", Path(path).stem)  # (Official Video), [HD], (Remastered)
    name = re.sub(r"[_]+", " ", name)
    name = re.sub(r"^\s*\d{1,3}\s*[-.]\s*", "", name)  # a track number at the start
    return " ".join(name.split()).strip(" -")


def plain_error(path, e, doing="read"):
    """What went wrong, and what to do next, in plain words: lines for the report, never a raw traceback."""
    name, said = path.name, str(e)
    kind = path.suffix.lower()[1:]
    if doing == "save":
        head = f"Could not save {name}."
    elif path.suffix.lower() in SONGS:
        head = f"Could not make a score from {name}."
    else:
        head = f"Could not open {name}."
    where = [f.filename for f in traceback.extract_tb(e.__traceback__)]
    if isinstance(e, PermissionError):
        saving = doing == "save" or Path(e.filename or "").suffix.lower() in TYPES
        why = (f"mabiscribe isn't allowed to save in that folder ({Path(e.filename or path).parent}). Copy the song "
               "into a folder of your own, such as Music or Documents, and open it from there." if saving else
               f"mabiscribe isn't allowed to open {name}. Copy it into a folder of your own, such as Music or "
               "Documents, and open it from there.")
    elif isinstance(e, FileNotFoundError) and e.filename:
        why = (f"{name} isn't there any more. It may have been moved, renamed or deleted. "
               "Open it again from where it is now.")
    elif isinstance(e, OSError) and e.errno == errno.ENOSPC:
        why = "The disk is full. Delete some files you don't need, then try again."
    elif isinstance(e, MemoryError):
        why = "The computer ran out of memory. Close other programs, or try a shorter song."
    elif any("mido" in Path(f).parts for f in where):  # the MIDI reader: the file is damaged, or not MIDI
        why = (f"{name} isn't a MIDI file mabiscribe can read. It may be damaged, or not really a MIDI file. "
               "Try another copy of the song.")
    elif isinstance(e, ImportError) and "Basic Pitch" in said:
        why = ("This copy of mabiscribe can't listen to recordings: the part that hears the notes is missing. "
               "Install mabiscribe again to repair it. MIDI files and pasted MML still work.\n"
               f"(If you installed it from source: {AUDIO_INSTALL})")
    elif said == "no playable notes found":
        why = (f"There are no notes in {name} that the game can play. A MIDI file with only drums does this, "
               "or a recording with no music in it. Try another file.")
    elif said == "these limits are too small for even the first bar":
        why = ("Even the start of the song is too long for a score scroll at the Composing rank you chose. "
               "Choose a higher rank, or let it be any length, and click Run again.")
    elif said == "there is no MML@ text in it":
        why = f"There is no MML in {name}. MML is the text the game reads a song from, and it starts with MML@."
    elif isinstance(e, (ValueError, OSError, ImportError)) and any("mabiscribe" in Path(f).parts for f in where[-1:]):
        why = said[:1].upper() + said[1:]  # mabiscribe's own messages already say what to do
        if why.startswith(f"Could not read {name}:") and "ffmpeg" not in why:
            why = (f"{name} may be damaged, or not really {kind} inside. Try another copy of the song, "
                   "or the same song in another kind of file.")
    else:
        why = ("Something went wrong, and mabiscribe doesn't know what. Try again, or try another file. If it keeps "
               "happening, please tell us on GitHub (Issues), and copy in this detail:\n"
               f"{type(e).__name__}: {said}")
    return [head, why]


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("mabiscribe")  # matches the app menu entry, so the taskbar shows its icon
    window = Window()
    window.resize(1200, 720)
    window.show()
    window.check_for_update()
    if len(sys.argv) > 1:  # opened with a file, e.g. "Open with mabiscribe" in the file manager
        window.run(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
