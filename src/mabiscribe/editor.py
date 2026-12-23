"""The window's typing box for a part's MML, and the list of its notes beside the piano roll."""
import re
from bisect import bisect_right

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QKeySequence, QSyntaxHighlighter, QTextCharFormat,
                           QTextCursor, QTextOption)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QToolTip

from .mml import NAMES
from .read import TOKEN

PAPER = "background: white; color: #333"  # in a dark theme too, so the colours below can be read
COLOURS = {"t": "#2e8b2e", "v": "#d97700", "l": "#8b1a1a", "o": "#1a1ad6", "n": "#b0006a", "r": "#999999"}
HINT = ("Type notes here, as MML: the text the game reads a song from. Or paste some.\n\n"
        "c d e f g a b are the notes. The number after a note is how long it is: d4 is a quarter note, d8 is half "
        "as long, d2 twice as long.\n"
        "o and a number is how high the notes after it are, from o1 (low) to o8 (high). So o1d4 is a low d, a "
        "quarter note long.\n\n"
        "The Space bar plays what you typed. Help, How to type notes, lists the rest.")
HELP = """<p>Each part (the tabs at the top, such as Melody and Chord 1) is a line of text, played one note at a time. Capital or small
letters are the same.</p><table cellpadding='3'>
<tr><td><b>c d e f g a b</b></td><td>The notes. <b>c+</b> is a little higher (sharp), <b>c-</b> a little lower
(flat).</td></tr>
<tr><td><b>d4</b></td><td>A number after a note is its length: 1 is a whole note, 2 a half, 4 a quarter, 8 an eighth,
up to 64. A dot makes it half as long again: <b>d4.</b></td></tr>
<tr><td><b>o4</b></td><td>How high the notes after it are, from o1 to o8. A score starts at o4.</td></tr>
<tr><td><b>&lt; &nbsp; &gt;</b></td><td>One o lower, one o higher.</td></tr>
<tr><td><b>l8</b></td><td>The length of every note after it that has no number of its own. A score starts at l4.</td></tr>
<tr><td><b>r4</b></td><td>Silence (a rest), as long as a note with that number.</td></tr>
<tr><td><b>v8</b></td><td>How loud, from v0 (silent) to v15. A score starts at v8.</td></tr>
<tr><td><b>t120</b></td><td>The speed for all the parts: beats a minute, from 32 to 255.</td></tr>
<tr><td><b>c4&amp;c8</b></td><td>Joins two of the same note into one long one.</td></tr></table>
<p>So <b>o1d4</b> is a low d, a quarter note long. Try <b>t120 l4 ccggaag2</b>, then press the Space bar.</p>"""


class Colours(QSyntaxHighlighter):
    """Colours each kind of command, so a long line of MML is easier to read."""

    def highlightBlock(self, text):
        for m in TOKEN.finditer(text):
            kind = "o" if m.group(9) else (m.group(5) or "").lower()
            if kind in COLOURS:
                style = QTextCharFormat()
                style.setForeground(QColor(COLOURS[kind]))
                if kind != "r":
                    style.setFontWeight(QFont.Bold)
                self.setFormat(m.start(), m.end() - m.start(), style)


