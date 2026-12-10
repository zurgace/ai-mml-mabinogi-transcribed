import json
import random
from pathlib import Path

import mido
import pytest

from mabiscribe import convert
from mabiscribe.cli import main
from mabiscribe.midi import arrange, read_midi
from mabiscribe.mml import encode
from mabiscribe.read import read_part

EXAMPLES = Path(__file__).parent.parent / "examples"


def decode(mml):
    """Play one part's MML back: (start, end, MIDI pitch) per note and (tick, bpm) per tempo.

    A tied note, or a silent (v0) one right after the same pitch, continues the note before it.
    """
    notes, tempos, problems = read_part(mml)
    assert not problems, problems
    out = []
    for n in notes:
        if n.volume == 0:
            assert out and out[-1][1:] == (n.start, n.pitch), "a v0 note must continue the same pitch"
            out[-1] = (out[-1][0], n.end, n.pitch)
        else:
            out.append((n.start, n.end, n.pitch))
    return out, tempos


def parts(report):
    return report["mml"][4:-1].split(",")


def write_midi(path, *tracks, tempos=((0, 120),), ppq=480):
    """Tracks are lists of (start beat, length in beats, MIDI pitch); tempos are (beat, bpm)."""
    mid = mido.MidiFile(ticks_per_beat=ppq)
    conductor = mido.MidiTrack()
    mid.tracks.append(conductor)
    now = 0
    for beat, bpm in tempos:
        conductor.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=round(beat * ppq) - now))
        now = round(beat * ppq)
    for notes in tracks:
        track = mido.MidiTrack()
        mid.tracks.append(track)
        events = sorted([(round(s * ppq), 1, p) for s, _, p in notes]
                        + [(round((s + n) * ppq), 0, p) for s, n, p in notes])
        now = 0
        for tick, on, p in events:
            track.append(mido.Message("note_on" if on else "note_off", note=p, velocity=80, time=tick - now))
            now = tick
    mid.save(path)
    return path


def test_scale_is_spelled_compactly(tmp_path):
    src = write_midi(tmp_path / "scale.mid", [(i, 1, p) for i, p in enumerate([60, 62, 64, 65, 67, 69, 71, 72])])
    r = convert(src)
    assert r["mml"] == "MML@cdefgab>c,,;"
    assert r["chars"] == {"melody": 9, "chord1": 0, "chord2": 0}
    assert (r["min_rank"], r["changes"], r["duration_s"]) == ("Practice", [], 4.0)


def test_chords_mode_splits_melody_inner_voice_and_bass(tmp_path):
    triads = [(0, 4, p) for p in (60, 64, 67)] + [(4, 4, p) for p in (65, 69, 72)]
    r = convert(write_midi(tmp_path / "c.mid", triads), mode="chords")
    melody, inner, bass = (decode(t)[0] for t in parts(r))
    assert melody == [(0, 384, 67), (384, 768, 72)]
    assert [n[2] for n in inner] == [64, 69]
    assert [n[2] for n in bass] == [60, 65]


def test_higher_note_cuts_the_held_melody_note(tmp_path):
    r = convert(write_midi(tmp_path / "s.mid", [(0, 4, 60), (1, 1, 67)]))
    assert decode(parts(r)[0])[0] == [(0, 96, 60), (96, 192, 67)]


def test_melody_track_wins_over_a_higher_track(tmp_path):
    lead = [(i, 1, 60 + i) for i in range(4)]
    pad = [(0, 4, 79), (2, 1, 62)]  # a high held note, and a doubling of the lead's third note
    r = convert(write_midi(tmp_path / "m.mid", pad, lead), melody_track=2)
    assert [n[2] for n in decode(parts(r)[0])[0]] == [60, 61, 62, 63]
    assert r["changes"] == ["Left out 1 note that did not fit 1 one-note-at-a-time part."]


def test_out_of_range_notes_fold_by_octaves(tmp_path):
    r = convert(write_midi(tmp_path / "f.mid", [(0, 1, 120), (1, 1, 12)]))
    assert [n[2] for n in decode(parts(r)[0])[0]] == [108, 24]
    assert r["changes"] == ["Moved 2 notes by octaves into the playable range, o1c to o8c."]


def test_tempo_change_inside_a_note_goes_in_a_free_part(tmp_path):
    r = convert(write_midi(tmp_path / "t.mid", [(0, 1, 60), (1, 2, 62)], tempos=[(0, 100), (2, 150)]))
    assert (r["mml"], r["changes"]) == ("MML@t100cd2,r2t150,;", [])  # any part's t sets the tempo for all
    mmi = (tmp_path / "t.mmi").read_text(encoding="utf-8").splitlines()
    assert "tempo=0T100,192T150" in mmi and "mml-track=MML@t100cdt150&d,,,;" in mmi  # tied, as MabiIcco saves


