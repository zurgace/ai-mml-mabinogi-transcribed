import json
import random
from pathlib import Path

import mido
import pytest

from mabiscribe import Song, convert, instruments
from mabiscribe.cli import main, summary
from mabiscribe.midi import Note, arrange, name_rank, read_midi, uncovered, voices
from mabiscribe.mml import encode
from mabiscribe.read import read_part
from mabiscribe.score import read_score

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


def test_the_notes_no_part_takes_are_kept_and_split_into_lines(tmp_path):
    song = Song(write_midi(tmp_path / "c.mid", [(0, 4, p) for p in (48, 55, 60, 64, 67)]))
    song.arrange(mode="chords")  # the tune 67, the higher backing part 64, the low one 48
    assert sorted(n.pitch for n in song.left_out) == [55, 60]
    lines = voices([Note(0, 96, 60), Note(0, 192, 64), Note(96, 192, 62), Note(192, 288, 59)])
    assert [[n.pitch for n in line] for line in lines] == [[64, 59], [60, 62]]  # each note whole


def test_uncovered_gives_the_pieces_no_line_plays():
    held, line = [Note(0, 96, 60), Note(0, 48, 64)], [Note(0, 24, 60), Note(48, 72, 60), Note(0, 96, 62)]
    line += [Note(200, 300, 60), Note(200, 300, 64)]  # the same pitches later on change nothing
    assert uncovered(held, line) == [Note(24, 48, 60), Note(72, 96, 60), Note(0, 48, 64)]
    assert uncovered(held, line, held) == [] and uncovered(held) == held


def test_extra_parts_play_the_rest_of_held_notes_and_nothing_an_edit_took_away():
    notes = [Note(0, 384, 60), Note(192, 384, 72), Note(384, 768, 62)]  # the C is cut short by the higher one
    unsure = [Note(0, 96, 60), Note(0, 96, 55), Note(600, 900, 50), Note(900, 960, 50)]
    six = lambda edits=(): arrange(notes, [], "six", edits=edits, unsure=unsure)[0]  # noqa: E731
    more = [Note(0, 96, 55, volume=4), Note(600, 768, 50, volume=4)]  # not the C, nor past the song's end
    assert six()[:3] == arrange(notes, [], "chords")[0]
    assert six()[3:] == [[more[0], Note(192, 384, 60, volume=4), more[1]], [], []]
    assert six([{"first": 1, "last": 1, "part": "melody", "choice": "leave_out"}])[3:] == [more, [], []]


def test_six_parts_hold_a_note_across_a_change_of_speed(tmp_path):
    report = convert(write_midi(tmp_path / "s.mid", [(0, 4, p) for p in (48, 67, 76)], tempos=[(0, 100), (2, 60)]),
                     mode="six")
    assert report["mml_six"] == "MML@t100>e2t60&e2,v5g1,,v5<c1,,;"
    assert report["mml"] == "MML@t100>e2t60v0e2,v5g1,v5<c1;"  # all Mabinogi can do: the rest of it is silent


def test_the_backing_is_softer_stays_under_the_tune_and_leaves_out_what_clashes_with_it():
    tune = [Note(0, 384, 72, 1), Note(384, 768, 72, 1), Note(768, 1056, 72, 1), Note(1056, 1152, 73, 1)]
    notes = tune + [Note(0, 384, p, 2) for p in (76, 47, 45)]  # the E goes under the tune; the B clashes with it
    notes += [Note(384, 768, p, 2) for p in (58, 45)]  # the A sharp clashes with the bass
    notes += [Note(768, 1152, 60, 2)]  # clashes with the tune, but only for its last quarter

    def play(mode="chords", *edits):
        parts, _, log = arrange(notes, [], mode, melody_track=1,
                                edits=[dict(first=1, last=3, part=part, choice="leave_out") for part in edits])
        return [[(n.start, n.end, n.pitch, n.volume) for n in p] for p in parts], log
    parts, log = play()
    high, low = [(0, 384, 64, 5)], [(0, 384, 45, 5), (384, 768, 45, 5), (768, 1152, 60, 5)]
    assert parts == [[(n.start, n.end, n.pitch, 8) for n in tune], high, low]
    assert sorted((n.pitch, n.volume) for n in log["left_out"]) == [(47, 4), (58, 4)] and log["dropped"] == 2
    # Leaving one part out changes nothing in the others
    assert play("chords", "melody")[0] == [[], high, low] and play("chords", "chord2")[0] == [parts[0], high, []]
    # The extra parts bring back neither the clashes nor the E, where the song has it or moved down
    for edits in ((), ("chord1",)):
        six, log = play("six", *edits)
        assert six[3:] == [[], [], []] and log["dropped"] == 2 + len(edits)


