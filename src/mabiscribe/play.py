"""Hear a score: MIDI export, and playback or WAV rendering through FluidSynth (docs/editor-spec.md, section 8)."""
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

import mido

from .midi import TPQN
from .read import PART_NAMES

# A General MIDI SoundFont as Linux packages install it: Arch (soundfont-fluid), Fedora
# (fluid-soundfont-gm), then Debian and Ubuntu (fluid-soundfont-gm).
SOUNDFONTS = ("/usr/share/soundfonts/default.sf2", "/usr/share/soundfonts/FluidR3_GM.sf2",
              "/usr/share/sounds/sf2/default-GM.sf2", "/usr/share/sounds/sf2/FluidR3_GM.sf2",
              "/usr/share/sounds/sf3/default-GM.sf3")
# Tried before FluidSynth's own default, which on Linux is often JACK.
DRIVERS = ("pipewire", "pulseaudio", "alsa") if sys.platform.startswith("linux") else ()
if getattr(sys, "frozen", False):  # the Windows download brings its own FluidSynth and SoundFont
    APP = os.path.dirname(sys.executable)
    os.environ["PATH"] = os.path.join(APP, "fluidsynth") + os.pathsep + os.environ.get("PATH", "")
    SOUNDFONTS = (os.path.join(APP, "sounds", "FluidR3Mono_GM.sf3"), *SOUNDFONTS)
PLAY_INSTALL = ("Playing needs FluidSynth and a General MIDI SoundFont. On Arch: sudo pacman -S fluidsynth "
                "soundfont-fluid; on Debian or Ubuntu: sudo apt install libfluidsynth3 fluid-soundfont-gm; "
                "then pip install pyfluidsynth, or run install.sh again.")


def to_midi(score):
    """The score as a MIDI file: a tempo track, then each part on its own channel."""
    mid = mido.MidiFile(ticks_per_beat=TPQN)
    head = [(0, mido.MetaMessage("track_name", name=score.title, time=0)),
            (0, mido.MetaMessage("time_signature", numerator=score.beat[0], denominator=score.beat[1]))]
    head += [(t, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm))) for t, bpm in score.tempos]
    mid.tracks.append(_track(head))
    for channel, (name, notes) in enumerate(zip(PART_NAMES, score.parts)):
        # shortcut: every part is a piano (GM 0); map the game's instruments once they are known (spec 11).
        events = [(0, mido.MetaMessage("track_name", name=name)), (0, mido.Message("program_change", channel=channel))]
        for n in notes:
            if n.volume:  # v0 is silent; it only holds the place of a note cut by a tempo change
                velocity = round(min(n.volume, 15) * 127 / 15)
                events += [(n.start, mido.Message("note_on", channel=channel, note=n.pitch, velocity=velocity)),
                           (n.end, mido.Message("note_off", channel=channel, note=n.pitch))]
        mid.tracks.append(_track(events))
    return mid


def _track(events):
    """Absolute-tick events as a track; at the same tick a note ends before the next one starts."""
    track, last = mido.MidiTrack(), 0
    for tick, msg in sorted(events, key=lambda e: (e[0], e[1].type != "note_off")):
        track.append(msg.copy(time=tick - last))
        last = tick
    return track


def default_sounds():
    return next((p for p in SOUNDFONTS if os.path.isfile(p)), None)


def _synth(sounds, **settings):
    if sounds and not os.path.isfile(sounds):
        raise FileNotFoundError(f"there is no sound bank at {sounds}")
    try:
        import fluidsynth
    except ImportError as e:  # pyfluidsynth missing, or it found no FluidSynth library
        raise ImportError(f"{e} {PLAY_INSTALL}") from None
    sounds = sounds or default_sounds()
    if not sounds:
        raise FileNotFoundError(f"there is no General MIDI SoundFont here. {PLAY_INSTALL} "
                                "Or choose a sound bank of your own with --sounds FILE.")
    synth = fluidsynth.Synth(gain=0.5, **settings)
    if synth.sfload(str(sounds)) == -1:
        synth.delete()
        raise ValueError(f"FluidSynth could not read the sound bank {sounds} (it reads SF2, SF3 and DLS)")
    return fluidsynth, synth


def play(score, sounds=None):
    """Play the score on this computer's speakers until it ends; Ctrl+C stops it early."""
    fluidsynth, synth = _synth(sounds)
    try:
        for driver in (*DRIVERS, synth.get_setting("audio.driver")):
            synth.setting("audio.driver", driver)
            synth.audio_driver = fluidsynth.new_fluid_audio_driver(synth.settings, synth.synth)
            if synth.audio_driver:
                break
        else:
            raise OSError("FluidSynth found no sound output (tried PipeWire, PulseAudio, ALSA and its default)")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "song.mid")
            to_midi(score).save(path)
            synth.play_midi_file(path)
            try:
                # Polling rather than fluid_player_join, which would block Ctrl+C until the song ends.
                # The player is done once the last note has died away.
                while fluidsynth.fluid_player_get_status(synth.player) == fluidsynth.FLUID_PLAYER_PLAYING:
                    time.sleep(0.1)
            finally:
                synth.play_midi_stop()
    finally:
        synth.delete()


def export(score, path, sounds=None):
    """Write the score as MIDI (.mid), or as sound (.wav) rendered with FluidSynth."""
    path = Path(path)
    if path.suffix.lower() in (".mid", ".midi"):
        to_midi(score).save(path)
        return
    if path.suffix.lower() != ".wav":
        raise ValueError(f"export writes .mid or .wav files, not {path.name}")
    # The player follows the samples rendered, not the clock, so this runs as fast as the computer allows.
    fluidsynth, synth = _synth(sounds, **{"player.timing-source": "sample"})
    rate = int(synth.get_setting("synth.sample-rate"))
    try:
        with tempfile.TemporaryDirectory() as folder, wave.open(str(path), "wb") as out:
            midi = os.path.join(folder, "song.mid")
            to_midi(score).save(midi)
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(rate)
            synth.play_midi_file(midi)
            # Written here rather than by FluidSynth, which writes WAV only when built with libsndfile.
            while fluidsynth.fluid_player_get_status(synth.player) == fluidsynth.FLUID_PLAYER_PLAYING:
                out.writeframes(synth.get_samples(rate // 10).tobytes())
            synth.play_midi_stop()
    finally:
        synth.delete()
