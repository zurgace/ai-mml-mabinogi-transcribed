"""Audio input. The end-to-end tests run only where the audio extra is installed (see README)."""
import importlib.util
import math
import struct
import wave

import pytest

from mabiscribe import convert
from mabiscribe.audio import audible, beat_clock
from mabiscribe.midi import Note
from test_mabiscribe import decode, parts

has_basic_pitch = importlib.util.find_spec("basic_pitch") is not None
needs_basic_pitch = pytest.mark.skipif(not has_basic_pitch, reason="needs the audio extra")
# Demucs downloads its model (80 MB) the first time
needs_demucs = pytest.mark.skipif(not (has_basic_pitch and importlib.util.find_spec("demucs")),
                                  reason="needs the audio and separate extras")
TWINKLE = [60, 60, 67, 67, 69, 69, 67, 65, 65, 64, 64, 62, 62, 60]  # quarter notes, the 7th and last held


def phrase(start=0):
    """(start beat, beats, pitch) for the first line of Twinkle Twinkle Little Star."""
    out, beat = [], start
    for i, p in enumerate(TWINKLE):
        beats = 2 if i in (6, 13) else 1
        out.append((beat, beats, p))
        beat += beats
    return out


def write_wav(path, notes, bpm, rate=22050):
    """A plucked tone with a few harmonics per note: (start beat, beats, MIDI pitch)."""
    spb = 60 / bpm
    buf = [0.0] * int((max(s + n for s, n, _ in notes) * spb + 0.5) * rate)
    for start, beats, pitch in notes:
        f, i0, length = 440 * 2 ** ((pitch - 69) / 12), int(start * spb * rate), int(beats * spb * rate)
        for i in range(length):
            t = i / rate
            fade = math.exp(-3 * t) * min(1, i / 200) * min(1, (length - i) / 400)
            buf[i0 + i] += fade * sum(math.sin(2 * math.pi * f * k * t) / k for k in (1, 2, 3))
    peak = max(map(abs, buf))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(x / peak * 30000)) for x in buf))
    return path


def test_beat_clock_makes_each_beat_a_quarter_note():
    tick, bpm = beat_clock([1.0, 1.5, 2.0, 2.6])  # the last beat comes late
    assert bpm == pytest.approx(60 * 3 / 1.6)
    assert [round(tick(t)) for t in (1.0, 1.25, 2.3, 2.6)] == [0, 48, 240, 288]
    assert tick(0.2) == pytest.approx(-0.8 / (1.6 / 3) * 96)  # outside the beats: the average beat
    assert tick(3.0) == pytest.approx(288 + 0.4 / (1.6 / 3) * 96)


def test_beat_clock_without_beats_runs_at_120_bpm():
    tick, bpm = beat_clock([])
    assert bpm == 120 and tick(1.0) == 192


def test_a_stem_counts_only_where_it_is_heard_in_the_mix():
    np = pytest.importorskip("numpy")
    mix = np.array([1.0, 1.0, 0.1, 0.0])
    stem = np.array([0.5, 0.01, 0.08, 1e-5])  # its part, bleed under a loud band, a quiet passage, silence
    events = [(t, t + 0.5, 60, 0.8, None) for t in range(4)]
    assert [e[0] for e in audible(events, stem, mix, frames_per_s=1)] == [0, 2]


def test_separate_takes_the_melody_from_the_vocals_when_they_sing(tmp_path, monkeypatch):
    high = [Note(b * 96, b * 96 + 48, 84, 2) for b in range(16)]  # the other stem plays above the singer

    def stems(sung):  # convert, with read_audio giving these sung (beat, pitch) quarter notes
        notes = [Note(b * 96, b * 96 + 96, p, 1) for b, p in sung] + high
        tracks = [{"index": i, "name": n, "notes": 0, "faint": 0} for i, n in enumerate(("vocals", "other", "bass"), 1)]
        monkeypatch.setattr("mabiscribe.read_audio", lambda path, separate: (notes, [(0, 100)], (4, 4), tracks))
        return convert(tmp_path / "song.wav", separate=True)

    r = stems(enumerate(TWINKLE))
    assert [p for _, _, p in decode(parts(r)[0])[0]] == TWINKLE
    assert r["changes"][0].endswith("Took the melody from the vocals.")
    r = stems([(0, 60)])  # a single note in 16 beats is bleed, not a singer
    assert {p for _, _, p in decode(parts(r)[0])[0]} == {84}