def test_the_backing_keeps_major_sevenths_and_leaves_out_flat_ninths():
    def play(*low):
        return [[n.pitch for n in p] for p in arrange([Note(0, 384, p) for p in (82, *low)], [], "chords")[0]]
    assert play(59) == [[82], [], [59]]  # B under A sharp, the chord Ichika Nito's I Miss You is built on
    assert play(69) == play(57) == [[82], [], []]  # A under A sharp, in any octave
    # Judged where it sounds, under the tune: a C sharp over its C ends a major seventh below, a B right beside it
    tune = [Note(0, 384, 72, 1)]

    def high(p):
        return arrange(tune + [Note(0, 384, p, 2), Note(0, 384, 52, 2)], [], "chords", melody_track=1)[0][1]
    assert [n.pitch for n in high(73 + 12)] == [61] and high(83) == []


def test_quick_slides_in_a_recording_go_just_before_their_note():
    notes = [Note(0, 90, 70), Note(98, 104, 68), Note(104, 192, 70),  # at 120 a minute, 192 ticks are a second
             Note(192, 288, 65), Note(192, 288, 67),  # together: a chord, not a slide
             Note(290, 300, 61), Note(300, 384, 65),  # further away than a slide goes
             Note(386, 480, 63), Note(394, 480, 65)]  # too long for a slide
    tune = lambda **kind: [(n.start, n.end, n.pitch) for n in arrange(notes, [], "melody", 24, **kind)[0][0]]  # noqa: E731
    assert tune(recording=True) == [(0, 90, 70), (90, 96, 68), (96, 192, 70), (192, 288, 67), (288, 384, 65),
                                    (384, 480, 65)]
    assert (90, 96, 68) not in tune()  # a MIDI file's notes stay as written
    # No room before the very first note, and a slide into a note under the tune: only Full music plays those
    more = [Note(0, 8, 68), Note(8, 96, 70), Note(96, 192, 72), Note(98, 106, 58), Note(106, 192, 60)]
    parts, _, log = arrange(more, [], "chords", 24, recording=True)
    assert [[(n.start, n.pitch) for n in p] for p in parts] == [[(0, 70), (96, 72)], [], [(96, 60)]]
    assert [(n.start, n.pitch) for n in log["left_out"]] == [(0, 68), (96, 58)] and log["dropped"] == 2
    # A slide into a note an edit took away goes with it
    edits = [dict(first=1, last=1, part="melody", choice="leave_out")]
    assert arrange(more[:2], [], "melody", 24, recording=True, edits=edits)[2]["left_out"] == []


def test_the_backing_stays_softer_than_a_tune_that_gets_louder():
    notes = [Note(b * 384, b * 384 + 384, p, volume=v) for b, v in enumerate((5, 8, 11)) for p in (72, 64, 60, 48)]
    parts, _, log = arrange(notes, [], "chords")
    assert [[n.volume for n in p] for p in parts] == [[5, 8, 11], [3, 5, 7], [3, 5, 7]]
    assert sorted(n.volume for n in log["left_out"]) == [2, 4, 6]


def test_six_mode_adds_three_parts_and_leaves_the_mabi_parts_alone(tmp_path, capsys):
    song = write_midi(tmp_path / "s.mid", [(b, 1, p) for b in range(32) for p in (36, 43, 48, 52, 55, 60, 64)],
                      tempos=[(0, 90), (5.5, 140)])
    three, six = convert(song, mode="chords", limits=[30] * 3), convert(song, mode="six", limits=[30] * 3)
    assert len(three["scrolls"]) > 1 and all(three[k] == six[k] for k in ("mml", "scrolls", "min_rank", "limits"))
    assert list(six["chars"]) == ["melody", "chord1", "chord2", "extra1", "extra2", "extra3"]
    assert six["mml_six"].count(",") == 5 and "mml_six" not in three
    # In the text the three high parts come first, then the three low ones.
    assert [read_part(part)[0][0].pitch for part in six["mml_six"][4:-1].split(",")] == [64, 60, 52, 36, 43, 48]
    score, texts, problems = read_score(six["output_path"])
    assert not problems and [p[0].pitch for p in score.parts] == [64, 60, 36, 43, 48, 52] and len(texts) == 6
    assert any("Left out 32 notes" in line and "6 parts" in line for line in six["changes"])  # the G, one a beat
    with pytest.raises(ValueError, match="needs a .mmi"):
        convert(song, tmp_path / "s.mne", mode="six")
    fitted = convert(song, mode="six", instrument=0)  # the Lute can't play the low notes, so those move, in every part
    low = instruments.instrument(0).low
    assert all(n.pitch >= low for p in read_score(fitted["output_path"])[0].parts for n in p)

    assert main([str(song), "--mode", "six"]) == 0
    assert "Extra parts, which Mabinogi can't play: extra 1 " in capsys.readouterr().out
    assert main(["check", str(tmp_path / "s.mmi")]) == 0
    assert "Extra parts, which Mabinogi can't play: extra 1 " in capsys.readouterr().out


