"""Audio input: Basic Pitch hears the notes, SwiftF0 the singer, librosa the beat. Demucs can split stems first."""
import logging
import math
import re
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
SHORTEST = 60  # ms: the shortest note to hear; Basic Pitch's own 128 misses fast playing and singing
SUNG = 0.35  # how sure SwiftF0 must be that someone sings; its own 0.5 leaves twice as much singing without a note
SETTLE = 50  # ms a new pitch must last to be a note; SwiftF0's own 80 misses fast singing
SURE = (0.5, 0.3)  # Basic Pitch's own onset and frame thresholds: how sure it must be that a note starts, and goes on
UNSURE = (0.4, 0.25)  # the same for notes heard less surely
AGAIN = 0.65  # how sure it must be that a note still sounding was played again; below that, the note goes on
HOLD = 1.3  # another voice must be this much stronger to take over from the one being sung
VOLUMES = (5, 11)  # the softest and the loudest a recording's tune plays, of 15; its middle bar plays at 8
VOLUME_STEP = 4  # dB louder or softer for each step of volume
OVERTONES = {12, 19, 24, 28, 31, 34, 36}  # harmonics 2 to 8, in semitones above the note
# Basic Pitch goes in without its dependencies: they pull in TensorFlow, which breaks on new Pythons.
AUDIO_INSTALL = "pip install '.[audio]' && pip install --no-deps basic-pitch==0.4.0 (in the mabiscribe folder)"


