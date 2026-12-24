"""Audio input. The end-to-end tests run only where the audio extra is installed (see README)."""
import importlib.util
import math
import shutil
import struct
import subprocess
import wave

import pytest

from mabiscribe import convert
from mabiscribe import audio
from mabiscribe import compare
from mabiscribe.audio import audible, beat_clock, to_wav
from mabiscribe.midi import Note
from test_mabiscribe import decode, parts

has_basic_pitch = importlib.util.find_spec("basic_pitch") is not None
needs_basic_pitch = pytest.mark.skipif(not has_basic_pitch, reason="needs the audio extra")
# Demucs downloads its model (80 MB) the first time
has_swift_f0 = importlib.util.find_spec("swift_f0") is not None
needs_demucs = pytest.mark.skipif(not (has_basic_pitch and has_swift_f0 and importlib.util.find_spec("demucs")),
                                  reason="needs the audio and separate extras")
needs_swift_f0 = pytest.mark.skipif(not (has_basic_pitch and has_swift_f0), reason="needs the audio extra and SwiftF0")
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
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


# How each new format is made for the tests: (sound codec, video codec or None)
FORMATS = {".opus": ("libopus", None), ".m4a": ("aac", None), ".webm": ("libopus", "libvpx"),
           ".mkv": ("libvorbis", "mpeg4"), ".mp4": ("aac", "mpeg4")}


def ffmpeg_file(out, sound=None, codec=None, video=None, seconds=1):
    """Encode a file with ffmpeg: a 440 Hz tone, or the WAV file `sound`, with an optional silent picture."""
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y"]
    if sound:
        args += ["-i", str(sound)]
    elif codec:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    if video:
        args += ["-f", "lavfi", "-i", f"color=size=64x64:rate=10:duration={seconds}", "-c:v", video]
    if codec:
        args += ["-c:a", codec]
    if subprocess.run(args + ["-shortest", str(out)], capture_output=True).returncode:
        pytest.skip(f"this ffmpeg can't write {out.suffix} with {codec} and {video}")
    return out


@needs_ffmpeg
@pytest.mark.parametrize("ext", FORMATS)
def test_ffmpeg_turns_each_new_format_into_a_wav_that_sounds_the_same(tmp_path, ext):
    np = pytest.importorskip("numpy")
    sf = pytest.importorskip("soundfile")
    src = ffmpeg_file(tmp_path / f"tone{ext}", None, *FORMATS[ext])
    wav = to_wav(src, tmp_path / "out.wav")
    y, rate = sf.read(str(wav))
    assert rate == 44100 and y.shape[1] == 2 and len(y) / rate == pytest.approx(1, abs=0.1)
    spectrum = np.abs(np.fft.rfft(y[:, 0]))
    assert np.argmax(spectrum) * rate / len(y) == pytest.approx(440, abs=3)


@needs_ffmpeg
def test_a_video_without_sound_says_so(tmp_path):
    src = tmp_path / "silent.mp4"
    if subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                       "color=size=64x64:rate=10:duration=1", "-c:v", "mpeg4", str(src)]).returncode:
        pytest.skip("this ffmpeg can't write mp4 video")
    with pytest.raises(ValueError, match="^silent.mp4 has no sound in it$"):
        to_wav(src, tmp_path / "out.wav")
    (tmp_path / "junk.m4a").write_text("not a sound file")
    with pytest.raises(ValueError, match="^could not read junk.m4a: it may be damaged"):
        to_wav(tmp_path / "junk.m4a", tmp_path / "out.wav")


@needs_ffmpeg
def test_a_file_named_like_one_libsndfile_reads_goes_through_ffmpeg_when_it_must(tmp_path, monkeypatch):
    pytest.importorskip("soundfile")
    wav = write_wav(tmp_path / "a.wav", [(0, 1, 60)], 120)
    assert audio.readable(wav, tmp_path) == wav  # read as it is
    fake = ffmpeg_file(tmp_path / "really-aac.m4a", wav, "aac")
    fake = fake.rename(tmp_path / "song.mp3")
    assert audio.readable(fake, tmp_path) == tmp_path / "sound.wav"
    monkeypatch.setattr(audio, "ffmpeg", lambda: None)
    with pytest.raises(ValueError, match="^could not read song.mp3: it may be damaged, or not really mp3 inside. "
                                         "To read mp3 files, mabiscribe needs a program called ffmpeg"):
        audio.readable(fake, tmp_path)