def test_tempo_change_every_part_holds_a_note_across_splits_the_melody(tmp_path):
    held = [[(0, 4, 72), (4, 4, 74)], [(0, 4, 64), (4, 4, 65)], [(0, 4, 48), (4, 4, 50)]]
    src = write_midi(tmp_path / "h.mid", *held, tempos=[(0, 90), (2, 140), (3, 60), (6, 200)])
    r = convert(src, mode="chords")
    assert parts(r)[0] == "t90>c2t140v0ct60cv8d2t200v0d2"
    assert r["changes"] == ["Shortened 2 melody notes to end at a tempo change that every part "
                            "holds a note across, as MabiIcco does."]


def test_tempo_is_clamped_to_the_game_range(tmp_path):
    r = convert(write_midi(tmp_path / "t.mid", [(0, 1, 60)], tempos=[(0, 20)]))
    assert r["mml"] == "MML@t32c,,;" and r["tempo_bpm"] == 32
    assert r["changes"] == ["Clamped 1 tempo to the game's 32-255 BPM."]


def test_leading_empty_bars_are_removed(tmp_path):
    r = convert(write_midi(tmp_path / "e.mid", [(9, 1, 60)]))
    assert r["mml"] == "MML@rc,,;"
    assert r["changes"] == ["Removed 2 empty bars at the start."]


def test_triplets_survive_a_fine_grid(tmp_path):
    src = write_midi(tmp_path / "t.mid", [(i / 3, 1 / 3, p) for i, p in enumerate([60, 62, 64])])
    assert convert(src, grid=48)["mml"] == "MML@l12cde,,;"


def test_limits_split_the_song_into_scrolls_at_bar_lines(tmp_path):
    src = write_midi(tmp_path / "long.mid", [(i / 2, 0.5, 60 + i * 7 % 12) for i in range(32 * 8)])
    whole = convert(src)
    full = decode(parts(whole)[0])[0]
    r = convert(src, limits=[100])
    scrolls = r["scrolls"]
    assert len(scrolls) > 1 and r["mml"] == scrolls[0]["mml"] and r["limits"] == [100]
    assert r["chars"] == whole["chars"] and r["changes"][-1].startswith(f"Split the song into {len(scrolls)} scrolls")
    got, bar = [], 384  # a 4/4 bar
    for i, s in enumerate(scrolls, 1):
        melody = s["mml"][4:].split(",")[0]
        assert len(melody) <= 100 and s["chars"]["melody"] == len(melody)
        assert s["path"] == str(tmp_path / f"long-{i}.mmi") and Path(s["path"]).exists()
        offset = (s["bars"][0] - 1) * bar
        got += [(a + offset, b + offset, pitch) for a, b, pitch in decode(melody)[0]]
    assert got == full  # nothing lost: the scrolls in turn play the whole song
    assert [s["bars"][0] for s in scrolls[1:]] == [s["bars"][1] + 1 for s in scrolls[:-1]]
    assert scrolls[0]["start_s"] == 0 and scrolls[-1]["end_s"] == whole["duration_s"]


def test_a_song_that_fits_is_one_scroll(tmp_path):
    src = write_midi(tmp_path / "short.mid", [(0, 1, 60), (1, 1, 64)])
    r = convert(src, rank="1")
    assert r["scrolls"] == [{"path": str(tmp_path / "short.mmi"), "mml": "MML@ce,,;",
                             "chars": {"melody": 2, "chord1": 0, "chord2": 0}, "bars": [1, 1],
                             "start_s": 0.0, "end_s": 1.0}]
    assert not (tmp_path / "short-1.mmi").exists() and r["changes"] == []


def test_each_scroll_starts_with_the_tempo_in_force(tmp_path):
    from mabiscribe import window
    from mabiscribe.midi import Note
    parts_ = [[Note(0, 96, 60), Note(384, 480, 62), Note(800, 900, 64)]]
    tempos = [(0, 90), (300, 150), (850, 120)]
    p, t = window(parts_, tempos, 384, 768)
    assert p == [[Note(0, 96, 62)]] and t == [(0, 150)]
    p, t = window(parts_, tempos, 768, 1152)
    assert p == [[Note(32, 132, 64)]] and t == [(0, 150), (82, 120)]
    p, t = window([[Note(0, 500, 60), Note(500, 600, 62)]], [(0, 120)], 384, 768)
    assert p == [[Note(116, 216, 62)]] and t == []  # the note begun in the scroll before is not played again


def test_a_bar_over_the_limits_says_to_choose_a_higher_rank(tmp_path):
    src = write_midi(tmp_path / "busy.mid", [(i / 4, 0.25, 60 + i % 12) for i in range(16)])
    with pytest.raises(ValueError, match="bar 1 alone is over these limits"):
        convert(src, limits=[5])


