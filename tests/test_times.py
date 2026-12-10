"""The part of a recording or video to use: the times the player types, and cutting the sound."""
import os
import shutil

import pytest

from mabiscribe import audio
from mabiscribe.audio import parse_time


@pytest.mark.parametrize("text, s", [("1:30", 90), ("0:45", 45), ("90", 90), ("1:02:03", 3723),
                                     (" 2:05.5 ", 125.5), ("", None)])
def test_times_as_the_player_types_them(text, s):
    assert parse_time(text) == s


@pytest.mark.parametrize("text", ["1m30", "abc", "1:2:3:4", "-5", "1:300"])
def test_a_time_it_cannot_read_says_how_to_write_one(text):
    with pytest.raises(ValueError, match="such as 1:30"):
        parse_time(text)


def write_tone(path, secs, rate=8000):
    import numpy
    import soundfile
    t = numpy.arange(int(secs * rate)) / rate
    soundfile.write(str(path), 0.3 * numpy.sin(2 * numpy.pi * 440 * t), rate)


def test_only_the_chosen_part_of_a_recording_is_kept(tmp_path):
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("numpy")
    song = tmp_path / "song.wav"
    write_tone(song, 10)
    out = audio.readable(song, tmp_path, 2, 5.5)
    assert out != song and soundfile.info(str(out)).duration == pytest.approx(3.5, abs=0.01)
    assert soundfile.info(str(audio.readable(song, tmp_path, 7, None))).duration == pytest.approx(3, abs=0.01)
    assert audio.readable(song, tmp_path) == song  # the whole song needs no copy
    with pytest.raises(ValueError, match="only 0:10 long, so it can't start at 0:12"):
        audio.readable(song, tmp_path, 12, None)
    with pytest.raises(ValueError, match="must come after the start"):
        audio.readable(song, tmp_path, 5, 4)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_ffmpeg_cuts_the_formats_it_converts(tmp_path):
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("numpy")
    write_tone(tmp_path / "tone.wav", 10)
    song = tmp_path / "song.opus"
    os.system(f"ffmpeg -loglevel error -y -i {tmp_path / 'tone.wav'} {song}")
    out = audio.readable(song, tmp_path, 2, 5.5)
    assert soundfile.info(str(out)).duration == pytest.approx(3.5, abs=0.05)
    with pytest.raises(ValueError, match="can't start at 0:12"):
        audio.readable(song, tmp_path, 12, None)


def test_times_are_for_recordings_only(tmp_path):
    from test_mabiscribe import write_midi
    from mabiscribe import convert
    song = write_midi(tmp_path / "song.mid", [(0, 1, 60)])
    with pytest.raises(ValueError, match="recordings and videos only"):
        convert(song, start=3)


def test_the_report_says_which_part_was_used(tmp_path, monkeypatch):
    from mabiscribe import convert
    from mabiscribe.midi import TPQN, Note
    seen = []

    def heard(path, separate, start, end, timing):
        seen.append((start, end))
        return [Note(0, TPQN, 60, 1)], [(0, 120)], (4, 4), [{"index": 1, "name": "audio", "notes": 1, "faint": 0}]
    monkeypatch.setattr("mabiscribe.read_audio", heard)
    (tmp_path / "song.wav").write_bytes(b"")
    report = convert(tmp_path / "song.wav", start=45, end=90)
    assert seen == [(45, 90)] and report["changes"][0] == "Used only the part of the recording from 0:45 to 1:30."
    report = convert(tmp_path / "song.wav", start=45)
    assert report["changes"][0] == "Used only the part of the recording from 0:45 to the end."