def test_higher_note_cuts_the_held_melody_note(tmp_path):
    r = convert(write_midi(tmp_path / "s.mid", [(0, 4, 60), (1, 1, 67)]))
    assert decode(parts(r)[0])[0] == [(0, 96, 60), (96, 192, 67)]


def tune(notes, **options):
    return [(n.start, n.end, n.pitch) for n in arrange(notes, [], "chords", **options)[0][0]]


def test_a_recordings_tune_steps_down_while_its_last_note_rings():
    ringing = [Note(0, 384, 76), Note(96, 384, 72), Note(192, 384, 60)]  # a little lower, then much lower
    assert tune(ringing, recording=True) == [(0, 96, 76), (96, 384, 72)]
    assert tune(ringing) == [(0, 384, 76)]  # a MIDI file's notes don't ring on: the held note is the tune


def test_low_backing_stays_out_of_the_gaps_in_a_recordings_tune():
    high = [Note(b * 96, b * 96 + 48, 76, 1) for b in range(8)]
    low = [Note(b * 96 + 48, b * 96 + 96, p, 2) for b in (1, 3, 5) for p in (45, 40)]  # under the 45 there is a 40
    assert {p for _, _, p in tune(high + low, recording=True)} == {76}
    assert {p for _, _, p in tune(high + low)} == {76, 45}
    assert {n.pitch for n in arrange(high + low, [], "chords", recording=True)[0][2]} == {40}  # the bass still has it
    assert len(tune([Note(n.start, n.end, 40) for n in high], recording=True)) == 8  # a low tune is still a tune
    sung = high + [Note(144, 192, 50, 1)]
    assert (144, 192, 50) in tune(sung + low, melody_track=1, recording=True)  # so is what the singer sings


def test_a_recordings_short_note_lasts_a_step_unless_another_starts_in_it():
    assert tune([Note(0, 8, 72), Note(24, 96, 70)], recording=True) == [(0, 24, 72), (24, 96, 70)]
    assert tune([Note(0, 8, 72), Note(10, 96, 70)], recording=True) == [(0, 96, 70)]
    assert tune([Note(0, 8, 72), Note(24, 96, 70)]) == [(24, 96, 70)]


def test_melody_track_wins_over_a_higher_track(tmp_path):
    lead = [(i, 1, 60 + i) for i in range(4)]
    pad = [(0, 4, 79), (2, 1, 62)]  # a high held note, and a doubling of the lead's third note
    r = convert(write_midi(tmp_path / "m.mid", pad, lead), melody_track=2)
    assert [n[2] for n in decode(parts(r)[0])[0]] == [60, 61, 62, 63]
    assert r["changes"] == ["Left out 1 note played at the same time as others: each part plays one note at a time, "
                            "and this score has 1 part. Mabi parts keeps more of them."]


def name_tracks(path, *names):
    """Give write_midi's tracks names. A bytes name is stored as those bytes, as Japanese and
    Korean editors write them."""
    mid = mido.MidiFile(path)
    for track, name in zip(mid.tracks[1:], names):
        name = name.decode("latin1") if isinstance(name, bytes) else name  # mido writes names as Latin-1
        track.insert(0, mido.MetaMessage("track_name", name=name))
    mid.save(path)
    return path


@pytest.mark.parametrize("name, rank", [
    ("Vocal", 2), ("VOX", 2), ("Singer", 2), ("ボーカル", 2), ("歌", 2), ("보컬", 2),
    ("Lead Vocal", 3), ("Main Vox", 3), ("Melody", 3), ("メロディ", 3), ("멜로디", 3),
    ("Synth Lead", 1), ("Lead Guitar", 1),
    ("Backing Vocals", 0), ("Chorus", 0), ("Vocal Harmony", 0), ("コーラス", 0), ("백보컬", 0),
    ("Voice Oohs", 0), ("Strings", 0), ("Piano", 0), ("Single Coil Gtr", 0), ("Melodica", 0),
])
def test_track_names_that_mark_the_melody(name, rank):
    assert name_rank(name)[0] == rank