def test_rank_sets_limits_and_bad_ranks_fail(tmp_path):
    src = write_midi(tmp_path / "r.mid", [(0, 1, 60)])
    assert convert(src, rank="f")["limits"] == [400, 200, 100]
    assert convert(src, rank=3)["limits"] == [1100, 600, 350]
    assert convert(src, rank="practice")["limits"] == [200, 100, 0]
    assert convert(src, rank=1, exclude_song=True)["limits"] == [1600, 1200, 900]
    with pytest.raises(ValueError):
        convert(src, rank="Z")
    with pytest.raises(ValueError):
        convert(src, rank=1, limits=[10])
    with pytest.raises(ValueError):
        convert(src, tmp_path / "r.txt")


def test_mmi_file_matches_the_editor_layout(tmp_path):
    src = write_midi(tmp_path / "m.mid", [(0, 1, 60), (1, 1, 64)], [(0, 2, 48)], tempos=[(0, 100)])
    r = convert(src, mode="chords", title="My  Song\n", exclude_song=True)
    assert r["output_path"] == str(tmp_path / "m.mmi")
    assert (tmp_path / "m.mmi").read_text(encoding="utf-8") == (
        "[mml-score]\nversion=1\ntitle=My Song\nauthor=\ntime=4/4\ntempo=0T100\n"
        "mml-track=MML@t100ce,,<c2,;\nname=Track1\nprogram=21\nsongProgram=-2\npanpot=64\nvisible=true\n")


def test_mne_file_matches_the_editor_layout(tmp_path):
    src = write_midi(tmp_path / "m.mid", [(i / 2, 0.5, 48 + i * 5 % 36) for i in range(64)])
    r = convert(src, tmp_path / "m.mne", mode="chords", title="My  Song\n")
    text = (tmp_path / "m.mne").read_text(encoding="utf-8")
    lines = text.split("\n")
    assert lines[:3] == ["// FORMAT: MNE", "// MODE: mabinogi", "// TITLE: My Song"]
    assert "// PART 1 INSTRUMENT: 21" in lines and "// BEAT: 4/4" in lines
    body = [line for line in lines if line and not line.startswith("//")]
    assert len(body[0]) == 74 and text.endswith(",;\n")  # 70 characters a line, like MNE writes
    assert "".join(body) == r["mml"][:-1] + ",;"


def test_cli_prints_json(tmp_path, capsys):
    src = write_midi(tmp_path / "s.mid", [(0, 1, 60)])
    assert main([str(src), "--json", "--mode", "chords"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["mml"] == "MML@c,,;" and r["tracks"] == [{"index": 1, "name": "", "notes": 1}]


def test_cli_reports_errors(tmp_path, capsys):
    bad = tmp_path / "bad.mid"
    bad.write_text("not a midi file")
    assert main([str(bad), "--json"]) == 1
    assert "error" in json.loads(capsys.readouterr().out)
    with pytest.raises(ValueError):
        convert(tmp_path / "song.txt")
    with pytest.raises(ValueError):
        convert(write_midi(tmp_path / "s.mid", [(0, 1, 60)]), separate=True)


@pytest.mark.parametrize("seed", range(5))
def test_random_music_plays_back_exactly(tmp_path, seed):
    rnd = random.Random(seed)
    tracks = [[(rnd.randrange(64) / rnd.choice([2, 3, 4]), rnd.choice([0.25, 1 / 3, 0.5, 1.5, 4]),
                rnd.randrange(10, 125)) for _ in range(60)] for _ in range(3)]
    changes = sorted((rnd.randrange(256) / 4, rnd.randrange(20, 300)) for _ in range(8))
    src = write_midi(tmp_path / "r.mid", *tracks, tempos=[(0, 90)] + changes)
    notes, tempos, beat, _ = read_midi(src)
    arranged, tempos, _ = arrange(notes, tempos, "chords", grid=8)
    for game in (True, False):
        texts, _ = encode(arranged, tempos, game)
        played = [decode(text) for text in texts]
        for part, (got, _) in zip(arranged, played):
            assert got == [(n.start, n.end, n.pitch) for n in part]
        assert sorted(t for _, ts in played for t in ts) == tempos  # each change exactly once


@pytest.mark.parametrize("mode", ["melody", "chords"])
def test_examples_match_their_saved_output(tmp_path, mode):
    out = tmp_path / "twinkle.mmi"
    convert(EXAMPLES / "twinkle.mid", out, mode=mode, title="Twinkle Twinkle Little Star")
    assert out.read_text(encoding="utf-8") == (EXAMPLES / f"twinkle-{mode}.mmi").read_text(encoding="utf-8")
