"""Compare by ear: hear the song the player opened at the same spot as the score, and keep the last few
versions of a score to play one after another.

Nothing here draws the window. gui.py puts these behind its buttons; RecordingSong is the only part
that needs Qt, and imports it when it is made.
"""
import shutil
import tempfile
import time
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import mido

from .audio import EXTENSIONS, clock
from .midi import TPQN

KEEP = 5  # versions kept; the oldest goes first


# ---- Where the score's spot is in the song ---------------------------------------------------------

def song_times(path, timing, skipped, end, bar):
    """[score tick, seconds into the file at `path`] at each of the score's bar lines and at its end.

    Between two of them, time runs evenly (see song_second). timing is what read_audio() filled for
    a recording, or {} for a MIDI file. skipped: the ticks arrange() dropped at the start, as whole
    empty bars.

    A recording's every beat became a quarter note, so its time is mapped through the beats librosa
    found, not through the average tempo, and the start the player typed is added back. A MIDI file's
    time is mapped through its own tempo changes, not the score's, which are rounded and kept within
    the game's 32 to 255.
    """
    if Path(path).suffix.lower() in EXTENSIONS:
        at = beat_seconds(timing.get("beats", []))
        shift, start = timing.get("shift", 0), timing.get("start", 0)
        def when(tick):
            return start + at(tick + skipped + shift)
    else:
        at = midi_seconds(path, Path(path).stat().st_mtime_ns)
        def when(tick):
            return at(tick + skipped)
    ticks = list(range(0, end, bar)) + [end] if end else [0]
    return [[t, round(float(max(when(t), 0.0)), 3)] for t in ticks]


def beat_seconds(beats):
    """The reverse of audio.beat_clock(): from ticks (a beat being a quarter note) to seconds."""
    period = (beats[-1] - beats[0]) / (len(beats) - 1) if len(beats) > 1 else 0.5
    beats = beats or [0.0]

    def seconds(tick):
        b = tick / TPQN
        if b < 0:
            return beats[0] + b * period
        if b >= len(beats) - 1:
            return beats[-1] + (b - len(beats) + 1) * period
        i = int(b)
        return beats[i] + (b - i) * (beats[i + 1] - beats[i])
    return seconds


@lru_cache(maxsize=4)  # each way to arrange the song asks again
def midi_seconds(path, changed):
    """A function from ticks (TPQN to a quarter note) to seconds into the MIDI file, by its own tempos.
    changed: when the file last changed, so that a changed file is read again."""
    mid = mido.MidiFile(path)
    scale = TPQN / mid.ticks_per_beat
    changes = []
    for track in mid.tracks:
        now = 0
        for msg in track:
            now += msg.time
            if msg.type == "set_tempo":
                changes.append((now * scale, msg.tempo))
    marks, total, last, tempo = [(0.0, 0.0, 500000)], 0.0, 0.0, 500000  # 120 beats a minute until set
    for tick, new in sorted(changes, key=lambda c: c[0]):
        total += (tick - last) / TPQN * tempo / 1e6
        last, tempo = tick, new
        marks.append((tick, total, tempo))
    ticks = [m[0] for m in marks]

    def seconds(tick):
        here, secs, rate = marks[max(bisect_right(ticks, tick) - 1, 0)]
        return secs + (tick - here) / TPQN * rate / 1e6
    return seconds


def song_second(points, tick):
    """Seconds into the song at this tick of the score (points from song_times)."""
    return _between(points, tick, 0, 1)


def score_tick(points, secs):
    """The tick of the score at this many seconds into the song: the reverse of song_second, never below 0."""
    return max(0, round(_between(points, secs, 1, 0)))


def _between(points, x, a, b):
    """Straight lines between the points, read from column a to column b, and carried on past either end."""
    if len(points) < 2:  # nothing to measure by: 120 beats a minute, half a second to a beat
        p, rate = (points[0] if points else (0, 0.0)), 0.5 / TPQN
        return p[1] + (x - p[0]) * rate if a == 0 else p[0] + (x - p[1]) / rate
    xs = [p[a] for p in points]
    i = min(max(bisect_right(xs, x) - 1, 0), len(points) - 2)
    (x0, y0), (x1, y1) = (points[i][a], points[i][b]), (points[i + 1][a], points[i + 1][b])
    return y0 if x1 == x0 else y0 + (x - x0) * (y1 - y0) / (x1 - x0)


# ---- Playing the song the player opened ------------------------------------------------------------

