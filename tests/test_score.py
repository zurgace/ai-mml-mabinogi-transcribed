"""Scores: reading and saving .mmi and .mne files, and volumes in MML (docs/editor-spec.md, sections 4 and 6)."""
import random

import pytest

from mabiscribe.cli import main
from mabiscribe.midi import Note, arrange, read_midi
from mabiscribe.mml import clipboard_six, encode
from mabiscribe.read import read_mml
from mabiscribe.score import Score, read_score, save_mml, save_score, score_from
from test_mabiscribe import EXAMPLES, write_midi


def plain(parts):
    return [[(n.start, n.end, n.pitch, n.volume) for n in p] for p in parts]


def random_parts(tmp_path, seed, volumes):
    rnd = random.Random(seed)
    tracks = [[(rnd.randrange(64) / rnd.choice([2, 4]), rnd.choice([0.25, 0.5, 1.5, 4]), rnd.randrange(30, 100))
               for _ in range(40)] for _ in range(3)]
    changes = sorted((rnd.randrange(128) / 4, rnd.randrange(40, 250)) for _ in range(6))
    notes, tempos, _, _ = read_midi(write_midi(tmp_path / "r.mid", *tracks, tempos=[(0, 90)] + changes))
    parts, tempos, _ = arrange(notes, tempos, "chords", grid=8)
    for p in parts:
        for n in p:
            n.volume = rnd.choice(volumes)
    return parts, tempos


def test_encode_writes_volume_changes():
    part = [Note(0, 96, 60), Note(96, 192, 62, volume=12), Note(192, 288, 64, volume=12), Note(288, 384, 65)]
    assert encode([part])[0][0] == "cv12dev8f"


@pytest.mark.parametrize("seed", range(4))
def test_game_text_keeps_volumes_across_tempo_splits(tmp_path, seed):
    parts, tempos = random_parts(tmp_path, seed, range(1, 16))  # no v0 notes, which would look like splits
    heard = []
    for p in read_mml("MML@" + ",".join(encode(parts, tempos)[0]) + ";").parts:
        out = []
        for n in p:  # a silent (v0) note right after the same pitch is the rest of a split note
            if n.volume == 0 and out and (out[-1].end, out[-1].pitch) == (n.start, n.pitch):
                out[-1].end = n.end
            else:
                out.append(n)
        heard.append(out)
    assert plain(heard) == plain(parts)


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("kind", [".mmi", ".mne"])
def test_saved_scores_read_back_exactly(tmp_path, seed, kind):
    parts, tempos = random_parts(tmp_path, seed, [0, 3, 8, 8, 15])
    score = Score("A  song\n", "Me", (3, 4), tempos, parts, "Lead", 5, exclude_song=True)
    save_score(score, tmp_path / f"s{kind}")
    got, texts, problems = read_score(tmp_path / f"s{kind}")
    assert not problems and len(texts) == 3
    assert plain(got.parts) == plain(parts) and got.tempos == tempos
    assert (got.title, got.author, got.beat, got.program) == ("A song", "Me", (3, 4), 5)
    if kind == ".mmi":  # .mne files keep neither
        assert (got.name, got.exclude_song) == ("Lead", True)


@pytest.mark.parametrize("mode", ["melody", "chords"])
def test_reads_the_examples(mode):
    score, _, problems = read_score(EXAMPLES / f"twinkle-{mode}.mmi")
    notes, tempos, beat, _ = read_midi(EXAMPLES / "twinkle.mid")
    parts, tempos, _ = arrange(notes, tempos, mode, 24, beat=beat)
    assert not problems and score.tempos == tempos
    assert plain(score.parts) == plain(parts + [[]] * (3 - len(parts)))
    assert score.title == "Twinkle Twinkle Little Star"


def test_mmi_problems(tmp_path):
    path = tmp_path / "s.mmi"
    path.write_bytes("\n".join([
        "[mml-score]", "version=1", "title=テスト", "author=Me", "time=3/4", "tempo=0T100,96T90", "marker=0",
        "mml-track=MML@t100cde,e,g,a;", "name=Lead", "program=5", "songProgram=-2", "panpot=64", "visible=true",
        "mml-track=MML@c,,,;", "name=Track2",
    ]).encode("cp932"))  # a Japanese editor's Shift_JIS
    score, texts, problems = read_score(path)
    assert [m for _, _, m in problems] == [
        "ignored what it does not know: marker",
        "only the first of its 2 tracks is read",
        "the song part is not read yet, so it is left out",
        "the tempo line disagrees with the MML's tempo changes; the MML's are used",
    ]
    assert (score.title, score.beat, score.name, score.program, score.exclude_song) == ("テスト", (3, 4), "Lead", 5, True)
    assert texts == ["t100cde", "e", "g"] and score.tempos == [(0, 100)]


