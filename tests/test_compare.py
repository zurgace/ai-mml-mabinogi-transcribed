"""Compare by ear: where the score's spot is in the song, playing the song, and keeping versions."""
import os
import time

import mido
import pytest

from mabiscribe import compare, convert
from mabiscribe.audio import beat_clock
from mabiscribe.midi import TPQN
from test_mabiscribe import write_midi
from test_play import needs_fluidsynth


def test_beat_seconds_reverses_beat_clock():
    beats = [1.0, 1.5, 2.5, 2.8]  # uneven: the music slows down, then speeds up
    tick, _ = beat_clock(beats)
    back = compare.beat_seconds(beats)
    for t in (0.2, 1.0, 1.2, 1.5, 2.0, 2.79, 2.8, 4.0):  # before the first beat and after the last too
        assert back(tick(t)) == pytest.approx(t)
    assert compare.beat_seconds([])(TPQN) == 0.5  # no beats found: 120 beats a minute


def test_a_recording_maps_through_its_beats_not_the_average_tempo():
    # The recording was cut at 30 s (From), and its notes moved back a beat to start on one.
    timing = {"beats": [1.0, 1.5, 2.5, 3.0], "shift": TPQN, "start": 30.0}
    points = compare.song_times("song.mp3", timing, 0, 2 * TPQN, TPQN)
    assert points == [[0, 31.5], [TPQN, 32.5], [2 * TPQN, 33.0]]  # beats of 1 s, then 0.5 s
    assert compare.song_second(points, TPQN // 2) == 32.0
    assert compare.score_tick(points, 32.75) == 3 * TPQN // 2
    assert compare.song_second(points, 3 * TPQN) == 33.5  # after the end, at the last bar's pace
    assert compare.score_tick(points, 10.0) == 0  # before the score starts
    # Empty bars dropped at the start push the score later into the song.
    assert compare.song_times("song.mp3", timing, TPQN, TPQN, TPQN)[0] == [0, 32.5]


def test_a_midi_file_maps_through_its_own_tempos(tmp_path):
    # 30 beats a minute, which the score raises to 32, then 200 from beat 10. The tune starts at beat 8:
    # two empty bars, which the score drops.
    song = write_midi(tmp_path / "song.mid", [(8, 1, 60), (9, 1, 62), (10, 2, 64), (12, 4, 65)],
                      tempos=((0, 30), (10, 200)))
    report = convert(song)
    assert report["song_times"] == [[0, 16.0], [384, 20.6], [768, 21.8]]
    assert report["duration_s"] != 21.8 - 16.0  # the score's own time differs: its tempo is 32, not 30
    with mido.MidiFile(song) as mid:
        assert mid.length == pytest.approx(21.8)


def test_from_second_starts_the_file_at_the_spot():
    events = [(0.0, mido.Message("program_change", channel=1, program=40)),
              (0.0, mido.Message("control_change", channel=1, control=7, value=50)),
              (0.5, mido.Message("control_change", channel=1, control=7, value=90)),
              (0.0, mido.Message("note_on", channel=1, note=60, velocity=80)),
              (1.0, mido.Message("note_off", channel=1, note=60)),
              (1.0, mido.Message("note_on", channel=1, note=62, velocity=70)),
              (3.0, mido.Message("note_off", channel=1, note=62)),
              (3.25, mido.Message("note_on", channel=1, note=64, velocity=60))]
    mid = compare.from_second(events, 2.0)
    msgs = list(mid.tracks[0])
    assert [(m.type, m.time) for m in msgs] == [("program_change", 0), ("control_change", 0), ("note_on", 0),
                                                ("note_off", 1000), ("note_on", 250)]
    assert msgs[1].value == 90 and msgs[2].note == 62  # the last volume set, and the note still held
    assert mid.ticks_per_beat == 500  # with the default tempo, a tick is a millisecond


@needs_fluidsynth
def test_a_midi_song_plays_pauses_and_seeks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60), (1, 1, 62), (2, 1, 64), (3, 1, 65)], [(0, 4, 48)])
    player = compare.MidiSong(song, drivers=("file",))  # FluidSynth's file output stands in for speakers
    try:
        assert player.length == pytest.approx(2.0) and not player.playing and player.time == 0
        player.seek(1.0)
        player.play()
        time.sleep(0.3)
        player.pause()
        assert 1.2 < player.time < 1.6 and not player.playing
        player.seek(1.9)
        player.play()
        time.sleep(0.3)
        assert not player.playing and player.time == 0  # it reached the end, and went back to the start
    finally:
        player.close()
    assert os.path.getsize(tmp_path / "fluidsynth.wav") > 1000


def test_a_recording_seeks_once_it_has_loaded(tmp_path):
    pytest.importorskip("PySide6.QtMultimedia", reason="needs the gui extra")
    from test_audio import write_wav
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    song = compare.song_player(write_wav(tmp_path / "song.wav", [(0, 6, 69)], 120))
    assert isinstance(song, compare.RecordingSong)
    try:
        song.seek(1.5)  # asked before the file has loaded: Qt alone would forget it
        assert song.time == 1.5
        deadline = time.monotonic() + 10
        while song.length == 0 and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()
        assert song.length == pytest.approx(3.5, abs=0.1) and song.time == 1.5 and song.error is None
        song.stop()
        assert song.time == 0 and not song.playing
    finally:
        song.close()


def test_versions_keep_the_last_few_and_save_the_one_picked(tmp_path):
    versions = compare.Versions(tmp_path / "kept")
    song = tmp_path / "song.mmi"

    def run(text, scrolls=0):
        """A run that saved song.mmi, and song-1.mmi and on when it split the song into scrolls."""
        song.write_text(text)
        paths = [tmp_path / f"song-{i}.mmi" for i in range(1, scrolls + 1)]
        for p in paths:
            p.write_text(f"{text} {p.stem}")
        report = {"output_path": str(song), "mml": text,
                  "scrolls": [{"path": str(p)} for p in paths] or [{"path": str(song)}]}
        return versions.add(compare.describe("Main tune only", "Lute"), report, None, [text])

    first = run("one", scrolls=2)
    for n in range(2, 8):
        run(str(n))
    assert [v.number for v in versions.items] == [3, 4, 5, 6, 7] and versions.picked.number == 7
    assert sorted(p.name for p in (tmp_path / "kept").iterdir()) == ["3", "4", "5", "6", "7"]
    assert first.title == "1. Main tune only, Lute"

    versions.items.insert(0, first)  # as if it were still kept (its copies are gone, so make them again)
    for kept, saved in first.files:
        kept.parent.mkdir(exist_ok=True)
        kept.write_text("one" if saved == song else f"one {saved.stem}")
    versions.pick(first)
    assert song.read_text() == "one" and (tmp_path / "song-2.mmi").read_text() == "one song-2"
    versions.pick(versions.items[2])
    assert song.read_text() == "4" and (tmp_path / "song-1.mmi").read_text() == "one song-1"  # others' stay
    versions.clear()
    assert versions.items == [] and list((tmp_path / "kept").iterdir()) == []


def test_a_version_says_how_it_was_made_in_plain_words():
    assert compare.describe("Mabi parts", "Lute", True, 30, 75) == \
        "Mabi parts, Lute, follows the singer, from 0:30 to 1:15"
    assert compare.describe("Main tune only", "Piano", end=60) == "Main tune only, Piano, from 0:00 to 1:00"
    assert compare.describe("Main tune only", "Piano", start=5) == "Main tune only, Piano, from 0:05 to the end"
