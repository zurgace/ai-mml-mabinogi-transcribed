"""Two ways the window shows a score's notes: bars beside a piano keyboard, and sheet music."""
import threading
from bisect import bisect_right
from itertools import accumulate

from PySide6.QtCore import QByteArray, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPixmapCache
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QLabel, QScrollArea

from . import instruments, sheet
from .midi import TPQN

# The tune, the higher backing part, the low backing part, then the three extra parts of Six parts.
COLOURS = ("#4d8dff", "#c07af0", "#ff9a2e", "#35c9c9", "#f0d04a", "#f79ac8")
OTHER = "#a8a8a8"  # Full music's other notes, which the game's three parts leave out
OUT = "#ff4545"  # notes the instrument can't play, and the lines past which they are
LINE = "#00b000"  # where the music is
WHITE_ROW, BLACK_ROW, BEAT_LINE, BAR_LINE, RULER = "#646464", "#585858", "#4b4b4b", "#262626", "#d8d8d8"
BLACK_KEYS = (1, 3, 6, 8, 10)  # C#, D#, F#, G# and A#, counted up from C
ROLL_HELP = ("Each bar is a note. Higher bars are higher notes, and longer bars are held longer. "
             "The part chosen in the tabs has thick bars, the other parts thin ones. "
             "The keyboard at the left shows which piano key each row is. The green line shows where the "
             "music is, and moves across as it plays. Click anywhere to move the music there. Red notes, "
             "past a red line, are too high or too low for the instrument. Grey notes are heard here only: "
             "the game plays at most three notes at once.")
SHEET_HELP = ("The notes written as sheet music, for players who read music. Melody, Chord 1 and Chord 2 are "
              "the score scroll's three parts; Extra 1 to 3 are there only with Six parts. "
              "The green line shows where the music is, and moves along as it plays. Click a note to move the music there. Red notes are too high or too low for the instrument.")