def test_mne_problems(tmp_path):
    path = tmp_path / "s.mne"
    path.write_text("// FORMAT: MNE\n// MODE: maplestory2\n// TITLE: T\n// BEAT: 6/8\n// PART 1 INSTRUMENT: 3\n"
                    "MML@cd\nef,g,;\nMML@a,,;\n", encoding="utf-8")
    score, texts, problems = read_score(path)
    assert [m for _, _, m in problems] == ["the file is made for maplestory2, not Mabinogi",
                                           "only the first of its 2 parts' MML is read"]
    assert (score.title, score.beat, score.program) == ("T", (6, 8), 3)
    assert [n.pitch for n in score.parts[0]] == [60, 62, 64, 65]  # the MML goes on across lines


def test_broken_files_are_problems_not_failures(tmp_path):
    path = tmp_path / "s.mmi"
    path.write_text("title=x\ntime=x\n", encoding="utf-8")
    score, texts, problems = read_score(path)
    assert [m for _, _, m in problems] == ["the file does not start with [mml-score]",
                                           "the time signature 'x' is not like 3/4, so 4/4 is used",
                                           "there is no MML@ text in it"]
    assert score.parts == [[], [], []] and score.beat == (4, 4)
    with pytest.raises(ValueError):
        read_score(tmp_path / "s.mid")
    with pytest.raises(ValueError):
        save_score(score, tmp_path / "s.txt")


def test_six_parts_are_two_tracks_in_a_file_and_the_first_is_the_mabi_parts(tmp_path):
    six = score_from("MML@t90c,d,a,e,f,g;")  # three high parts, then three low ones: chord 2, extra 1, extra 2
    assert six.named == 6 and six.texts == ["t90c", "d", "e", "f", "g", "a"]
    assert clipboard_six(six.texts) == "MML@t90c,d,a,e,f,g;"
    six.program, six.beat = 3, (3, 4)
    path = tmp_path / "s.mmi"
    save_score(six, path, six.texts)
    text = path.read_text()
    assert [line for line in text.splitlines() if line.startswith(("mml-track", "name", "program"))] == [
        "mml-track=MML@t90c,d,e,;", "name=Track1", "program=3", "mml-track=MML@f,g,a,;", "name=Extra parts", "program=3"]
    score, texts, problems = read_score(path)
    assert texts == six.texts and score.parts == six.parts and not problems
    assert (score.program, score.beat, score.tempos) == (3, (3, 4), [(0, 90)])
    save_mml("MML@t90c,d,a,e,f,g;", path)  # pasted
    assert read_score(path)[1] == six.texts

    path.write_text(text.replace("MML@f,g,a,;", "MML@f,g,a,gg;"))  # a song part added in another editor
    score, texts, problems = read_score(path)
    assert texts == six.texts and [m for _, _, m in problems] == ["the song part is not read yet, so it is left out"]
    path.write_text(text.replace("Extra parts", "Drums"))  # any other second track is another instrument's
    assert len(read_score(path)[0].parts) == 3 and "only the first of its 2 tracks" in read_score(path)[2][0][2]
    with pytest.raises(ValueError, match="save a score with six as .mmi"):
        save_score(six, tmp_path / "s.mne", six.texts)


def test_check_takes_the_song_part_setting_from_the_file(tmp_path, capsys):
    path = tmp_path / "s.mmi"
    for program, rank in ((-1, "F"), (-2, "Practice")):  # 220 characters fit Practice only without the song part
        path.write_text(f"[mml-score]\nmml-track=MML@{'c' * 220},,,;\nsongProgram={program}\n", encoding="utf-8")
        assert main(["check", str(path)]) == 0
        assert f"fits rank {rank}" in capsys.readouterr().out


@pytest.mark.parametrize("kind", [".mmi", ".mne"])
def test_pasted_mml_is_saved_as_written(tmp_path, kind):
    # Musical Nexus copies one part as game MML: here with a tempo in chord 1 and a line break.
    pasted = "MML@t130v12l8cde\n>c,r2t90v10e2,o2c1;\n"
    path = tmp_path / f"pasted{kind}"
    save_mml(pasted, path)
    score, texts, problems = read_score(path)
    assert texts == ["t130v12l8cde>c", "r2t90v10e2", "o2c1"] and not problems
    assert score.tempos == [(0, 130), (192, 90)]  # r2 is two quarter notes of 96 ticks
    assert score.title == "pasted"
    assert read_mml(pasted).parts == score.parts

    with pytest.raises(ValueError, match="no MML@"):
        save_mml("just some text", tmp_path / "x.mmi")
    with pytest.raises(ValueError, match="one part at a time"):
        save_mml("MML@c,,; MML@d,,;", tmp_path / "x.mmi")
    with pytest.raises(ValueError, match=".mmi or .mne"):
        save_mml(pasted, tmp_path / "x.txt")