def song_player(path, on_error=None):
    """Something that plays the song at `path` from any second: the file's own sound for a recording or
    video, or every track of a MIDI file. All have play(), pause(), stop(), seek(seconds), close(), and
    `time`, `length` and `playing`. on_error: see RecordingSong."""
    if Path(path).suffix.lower() in EXTENSIONS:
        return RecordingSong(path, on_error)
    return MidiSong(path)


class MidiSong:
    """Plays a MIDI file with all its tracks, through FluidSynth and General MIDI sounds.

    As play.Player does, a pause forgets FluidSynth's player, and Play starts a new one on the rest of
    the file, written from the spot.
    """

    def __init__(self, path, drivers=None):
        from . import play
        self._play = play
        self.events, now = [], 0.0  # (seconds, message) for the whole file, every track together
        for msg in mido.MidiFile(path):  # mido gives the time since the last message, in seconds
            now += msg.time
            if not msg.is_meta:
                self.events.append((now, msg))
        self.length = now
        # The file's own General MIDI instruments, so never the game's sounds, which number them otherwise.
        self._fluidsynth, self.synth = play.open_output(play.default_sounds(), drivers)
        self._folder = tempfile.TemporaryDirectory()
        self._player, self._at, self._from = None, 0.0, 0.0

    @property
    def playing(self):
        if self._player is not None and self._now() >= self.length:
            self.stop()
        return self._player is not None

    @property
    def time(self):
        return min(self._now(), self.length)

    def play(self):
        if self._player is not None:
            return
        if self._at >= self.length:
            self._at = 0.0
        path = Path(self._folder.name, "rest.mid")
        from_second(self.events, self._at).save(path)
        self._player = self._play.start_player(self._fluidsynth, self.synth, path)
        self._from = time.monotonic()

    def pause(self):
        if self._player is not None:
            self._at = self._now()
            self._halt()

    def stop(self):
        self._halt()
        self._at = 0.0

    def seek(self, secs):
        playing = self._player is not None
        self._halt()
        self._at = max(0.0, min(float(secs), self.length))
        if playing:
            self.play()

    def close(self):
        self.stop()
        if self.synth is not None:
            self.synth.delete()
            self.synth = None
            self._folder.cleanup()

    def _now(self):
        return self._at + (time.monotonic() - self._from if self._player is not None else 0.0)

    def _halt(self):
        if self._player is not None:
            self._play.halt_player(self._fluidsynth, self.synth, self._player)
            self._player = None


def from_second(events, at):
    """A MIDI file of `events` ((seconds, message), every track together) from `at` seconds on, as one
    track timed in milliseconds.

    The instruments, controls and bends set before the spot come first, and notes already sounding
    there start again at once.
    """
    mid = mido.MidiFile(ticks_per_beat=500)  # at the default 120 beats a minute, a tick is 1 ms
    track = mido.MidiTrack()
    mid.tracks.append(track)
    setup, held, last, begun = {}, {}, 0, False
    for t, msg in events:
        if t < at:
            key = (msg.type, getattr(msg, "channel", None), getattr(msg, "note", None))
            if msg.type in ("note_on", "note_off"):
                if msg.type == "note_on" and msg.velocity:
                    held[key[1:]] = msg
                else:
                    held.pop(key[1:], None)
            elif msg.type == "control_change":
                setup[(msg.type, msg.channel, msg.control)] = msg
            elif msg.type in ("program_change", "pitchwheel"):
                setup[key[:2]] = msg
            elif msg.type == "sysex":
                setup[(msg.type, len(setup))] = msg
            continue
        if not begun:
            track.extend(m.copy(time=0) for m in [*setup.values(), *held.values()])
            begun = True
        tick = round((t - at) * 1000)
        track.append(msg.copy(time=tick - last))
        last = tick
    if not begun:
        track.extend(m.copy(time=0) for m in setup.values())
    return mid