def test_a_vocal_track_by_name_wins_over_higher_strings(tmp_path):
    strings = [(0, 8, 84)]
    vocal = [(i, 1, 60 + i) for i in range(8)]
    src = name_tracks(write_midi(tmp_path / "v.mid", strings, vocal), "Strings", "Lead Vocal")
    r = convert(src)
    assert [n[2] for n in decode(parts(r)[0])[0]] == list(range(60, 68))
    assert r["melody"] == {"track": 2, "name": "Lead Vocal", "why": "its name says it is the lead singer",
                           "silent": []}
    assert summary(r)[2:4] == [
        '- The melody is track 2, "Lead Vocal", because its name says it is the lead singer.',
        "- To take the melody from another track, use --melody-track and the track's number. "
        "--json lists the tracks."]


def test_the_lead_vocal_wins_over_backing_vocals(tmp_path):
    backing = [(i, 1, 72 + i) for i in range(8)]
    vocal = [(i, 1, 60 + i) for i in range(8)]
    src = name_tracks(write_midi(tmp_path / "b.mid", backing, vocal), "Backing Vocals", "Vocal")
    assert convert(src)["melody"]["track"] == 2


def test_two_tracks_named_alike_keep_the_highest_note(tmp_path):
    src = name_tracks(write_midi(tmp_path / "a.mid", [(0, 4, 72)], [(0, 4, 60)]), "Vocal 1", "Vocal 2")
    r = convert(src)
    assert r["melody"] is None and decode(parts(r)[0])[0] == [(0, 384, 72)]
    assert not any("--melody-track" in line for line in summary(r))


def test_a_track_that_plays_only_a_few_notes_is_not_taken(tmp_path):
    src = name_tracks(write_midi(tmp_path / "f.mid", [(0, 40, 72)], [(0, 1, 60)]), "Pad", "Vocal")
    assert convert(src)["melody"] is None


def test_the_other_tracks_fill_where_the_named_track_is_silent(tmp_path):
    vocal = [(0, 4, 60), (12, 4, 62)]  # silent in bars 2 and 3
    flute = [(0, 16, 72)] + [(i, 1, 67) for i in range(4, 12)]
    src = name_tracks(write_midi(tmp_path / "s.mid", flute, vocal), "Flute", "Vocal")
    r = convert(src)
    assert [n[2] for n in decode(parts(r)[0])[0]] == [60] + [67] * 8 + [62]
    assert r["melody"]["silent"] == ["bars 2-3 (0:02-0:06)"]
    assert not any("No singing" in c for c in r["changes"])
    assert summary(r)[2].endswith("Where it is silent for a bar or more (bars 2-3 (0:02-0:06)), "
                                  "the melody follows the other tracks.")


def test_a_chosen_melody_track_is_kept_as_it_is(tmp_path):
    src = name_tracks(write_midi(tmp_path / "c.mid", [(0, 8, 72)], [(0, 8, 60)]), "Flute", "Vocal")
    r = convert(src, melody_track=1)
    assert r["melody"] is None and decode(parts(r)[0])[0] == [(0, 768, 72)]


def test_japanese_and_korean_track_names_are_read(tmp_path):
    notes = [(0, 8, 60)]
    src = name_tracks(write_midi(tmp_path / "j.mid", notes, notes, notes, notes), "メロディ".encode("cp932"),
                      "보컬".encode("euc-kr"), "歌".encode("utf-8"), "Mélodie".encode("latin1"))
    assert [t["name"] for t in read_midi(src)[3]] == ["メロディ", "보컬", "歌", "Mélodie"]


def test_out_of_range_notes_fold_by_octaves(tmp_path):
    r = convert(write_midi(tmp_path / "f.mid", [(0, 1, 120), (1, 1, 12)]))
    assert [n[2] for n in decode(parts(r)[0])[0]] == [108, 24]
    assert r["changes"] == ["Moved 2 notes too high or too low for the game up or down by octaves (the same "
                            "note, higher or lower), so the game can play them."]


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
    assert r["changes"] == ["Shortened 2 melody notes where the song changes speed: the game changes "
                            "speed only between notes."]


def test_tempo_is_clamped_to_the_game_range(tmp_path):
    r = convert(write_midi(tmp_path / "t.mid", [(0, 1, 60)], tempos=[(0, 20)]))
    assert r["mml"] == "MML@t32c,,;" and r["tempo_bpm"] == 32
    assert r["changes"] == ["Changed 1 speed change to fit the game's speeds, 32 to 255 beats a minute."]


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
        "mml-track=MML@t100ce,,v5<c2,;\nname=Track1\nprogram=21\nsongProgram=-2\npanpot=64\nvisible=true\n")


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