class PianoRoll(QAbstractScrollArea):
    """The notes as bars, time across and pitch up, with a keyboard at the left that stays put.

    set_score() shows a score (or None); set_tick() moves the green line, and turns the page when the line
    goes past the right edge, so it stays in sight while music plays. Every row fits the height. The part
    chosen in the tabs (set_active()) has thick bars, the others thin ones, and a ruler at the top counts the
    bars of the music. A click sends `clicked` with the tick there.
    """
    KEYS, BEAT, TOP = 46, 36, 18  # the keyboard's width, the pixels a quarter note takes, the ruler's height
    clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.score, self.tick, self.low, self.high, self.end, self.active = None, 0, 48, 72, 0, 0
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setToolTip(ROLL_HELP)
        self.setMinimumHeight(160)
        self.horizontalScrollBar().valueChanged.connect(self.viewport().update)

    def set_active(self, part):
        self.active = part
        self.viewport().update()

    def set_score(self, score, stay=False):
        """stay: the same score, changed by typing, so the view and the line stay where they are."""
        notes = [n for part in score.parts for n in part] if score else []
        self.score = score
        top = max((n.pitch for n in notes), default=72)
        self.low = min(min((n.pitch for n in notes), default=48), top - 24) - 2  # two octaves at least
        self.high = top + 2
        self.end = max((n.end for n in notes), default=0)
        self.fit()
        if not stay:
            self.tick = 0
            self.horizontalScrollBar().setValue(0)
        self.viewport().update()

    def fit(self):
        width = self.viewport().width() - self.KEYS
        bar = self.horizontalScrollBar()
        bar.setPageStep(width)
        bar.setSingleStep(self.BEAT)
        bar.setRange(0, max(0, round(self.end * self.BEAT / TPQN) + self.BEAT - width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def set_tick(self, tick):
        if tick == self.tick:
            return
        self.tick = tick
        self.see(tick)
        self.viewport().update()

    def see(self, tick):
        """Turn the page if this tick is out of sight, so that it is near the left."""
        bar, x = self.horizontalScrollBar(), tick * self.BEAT / TPQN
        if not bar.value() <= x < bar.value() + bar.pageStep() * 0.9:
            bar.setValue(round(x - bar.pageStep() * 0.1))

    def x(self, tick):
        return self.KEYS + tick * self.BEAT / TPQN - self.horizontalScrollBar().value()

    def mousePressEvent(self, event):
        x = event.position().x()
        if self.score is not None and x >= self.KEYS:
            tick = (x - self.KEYS + self.horizontalScrollBar().value()) * TPQN / self.BEAT
            self.clicked.emit(round(min(tick, self.end)))

    def paintEvent(self, event):
        view = self.viewport()
        width, height = view.width(), view.height() - self.TOP
        row = height / (self.high - self.low + 1)
        top, bottom = self.score.beat if self.score else (4, 4)
        bar, beat = TPQN * 4 * top // bottom, TPQN * 4 // bottom
        first = self.horizontalScrollBar().value() * TPQN // self.BEAT // beat * beat
        last = first + (width * TPQN // self.BEAT) + beat
        p = QPainter(view)
        p.fillRect(view.rect(), QColor(WHITE_ROW))
        p.fillRect(0, 0, width, self.TOP, QColor(RULER))
        for tick in range(-(-first // bar) * bar, last, bar):  # the ruler: each bar's number, from 1
            p.setPen(QColor("#333"))
            p.drawLine(round(self.x(tick)), self.TOP - 6, round(self.x(tick)), self.TOP)
            p.drawText(round(self.x(tick)) + 3, self.TOP - 5, str(tick // bar + 1))
        p.translate(0, self.TOP)
        for pitch in range(self.low, self.high + 1):
            if pitch % 12 in BLACK_KEYS:
                p.fillRect(QRectF(self.KEYS, (self.high - pitch) * row, width, row), QColor(BLACK_ROW))
        for tick in range(first, last, beat):
            p.setPen(QColor(BAR_LINE if tick % bar == 0 else BEAT_LINE))
            p.drawLine(round(self.x(tick)), 0, round(self.x(tick)), height)
        if self.score is not None:
            inst = instruments.instrument(self.score.program)
            named = self.score.named
            fills = COLOURS[:named] + (OTHER,) * (len(self.score.parts) - named)
            bars = list(enumerate(zip(fills, self.score.parts)))
            for i, (colour, part) in sorted(bars, key=lambda b: (b[0] == self.active, -b[0])):  # the chosen part on top
                thick = row if i == self.active else row * 0.5
                for n in part:
                    if n.volume and n.end > first and n.start < last:
                        fill = QColor(colour if inst.low <= n.pitch <= inst.high else OUT)
                        p.setPen(fill.darker(170))
                        p.setBrush(fill)
                        p.drawRect(QRectF(self.x(n.start), (self.high - n.pitch) * row + (row - thick) / 2,
                                          (n.end - n.start) * self.BEAT / TPQN, thick))
            self.paint_limits(p, inst, row, width)
        p.setPen(QPen(QColor(LINE), 2))
        p.drawLine(round(self.x(self.tick)), 0, round(self.x(self.tick)), height)
        self.paint_keys(p, row, height)

    def paint_limits(self, p, inst, row, width):
        """A red line above the highest note the instrument plays and below the lowest, where they are in sight."""
        p.setPen(QPen(QColor(OUT), 2))
        for shown, y, words in ((self.low <= inst.high < self.high, (self.high - inst.high) * row, "above"),
                                (self.low < inst.low <= self.high, (self.high - inst.low + 1) * row, "below")):
            if shown:
                p.drawLine(self.KEYS, round(y), width, round(y))
                box = QRectF(self.KEYS + 6, y - 16 if words == "above" else y + 2, width, 14)
                p.drawText(box, Qt.AlignLeft | (Qt.AlignBottom if words == "above" else Qt.AlignTop),
                           f"Notes {words} this line are too {'high' if words == 'above' else 'low'} "
                           f"for the {inst.name}")

    def paint_keys(self, p, row, height):
        """The keyboard: a white or black key for each row, with each C named, as C4 for the C in the
        middle of a piano (the game's o4c)."""
        p.fillRect(0, 0, self.KEYS, height, QColor("white"))
        font = p.font()
        font.setPixelSize(max(7, min(11, round(row * 1.6))))
        p.setFont(font)
        for pitch in range(self.low, self.high + 1):
            y = (self.high - pitch) * row
            if pitch % 12 in BLACK_KEYS:
                p.fillRect(QRectF(0, y, self.KEYS * 0.6, row), QColor("black"))
            elif pitch % 12 in (0, 5):  # the line between two white keys, under C and F
                p.setPen(QColor("#999"))
                p.drawLine(0, round(y + row), self.KEYS, round(y + row))
            if pitch % 12 == 0:
                p.setPen(QColor("#555"))
                p.drawText(QRectF(0, y + row - 14, self.KEYS - 3, 14), Qt.AlignRight | Qt.AlignBottom,
                           f"C{pitch // 12 - 1}")
        p.setPen(QColor("#999"))
        p.drawLine(self.KEYS - 1, 0, self.KEYS - 1, height)


def picture(svg, ratio):
    """A line of music as a picture. Qt keeps the ones shown last."""
    key, kept = f"{hash(svg)} {ratio}", QPixmap()
    if QPixmapCache.find(key, kept):
        return kept
    drawing = QSvgRenderer(QByteArray(svg))
    size = drawing.defaultSize()
    kept = QPixmap(round(size.width() * ratio), round(size.height() * ratio))
    kept.setDevicePixelRatio(ratio)
    kept.fill(QColor("white"))
    p = QPainter(kept)
    drawing.render(p, QRectF(0, 0, size.width(), size.height()))
    p.end()
    QPixmapCache.insert(key, kept)
    return kept


class Paper(QLabel):
    """The lines of music, one under another, or words while there are none. It paints only the lines in sight,
    so a long song shows as fast as a short one."""

    def __init__(self):
        super().__init__(alignment=Qt.AlignLeft | Qt.AlignTop, wordWrap=True, margin=12)
        self.setStyleSheet("background: white; color: black")  # paper, in a dark theme too
        self.lines, self.boxes = [], []

    def show_lines(self, lines, width):
        """lines are sheet.pages()'s; boxes has where each one is, inside the margin, up to its last bar's end."""
        tops, edges = [0, *accumulate(height for _, height, _ in lines)], 2 * self.margin()
        self.lines = lines
        self.boxes = [QRectF(0, top, right, height) for top, (_, height, right) in zip(tops, lines)]
        self.setText("")
        self.setMinimumSize(width + edges if lines else 0, tops[-1] + edges if lines else 0)
        self.adjustSize()  # now, so that the scroll bar reaches the end of the music
        self.update()

    def say(self, words):
        self.show_lines([], 0)
        self.setText(words)

    def paintEvent(self, event):
        super().paintEvent(event)
        p, margin = QPainter(self), self.margin()
        for (svg, height, _), box in zip(self.lines, self.boxes):
            if event.rect().intersects(QRect(0, round(box.top()) + margin, self.width(), height)):
                p.drawPixmap(margin, round(box.top()) + margin, picture(svg, self.devicePixelRatioF()))


class SheetMusic(QScrollArea):
    """The score as sheet music, drawn by verovio in a process of its own (a long song takes a few seconds).

    It draws only while shown, and only when the score or the view's width changed: set_score() any time. The
    old drawing stays in sight until the one for the new width is ready. The last drawings are kept (see
    drawing()), so one made before, or made ahead, shows at once. set_tick() moves the green line from note to
    note, and turns the page when the line goes out of sight. A click sends `clicked` with the tick there.
    """
    KEEP = 16  # drawings: up to 4 MB each for a long song
    drawn = Signal(object, object)  # what was asked for (see `shown`), and sheet.pages() or what went wrong
    ready = Signal()  # the music shows
    clicked = Signal(int)
    lock = threading.Lock()  # one score is drawn at a time

    def __init__(self):
        super().__init__()
        self.score, self.shown = None, (None, 0)  # shown: the score last drawn or being drawn, and the width
        self.text, self.kept = None, {}  # the score as sheet.kern() text, and drawings by (text, width)
        self.holding = None  # verovio taking up a kept drawing (see draw())
        self.tick, self.marks, self.rows, self.end = 0, [], [], 0  # marks and end: see sheet.pages()
        self.top = (0, 0)  # the tick kept at the top when it was drawn, and where the scroll bar was then
        self.page = Paper()
        self.line = QFrame(self.page)
        self.line.setStyleSheet(f"background: {LINE}")
        self.line.hide()
        self.setWidget(self.page)
        self.setWidgetResizable(True)
        self.setToolTip(SHEET_HELP)
        self.setMinimumHeight(160)
        QPixmapCache.setCacheLimit(max(QPixmapCache.cacheLimit(), 100_000))  # KB: a few screens of music
        self.drawn.connect(self.show_pages)
        self.resized = QTimer(self, singleShot=True, interval=200)  # draw once, not at every step of a drag
        self.resized.timeout.connect(self.draw)

    def set_score(self, score):
        self.score = score
        self.draw()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.score is self.shown[0] and (self.text, self.width_in()) in self.kept:
            self.draw()
        else:
            self.resized.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.draw()

    def width_in(self, window=None):
        """How wide to draw, now or in a window this wide: without a scroll bar, less the room for one, so it is
        the same whether or not one shows now. In steps of 20, so a window put back finds its drawing again."""
        wider = window - self.window().width() if window else 0
        room = self.maximumViewportSize().width() + wider - self.verticalScrollBar().sizeHint().width() - 30
        return max(400, room // 20 * 20)

    def drawing(self, text, width, ahead=False):
        """The drawing of this text, kept or made now. Not on the window's thread: it waits for it."""
        if (text, width) not in self.kept:
            made = sheet.elsewhere(sheet.pages, text, width, ahead=ahead)
            while len(self.kept) >= self.KEEP:
                self.kept.pop(next(iter(self.kept)), None)  # the oldest
            self.kept[text, width] = made
        return self.kept[text, width]

    def draw(self):
        width = self.width_in()
        score, drawn_width = self.shown
        if not self.isVisible() or (self.score is score and width == drawn_width):
            return
        asked = self.shown = (self.score, width)
        if self.score is not score:
            self.text = None
            try:
                self.text = sheet.kern(self.score) if self.score else None
            except Exception as e:  # shown in the view, in plain words
                self.marks = []
                self.line.hide()
                return self.show_pages(asked, e)
        text = self.text
        if self.holding is not None and self.score is not score:
            self.holding.cancel()  # if it has not begun, there is something newer to do
        if (text, width) in self.kept:
            self.show_pages(asked, self.kept[text, width])
            if self.score is score:  # another width of the same music, which verovio has already
                return
            try:  # verovio takes up what shows now, so a width not drawn yet comes sooner
                self.holding = sheet.process(False).submit(sheet.hold, text, width)
            except RuntimeError:  # its process was stopped: the next drawing starts it again
                pass
            return
        if self.score is not score:
            self.marks, self.top = [], (0, 0)
            self.line.hide()
            self.page.say("" if self.score is None else "Writing the sheet music…" if text else
                          "There are no notes to show.")
        if text is None:
            return

        def work():
            try:
                with self.lock:
                    if asked is self.shown:  # else another was asked for while this one waited, as when typing
                        self.drawn.emit(asked, self.drawing(text, width))
            except Exception as e:  # shown in the view, in plain words
                self.drawn.emit(asked, e)
        threading.Thread(target=work, daemon=True).start()

    def show_pages(self, asked, drawn):
        if asked is not self.shown:  # another score or width was asked for since
            return
        if isinstance(drawn, ImportError):
            return self.page.say("Sheet music can't be shown: a part of mabiscribe is missing. Install "
                                 f"mabiscribe again to repair it.\n\n({sheet.INSTALL})")
        if isinstance(drawn, Exception):
            return self.page.say("Something went wrong while writing the sheet music. Please tell us on "
                                 f"GitHub (Issues), and copy in this detail:\n{type(drawn).__name__}: {drawn}")
        bar = self.verticalScrollBar()
        follow = not self.marks or not self.line.visibleRegion().isEmpty()  # else the player scrolled away from it
        tick, left_at = self.top
        if self.marks and bar.value() != left_at:  # scrolled since; else the same tick, so resizing never drifts
            tick = self.tick_at(0, bar.value())
        lines, self.marks, self.end = drawn
        self.page.show_lines(lines, asked[1])
        self.rows = self.page.boxes
        if self.marks:
            row = self.marks[self.mark_at(tick)][2]
            bar.setValue(round(self.rows[row].top()) if row else 0)
        self.place_line(follow)
        self.top = (tick, bar.value())
        self.ready.emit()

    def set_tick(self, tick):
        if tick != self.tick:
            self.tick = tick
            self.place_line()

    def mark_at(self, tick):
        return max(0, bisect_right(self.marks, tick, key=lambda mark: mark[0]) - 1)

    def place_line(self, follow=True):
        """Put the green line where the music is: on each note as it starts, sliding on to the next one."""
        if not self.marks:
            return self.line.hide()
        i = self.mark_at(self.tick)
        start, x, row = self.marks[i]
        end, ahead, next_row = self.marks[i + 1] if i + 1 < len(self.marks) else (self.end, None, None)
        if next_row != row:
            ahead = self.rows[row].right()  # the last note on its line: on to the line's end
        x += (ahead - x) * min(1, max(0, (self.tick - start) / max(1, end - start)))
        margin = self.page.margin()  # the picture's place on the page, as it's at the top left
        box = self.rows[row].translated(margin, margin)
        self.line.setGeometry(round(x + margin) - 1, round(box.top()), 2, round(box.height()))
        self.line.show()
        bar = self.verticalScrollBar()
        if follow and (box.top() < bar.value() or box.bottom() > bar.value() + self.viewport().height()):
            bar.setValue(round(box.top()) - margin)  # turn the page: the line of music at the top

    def mousePressEvent(self, event):
        if self.marks:
            spot = self.page.mapFrom(self.viewport(), event.position().toPoint())
            margin = self.page.margin()
            self.clicked.emit(self.tick_at(spot.x() - margin, spot.y() - margin))

    def tick_at(self, x, y):
        """The tick at this spot of the picture: place_line() the other way round. A spot between two lines
        of music is on the lower one."""
        row = next((i for i, box in enumerate(self.rows) if y <= box.bottom()), len(self.rows) - 1)
        row = next((mark[2] for mark in self.marks if mark[2] >= row), self.marks[-1][2])  # one where notes start
        here = [i for i, mark in enumerate(self.marks) if mark[2] == row]
        i = max((i for i in here if self.marks[i][1] <= x), default=here[0])
        start, left, _ = self.marks[i]
        end, right, next_row = self.marks[i + 1] if i + 1 < len(self.marks) else (self.end, None, None)
        if next_row != row:
            right = self.rows[row].right()
        return round(start + (end - start) * min(1, max(0, (x - left) / max(1, right - left))))
