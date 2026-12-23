"""Hear a score: MIDI export, and playback or WAV rendering through FluidSynth (docs/editor-spec.md, section 8)."""
import os
import sys
import tempfile
import time
import wave
from dataclasses import replace
from pathlib import Path

import mido

from . import instruments, seconds
from .midi import TPQN
from .read import SIX_NAMES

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


def to_midi(score, game=False):
    """The score as a MIDI file: a tempo track, then each part on its own channel.

    game: for the game's own sound file, which keeps the game's instrument numbers. Otherwise each
    part plays the nearest General MIDI instrument.
    """
    program = score.program if game else instruments.instrument(score.program).gm
    mid = mido.MidiFile(ticks_per_beat=TPQN)
    head = [(0, mido.MetaMessage("track_name", name=score.title, time=0)),
            (0, mido.MetaMessage("time_signature", numerator=score.beat[0], denominator=score.beat[1]))]
    head += [(t, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm))) for t, bpm in score.tempos]
    mid.tracks.append(_track(head))
    for i, notes in enumerate(score.parts):  # Full music in the window has more than the game's three
        channel = min(i + (i >= 9), 15)  # shortcut: channel 10 is drums; parts past 15 share the last channel
        name = SIX_NAMES[i] if i < score.named else "other notes"
        events = [(0, mido.MetaMessage("track_name", name=name)),
                  (0, mido.Message("program_change", channel=channel, program=program & 0x7F))]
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


def sounds_to_use(sounds=None, program=None):
    """The sound bank to play with: the one asked for, else the game's own when it has the instrument,
    else General MIDI."""
    if sounds:
        return sounds
    game = instruments.game_sounds()
    try:
        if game and (program is None or program in instruments.read_dls(game)):
            return game
    except (OSError, ValueError):  # unreadable or not a DLS file: play the stand-in sounds
        pass
    return default_sounds()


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
    synth.sfid = synth.sfload(str(sounds))  # kept, so a Player can change sound banks
    if synth.sfid == -1:
        synth.delete()
        dls = (" A DLS file needs a FluidSynth built with libinstpatch, as Arch's, Debian's and Ubuntu's are."
               if instruments.is_game_bank(sounds) else "")
        raise ValueError(f"FluidSynth could not read the sound bank {sounds} (it reads SF2, SF3 and DLS).{dls}")
    return fluidsynth, synth


def play(score, sounds=None):
    """Play the score on this computer's speakers until it ends; Ctrl+C stops it early."""
    sounds = sounds_to_use(sounds, score.program)
    fluidsynth, synth = open_output(sounds)
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "song.mid")
            to_midi(score, instruments.is_game_bank(sounds)).save(path)
            player = start_player(fluidsynth, synth, path)
            try:
                # Polling rather than fluid_player_join, which would block Ctrl+C until the song ends.
                # The player is done once the last note has died away.
                while fluidsynth.fluid_player_get_status(player) == fluidsynth.FLUID_PLAYER_PLAYING:
                    time.sleep(0.1)
            finally:
                halt_player(fluidsynth, synth, player)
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
    sounds = sounds_to_use(sounds, score.program)
    fluidsynth, synth = _synth(sounds, **{"player.timing-source": "sample"})
    rate = int(synth.get_setting("synth.sample-rate"))
    try:
        with tempfile.TemporaryDirectory() as folder, wave.open(str(path), "wb") as out:
            midi = os.path.join(folder, "song.mid")
            to_midi(score, instruments.is_game_bank(sounds)).save(midi)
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


def seconds_at(tick, tempos):
    """How many seconds into the score this tick is."""
    return seconds(tick, [t for t in tempos if t[0] <= tick])


def tick_at(secs, tempos):
    """The tick reached after this many seconds: the reverse of seconds_at()."""
    tick, last, bpm = 0, 0.0, 120
    for at, new in tempos:
        took = (at - tick) / TPQN * 60 / bpm
        if last + took > secs:
            break
        tick, last, bpm = at, last + took, new
    return tick + round((secs - last) * bpm / 60 * TPQN)


def from_tick(score, tick):
    """The score from this tick on, moved to start at 0. A note already sounding at the tick starts there."""
    tempos = [(0, bpm) for t, bpm in score.tempos if t <= tick][-1:] + [(t - tick, bpm) for t, bpm in score.tempos
                                                                          if t > tick]
    parts = [[replace(n, start=max(n.start, tick) - tick, end=n.end - tick) for n in part if n.end > tick]
             for part in score.parts]
    return replace(score, tempos=tempos, parts=parts)


