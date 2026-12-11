"""The game's instruments: reading its sound file, finding it, and fitting a score to an instrument."""
import math
import struct

import pytest

import mabiscribe.instruments as ins
import mabiscribe.play as play
from mabiscribe import Song, convert
from mabiscribe.cli import main
from mabiscribe.read import read_mml
from mabiscribe.score import Score, read_score
from test_mabiscribe import write_midi
from test_play import needs_fluidsynth, peak


def chunk(cid, data):
    return cid + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)


def riff_list(kind, *parts):
    return chunk(b"LIST", kind + b"".join(parts))


def make_dls(path, instruments, rate=22050):
    """A small DLS sound bank in the layout the game's uses: [(bank, program, name)], one looped tone each."""
    n = rate // 10
    pcm = b"".join(struct.pack("<h", int(20000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(n))
    loop = round(rate / 440 * 40)
    found = []
    for bank, program, name in instruments:
        region = riff_list(b"rgn ", chunk(b"rgnh", struct.pack("<6H", 0, 127, 0, 127, 0, 0)),
                           chunk(b"wsmp", struct.pack("<IhhiII4I", 20, 69, 0, 0, 0, 1, 16, 0, n - loop, loop)),
                           chunk(b"wlnk", struct.pack("<HHII", 0, 0, 1, 0)))
        found.append(riff_list(b"ins ", chunk(b"insh", struct.pack("<III", 1, bank, program)),
                               riff_list(b"lrgn", region),
                               riff_list(b"INFO", chunk(b"INAM", name.encode("utf-8") + b"\0"))))
    wave = riff_list(b"wave", chunk(b"fmt ", struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)),
                     chunk(b"data", pcm))
    body = (b"DLS " + chunk(b"colh", struct.pack("<I", len(found))) + riff_list(b"lins", *found)
            + chunk(b"ptbl", struct.pack("<III", 8, 1, 0)) + riff_list(b"wvpl", wave))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(chunk(b"RIFF", body))
    return path


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A home folder of its own, so no test finds the real game or changes the real settings."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "WINEPREFIX"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(ins.sys, "platform", "linux")
    return home


def test_reads_the_instrument_list_of_a_dls_file(tmp_path):
    dls = make_dls(tmp_path / "s.dls", [(0, 0, "Lute"), (0, 21, "피아노"), (1 << 8, 5, "Other bank"),
                                        (0x80000000, 0, "Drums")])
    assert ins.read_dls(dls) == {0: "Lute", 21: "피아노"}
    (tmp_path / "x.dls").write_bytes(b"RIFF\0\0\0\0sfbk")
    with pytest.raises(ValueError, match="not a DLS"):
        ins.read_dls(tmp_path / "x.dls")


def test_the_game_file_names_and_lists_the_instruments():
    assert ins.instrument(0).name == "Lute" and ins.instrument(0).gm == 24  # a nylon guitar, not a piano
    assert ins.instrument(0, {0: "Lute (new)"}).name == "Lute (new)"
    assert ins.instrument(77).name == "Instrument 77"
    assert [i.number for i in ins.choices({21: "Piano", 0: "Lute", 77: "Drum set"})] == [0, 21, 77]
    assert ins.find("lute").number == 0 and ins.find("21").name == "Piano" and ins.find("Cel").number == 23
    assert ins.find("nothing") is None
    assert ins.note_name(60) == "o4c" and ins.note_name(27) == "o1d+"


@pytest.mark.parametrize("where", [
    ".local/share/Steam/steamapps/common/Mabinogi",
    ".local/share/Steam/steamapps/compatdata/212200/pfx/drive_c/Nexon/Library/mabinogi/appdata",
    "Games/mabinogi/drive_c/Nexon/Mabinogi",
    ".wine/drive_c/Program Files (x86)/Nexon/Mabinogi",
])
def test_finds_the_game_on_linux(home, where):
    assert ins.find_game_sounds() is None
    dls = make_dls(home / where / "mp3" / "MSXspirits.dls", [(0, 0, "Lute")])  # any case
    assert ins.find_game_sounds() == dls


def test_finds_the_game_where_lutris_installed_it(home, tmp_path):
    games = home / ".config/lutris/games"
    games.mkdir(parents=True)
    prefix = tmp_path / "somewhere else/mabinogi"
    (games / "mabinogi-1700000000.yml").write_text(f"game:\n  exe: x.exe\n  prefix: '{prefix}'\n")
    dls = make_dls(prefix / "drive_c/Nexon/Library/mabinogi/appdata/MP3/MSXSpirits.DLS", [(0, 0, "Lute")])
    assert ins.find_game_sounds() == dls


def test_finds_the_game_in_another_steam_library(home, tmp_path):
    library = tmp_path / "games"
    steam = home / ".local/share/Steam/steamapps"
    steam.mkdir(parents=True)
    (steam / "libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n "1"\n {{\n  "path"  "{library}"\n }}\n}}\n')
    dls = make_dls(library / "steamapps/common/Mabinogi/MP3/MSXSpirits.DLS", [(0, 0, "Lute")])
    assert ins.find_game_sounds() == dls


def test_remembers_the_file_the_player_chose(home, tmp_path):
    dls = make_dls(tmp_path / "copied from windows/MSXSpirits.DLS", [(0, 0, "Lute")])
    assert ins.game_sounds() is None
    ins.save_setting("game_sounds", str(dls))
    ins.save_setting("instrument", 0)
    assert ins.game_sounds() == dls and ins.load_settings()["instrument"] == 0
    assert (home / ".config/mabiscribe/settings.json").is_file()
    dls.unlink()  # moved or deleted: back to looking for it
    assert ins.game_sounds() is None


def test_notes_move_by_octaves_into_the_range():
    parts = read_mml("MML@o0co4co8c,o1c,;").parts[:3]
    lute = ins.instrument(0)  # o1e to o7e
    fitted, moved = ins.fit(parts, lute)
    assert [n.pitch for n in fitted[0]] == [36, 60, 96] and [n.pitch for n in fitted[1]] == [36]
    assert moved == 3
    assert ins.report(parts, lute)[0] == "3 notes are outside what the Lute can play (o1e to o7e)."
    assert ins.report(fitted, lute) == []
    flute = ins.Instrument(5, "Flute", 73, melody_only=True)
    assert ins.report(parts, flute) == ["The Flute plays only the melody, so the two chord parts will be "
                                        "silent in game."]


def test_midi_plays_the_game_number_or_the_nearest_general_midi_one():
    s = Score(parts=read_mml("MML@c,e,g;").parts[:3], program=0)
    programs = {m.program for t in play.to_midi(s).tracks for m in t if m.type == "program_change"}
    assert programs == {24}
    programs = {m.program for t in play.to_midi(s, game=True).tracks for m in t if m.type == "program_change"}
    assert programs == {0}


def test_plays_with_the_game_file_when_it_has_the_instrument(home, monkeypatch):
    dls = make_dls(home / ".wine/drive_c/Nexon/Mabinogi/MP3/MSXSpirits.DLS", [(0, 0, "Lute")])
    monkeypatch.setattr(play, "default_sounds", lambda: "/gm.sf2")
    assert play.sounds_to_use(None, 0) == dls
    assert play.sounds_to_use(None, 21) == "/gm.sf2"  # not in this file: the stand-in sounds
    assert play.sounds_to_use("/mine.sf2", 0) == "/mine.sf2"
    assert ins.is_game_bank(dls) and not ins.is_game_bank("/gm.sf2")


def test_convert_fits_and_saves_the_instrument(tmp_path):
    src = write_midi(tmp_path / "s.mid", [(0, 1, 24), (1, 1, 64)])  # o1c is below the lute's o1e
    r = convert(src, tmp_path / "s.mmi", instrument=0)
    assert r["instrument"] == {"number": 0, "name": "Lute"}
    assert ("Moved 1 note up or down by octaves (the same note, higher or lower) into what the Lute can play, "
            "o1e to o7e.") in r["changes"]
    score = read_score(tmp_path / "s.mmi")[0]
    assert score.program == 0 and [n.pitch for n in score.parts[0]] == [36, 64]
    kept = Song(src).arrange(tmp_path / "k.mmi", instrument=0, fit=False)  # as the window's Full music
    assert "1 note is outside what the Lute can play (o1e to o7e)." in kept["changes"]
    assert [n.pitch for n in read_score(tmp_path / "k.mmi")[0].parts[0]] == [24, 64]
    r = convert(src, tmp_path / "s.mne", instrument=23)
    assert read_score(tmp_path / "s.mne")[0].program == 23
    assert convert(src, tmp_path / "p.mmi")["instrument"] == {"number": 21, "name": "Piano"}


def test_command_line_lists_and_takes_instruments(tmp_path, capsys):
    assert main(["instruments"]) == 0
    out = capsys.readouterr().out
    assert "was not found" in out and "   0  Lute" in out
    dls = make_dls(tmp_path / "MSXSpirits.DLS", [(0, 0, "Lute"), (0, 40, "Mystery")])
    assert main(["instruments", "--sounds", str(dls), "--remember"]) == 0
    out = capsys.readouterr().out
    assert "  40  Mystery" in out and "not in mabiscribe's list yet" in out and "Piano" not in out
    assert ins.game_sounds() == dls
    src = write_midi(tmp_path / "s.mid", [(0, 1, 60)])
    assert main([str(src), "--instrument", "mystery"]) == 0
    assert read_score(tmp_path / "s.mmi")[0].program == 40
    assert main([str(src), "--instrument", "kazoo"]) == 1
    assert "no instrument 'kazoo'" in capsys.readouterr().err


@needs_fluidsynth
def test_fluidsynth_plays_a_dls_file(tmp_path):
    """FluidSynth reads DLS only when built with libinstpatch; Arch's, Debian's and Ubuntu's are."""
    dls = make_dls(tmp_path / "MSXSpirits.DLS", [(0, 0, "Lute")])
    s = Score(tempos=[(0, 120)], parts=read_mml("MML@l2cg,,;").parts[:3], program=0)
    play.export(s, tmp_path / "s.wav", dls)
    assert peak(tmp_path / "s.wav") > 1000


@needs_fluidsynth
def test_the_window_player_uses_the_game_sounds_when_they_have_the_instrument(home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dls = make_dls(home / "Games/mabinogi/drive_c/Nexon/Mabinogi/MP3/MSXSpirits.DLS", [(0, 0, "Lute")])
    player = play.Player(drivers=("file",))  # FluidSynth's file output stands in for speakers
    try:
        player.load(Score(tempos=[(0, 120)], parts=read_mml("MML@c,,;").parts[:3], program=21))
        assert player._sounds == play.default_sounds()  # no piano in this file: the stand-in sounds
        player.load(Score(tempos=[(0, 120)], parts=read_mml("MML@c,,;").parts[:3], program=0))
        assert player._sounds == dls
        player.play()
        assert player.playing
    finally:
        player.close()
