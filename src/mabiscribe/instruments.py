"""The game's instruments: their numbers, ranges and sounds (docs/editor-spec.md, sections 8 and 11).

The sounds come from the player's own game install (MSXSpirits.DLS in the game's MP3 folder),
read where it is. mabiscribe never copies or ships that file.
"""
import json
import os
import re
import struct
import sys
from dataclasses import dataclass, replace
from pathlib import Path

DLS_NAME = "msxspirits.dls"  # matched without regard to case: Wine prefixes keep Windows' spelling


@dataclass(frozen=True)
class Instrument:
    number: int  # the number .mmi (program=) and .mne (PART 1 INSTRUMENT) files use
    name: str
    gm: int  # the nearest General MIDI program, played when the game's sounds are not found
    low: int = 12  # the lowest and highest notes it plays, as MIDI numbers (o4c = 60)
    high: int = 108
    melody_only: bool = False  # plays only the melody part; the chord parts stay silent
    confirmed: bool = False  # the number is backed by a source in docs/editor-spec.md, section 8


def _o(octave, note):
    """An MML octave and note name, such as (1, "e") or (1, "d+"), as a MIDI number."""
    steps = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}[note[0]] + note.count("+")
    return 12 * (octave + 1) + steps


# Numbers: Piano 21 from saved .mmi and .mne files; Chalumeau 6, Gayageum 28 and Bass 29 from
# Musical Nexus Editor's release notes. The others are as community posts give them and wait to be
# checked against the game's file (`mabiscribe instruments`). Ranges are from Mabinogi World Wiki's
# "Instrument Types" page, not yet checked in game. See docs/editor-spec.md, section 8.
INSTRUMENTS = (
    Instrument(0, "Lute", 24, _o(1, "e"), _o(7, "e")),
    Instrument(1, "Ukulele", 24, _o(1, "e"), _o(7, "e")),
    Instrument(2, "Mandolin", 25, _o(1, "e"), _o(7, "e")),
    Instrument(3, "Whistle", 78, _o(1, "c"), _o(7, "e")),
    Instrument(4, "Roncadora", 74, _o(1, "c"), _o(7, "e")),
    Instrument(5, "Flute", 73, _o(1, "d+"), _o(7, "e")),
    Instrument(6, "Chalumeau", 71, _o(1, "d+"), _o(7, "e"), confirmed=True),
    Instrument(18, "Tuba", 58, _o(1, "c"), _o(7, "b")),
    Instrument(19, "Lyre", 46, _o(0, "a"), _o(6, "g+")),
    Instrument(20, "Electric guitar", 29, _o(0, "e"), _o(8, "c")),
    Instrument(21, "Piano", 0, _o(0, "c"), _o(7, "c"), confirmed=True),
    Instrument(22, "Violin", 40, _o(1, "e"), _o(4, "b")),
    Instrument(23, "Cello", 42, _o(0, "c"), _o(3, "a+")),
    Instrument(28, "Gayageum", 107, confirmed=True),
    Instrument(29, "Bass", 33, confirmed=True),
)
BY_NUMBER = {i.number: i for i in INSTRUMENTS}
NOTE_NAMES = ("c", "c+", "d", "d+", "e", "f", "f+", "g", "g+", "a", "a+", "b")


def note_name(pitch):
    """A MIDI number as MML, such as 64 -> o4e."""
    return f"o{pitch // 12 - 1}{NOTE_NAMES[pitch % 12]}"


def instrument(number, sounds=None):
    """The instrument with this number. A name from the game's file wins over the built-in one."""
    known = BY_NUMBER.get(number)
    name = (sounds or {}).get(number)
    if known:
        return replace(known, name=name) if name else known
    return Instrument(number, name or f"Instrument {number}", 0)


def choices(sounds=None):
    """The instruments to offer: those in the game's file when it is found, else the built-in list."""
    if sounds:
        return [instrument(n, sounds) for n in sorted(sounds)]
    return list(INSTRUMENTS)


def find(text, sounds=None):
    """An instrument by number or name (any case, or the start of a name), or None."""
    text = str(text).strip()
    if text.isdigit():
        return instrument(int(text), sounds)
    for i in choices(sounds):
        if i.name.lower() == text.lower():
            return i
    starts = [i for i in choices(sounds) if i.name.lower().startswith(text.lower())]
    return starts[0] if len(starts) == 1 else None


