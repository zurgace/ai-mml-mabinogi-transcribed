"""Opt-in: check mabiscribe's files and MML with MabiMmlEmu's reader (logue's @logue/smfplayer, MIT).

Runs only when Node.js is installed and the reader is installed next to this file:
    npm install --prefix tests
    pytest tests/test_mabimmlemu.py
"""
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from mabiscribe import convert
from mabiscribe.midi import BACKING_VOLUME, TPQN, arrange, read_midi
from mabiscribe.read import read_mml
from test_mabiscribe import EXAMPLES, write_midi

HERE = Path(__file__).parent
pytestmark = pytest.mark.skipif(not shutil.which("node") or not (HERE / "node_modules/@logue/smfplayer").exists(),
                                reason="run npm install --prefix tests to check with MabiMmlEmu's reader")


VOLUMES = (8, BACKING_VOLUME, BACKING_VOLUME)  # melody, chord 1, chord 2


def reader(*args):
    """Tempos and each part's notes (start, end, MIDI note, volume) as the reader plays them."""
    lines = subprocess.run(["node", str(HERE / "mabimmlemu_check.mjs"), *args],
                           check=True, capture_output=True, text=True).stdout.splitlines()
    tempos, notes = [], [[], [], [], []]
    for line in lines:
        kind, *values = line.split()
        if kind == "tempo":
            tempos.append(tuple(map(int, values)))
        else:
            part, *note = map(int, values)
            notes[part].append(tuple(note))
    return sorted(tempos), notes


def heard(notes, loud):
    """Notes as the game plays them: a silent (v0) note right after the same pitch continues it."""
    out = []
    for start, end, pitch, volume in notes:
        if volume == 0 and out and out[-1][1:] == (start, pitch):
            out[-1] = (out[-1][0], end, pitch)
        else:
            assert volume == loud
            out.append((start, end, pitch))
    return out


def cut(part, tempos):
    """Notes split at each tempo change inside them: the reader plays a tie across a 't' as a new note.

    A saved file keeps every tempo change in the melody, so only the melody is split.
    """
    out = []
    for start, end, pitch in part:
        for tick in [t for t, _ in tempos if start < t < end] + [end]:
            out.append((start, tick, pitch))
            start = tick
    return out


def songs(folder):
    rnd = random.Random(7)
    held = [[(0, 4, 72), (4, 4, 74)], [(0, 4, 64), (4, 4, 65)], [(0, 4, 48), (4, 4, 50)]]
    yield write_midi(folder / "held.mid", *held, tempos=[(0, 90), (2, 140), (3, 60), (6, 200)])
    for k in range(4):
        tracks = [[(rnd.randrange(128) / rnd.choice([1, 2, 4]), rnd.choice([0.25, 0.5, 1, 1.5, 2, 4, 6]),
                    rnd.randrange(20, 120)) for _ in range(rnd.randrange(20, 90))] for _ in range(3)]
        changes = sorted((rnd.randrange(512) / 4, rnd.randrange(25, 290)) for _ in range(rnd.randrange(25)))
        yield write_midi(folder / f"random{k}.mid", *tracks, tempos=[(0, rnd.randrange(40, 200))] + changes)
    yield EXAMPLES / "twinkle.mid"


@pytest.mark.parametrize("mode", ["melody", "chords"])
def test_mabimmlemu_reads_back_every_note_and_tempo(tmp_path, mode):
    for src in songs(tmp_path):
        report = convert(src, tmp_path / f"{src.stem}.mmi", mode=mode)
        notes, tempos, beat, _ = read_midi(src)
        parts, tempos, _ = arrange(notes, tempos, mode, TPQN // 4, beat=beat)
        want = [[(n.start, n.end, n.pitch) for n in p] for p in parts] + [[]] * (3 - len(parts))

        got_tempos, got = reader("mmi", report["output_path"])  # the file
        assert got_tempos == tempos and got[3] == []
        assert [[n[:3] for n in p] for p in got[:3]] == [cut(want[0], tempos)] + want[1:]
        assert all(n[3] == loud for p, loud in zip(got, VOLUMES) for n in p)

        got_tempos, got = reader("game", report["mml"])  # the MML@ text, as the game reads it
        assert got_tempos == tempos and [heard(p, loud) for p, loud in zip(got, VOLUMES)] == want


@pytest.mark.parametrize("text", [
    "MML@t150l8cde4.&e16r8>c<b+c-n60,o3v12a2&a8g+f#,l16.ff+g-&g-v0r4dv8e;",
    "MML@o2l64cdefgab>c&c32.r1t60c1,,t200;",
    "MML@O5L3C<B-r12.N40,,;",
])
def test_reader_agrees_with_mabimmlemu(text):
    """Hand-written cases within docs/editor-spec.md section 3, where both readers follow it."""
    mml = read_mml(text)
    tempos, notes = reader("game", text)
    assert not mml.problems and tempos == mml.tempos
    assert notes[:len(mml.parts)] == [[(n.start, n.end, n.pitch, n.volume) for n in p] for p in mml.parts]
