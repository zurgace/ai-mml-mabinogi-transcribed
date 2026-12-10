"""Audio input: Basic Pitch hears the notes, librosa finds the beat, Demucs can split stems first."""
import contextlib
import io
import logging
import shutil
import statistics
import subprocess
import sys
import tempfile
from bisect import bisect_left, bisect_right
from pathlib import Path

from .midi import TPQN, Note

NATIVE = (".wav", ".mp3", ".flac", ".ogg")  # libsndfile reads these itself
EXTENSIONS = (*NATIVE, ".opus", ".m4a", ".webm", ".mkv", ".mp4")  # the rest go through ffmpeg first (to_wav)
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

    with tempfile.TemporaryDirectory() as folder:
        shown = Path(path).name
        path = readable(path, folder)  # everything below opens the file by its path
        try:
            y, sr = librosa.load(str(path), sr=22050, mono=True)
        except Exception as e:  # soundfile raises many kinds of errors for bad files
            raise ValueError(f"could not read {shown}: {e}") from e
        # beat_track's own onset measure (a median over frequencies) hears nothing in clean tones
        onsets = librosa.onset.onset_strength(y=y, sr=sr)
        beats = librosa.beat.beat_track(onset_envelope=onsets, sr=sr, units="time")[1].tolist()

        mix = librosa.feature.rms(y=y)[0]
        heard = []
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


def readable(path, folder):
    """A path librosa, Basic Pitch and Demucs can all open: the file itself when libsndfile reads it,
    or else a WAV copy that to_wav writes in `folder`."""
    path = Path(path)
    if path.suffix.lower() in NATIVE:
        import soundfile
        try:
            soundfile.info(str(path))
            return path
        except Exception:  # such as an .mp3 that is really something else: let ffmpeg try
            if not ffmpeg():
                raise ValueError(f"could not read {path.name}: it may be damaged, or not really "
                                 f"{path.suffix.lower()[1:]} inside. {ffmpeg_missing(path)}") from None
    return to_wav(path, Path(folder, "sound.wav"))


def to_wav(path, out):
    """Write the sound of an audio or video file (opus, m4a, webm, mkv, mp4 and more) as a WAV
    file at `out`, with ffmpeg, and return `out`.

    Only the first sound track is kept, as 16-bit stereo at 44.1 kHz: what Demucs expects, and
    plenty for Basic Pitch, which listens at 22.05 kHz.
    """
    path, out = Path(path).resolve(), Path(out)  # absolute, so a name starting with "-" isn't an option
    tool = ffmpeg()
    if not tool:
        raise FileNotFoundError(ffmpeg_missing(path))
    if not path.is_file():
        raise FileNotFoundError(f"could not find {path}")
    done = subprocess.run([tool, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
                           "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(out)],
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        said = done.stderr.strip()
        if "matches no streams" in said:
            raise ValueError(f"{path.name} has no sound in it")
        if "Decoder" in said and "not found" in said:  # e.g. Fedora's ffmpeg-free without a codec
            raise ValueError(f"your ffmpeg can't read the kind of sound in {path.name}. {FULL_FFMPEG}")
        last = said.splitlines()[-1] if said else f"ffmpeg stopped with code {done.returncode}"
        raise ValueError(f"could not read {path.name}: it may be damaged ({last})")
    return out


def ffmpeg():
    return shutil.which("ffmpeg")


# Fedora's own ffmpeg-free may leave out codecs; RPM Fusion's ffmpeg has them all.
FULL_FFMPEG = ("On Fedora, install the full ffmpeg from RPM Fusion: see "
               "https://rpmfusion.org/Configuration, then run: sudo dnf swap ffmpeg-free ffmpeg --allowerasing")


def ffmpeg_missing(path):
    """What to tell the player when ffmpeg is needed but not installed, with the command to paste."""
    kind = Path(path).suffix.lower()[1:] or "this kind of"
    if sys.platform == "win32":  # until the installer brings ffmpeg (TODO.md)
        return (f"mabiscribe can't read {kind} files on Windows yet. "
                "Use an mp3, wav, flac or ogg file instead.")
    elif shutil.which("pacman"):
        how = "To install it, paste this into a terminal:\n  sudo pacman -S ffmpeg\n"
    elif shutil.which("apt-get"):
        how = "To install it, paste this into a terminal:\n  sudo apt install ffmpeg\n"
    elif shutil.which("dnf"):
        how = "To install it, paste this into a terminal:\n  sudo dnf install ffmpeg-free\n"
    else:
        how = "Install ffmpeg with your system's package manager. "
    return (f"To read {kind} files, mabiscribe needs a program called ffmpeg, which isn't installed. "
            f"{how}Then open the file again.")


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
        raise ImportError(f"--separate needs Demucs ({e}). Tick the box that makes the melody follow the singer "
                          "in the window to add it, or see the README") from e
    from .splitter import use_model_folder
    use_model_folder()  # install.sh's copy keeps the model in its own folder
    try:
        separator = Separator()  # htdemucs
    except Exception as e:  # Demucs raises its own errors as well as network ones
        raise OSError(f"Demucs could not load its model, which it downloads the first time it runs: {e}") from e
    _, stems = separator.separate_audio_file(Path(path))
    files = [(name, Path(folder, f"{name}.wav")) for name in STEMS]
    for name, file in files:
        save_audio(stems[name], file, samplerate=separator.samplerate)
    return files