def test_without_ffmpeg_it_says_how_to_install_it(tmp_path, monkeypatch):
    tools = {"apt-get": "/usr/bin/apt-get"}
    monkeypatch.setattr(audio.shutil, "which", tools.get)
    monkeypatch.setattr(audio.sys, "platform", "linux")
    with pytest.raises(FileNotFoundError) as e:
        to_wav(tmp_path / "song.m4a", tmp_path / "out.wav")
    assert str(e.value) == ("To read m4a files, mabiscribe needs a program called ffmpeg, which isn't installed. "
                            "To install it, paste this into a terminal:\n  sudo apt install ffmpeg\n"
                            "Then open the file again.")
    tools["pacman"] = "/usr/bin/pacman"
    assert "\n  sudo pacman -S ffmpeg\n" in audio.ffmpeg_missing("song.webm")
    monkeypatch.setattr(audio.sys, "platform", "win32")
    assert audio.ffmpeg_missing("a.mp4") == ("mabiscribe can't read mp4 files on Windows yet. "
                                             "Use an mp3, wav, flac or ogg file instead.")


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


def test_each_bar_plays_as_loud_as_the_recording_beside_its_middle_bar():
    np = pytest.importorskip("numpy")
    mix = np.repeat([0.1, 0.1, 0.1 * 10 ** (4 / 20), 1.0, 0.0], 10)  # 4 dB louder, 20 dB louder, silent
    bar = lambda s: round(s * 22050 / 512) // 10  # noqa: E731
    assert audio.bar_volumes(mix, bar, 5) == [8, 8, 9, 11, 5]
    assert audio.bar_volumes(mix, bar, 1) == [8]  # sound after the last bar doesn't count


def test_the_singers_line_is_the_strongest_voice_not_the_highest():
    lead = [(0.0, 1.0, 60, 0.8, None), (1.0, 2.0, 62, 0.8, None)]
    harmony, blip = (0.0, 1.0, 64, 0.5, None), (1.2, 1.4, 74, 0.9, None)  # blip: not enough stronger to take over
    assert audio.one_voice(sorted([*lead, harmony, blip])) == (lead, [harmony, blip])
    louder = (1.5, 2.0, 67, 1.2, None)  # another voice takes over where it is much stronger
    assert audio.one_voice([*lead, louder]) == ([lead[0], (1.0, 1.5, 62, 0.8, None), louder], [])
    assert audio.one_voice([]) == ([], [])


def write_singer(path, notes, rate=22050):
    """A buzzing voice that slides from note to note: (start s, end s, pitch). Notes over 0.6 s get vibrato, and
    each one starts with a soft consonant."""
    np, sf = pytest.importorskip("numpy"), pytest.importorskip("soundfile")
    pitch, loud = np.zeros(int((notes[-1][1] + 0.3) * rate)), np.zeros(int((notes[-1][1] + 0.3) * rate))
    before = notes[0][2]
    for start, end, p in notes:
        i, j = int(start * rate), int(end * rate)
        t = np.arange(j - i) / rate
        wobble = 0.6 * np.sin(2 * np.pi * 5.8 * t) * np.clip((t - 0.15) / 0.15, 0, 1) if end - start > 0.6 else 0
        pitch[i:j] = p + (before - p) * np.exp(-t / 0.025) + wobble
        loud[i:j] = np.where(t < 0.045, 0.3, 1)
        before = p
    turns = np.cumsum(440 * 2 ** ((pitch - 69) / 12)) / rate
    voice = sum(np.sin(2 * np.pi * k * turns) / k for k in range(1, 12)) * np.convolve(loud, np.ones(200) / 200, "same")
    sf.write(str(path), 0.5 * voice / np.abs(voice).max(), rate)
    return path