def read_audio(path, separate=False, start=None, end=None, timing=None):
    """Notes from a recording, shaped like read_midi's result: (notes, tempos, beat, tracks).

    start and end, in seconds, keep only that part of the recording (see readable).
    timing: a dict to fill with where the notes are in the recording, for hearing it at the same
    spot as the score (compare.song_times): the beats in seconds from `start`, the ticks the notes
    were moved back by to start on a beat ("shift"), and `start`. Also "unsure": notes of the instruments
    (or of the whole recording, without separate) heard less surely, for the window's Six parts.

    Every beat librosa finds becomes a quarter note, so notes keep to the music's own beat even
    where the recording speeds up or slows down. The tempo is the average beat. Each note's volume is how
    loud the recording is in its bar (see bar_volumes). Each track also
    counts the "faint" notes left out (see clean and, for stems, audible). The vocals stem gives two
    tracks: the singer's own line (see sung_notes), and the voices around it (see one_voice), which come last.
    """
    try:
        import librosa
        logging.disable(logging.WARNING)  # Basic Pitch warns about each model runtime that is missing
        try:
            from basic_pitch import ICASSP_2022_MODEL_PATH
            from basic_pitch.inference import run_inference
            from basic_pitch.note_creation import model_output_to_notes
        finally:
            logging.disable(logging.NOTSET)
    except ImportError as e:
        raise ImportError(f"audio input needs Basic Pitch ({e}). Install it with: {AUDIO_INSTALL}") from e

    with tempfile.TemporaryDirectory() as folder:
        shown = Path(path).name
        path = readable(path, folder, start, end)  # everything below opens the file by its path
        try:
            y, sr = librosa.load(str(path), sr=22050, mono=True)
        except Exception as e:  # soundfile raises many kinds of errors for bad files
            raise ValueError(f"could not read {shown}: {e}") from e
        # beat_track's own onset measure (a median over frequencies) hears nothing in clean tones
        onsets = librosa.onset.onset_strength(y=y, sr=sr)
        beats = librosa.beat.beat_track(onset_envelope=onsets, sr=sr, units="time")[1].tolist()

        mix = librosa.feature.rms(y=y)[0]
        heard, unsure = [], []
        for name, file in split_stems(path, folder) if separate else [("audio", path)]:
            output = run_inference(str(file), ICASSP_2022_MODEL_PATH)
            events = played(output)
            keep = clean
            if separate:  # bleed goes first, so that clean's median is of the stem's own notes
                stem = librosa.load(str(file), sr=sr, mono=True)[0]
                rms = librosa.feature.rms(y=stem)[0]
                keep = lambda events, rms=rms: clean(audible(events, rms, mix))  # noqa: E731
            heard.append((name, keep(events), len(events)))
            if name == "vocals":
                sung = sung_notes(stem, sr)
                line = audible(sung, rms, mix)
            if name in ("audio", "other"):
                unsure = keep(model_output_to_notes(output, *UNSURE)[1])
        if separate:
            name, voices, total = heard[0]
            around = [e for e in one_voice(voices)[1]  # not the singer's own notes a second time
                      if not any(n[2] == e[2] and n[0] < e[1] and n[1] > e[0] for n in line)]
            heard[0] = (name, line, len(sung))
            heard.append(("backing vocals", around, len(around) + total - len(voices)))

    tick, bpm = beat_clock(beats)
    found = [(tick(s), tick(e), int(p), i) for i, (_, events, _) in enumerate(heard, 1) for s, e, p, *_ in events]
    # Start on the beat of the first note; up to a 32nd early still counts as on it.
    shift = (min((n[0] for n in found), default=0) + TPQN / 8) // TPQN * TPQN
    bar = lambda t: int((t - shift + TPQN / 8) // (4 * TPQN))  # noqa: E731  as snapped to sixteenths
    volumes = bar_volumes(mix, lambda s: bar(tick(s)), max((bar(n[0]) for n in found), default=0) + 1)
    def note(s, e, p, i):
        volume = volumes[min(max(bar(s), 0), len(volumes) - 1)]
        return Note(max(0, round(s - shift)), max(0, round(e - shift)), p, i, volume)
    notes = [note(*n) for n in found]
    tracks = [{"index": i, "name": name, "notes": len(events), "faint": total - len(events)}
              for i, (name, events, total) in enumerate(heard, 1)]
    if timing is not None:
        timing.update(beats=beats, shift=shift, start=start or 0,
                      unsure=[note(tick(s), tick(e), int(p), 0) for s, e, p, *_ in unsure])
    return notes, [(0, bpm)], (4, 4), tracks


def readable(path, folder, start=None, end=None):
    """A path librosa, Basic Pitch and Demucs can all open: the file itself when libsndfile reads it,
    or else a WAV copy that to_wav writes in `folder`.

    start and end (seconds, either may be None) keep only that part of the sound, in a WAV copy.
    libsndfile cuts the files it reads itself, so those need no ffmpeg.
    """
    path = Path(path)
    trim = start is not None or end is not None
    if start is not None and end is not None and end <= start:
        raise ValueError(f"the end ({clock(end)}) must come after the start ({clock(start)})")
    if path.suffix.lower() in NATIVE:
        import soundfile
        try:
            info = soundfile.info(str(path))
        except Exception:  # such as an .mp3 that is really something else: let ffmpeg try
            if not ffmpeg():
                raise ValueError(f"could not read {path.name}: it may be damaged, or not really "
                                 f"{path.suffix.lower()[1:]} inside. {ffmpeg_missing(path)}") from None
        else:
            if not trim:
                return path
            if start and start >= info.duration:
                raise ValueError(too_late(start, info.duration))
            rate = info.samplerate
            sound, rate = soundfile.read(str(path), start=round((start or 0) * rate),
                                         stop=None if end is None else round(end * rate), always_2d=True)
            out = Path(folder, "sound.wav")
            soundfile.write(str(out), sound, rate, subtype="PCM_16")
            return out
    out = to_wav(path, Path(folder, "sound.wav"), start, end)
    if trim:
        import soundfile
        if soundfile.info(str(out)).frames == 0:
            raise ValueError(too_late(start or 0))
    return out


def too_late(start, length=None):
    long = f"only {clock(length)} long" if length is not None else "shorter than that"
    return f"the song is {long}, so it can't start at {clock(start)}. Choose an earlier start"


def clock(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def parse_time(text):
    """Seconds from a time the player typed: 1:30, 0:45, 1:02:03, or just 90. None when blank."""
    text = text.strip()
    if not text:
        return None
    if not re.fullmatch(r"\d+(\.\d+)?|(\d+:)?\d{1,2}:\d{1,2}(\.\d+)?", text.replace(" ", "")):
        raise ValueError(f"{text!r} isn't a time. Write minutes and seconds with a colon, such as 1:30")
    total = 0.0
    for piece in text.replace(" ", "").split(":"):
        total = total * 60 + float(piece)
    return total


def to_wav(path, out, start=None, end=None):
    """Write the sound of an audio or video file (opus, m4a, webm, mkv, mp4 and more) as a WAV
    file at `out`, with ffmpeg, and return `out`. start and end (seconds) keep only that part.

    Only the first sound track is kept, as 16-bit stereo at 44.1 kHz: what Demucs expects, and
    plenty for Basic Pitch, which listens at 22.05 kHz.
    """
    path, out = Path(path).resolve(), Path(out)  # absolute, so a name starting with "-" isn't an option
    tool = ffmpeg()
    if not tool:
        raise FileNotFoundError(ffmpeg_missing(path))
    if not path.is_file():
        raise FileNotFoundError(f"could not find {path}")
    cut = [*(["-ss", str(start)] if start else []), *(["-to", str(end)] if end is not None else [])]
    done = subprocess.run([tool, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path), *cut,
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


def played(output):
    """The notes Basic Pitch hears start, from the model's output (run_inference).

    predict() also guesses: a note where a pitch gets louder, and one where a pitch sounds that it never heard
    start. Most of its guesses are wrong. And a ringing note wavers, so a pitch that sounds already must start more
    surely (AGAIN) to count as played again. The numbers: docs/editor-spec.md, section 7, The tune of a recording.
    """
    from basic_pitch.note_creation import model_output_to_notes
    shortest = round(SHORTEST / 1000 * 22050 / 256)  # in the model's frames
    onsets = output["onset"].copy()
    onsets[1], onsets[0] = onsets[:2].max(axis=0), 0  # it never counts a start in the very first frame
    later = onsets[shortest:]
    later[(later < AGAIN) & (output["note"][:-shortest] >= SURE[1])] = 0  # this pitch was sounding already
    return model_output_to_notes({**output, "onset": onsets}, *SURE, infer_onsets=False, min_note_len=shortest,
                                 include_pitch_bends=False, melodia_trick=False)[1]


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


def sung_notes(y, sr):
    """The singer's notes in the vocals stem, shaped like Basic Pitch's events. Voices around the singer are left out.

    SwiftF0 follows the pitch of one voice, so vibrato and slides stay in one note. It joins syllables
    sung at one pitch, so notes are cut where librosa hears a new one start.
    """
    import librosa
    from swift_f0 import SwiftF0, segment_notes
    sung = SwiftF0().detect(y, sr)
    sure = sung.confidence * (1 - SUNG)
    sung.confidence = sure / (sure + (1 - sung.confidence) * SUNG)  # moves SUNG to 0.5, segment_notes' own bar
    # lag and max_size (SuperFlux) keep vibrato from counting as new syllables
    onsets = librosa.onset.onset_strength(y=y, sr=sr, hop_length=256, lag=2, max_size=3)
    starts = librosa.onset.onset_detect(onset_envelope=onsets, sr=sr, hop_length=256, units="time", delta=0.05).tolist()
    notes = []
    for n in segment_notes(sung, pitch_hold_ms=SETTLE):
        cuts = [n.start]
        for t in starts:
            if min(t - cuts[-1], n.end - t) >= SHORTEST / 1000:
                cuts.append(t)
        notes += [(a, b, round(librosa.hz_to_midi(n.pitch_hz)), 1.0, None) for a, b in zip(cuts, [*cuts[1:], n.end])]
    return notes


def one_voice(events):
    """The singer's own line out of the vocals' notes, and the notes of the voices around it: (line, around).

    Where notes overlap, the strongest is the singer's. The highest is often a harmony, or an overtone.
    around holds the notes the line has nothing of. events are as in clean().
    """
    cuts = sorted({t for e in events for t in e[:2]})
    line, last, sung = [], None, set()  # last: the event the line's last note comes from
    for a, b in zip(cuts, cuts[1:]):
        on = [e for e in events if e[0] <= a and e[1] >= b]
        if not on:
            last = None
            continue
        best = max(on, key=lambda e: e[3] * (HOLD if e is last else 1))
        if best is last:
            line[-1] = (line[-1][0], b, *best[2:])
        else:
            line.append((a, b, *best[2:]))
        last = best
        sung.add(id(best))
    return line, [e for e in events if id(e) not in sung]


def audible(events, stem, mix, frames_per_s=22050 / 512):
    """The notes where a stem is heard in the mix. Basic Pitch hears notes even in a near-silent stem.

    stem and mix are librosa.feature.rms frames (hop 512 at 22050 Hz).
    """
    floor = QUIET * mix.max()  # where the mix itself is near silent, compare with its loud parts
    def peak(rms, e):
        return rms[int(e[0] * frames_per_s):int(e[1] * frames_per_s) + 1].max(initial=0)
    return [e for e in events if peak(stem, e) >= QUIET * max(peak(mix, e), floor)]


def bar_volumes(mix, bar, bars):
    """The tune's volume in each of the song's bars, from how loud the recording is there beside its middle bar.

    mix is as in audible(). bar: a function from seconds to the number of the bar, from 0.
    """
    power = [[] for _ in range(bars)]
    for i, x in enumerate(mix.tolist()):
        b = bar(i * 512 / 22050)
        if 0 <= b < bars:
            power[b].append(x * x)
    db = [10 * math.log10(statistics.fmean(p) + 1e-9) if p else -90 for p in power]
    middle, (low, high) = statistics.median(db), VOLUMES
    return [min(high, max(low, round(8 + (d - middle) / VOLUME_STEP))) for d in db]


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
        import swift_f0  # noqa: F401  sung_notes needs it: say so before the slow part
    except ImportError as e:
        raise ImportError(f"--separate needs Demucs and SwiftF0 ({e}). Tick the box that makes the melody follow "
                          "the singer in the window to add it, or see the README") from e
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