# ---- The game's sound file -----------------------------------------------------------------------

def read_dls(path):
    """The instruments a DLS file holds, as {number: name}, read from its list without loading sounds.

    Only bank 0 counts: that is where the game's numbers are, as far as is known (spec, section 8).
    """
    with open(path, "rb") as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"DLS ":
            raise ValueError(f"{Path(path).name} is not a DLS sound bank")
        found = {}
        end = 12 + struct.unpack("<I", head[4:8])[0] - 4
        for cid, kind, start, size in _chunks(f, 12, end):
            if cid == b"LIST" and kind == b"lins":
                for cid2, kind2, start2, size2 in _chunks(f, start + 4, start + size):
                    if cid2 == b"LIST" and kind2 == b"ins ":
                        number, bank, name = _instrument(f, start2 + 4, start2 + size2)
                        if bank == 0 and number is not None:
                            found.setdefault(number, name or f"Instrument {number}")
        return found


def _chunks(f, pos, end):
    """(id, list kind or None, data start, data size) for each RIFF chunk between pos and end."""
    while pos + 8 <= end:
        f.seek(pos)
        cid, size = struct.unpack("<4sI", f.read(8))
        kind = f.read(4) if cid == b"LIST" else None
        yield cid, kind, pos + 8, size
        pos += 8 + size + (size & 1)


def _instrument(f, pos, end):
    number = bank = name = None
    for cid, kind, start, size in _chunks(f, pos, end):
        f.seek(start)
        if cid == b"insh" and size >= 12:
            _, ul_bank, ul_instrument = struct.unpack("<III", f.read(12))
            # A drum kit has the top bit set; a melodic bank's number is CC0 * 128 + CC32.
            bank = -1 if ul_bank & 0x80000000 else ((ul_bank >> 8) & 0x7F) * 128 + (ul_bank & 0x7F)
            number = ul_instrument & 0x7F
        elif cid == b"LIST" and kind == b"INFO":
            for cid2, _, start2, size2 in _chunks(f, start + 4, start + size):
                if cid2 == b"INAM":
                    f.seek(start2)
                    name = _text(f.read(size2))
    return number, bank, name


def _text(data):
    data = data.split(b"\0")[0]
    for codec in ("utf-8", "cp949"):  # the game is Korean; its file may name things in Korean
        try:
            return data.decode(codec).strip()
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1").strip()


def game_folders():
    """Folders that may hold the game, on this computer: Steam libraries, Wine and Lutris prefixes, Nexon."""
    home = Path.home()
    folders = []
    if sys.platform == "win32":
        for drive in ("C:", "D:", "E:"):
            for sub in ("Nexon/Mabinogi", "Nexon/Library/mabinogi/appdata", "Program Files (x86)/Nexon/Mabinogi",
                        "Program Files/Nexon/Mabinogi", "Program Files (x86)/Steam/steamapps/common/Mabinogi"):
                folders.append(Path(drive + "/") / sub)
        for steam in (Path("C:/Program Files (x86)/Steam"), Path("C:/Program Files/Steam")):
            folders += [g for lib in [steam, *_steam_libraries(steam)] for g in _steam_games(lib)]
        return folders
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    steams = [data / "Steam", home / ".steam/steam", home / ".steam/root",
              home / ".var/app/com.valvesoftware.Steam/.local/share/Steam", home / "snap/steam/common/.local/share/Steam"]
    for steam in steams:
        folders += [g for lib in [steam, *_steam_libraries(steam)] for g in _steam_games(lib)]
    # Wine prefixes: the default one, Lutris' (~/Games/<game>), Bottles' and Steam's Proton prefixes.
    prefixes = [Path(os.environ["WINEPREFIX"])] if os.environ.get("WINEPREFIX") else []
    prefixes += [home / ".wine", *_lutris_prefixes(home, data), *_children(home / "Games"),
                 *_children(data / "lutris/prefixes"),
                 *_children(data / "bottles/bottles"),
                 *_children(home / ".var/app/com.usebottles.bottles/data/bottles/bottles")]
    for steam in steams:
        for lib in [steam, *_steam_libraries(steam)]:
            prefixes += [p / "pfx" for p in _children(lib / "steamapps/compatdata")]
    for prefix in prefixes:
        c = prefix / "drive_c"
        folders += [c / "Nexon/Mabinogi", c / "Nexon/Library/mabinogi/appdata",
                    c / "Program Files (x86)/Nexon/Mabinogi", c / "Program Files/Nexon/Mabinogi",
                    c / "Program Files (x86)/Steam/steamapps/common/Mabinogi"]
    return folders


