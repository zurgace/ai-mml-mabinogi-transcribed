"""Hearing a score: MIDI export, and FluidSynth playback where it is installed (docs/editor-spec.md, section 8)."""
import array
import sys
import wave

import mido
import pytest

import mabiscribe.play as play
from mabiscribe.cli import main
from mabiscribe.midi import read_midi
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
