"""Hearing a score: MIDI export, and FluidSynth playback where it is installed (docs/editor-spec.md, section 8)."""
import array
import sys
import wave
from dataclasses import replace

import mido
import pytest

import mabiscribe.play as play
from mabiscribe.cli import main
from mabiscribe.midi import Note, read_midi
from mabiscribe.read import read_mml
from mabiscribe.score import Score, save_score

try:
    import fluidsynth  # noqa: F401  (pyfluidsynth raises ImportError when the FluidSynth library is missing)
    HAS_FLUIDSYNTH = play.default_sounds() is not None
except ImportError:
    HAS_FLUIDSYNTH = False
needs_fluidsynth = pytest.mark.skipif(not HAS_FLUIDSYNTH,
                                      reason="needs pyfluidsynth, the FluidSynth library and a General MIDI SoundFont")


def score(mml="MML@t150l8cv15dv0e&t90el4v4f,o3c2.,;", beat=(3, 4)):
    read = read_mml(mml)
    return Score(title="test", beat=beat, tempos=read.tempos, parts=read.parts[:3])


def peak(path):
    with wave.open(str(path)) as w:
        return max(map(abs, array.array("h", w.readframes(w.getnframes()))))


def test_midi_keeps_notes_tempos_and_beat(tmp_path):
    s = score()
    play.export(s, tmp_path / "s.mid")
    notes, tempos, beat, tracks = read_midi(tmp_path / "s.mid")
    heard = [(n.start, n.end, n.pitch, part) for part, p in enumerate(s.parts, 1) for n in p if n.volume]
    assert sorted((n.start, n.end, n.pitch, n.track) for n in notes) == sorted(heard)
    assert [(t, round(b)) for t, b in tempos] == s.tempos == [(0, 150), (144, 90)]
    assert beat == (3, 4)
    assert [t["name"] for t in tracks] == ["melody", "chord 1"]


def test_midi_channels_and_volumes():
    mid = play.to_midi(score())
    melody = [m for m in mid.tracks[1] if m.type == "note_on"]
    assert [m.velocity for m in melody] == [68, 127, 34]  # v8, v15, v4; the v0 note is silent
    assert {m.channel for m in mid.tracks[2] if not m.is_meta} == {1}


def test_more_parts_than_the_game_has_each_get_a_channel():
    mid = play.to_midi(Score(parts=[[Note(0, 96, 60 + i)] for i in range(12)]))  # the window's Full music
    assert [{m.channel for m in t if not m.is_meta} for t in mid.tracks[1:]] == [{c} for c in (*range(9), 10, 11, 12)]
    assert mid.tracks[4][0].name == "other notes"
    six = play.to_midi(Score(parts=[[Note(0, 96, 60 + i)] for i in range(6)]))
    assert [t[0].name for t in six.tracks[1:]] == ["melody", "chord 1", "chord 2", "extra 1", "extra 2", "extra 3"]


def test_repeated_note_ends_before_it_starts_again():
    msgs = [m for m in play.to_midi(score("MML@cc,,;")).tracks[1] if m.type.startswith("note")]
    assert [(m.type, m.time) for m in msgs] == [("note_on", 0), ("note_off", 96), ("note_on", 0), ("note_off", 96)]


def test_export_refuses_other_types(tmp_path):
    with pytest.raises(ValueError, match="mid or .wav"):
        play.export(score(), tmp_path / "s.mp3")


def test_without_pyfluidsynth_says_how_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "fluidsynth", None)
    with pytest.raises(ImportError, match="pacman -S fluidsynth soundfont-fluid"):
        play.play(score())


@needs_fluidsynth
def test_wav_has_sound(tmp_path):
    play.export(score(), tmp_path / "s.wav")
    assert peak(tmp_path / "s.wav") > 1000


@needs_fluidsynth
def test_play_through_a_sound_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(play, "DRIVERS", ("file",))  # FluidSynth's file output stands in for speakers
    play.play(score("MML@t255l16cdef,,;"))
    assert peak(tmp_path / "fluidsynth.wav") > 1000


@needs_fluidsynth
def test_a_bank_fluidsynth_cannot_read(tmp_path):
    (tmp_path / "bad.sf2").write_bytes(b"RIFF nonsense")
    with pytest.raises(ValueError, match="could not read the sound bank"):
        play.export(score(), tmp_path / "s.wav", tmp_path / "bad.sf2")


def test_cli_export_and_errors(tmp_path, capsys):
    save_score(score(), tmp_path / "s.mmi")
    assert main(["export", str(tmp_path / "s.mmi")]) == 0
    assert mido.MidiFile(tmp_path / "s.mid").tracks[0].name == "test"
    assert main(["play", str(tmp_path / "s.mmi"), "--sounds", str(tmp_path / "none.sf2")]) == 1
    assert main(["export", str(tmp_path / "s.mid")]) == 1
    err = capsys.readouterr().err
    assert "there is no sound bank at" in err and "must be a .mmi or .mne file" in err