class CodeBox(QPlainTextEdit):
    """One part's MML, to type in. show_marks() underlines the problems and marks what is playing.

    Space, and Ctrl with the arrow keys, are left to the window: they play and move the music, as MML needs
    no spaces. So is Ctrl+Z when there is no typing to undo, for the passage buttons. A whole MML@...; pasted here has all the parts, so it is sent as `pasted` instead.
    """
    pasted = Signal(str)

    def __init__(self):
        super().__init__()
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(font.pointSize() + 2)
        self.setFont(font)
        self.setStyleSheet(f"QPlainTextEdit {{ {PAPER} }}")
        self.setWordWrapMode(QTextOption.WrapAnywhere)
        self.setPlaceholderText(HINT)
        self.setTabChangesFocus(True)
        self.setAcceptDrops(False)  # a file dropped here goes on to the window, which opens it
        self.setMinimumHeight(90)
        self.colours, self.problems, self.playing = Colours(self.document()), [], None

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and (
                event.key() == Qt.Key_Space
                or event.matches(QKeySequence.Undo) and not self.document().isUndoAvailable()
                or event.modifiers() == Qt.ControlModifier and event.key() in (Qt.Key_Left, Qt.Key_Right)):
            event.ignore()
            return False
        return super().event(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:  # why the text under the mouse is underlined
            at = self.cursorForPosition(event.pos()).position()
            why = next((message for start, message in self.problems if start <= at <= start + 1), "")
            QToolTip.showText(event.globalPos(), why, self)
            return True
        return super().viewportEvent(event)

    def insertFromMimeData(self, source):
        if "MML@" in source.text().upper():
            self.pasted.emit(source.text())
        else:
            self.insertPlainText(source.text())

    def show_marks(self, problems, playing=None):
        """problems: (index, message) as read_part() gives them. playing: the Spot sounding now, or None."""
        if problems is self.problems and playing == self.playing:  # asked 25 times a second while music plays
            return
        self.problems, self.playing = problems, playing
        wrong, now = QTextCharFormat(), QTextCharFormat()
        wrong.setUnderlineStyle(QTextCharFormat.WaveUnderline)
        wrong.setUnderlineColor(QColor("red"))
        wrong.setBackground(QColor("#ffd9d9"))
        now.setBackground(QColor("#9be89b"))
        marks = []
        for start, end, style in ([(at, at + 1, wrong) for at, _ in problems[:200]]  # shortcut: the first 200
                                  + ([(playing.at, playing.end, now)] if playing else [])):
            mark = QTextEdit.ExtraSelection()
            mark.format, mark.cursor = style, self.textCursor()
            mark.cursor.setPosition(start)
            mark.cursor.setPosition(end, QTextCursor.KeepAnchor)
            marks.append(mark)
        self.setExtraSelections(marks)
        if playing:  # keep it in sight, without moving the player's cursor
            box, bar = self.cursorRect(marks[-1].cursor), self.verticalScrollBar()
            if box.top() < 0 or box.bottom() > self.viewport().height():
                bar.setValue(bar.value() + box.top() // max(1, box.height()))


class NoteList(QPlainTextEdit):
    """A part's notes, one to a line, under a heading for each bar. set_tick() marks the note playing."""

    def __init__(self):
        super().__init__(readOnly=True)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.setStyleSheet("QPlainTextEdit { background: #585858; color: #e4e4e4 }")
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setToolTip("The notes of the part chosen in the tabs, in order. Tick is how far into the bar the note "
                        "starts, and Length how long it is held: 96 is a quarter note. Volume goes from 0 to 15.")
        self.starts, self.rows, self.marked = [], [], None

    def set_notes(self, notes, bar):
        lines, last = ["Tick  Note  Length  Volume"], None
        self.starts, self.rows, self.marked = [], [], None
        for n in notes:
            if n.start // bar != last:
                last = n.start // bar
                lines.append(f"---- Bar {last + 1} ----")
            self.starts.append(n.start)
            self.rows.append(len(lines))
            name = f"{NAMES[n.pitch % 12].upper()}{n.pitch // 12 - 1}"
            lines.append(f"{n.start % bar:4}  {name:4}  {n.end - n.start:6}  {n.volume:6}")
        self.setPlainText("\n".join(lines))

    def set_tick(self, tick):
        i = bisect_right(self.starts, tick) - 1
        if i == self.marked:
            return
        self.marked, marks = i, []
        if i >= 0:
            mark = QTextEdit.ExtraSelection()
            mark.format.setBackground(QColor("#2f6fdf"))
            mark.format.setProperty(QTextCharFormat.FullWidthSelection, True)
            mark.cursor = QTextCursor(self.document().findBlockByNumber(self.rows[i]))
            marks.append(mark)
            if mark.cursor.block() != self.textCursor().block():
                self.setTextCursor(mark.cursor)  # scrolls it into sight
        self.setExtraSelections(marks)


def clean(text):
    """A part's text for a file or the game: no spaces or line breaks, and no , or ; (they end a part)."""
    return re.sub(r"[\s,;]", "", text)


def spot_before(spots, at):
    """The last command that ends at or before this index in the text, or None: what is in force there."""
    i = bisect_right(spots, at, key=lambda s: s.end)
    return spots[i - 1] if i else None


def spot_at(spots, tick):
    """The note or rest sounding at this tick, or None after the end."""
    i = bisect_right(spots, tick, key=lambda s: s.stop)
    return spots[i] if i < len(spots) else None
