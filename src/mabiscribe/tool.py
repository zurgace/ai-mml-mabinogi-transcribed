"""The JSON contract every LLM adapter shares: a request schema, a report schema and `run`.

`run(request)` checks a request dict against REQUEST_SCHEMA, calls `convert` and returns its
report, or {"error": "..."}. The MCP server, the OpenAI-style tool and the HTTP endpoint all go
through it. No LLM code lives here.
"""
from . import convert
from .midi import MODES
from .mml import LENGTHS, RANK_LIMITS
from .passage import CHOICES, PARTS

NAME = "mabiscribe_convert"
DESCRIPTION = (
    "Turn a local MIDI (.mid) or audio or video (.wav, .mp3, .flac, .ogg, .opus, .m4a, .webm, .mkv, "
    ".mp4) file into Mabinogi MML and save it as a MabiIcco (.mmi) score, or a Musical Nexus Editor (.mne) file. Returns the written file's "
    "path, the MML@ text for the game's clipboard, each part's character count, the lowest Composing "
    "rank it fits, and a list of everything that was changed or left out. With a rank or limits, a "
    "song too long for one scroll is split at bar lines into several scrolls, listed in \"scrolls\", "
    "to paste and play one after another; \"mml\" is then the first scroll.")

EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "first": {"type": "integer", "minimum": 1,
                  "description": "The first bar it covers, counted from 1 in the written score."},
        "last": {"type": "integer", "minimum": 1, "description": "The last bar it covers, included."},
        "part": {"type": "string", "enum": list(PARTS),
                 "description": "melody (the tune), chord1 (the higher backing part) or chord2 (the low "
                                "backing part). chord1 and chord2 need mode chords."},
        "choice": {"type": "string", "enum": list(CHOICES),
                   "description": "next_note: the part takes the next note in line instead, down for melody "
                                  "and chord1, up for chord2 (the same edit twice goes one further). "
                                  "leave_out: the part is silent there."},
    },
    "required": ["first", "last", "part", "choice"],
    "additionalProperties": False,
}

REQUEST_SCHEMA = {
    "type": "object",
    "properties": {
        "input_path": {"type": "string", "minLength": 1,
                       "description": "The MIDI or audio file to convert. Use an absolute path."},
        "output_path": {"type": ["string", "null"], "minLength": 1,
                        "description": "Where to write: a .mmi file, or a .mne file for Musical Nexus "
                                       "Editor. Default: the input with .mmi."},
        "mode": {"type": "string", "enum": list(MODES), "default": "melody",
                 "description": "melody: one part. chords: melody, chord 1 (inner voice) and chord 2 (bass). "
                                "six: those three and three softer parts, for a game that takes six; Mabinogi "
                                "can't. The report's mml_six is then all six as one text, and mml, rank, "
                                "limits and scrolls stay about the first three. Not for a .mne file."},
        "rank": {"type": ["string", "null"], "enum": [*RANK_LIMITS, None],
                 "description": "Split the song at bar lines into scrolls that each fit this Composing "
                                "rank's character limits. Not with limits. Default: one scroll, "
                                "however long."},
        "limits": {"type": ["array", "null"], "items": {"type": "integer", "minimum": 1},
                   "minItems": 1, "maxItems": 3,
                   "description": "Split the song into scrolls that each fit these character limits: "
                                  "melody, chord 1, chord 2. Not with rank."},
        "grid": {"type": "integer", "enum": list(LENGTHS),
                 "description": "Snap notes to 1/grid notes. 48 keeps triplets. Default: 16, or 32 for a recording "
                                "with fast notes over a slow beat."},
        "melody_track": {"type": ["integer", "null"], "minimum": 0,
                         "description": "Take the melody from this MIDI track, or with separate this "
                                        "stem (1 vocals, 2 other, 3 bass). The report lists tracks."},
        "title": {"type": ["string", "null"],
                  "description": "Song title stored in the file. Default: the input file's name."},
        "exclude_song": {"type": "boolean", "default": False,
                         "description": "For a score without the song part, which gives each part a "
                                        "third of the melody limit more."},
        "separate": {"type": "boolean", "default": False,
                     "description": "Audio only: split vocals, other and bass with Demucs first."},
        "instrument": {"type": ["integer", "null"], "minimum": 0,
                       "description": "The game instrument the score is for, by the number .mmi files "
                                      "use (21 Piano; `mabiscribe instruments` lists them). Notes it "
                                      "can't play move by octaves. Default: Piano, notes kept as they are."},
        "edits": {"type": ["array", "null"], "items": EDIT_SCHEMA,
                  "description": "Passage edits, applied in order: each changes which notes one part takes "
                                 "for some bars, where the song sounds wrong. The report's changes list them "
                                 "with their times."},
    },
    "required": ["input_path"],
    "additionalProperties": False,
}

REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "output_path": {"type": "string"},
        "mml": {"type": "string"},
        "mml_six": {"type": "string"},  # only with mode six, as are the extra parts' characters
        "chars": {
            "type": "object",
            "properties": {k: {"type": "integer", "minimum": 0}
                           for k in ("melody", "chord1", "chord2", "extra1", "extra2", "extra3")},
            "required": ["melody", "chord1", "chord2"],
            "additionalProperties": False,
        },
        "min_rank": {"type": ["string", "null"], "enum": [*RANK_LIMITS, None]},
        "limits": {"type": ["array", "null"], "items": {"type": "integer", "minimum": 1}},
        "duration_s": {"type": "number"},
        "tempo_bpm": {"type": "integer"},
        "changes": {"type": "array", "items": {"type": "string"}},
        "tracks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"index": {"type": "integer"}, "name": {"type": "string"},
                               "notes": {"type": "integer"}, "faint": {"type": "integer"}},
                "required": ["index", "name", "notes"],
                "additionalProperties": False,
            },
        },
        "instrument": {
            "type": "object",
            "properties": {"number": {"type": "integer"}, "name": {"type": "string"}},
            "required": ["number", "name"],
            "additionalProperties": False,
        },
        "melody": {  # the MIDI track taken as the melody by its name, when melody_track was not given
            "type": ["object", "null"],
            "properties": {"track": {"type": "integer"}, "name": {"type": "string"},
                           "why": {"type": "string"},
                           "silent": {"type": "array", "items": {"type": "string"}}},
            "required": ["track", "name", "why", "silent"],
            "additionalProperties": False,
        },
        "scrolls": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"}, "mml": {"type": "string"},
                    "chars": {"type": "object",
                              "properties": {k: {"type": "integer", "minimum": 0}
                                             for k in ("melody", "chord1", "chord2")},
                              "required": ["melody", "chord1", "chord2"], "additionalProperties": False},
                    "bars": {"type": "array", "items": {"type": "integer", "minimum": 1},
                             "minItems": 2, "maxItems": 2},
                    "start_s": {"type": "number"}, "end_s": {"type": "number"},
                },
                "required": ["path", "mml", "chars", "bars", "start_s", "end_s"],
                "additionalProperties": False,
            },
        },
        "edits": {"type": "array", "items": EDIT_SCHEMA},
        "song_times": {  # [score tick, seconds into the input file] at each bar line and at the end
            "type": "array",
            "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        },
    },
    "required": ["output_path", "mml", "chars", "min_rank", "limits", "duration_s", "tempo_bpm",
                 "changes", "tracks", "instrument", "scrolls", "song_times"],
    "additionalProperties": False,
}

ERROR_SCHEMA = {
    "type": "object",
    "properties": {"error": {"type": "string"}},
    "required": ["error"],
    "additionalProperties": False,
}


def run(request):
    """Validate a request dict, convert, and return the report or {"error": "..."}. Never raises."""
    problem = check(request, REQUEST_SCHEMA)
    if problem:
        return {"error": problem}
    try:
        return convert(**request)
    except Exception as e:  # a trust boundary: never hand a traceback back
        known = isinstance(e, (OSError, EOFError, ValueError, ImportError))
        return {"error": (str(e) if known else f"{type(e).__name__}: {e}") or type(e).__name__}


def openai_tool():
    """The OpenAI-style function-calling definition (also saved as openai-tool.json)."""
    return {"type": "function", "function": {"name": NAME, "description": DESCRIPTION,
                                             "parameters": REQUEST_SCHEMA}}


TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def check(value, schema, where="request"):
    """The first way `value` breaks `schema`, as a sentence, or None.

    Covers the parts of JSON Schema the schemas above use.
    """
    types = schema.get("type")
    types = [types] if isinstance(types, str) else types or []
    if types and not any(is_type(value, t) for t in types):
        return f"{where} must be {' or '.join(types)}, not {json_type(value)}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{where} must be one of {', '.join('null' if v is None else str(v) for v in schema['enum'])}"
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        return f"{where} must not be empty"
    if is_type(value, "number") and value < schema.get("minimum", value):
        return f"{where} must be at least {schema['minimum']}"
    if isinstance(value, list):
        low, high = schema.get("minItems", 0), schema.get("maxItems", len(value))
        if not low <= len(value) <= high:
            return f"{where} must have {low} to {schema.get('maxItems', 'any number of')} items"
        for i, item in enumerate(value):
            problem = check(item, schema.get("items", {}), f"{where}[{i}]")
            if problem:
                return problem
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                return f"{where} is missing {key}"
        for key, item in value.items():
            if key not in props:
                if schema.get("additionalProperties", True) is False:
                    return f"{where} has an unknown key {key!r}; known keys: {', '.join(props)}"
                continue
            problem = check(item, props[key], f"{where}.{key}" if where != "request" else key)
            if problem:
                return problem
    return None


def is_type(value, name):
    if name in ("integer", "number"):  # bool is an int in Python, but not in JSON
        kinds = int if name == "integer" else (int, float)
        return isinstance(value, kinds) and not isinstance(value, bool)
    return isinstance(value, TYPES[name])


def json_type(value):
    for name in ("null", "boolean", "integer", "number", "string", "array", "object"):
        if is_type(value, name):
            return name
    return type(value).__name__
