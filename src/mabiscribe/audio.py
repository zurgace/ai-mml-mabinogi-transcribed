"""Audio input: Basic Pitch hears the notes, librosa finds the beat, Demucs can split stems first."""
import contextlib
import io
import logging
import statistics
import tempfile
from bisect import bisect_left, bisect_right
from pathlib import Path

from .midi import TPQN, Note

EXTENSIONS = (".wav", ".mp3", ".flac", ".ogg")
STEMS = ("vocals", "other", "bass")  # the Demucs stems that have pitch; drums are left out
FAINT = 0.6  # notes heard this much less surely than the median are mostly noise
QUIET = 0.05  # a stem this much quieter than the mix during a note is only other instruments bleeding in
OVERTONES = {12, 19, 24, 28, 31, 34, 36}  # harmonics 2 to 8, in semitones above the note
# Basic Pitch goes in without its dependencies: they pull in TensorFlow, which breaks on new Pythons.
AUDIO_INSTALL = "pip install '.[audio]' && pip install --no-deps basic-pitch==0.4.0 (in the mabiscribe folder)"


def read_audio(path, separate=False):
    """Notes from a recording, shaped like read_midi's result: (notes, tempos, beat, tracks).

    Every beat librosa finds becomes a quarter note, so notes keep to the music's own beat even
    where the recording speeds up or slows down. The tempo is the average beat. Each track also
    counts the "faint" notes left out (see clean and, for stems, audible).
    """
    try:
        import librosa
        logging.disable(logging.WARNING)  # Basic Pitch warns about each model runtime that is missing
        try:
            from basic_pitch.inference import predict
        finally:
            logging.disable(logging.NOTSET)
    except ImportError as e:
        raise ImportError(f"audio input needs Basic Pitch ({e}). Install it with: {AUDIO_INSTALL}") from e

    try:
        y, sr = librosa.load(str(path), sr=22050, mono=True)
    except Exception as e:  # soundfile and audioread raise many kinds of errors for bad files
        raise ValueError(f"could not read {path}: {e}") from e
    # beat_track's own onset measure (a median over frequencies) hears nothing in clean tones
    onsets = librosa.onset.onset_strength(y=y, sr=sr)
    beats = librosa.beat.beat_track(onset_envelope=onsets, sr=sr, units="time")[1].tolist()

    mix = librosa.feature.rms(y=y)[0]
    heard = []
    with tempfile.TemporaryDirectory() as folder:
        for name, file in split_stems(path, folder) if separate else [("audio", path)]:
            with contextlib.redirect_stdout(io.StringIO()):  # Basic Pitch prints its progress
                events = predict(str(file))[2]
            kept = events
            if separate:  # bleed goes first, so that clean's median is of the stem's own notes
                stem = librosa.load(str(file), sr=sr, mono=True)[0]
                kept = audible(kept, librosa.feature.rms(y=stem)[0], mix)
            heard.append((name, clean(kept), len(events)))

    tick, bpm = beat_clock(beats)
    found = [(tick(s), tick(e), int(p), i) for i, (_, events, _) in enumerate(heard, 1) for s, e, p, *_ in events]
    # Start on the beat of the first note; up to a 32nd early still counts as on it.
    shift = (min((n[0] for n in found), default=0) + TPQN / 8) // TPQN * TPQN
    notes = [Note(max(0, round(s - shift)), max(0, round(e - shift)), p, i) for s, e, p, i in found]
    tracks = [{"index": i, "name": name, "notes": len(events), "faint": total - len(events)}
              for i, (name, events, total) in enumerate(heard, 1)]
    return notes, [(0, bpm)], (4, 4), tracks


def clean(events):
    """Basic Pitch's notes without the ones it hears faintly, which would otherwise top the melody.

    Overtones come first: a note struck with a much stronger note an overtone below it. Then
    anything far fainter than the median note. events are (start s, end s, pitch, amplitude, bends).
    """
    events = sorted(events, key=lambda e: e[0])
    starts = [e[0] for e in events]

    def overtone(n):
        together = events[bisect_left(starts, n[0] - 0.05):bisect_right(starts, n[0] + 0.05)]
        return any(n[2] - m[2] in OVERTONES and n[3] < 0.7 * m[3] for m in together)

    events = [n for n in events if not overtone(n)]
    floor = FAINT * statistics.median(e[3] for e in events) if events else 0
    return [e for e in events if e[3] >= floor]


def audible(events, stem, mix, frames_per_s=22050 / 512):
    """The notes where a stem is heard in the mix. Basic Pitch hears notes even in a near-silent stem.

    stem and mix are librosa.feature.rms frames (hop 512 at 22050 Hz).
    """
    floor = QUIET * mix.max()  # where the mix itself is near silent, compare with its loud parts
    def peak(rms, e):
        return rms[int(e[0] * frames_per_s):int(e[1] * frames_per_s) + 1].max(initial=0)
    return [e for e in events if peak(stem, e) >= QUIET * max(peak(mix, e), floor)]


def beat_clock(beats):
    """A function from seconds to ticks that makes each beat a quarter note, and the tempo in BPM.

    Between beats, time stretches to fit. Before the first beat and after the last it runs at the
    average beat, which is 120 BPM when fewer than two beats were found.
    """
    period = (beats[-1] - beats[0]) / (len(beats) - 1) if len(beats) > 1 else 0.5
    beats = beats or [0.0]

    def tick(t):
        i = bisect_right(beats, t) - 1  # the last beat at or before t
        if 0 <= i < len(beats) - 1:
            return (i + (t - beats[i]) / (beats[i + 1] - beats[i])) * TPQN
        edge = max(i, 0)
        return (edge + (t - beats[edge]) / period) * TPQN
    return tick, 60 / period


def split_stems(path, folder):
    """Demucs stems with pitch, written as WAV files in `folder`: [(name, path)]."""
    try:
        from demucs.api import Separator, save_audio
    except ImportError as e:
        raise ImportError(f"--separate needs Demucs ({e}). Install it with: pip install '.[separate]' "
                          "(in the mabiscribe folder)") from e
    try:
        separator = Separator()  # htdemucs
    except Exception as e:  # Demucs raises its own errors as well as network ones
        raise OSError(f"Demucs could not load its model, which it downloads the first time it runs: {e}") from e
    _, stems = separator.separate_audio_file(Path(path))
    files = [(name, Path(folder, f"{name}.wav")) for name in STEMS]
    for name, file in files:
        save_audio(stems[name], file, samplerate=separator.samplerate)
    return files