# Held with vibrato, one pitch sung four times, then slides up and down
SUNG = [(0.5, 1.7, 64), (1.7, 1.95, 67), (1.95, 2.2, 67), (2.2, 2.45, 67), (2.45, 2.7, 67), (2.7, 3.2, 72), (3.2, 3.7, 65)]


@needs_swift_f0
def test_sung_syllables_stay_apart_and_vibrato_stays_together(tmp_path):
    import librosa
    y, sr = librosa.load(str(write_singer(tmp_path / "voice.wav", SUNG)), sr=22050)
    heard = audio.sung_notes(y, sr)
    assert [n[2] for n in heard] == [p for _, _, p in SUNG]
    assert [n[0] for n in heard] == pytest.approx([s for s, _, _ in SUNG], abs=0.06)
    assert audio.sung_notes(0 * y, sr) == []


@needs_swift_f0
def test_separate_hears_the_singer_once(tmp_path, monkeypatch):
    voice = write_singer(tmp_path / "voice.wav", SUNG)
    monkeypatch.setattr(audio, "split_stems", lambda path, folder: [("vocals", voice)])
    notes, _, _, tracks = audio.read_audio(voice, separate=True)
    assert [n.pitch for n in notes if n.track == 1] == [p for _, _, p in SUNG]
    line = [n for n in notes if n.track == 1]
    assert tracks[0] == {"index": 1, "name": "vocals", "notes": 7, "faint": 0} and tracks[1]["name"] == "backing vocals"
    assert not [n for n in notes if n.track == 2 for m in line
                if n.pitch == m.pitch and n.start < m.end and n.end > m.start]  # not again as a backing voice


@pytest.mark.parametrize("bpm, tune", [(90, [(0, 12, 60), (12, 96, 62)]), (150, [(0, 96, 62)])])
def test_a_recording_with_a_slow_beat_keeps_shorter_notes(tmp_path, monkeypatch, bpm, tune):
    notes = [Note(0, 11, 60, 1), Note(11, 96, 62, 1)]  # a 1/32 note, then a longer one

    def heard(path, separate, begin, end, timing):
        timing.update(beats=[0.0, 1.0], shift=0, start=0)
        return notes, [(0, bpm)], (4, 4), [{"index": 1, "name": "audio", "notes": 2, "faint": 0}]
    monkeypatch.setattr("mabiscribe.read_audio", heard)
    assert decode(parts(convert(tmp_path / "song.wav"))[0])[0] == tune


def test_separate_takes_the_melody_from_the_vocals_when_they_sing(tmp_path, monkeypatch):
    high = [Note(b * 96, b * 96 + 48, 84, 2) for b in range(16)]  # the other stem plays above the singer

    def stems(sung):  # convert, with read_audio giving these sung (beat, pitch) quarter notes
        notes = [Note(b * 96, b * 96 + 96, p, 1) for b, p in sung] + high
        tracks = [{"index": i, "name": n, "notes": 0, "faint": 0} for i, n in enumerate(("vocals", "other", "bass"), 1)]
        monkeypatch.setattr("mabiscribe.read_audio", lambda path, separate, *times: (notes, [(0, 100)], (4, 4), tracks))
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
    monkeypatch.setattr("mabiscribe.read_audio", lambda path, separate, *times: (sung + solo, [(0, 100)], (4, 4), tracks))
    r = convert(tmp_path / "song.wav", separate=True)
    assert [p for _, _, p in decode(parts(r)[0])[0]] == [67] * 8 + [72] * 8 + [67] * 8
    assert "No singing in bars 3-4 (0:04-0:09), so the melody follows the instruments there." in r["changes"]


@pytest.mark.skipif(has_basic_pitch, reason="the audio extra is installed")
def test_audio_without_the_extra_says_how_to_install_it(tmp_path):
    with pytest.raises(ImportError, match="--no-deps basic-pitch"):
        convert(write_wav(tmp_path / "a.wav", [(0, 1, 60)], 120))