class Player:
    """Plays one score at a time and keeps track of where it is, for the window's Play, Pause and Stop.

    It has no Qt in it, so anything that wants to play a score (such as comparing two versions at the
    same spot) can use it: load() a score, play(), pause(), stop(), seek(); `tick` is where it is.
    play_alone() plays one part and leaves the others out, until it is told None.
    Every call is made from one thread; nothing here blocks while music plays.
    """

    def __init__(self, sounds=None, drivers=None):
        # FluidSynth 2.3's own pause, resume and seek corrupt its memory, so a pause forgets FluidSynth's
        # player, and Play starts a new one on the rest of the score, written from the paused spot.
        self._asked, self._sounds = sounds, sounds_to_use(sounds)
        self._fluidsynth, self.synth = open_output(self._sounds, drivers)
        self._folder = tempfile.TemporaryDirectory()
        self._player = None
        self.score, self.end, self._tick, self._from = None, 0, 0, 0.0
        self.alone = None  # the one part that plays (0 the tune, 1 and 2 the backing parts), or None for all

    def load(self, score):
        """The score to play from now on, from its start. Any music playing stops."""
        self.stop()
        want = sounds_to_use(self._asked, score.program)  # the game's sounds, when they have its instrument
        if want and want != self._sounds:
            sfid = self.synth.sfload(str(want))
            if sfid != -1:
                self.synth.sfunload(self.synth.sfid)
                self.synth.sfid, self._sounds = sfid, want
        self.score = score
        self.end = max((n.end for part in score.parts for n in part), default=0)

    def change(self, score):
        """The score was changed by hand: the music pauses, and the spot stays."""
        self.pause()
        if self.score is None or score.program != self.score.program:
            spot = self._tick
            self.load(score)  # another instrument may need another sound bank
            self._tick = spot
        self.score, self.end = score, max((n.end for part in score.parts for n in part), default=0)

    @property
    def playing(self):
        """True while music plays. A song that has reached its end stops, and goes back to the start."""
        if self._player is not None and self._now() >= self.end:
            self.stop()
        return self._player is not None

    @property
    def tick(self):
        """Where playback is, in the score's ticks: the paused spot while paused, 0 when stopped."""
        return min(self._now(), self.end)

    @property
    def time(self):
        """Where playback is, in seconds."""
        return seconds_at(self.tick, self.score.tempos) if self.score else 0.0

    @property
    def length(self):
        """How long the score is, in seconds."""
        return seconds(self.end, self.score.tempos) if self.score else 0.0

    @property
    def bar(self):
        """The bar playback is in, counted from 1."""
        return self.tick // self.bar_ticks + 1

    @property
    def bar_ticks(self):
        beat = self.score.beat if self.score else (4, 4)
        return TPQN * 4 * beat[0] // beat[1]

    def play(self):
        """Play from where playback is: the start, or the paused spot."""
        if self.score is None or self._player is not None:
            return
        if self._tick >= self.end:
            self._tick = 0
        path = os.path.join(self._folder.name, "rest.mid")
        rest = from_tick(self.score, self._tick)
        if self.alone is not None:
            rest = replace(rest, parts=[p if i == self.alone else [] for i, p in enumerate(rest.parts)])
        to_midi(rest, instruments.is_game_bank(self._sounds)).save(path)
        self._player, self._from = start_player(self._fluidsynth, self.synth, path), time.monotonic()

    def pause(self):
        """Stop the music but keep the spot, so play() goes on from there."""
        if self._player is not None:
            self._tick = self._now()
            self._halt()

    def stop(self):
        """Stop the music and go back to the start."""
        self._halt()
        self._tick = 0

    def seek(self, tick):
        """Move to this tick; music that is playing goes on from there."""
        playing = self._player is not None
        self._halt()
        self._tick = max(0, min(int(tick), self.end))
        if playing:
            self.play()

    def play_alone(self, part):
        """Play only this part from now on (an index into score.parts), or every part with None. It lasts
        through load(). Music playing goes on from the same spot. The score itself doesn't change."""
        if part != self.alone:
            self.alone = part
            if self._player is not None:
                self.seek(self._now())

    def close(self):
        """Stop, and free the synthesizer and the sound output."""
        self.stop()
        if self.synth is not None:
            self.synth.delete()
            self.synth = None
            self._folder.cleanup()

    def _now(self):
        if self._player is None:
            return self._tick
        start = seconds_at(self._tick, self.score.tempos)
        return tick_at(start + time.monotonic() - self._from, self.score.tempos)

    def _halt(self):
        halt_player(self._fluidsynth, self.synth, self._player)
        self._player = None


def open_output(sounds, drivers=None):
    """A synthesizer with this sound bank, and a sound output of this computer that works: (fluidsynth, synth).
    The output found is stopped again until start_player() needs it."""
    fluidsynth, synth = _synth(sounds)
    try:
        for driver in (*(DRIVERS if drivers is None else drivers), synth.get_setting("audio.driver")):
            synth.setting("audio.driver", driver)
            synth.audio_driver = fluidsynth.new_fluid_audio_driver(synth.settings, synth.synth)
            if synth.audio_driver:
                quiet(fluidsynth, synth)
                return fluidsynth, synth
        raise OSError("FluidSynth found no sound output (tried PipeWire, PulseAudio, ALSA and its default). "
                      "Check that this computer's sound works, then try again.")
    except BaseException:
        synth.delete()
        raise


def start_player(fluidsynth, synth, path):
    """Start a FluidSynth player on the MIDI file at `path`, then the sound output, and return the player.

    FluidSynth must not make or delete a player while the sound output runs (see delete_fluid_player in
    its documentation): the output's thread runs the player's timer, and it crashed about one pause or
    seek in twenty. So the output runs only while a player plays, and halt_player() stops it first.
    """
    player = fluidsynth.new_fluid_player(synth.synth)
    if player and fluidsynth.fluid_player_add(player, str(path).encode()) != fluidsynth.FLUID_FAILED:
        fluidsynth.fluid_player_play(player)
        synth.audio_driver = fluidsynth.new_fluid_audio_driver(synth.settings, synth.synth)
        if synth.audio_driver:
            return player
    if player:
        fluidsynth.delete_fluid_player(player)
    raise OSError("FluidSynth could not start playing")


def quiet(fluidsynth, synth):
    """Stop the sound output; FluidSynth waits for its thread to end."""
    if synth.audio_driver:
        fluidsynth.delete_fluid_audio_driver(synth.audio_driver)
        synth.audio_driver = None


def halt_player(fluidsynth, synth, player):
    """Stop the sound output, then a player from start_player(), and free the player."""
    if player is not None:
        fluidsynth.fluid_player_stop(player)
        quiet(fluidsynth, synth)
        fluidsynth.delete_fluid_player(player)
        synth.all_sounds_off(-1)  # at once: notes left fading would be heard when the output starts again
