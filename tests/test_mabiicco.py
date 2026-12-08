"""Opt-in: check mabiscribe's files and MML with MabiIcco's own parser.

Runs only when MABIICCO_SRC points to a MabiIcco (mmlTools) checkout and a JDK 17+ is installed:
    MABIICCO_SRC=~/src/mmlTools-EN pytest tests/test_mabiicco.py
"""
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from mabiscribe import convert
from mabiscribe.midi import TPQN, arrange, read_midi
from test_mabiscribe import EXAMPLES, write_midi

SRC = os.environ.get("MABIICCO_SRC")
pytestmark = pytest.mark.skipif(not SRC or not shutil.which("javac"),
                                reason="set MABIICCO_SRC to a MabiIcco checkout to run")
EXPORTS = ["--add-exports", "java.desktop/com.sun.media.sound=ALL-UNNAMED",
           "--add-exports", "java.desktop/sun.swing=ALL-UNNAMED"]


@pytest.fixture(scope="module")
def mabiicco(tmp_path_factory):
    """Compile MabiIccoCheck against the checkout; return a function that runs it."""
    out = tmp_path_factory.mktemp("mabiicco")
    cp = os.pathsep.join([str(out)] + [str(j) for j in Path(SRC, "lib").rglob("*.jar")])
    subprocess.run(["javac", "-nowarn", "-d", str(out), "-cp", cp, *EXPORTS, "-sourcepath", str(Path(SRC, "src")),
                    str(Path(__file__).with_name("MabiIccoCheck.java"))], check=True, capture_output=True)

    def run(*args):
        lines = subprocess.run(["java", "-cp", cp, *EXPORTS[:2], "MabiIccoCheck", *args], cwd=SRC,
                               check=True, capture_output=True, text=True).stdout.splitlines()
        tempos, notes, game = [], [[], [], [], []], None
        for line in lines:
            kind, _, rest = line.partition(" ")
            if kind == "tempo":
                tempos.append(tuple(map(int, rest.split())))
            elif kind == "note":
                part, start, end, note, volume = map(int, rest.split())
                notes[part].append((start, end, note + 12, volume))  # MabiIcco counts notes like n: MIDI - 12
            elif kind == "game":
                game = rest
        return tempos, notes, game
    return run


def heard(notes):
    """Notes as the game plays them: a silent (v0) note right after the same pitch continues it."""
    out = []
    for start, end, pitch, volume in notes:
        if volume == 0 and out and out[-1][1:] == (start, pitch):
            out[-1] = (out[-1][0], end, pitch)
        else:
            assert volume == 8
            out.append((start, end, pitch))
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
def test_mabiicco_reads_back_every_note_and_tempo(tmp_path, mabiicco, mode):
    for src in songs(tmp_path):
        report = convert(src, tmp_path / f"{src.stem}.mmi", mode=mode)
        notes, tempos, beat, _ = read_midi(src)
        parts, tempos, _ = arrange(notes, tempos, mode, TPQN // 4, beat=beat)
        want = [[(n.start, n.end, n.pitch) for n in p] for p in parts] + [[]] * (3 - len(parts))

        got_tempos, got, game = mabiicco("mmi", report["output_path"])  # the file, as MabiIcco opens it
        assert got_tempos == tempos and got[3] == [] and game
        assert [[n[:3] for n in p] for p in got[:3]] == want and all(n[3] == 8 for p in got for n in p)

        got_tempos, got, _ = mabiicco("game", report["mml"])  # the MML@ text, as the game reads it
        assert got_tempos == tempos and [heard(p) for p in got[:3]] == want