@needs_basic_pitch
def test_a_ringing_note_stays_whole_and_guessed_notes_are_left_out():
    import numpy as np
    heard = {"note": np.zeros((170, 88)), "onset": np.zeros((170, 88)), "contour": np.zeros((170, 264))}
    for pitch, start, end, starts in ((69, 10, 120, {10: 0.9, 40: 0.6, 80: 0.8}),  # wavers at 40, played again at 80
                                      (60, 30, 70, {}),  # never heard to start: Basic Pitch's own list guesses a note
                                      (76, 140, 148, {140: 0.6}),  # 90 ms, and new, so less sure is enough
                                      (50, 0, 60, {0: 0.9})):  # from the very start of the recording
        heard["note"][start:end, pitch - 21] = 0.8
        for frame, sure in starts.items():
            heard["onset"][frame, pitch - 21] = sure
    assert sorted((n[2], round(n[0] * 22050 / 256)) for n in audio.played(heard)) == [(50, 1), (69, 10), (69, 80),
                                                                                             (76, 140)]


@needs_basic_pitch
def test_a_recorded_melody_comes_back_note_for_note(tmp_path):
    r = convert(write_wav(tmp_path / "twinkle.wav", phrase(), 100))
    melody = decode(parts(r)[0])[0]
    assert [p for _, _, p in melody] == TWINKLE
    assert [e - s for s, e, _ in melody] == [96 * (2 if i in (6, 13) else 1) for i in range(14)]
    assert abs(r["tempo_bpm"] - 100) <= 2 and r["changes"][0].startswith("Transcribed 14 notes")
    assert [(t["index"], t["name"], t["notes"]) for t in r["tracks"]] == [(1, "audio", 14)]  # any faint overtones are out


@needs_basic_pitch
def test_a_recording_that_gets_louder_is_played_louder(tmp_path):
    import soundfile as sf
    y, rate = sf.read(str(write_wav(tmp_path / "twinkle.wav", phrase(), 100)))
    y[:int(8 * 0.6 * rate)] *= 0.25  # the first two bars of four, 12 dB softer
    sf.write(str(tmp_path / "swell.wav"), y, rate)
    notes = audio.read_audio(tmp_path / "swell.wav")[0]
    assert [n.pitch for n in sorted(notes, key=lambda n: n.start)] == TWINKLE
    soft, loud = ({n.volume for n in notes if (n.start + 12) // 384 in bars} for bars in ((0, 1), (2, 3)))
    assert max(soft) < 8 < min(loud)


@needs_basic_pitch
@needs_ffmpeg
def test_a_melody_in_a_video_file_comes_back_note_for_note(tmp_path):
    song = ffmpeg_file(tmp_path / "twinkle.mp4", write_wav(tmp_path / "twinkle.wav", phrase(), 100),
                       "aac", "mpeg4", seconds=10)
    r = convert(song)
    assert [p for _, _, p in decode(parts(r)[0])[0]] == TWINKLE
    assert r["output_path"] == str(tmp_path / "twinkle.mmi")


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
    assert [p for _, _, p in low] == [48, 53, 48, 55]  # whole, though the tune strikes their octave meanwhile


@needs_demucs
def test_separate_finds_no_singer_in_an_instrumental(tmp_path):
    chords = [(b, 2, p) for b in range(0, 16, 2) for p in (52, 55)]
    r = convert(write_wav(tmp_path / "full.wav", phrase() + chords, 100), separate=True)
    assert [p for _, _, p in decode(parts(r)[0])[0]] == TWINKLE
    assert r["tracks"][0]["name"] == "vocals" and r["tracks"][0]["notes"] == 0
    assert r["changes"][0].startswith("Split the stems with Demucs")


@needs_basic_pitch
def test_the_score_maps_back_to_the_same_spot_of_the_recording(tmp_path):
    # The tune starts 6 s in (beat 10 at 100 beats a minute); the player cut the first 2 s off.
    song = write_wav(tmp_path / "late.wav", phrase(start=10), 100)
    r = convert(song, start=2.0)
    melody = decode(parts(r)[0])[0]
    first, last = melody[0][0], melody[13][0]  # the last note of the tune (it may come back split in two)
    assert compare.song_second(r["song_times"], first) == pytest.approx(6.0, abs=0.15)
    assert compare.song_second(r["song_times"], last) == pytest.approx(6.0 + 14 * 0.6, abs=0.15)