def _children(folder):
    try:
        return [p for p in Path(folder).iterdir() if p.is_dir()]
    except OSError:
        return []


def _lutris_prefixes(home, data):
    """Wine prefixes named in Lutris' game settings ("prefix: /path"), wherever the player installed."""
    prefixes = []
    for folder in (home / ".config/lutris/games", data / "lutris/games"):
        try:
            files = sorted(folder.glob("*.yml"))
        except OSError:
            continue
        for f in files:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            prefixes += [Path(m.strip().strip("'\"")).expanduser() for m in re.findall(r"^\s*prefix:\s*(.+)$", text, re.M)]
    return prefixes


def _steam_games(library):
    """The game's folders in a Steam library: any in steamapps/common whose name has "mabinogi" in it."""
    return [p for p in _children(Path(library) / "steamapps/common") if "mabinogi" in p.name.lower()]


def _steam_libraries(steam):
    """Other Steam library folders, as Steam lists them in libraryfolders.vdf."""
    try:
        text = (Path(steam) / "steamapps/libraryfolders.vdf").read_text(errors="replace")
    except OSError:
        return []
    return [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]


def _in(folder, name):
    """The entry of folder called name, in any case, or None."""
    try:
        return next((p for p in Path(folder).iterdir() if p.name.lower() == name), None)
    except OSError:
        return None


def find_game_sounds(folders=None):
    """The game's MSXSpirits.DLS, from the first game folder that has one, or None."""
    seen = set()
    for folder in game_folders() if folders is None else folders:
        if folder in seen:
            continue
        seen.add(folder)
        mp3 = _in(folder, "mp3")
        dls = mp3 and _in(mp3, DLS_NAME)
        if dls and dls.is_file():
            return dls
    return None


# ---- What the player chose, remembered between runs ----------------------------------------------

def settings_path():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "mabiscribe" / "settings.json"


def load_settings():
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(key, value):
    """Remember one choice, such as the game's sound file (its path only: the file stays where it is)."""
    settings = load_settings()
    settings[key] = value
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")


def game_sounds():
    """The game's sound file: the one the player chose, else one found on this computer, else None."""
    chosen = load_settings().get("game_sounds")
    if chosen and os.path.isfile(chosen):
        return Path(chosen)
    return find_game_sounds()


def is_game_bank(sounds):
    """A DLS file plays the game's instrument numbers; an SF2 or SF3 file plays General MIDI ones."""
    return bool(sounds) and str(sounds).lower().endswith(".dls")


# ---- Fitting a score to an instrument ------------------------------------------------------------

def fit(parts, inst):
    """Move notes outside the instrument's range by octaves until they fit: (parts, how many moved)."""
    moved, out = 0, []
    for part in parts:
        new = []
        for n in part:
            pitch = n.pitch
            while pitch < inst.low and pitch + 12 <= inst.high:
                pitch += 12
            while pitch > inst.high and pitch - 12 >= inst.low:
                pitch -= 12
            moved += pitch != n.pitch
            new.append(replace(n, pitch=pitch) if pitch != n.pitch else n)
        out.append(new)
    return out, moved


def report(parts, inst):
    """Plain lines about how a score suits the instrument: notes out of its range, and silent parts."""
    lines = []
    outside = sum(1 for p in parts for n in p if n.volume and not inst.low <= n.pitch <= inst.high)
    if outside:
        lines.append(f"{outside} note{'s' * (outside != 1)} {'are' if outside != 1 else 'is'} outside what the "
                     f"{inst.name} can play ({note_name(inst.low)} to {note_name(inst.high)}).")
    if inst.melody_only and any(parts[1:]) and len(parts) <= 3:  # six parts are for another game
        lines.append(f"The {inst.name} plays only the melody, so the two chord parts will be silent in game.")
    return lines