class RecordingSong:
    """Plays a recording or video's own sound with QtMultimedia, which reads every kind mabiscribe opens.

    on_error is called with what went wrong, in Qt's words, if the file can't be played.
    """

    def __init__(self, path, on_error=None):
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self._media = QMediaPlayer
        self._player, self._output = QMediaPlayer(), QAudioOutput()
        self._player.setAudioOutput(self._output)
        self._pending = None  # a spot asked for before the file was loaded, which Qt would forget
        self.error = None
        self.on_error = on_error
        self._player.mediaStatusChanged.connect(self._loaded)
        self._player.errorOccurred.connect(self._failed)
        self._player.setSource(QUrl.fromLocalFile(str(Path(path).resolve())))

    @property
    def playing(self):
        return self._player.playbackState() == self._media.PlayingState

    @property
    def time(self):
        return (self._pending if self._pending is not None else self._player.position()) / 1000

    @property
    def length(self):
        return self._player.duration() / 1000

    def play(self):
        self._player.play()

    def pause(self):
        self._player.pause()

    def stop(self):
        self._player.pause()  # Qt's own stop forgets the spot the next seek asks for
        self.seek(0)

    def seek(self, secs):
        ms = max(0, round(secs * 1000))
        if self._player.mediaStatus() in (self._media.NoMedia, self._media.LoadingMedia):
            self._pending = ms
        else:
            self._player.setPosition(ms)

    def close(self):
        self._player.stop()
        self._player.setSource(type(self._player.source())())

    def _loaded(self, status):
        if self._pending is not None and status not in (self._media.NoMedia, self._media.LoadingMedia):
            self._player.setPosition(self._pending)
            self._pending = None

    def _failed(self, error, said):
        self.error = said or str(error)
        if self.on_error:
            self.on_error(self.error)


# ---- The last few versions -------------------------------------------------------------------------

@dataclass
class Version:
    """One run's score: what the window shows, plays and copies when the player picks it."""
    number: int
    label: str  # how it was made, in plain words
    report: dict  # convert()'s report
    score: object  # the whole score, as Play plays it
    lines: list  # the report's lines, as the window shows them
    files: list = field(default_factory=list)  # [(kept copy, where it is saved)]
    # What passage edits change it with (see gui.py): the song's notes (a Song), the arranging choices and
    # the edits in force; and for a version an edit made, the version it was changed from.
    song: object = None
    arranging: dict = None
    edits: list = field(default_factory=list)
    base: object = None

    @property
    def title(self):
        return f"{self.number}. {self.label}"


class Versions:
    """The last KEEP versions of one song's score, each with a copy of its files, so that picking one
    saves it again where its run saved it (song.mmi, and song-1.mmi and on for scrolls)."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.items, self.made, self.picked = [], 0, None

    def clear(self):
        self.items, self.picked = [], None
        for kept in self.folder.glob("*"):
            shutil.rmtree(kept, ignore_errors=True)

    def add(self, label, report, score, lines):
        """Keep a new version, and pick it. Its files must be the ones just saved."""
        self.made += 1
        version = Version(self.made, label, report, score, list(lines))
        self._copy(version)
        self.items.append(version)
        while len(self.items) > KEEP:
            self.drop(self.items[0])
        self.picked = version
        return version

    def update(self, version, report, score, lines):
        """Change a version in place, to the files just saved, and pick it: a passage edit changed it."""
        version.report, version.score, version.lines = report, score, list(lines)
        self._copy(version)
        self.picked = version

    def drop(self, version):
        """Forget a version, and its copies."""
        self.items.remove(version)
        shutil.rmtree(self.folder / str(version.number), ignore_errors=True)

    def _copy(self, version):
        """Copy the files the version's report saved into its own folder, to save them again when picked."""
        home = self.folder / str(version.number)
        shutil.rmtree(home, ignore_errors=True)
        home.mkdir(parents=True)
        version.files = []
        for i, saved in enumerate(saved_files(version.report)):
            kept = home / f"{i}{saved.suffix}"
            shutil.copyfile(saved, kept)
            version.files.append((kept, saved))

    def pick(self, version):
        """Save this version's files again where its run saved them. Other versions' files stay, such as a
        song-3.mmi only another version has: deleting them is not worth the risk (decided 2026-12-10)."""
        for kept, saved in version.files:
            shutil.copyfile(kept, saved)
        self.picked = version


def saved_files(report):
    """The files a run saved: the whole score, and each scroll's own file when it was split."""
    paths = [report["output_path"], *(s["path"] for s in report["scrolls"])]
    return [Path(p) for p in dict.fromkeys(paths)]


EDITED = ", changed by hand"  # ends the name of a version changed with the passage buttons


def describe(way, instrument, separate=False, start=None, end=None):
    """How a version was made, in plain words, such as "Mabi parts, Lute, from 0:30 to 1:15"; way is the
    choice in the window's first list."""
    words = [way, instrument]
    if separate:
        words.append("follows the singer")
    if start is not None or end is not None:
        words.append(f"from {clock(start or 0)} to {'the end' if end is None else clock(end)}")
    return ", ".join(w for w in words if w)