def test_tick_at_reverses_seconds():
    tempos = [(0, 150), (144, 90), (480, 200)]
    assert play.seconds_at(144, tempos) == 0.6 and play.seconds_at(48, tempos) == 0.2
    for tick in (0, 50, 144, 300, 480, 1000):
        assert play.tick_at(play.seconds_at(tick, tempos), tempos) == tick
    assert play.tick_at(1.0, []) == 192  # 120 beats a minute when the score sets none


def test_from_tick_keeps_the_rest_of_the_score():
    s = score()  # t150 l8 c d, then e held across a change to t90, then l4 f; chord 1 holds c for 3 beats
    rest = play.from_tick(s, 60)  # a quarter of the way through d
    assert rest.tempos == [(0, 150), (84, 90)] and rest.beat == s.beat
    assert [(n.start, n.end, n.pitch) for n in rest.parts[0]] == [(0, 36, 62), (36, 132, 64), (132, 228, 65)]
    assert [(n.start, n.end) for n in rest.parts[1]] == [(0, 228)]
    assert play.from_tick(s, 0) == s
    assert play.from_tick(s, 10_000).parts == [[], [], []]


@needs_fluidsynth
def test_player_plays_pauses_and_goes_on_from_the_same_spot(tmp_path, monkeypatch):
    import time
    monkeypatch.chdir(tmp_path)
    player = play.Player(drivers=("file",))  # FluidSynth's file output stands in for speakers
    try:
        s = score("MML@t120l4cdefgab>c,,;")  # 8 beats: 4 seconds
        player.load(s)
        assert not player.playing and player.tick == 0 and player.length == 4.0 and player.bar_ticks == 288
        player.play()
        time.sleep(0.6)
        assert player.playing
        player.pause()
        here = player.tick
        assert 90 < here < 200 and not player.playing  # about 0.6 s in: a little more than a beat
        time.sleep(0.3)
        assert player.tick == here and round(player.time, 2) == round(here / 192, 2) and player.bar == 1
        player.play()
        time.sleep(0.3)
        assert player.tick > here
        player.stop()
        assert player.tick == 0 and not player.playing
        player.seek(700)  # near the end: the song ends by itself and goes back to the start
        player.play()
        time.sleep(0.6)
        assert not player.playing and player.tick == 0
        player.load(score())  # a new score stops the music and starts from its beginning
        assert player.score.tempos == [(0, 150), (144, 90)] and player.tick == 0
    finally:
        player.close()
    assert peak(tmp_path / "fluidsynth.wav") > 1000


@needs_fluidsynth
def test_player_plays_one_part_alone(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    played = []
    to_midi = play.to_midi
    monkeypatch.setattr(play, "to_midi", lambda s, game=False: played.append(s) or to_midi(s, game))
    player = play.Player(drivers=("file",))
    try:
        s = score("MML@t60l1cdef,l1o3cdef,l1o2cdef;")  # 16 seconds
        player.play_alone(1)
        player.load(s)  # it lasts through load()
        player.play()
        assert played[-1].parts[0] == played[-1].parts[2] == [] and len(played[-1].parts[1]) == 4
        assert player.end == 4 * 384 and s.parts[0]  # the score itself keeps every part
        player.pause()
        player.seek(500)
        player.play()
        player.play_alone(None)  # every part again, going on from the same spot
        assert player.playing and all(played[-1].parts) and 500 <= player.tick < 600
        assert len(played[-1].parts[0]) == 3  # from the second note on
        player.play_alone(None)  # no change: the music isn't started again
        assert len(played) == 3
    finally:
        player.close()


@needs_fluidsynth
def test_seeking_again_and_again_while_playing_does_not_crash(tmp_path, monkeypatch):
    import random
    import time
    monkeypatch.chdir(tmp_path)
    player = play.Player(drivers=("file",))
    try:
        player.load(score("MML@t60l1cdef,l1o3cdef,l1o2cdef;"))
        player.play()
        random.seed(1)
        for _ in range(300):  # each seek deletes FluidSynth's player and starts another: this crashed every time
            player.seek(random.randint(0, 1500))
            time.sleep(random.random() * 0.005)
        assert player.playing
    finally:
        player.close()


def test_player_without_pyfluidsynth_says_how_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "fluidsynth", None)
    with pytest.raises(ImportError, match="apt install libfluidsynth3 fluid-soundfont-gm"):
        play.Player()


def test_a_score_changed_by_hand_pauses_and_keeps_the_spot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    player = play.Player(drivers=("file",))
    try:
        player.load(score("MML@t120l4cdef,,;"))
        player.seek(100)
        player.play()
        typed = score("MML@t120l4cdefgab,,;")
        player.change(typed)
        here = player.tick
        assert not player.playing and player.score is typed and player.end == 96 * 7 and 100 <= here < 150
        player.change(replace(typed, program=22))  # another instrument, so its sounds are looked up again
        assert player.score.program == 22 and player.tick == here
        player.play()
        assert player.playing
    finally:
        player.close()