def test_the_melody_follows_the_instruments_where_the_singer_stops(tmp_path, monkeypatch):
    sung = [Note(b * 96, b * 96 + 96, 67, 1) for b in (*range(8), *range(16, 24))]  # bars 1-2 and 5-6
    solo = [Note(b * 96, b * 96 + 96, 72, 2) for b in range(8, 16)]  # bars 3-4
    tracks = [{"index": i, "name": n, "notes": 0, "faint": 0} for i, n in enumerate(("vocals", "other", "bass"), 1)]
    monkeypatch.setattr("mabiscribe.read_audio", lambda path, separate: (sung + solo, [(0, 100)], (4, 4), tracks))
    r = convert(tmp_path / "song.wav", separate=True)
    assert [p for _, _, p in decode(parts(r)[0])[0]] == [67] * 8 + [72] * 8 + [67] * 8
    assert "No singing in bars 3-4 (0:04-0:09), so the melody follows the instruments there." in r["changes"]


@pytest.mark.skipif(has_basic_pitch, reason="the audio extra is installed")
def test_audio_without_the_extra_says_how_to_install_it(tmp_path):
    with pytest.raises(ImportError, match="--no-deps basic-pitch"):
        convert(write_wav(tmp_path / "a.wav", [(0, 1, 60)], 120))


@needs_basic_pitch
def test_a_recorded_melody_comes_back_note_for_note(tmp_path):
    r = convert(write_wav(tmp_path / "twinkle.wav", phrase(), 100))
    melody = decode(parts(r)[0])[0]
    assert [p for _, _, p in melody] == TWINKLE
    assert [e - s for s, e, _ in melody] == [96 * (2 if i in (6, 13) else 1) for i in range(14)]
    assert abs(r["tempo_bpm"] - 100) <= 2 and r["changes"][0].startswith("Transcribed 14 notes")
    assert r["tracks"] == [{"index": 1, "name": "audio", "notes": 14, "faint": 0}]


@needs_basic_pitch
def test_overtones_stay_out_of_the_melody(tmp_path):
    chords = [(b, 2, p) for b in range(0, 16, 2) for p in (52, 55)]  # held thirds under the tune
    r = convert(write_wav(tmp_path / "full.wav", phrase() + chords, 100))
    assert [p for _, _, p in decode(parts(r)[0])[0]] == TWINKLE


@needs_basic_pitch
def test_chords_mode_takes_the_bass_from_a_recording(tmp_path):
    bass = [(b, 4, p) for b, p in zip(range(0, 16, 4), (48, 53, 48, 55))]
    r = convert(write_wav(tmp_path / "duo.wav", phrase() + bass, 100), mode="chords")
    melody, _, low = (decode(t)[0] for t in parts(r))
    assert [p for _, _, p in melody] == TWINKLE
    # Basic Pitch re-strikes a held note when another voice strikes its octave, so compare the line
    line = [p for i, (_, _, p) in enumerate(low) if i == 0 or p != low[i - 1][2]]
    assert line == [48, 53, 48, 55]


@needs_demucs
def test_separate_finds_no_singer_in_an_instrumental(tmp_path):
    chords = [(b, 2, p) for b in range(0, 16, 2) for p in (52, 55)]
    r = convert(write_wav(tmp_path / "full.wav", phrase() + chords, 100), separate=True)
    assert [p for _, _, p in decode(parts(r)[0])[0]] == TWINKLE
    assert r["tracks"][0]["name"] == "vocals" and r["tracks"][0]["notes"] == 0
    assert r["changes"][0].startswith("Split the stems with Demucs")
