"""Song ideas from the Write page: one folder each, with the chords and a MIDI file for Logic Pro."""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import subprocess
from pathlib import Path
from typing import Any

from cover.services.drum_midi import TICKS_PER_BEAT, _write_varlen
from cover.services.song_files import move_to_trash


IDEA_FILE = "idea.json"
CHART_FILE = "chords.txt"
VERSION = 1
MAX_SECTIONS, MAX_CHORDS, MAX_NOTES = 12, 64, 40_000
LENGTHS = {1, 2, 3, 4, 8}
CHORD = re.compile(r"[A-G][♯♭]?[^\s<>\"&]{0,16}")
WORD = re.compile(r"[a-z0-9_]{1,24}")
LOGIC_BUNDLE = "com.apple.logic10"
# Sharps (positive) or flats (negative) in the key signature.
SIGNATURES = {
    "major": {"C": 0, "D♭": -5, "D": 2, "E♭": -3, "E": 4, "F": -1, "F♯": 6, "G": 1, "A♭": -4, "A": 3, "B♭": -2, "B": 5},
    "minor": {"C": -3, "C♯": 4, "D": -1, "E♭": -6, "E": 1, "F": -4, "F♯": 3, "G": -2, "G♯": 5, "A": 0, "B♭": -5, "B": 2},
}


class IdeaConflict(ValueError):
    """The idea was changed somewhere else since it was read."""


def ideas_root(workspace: dict[str, Path]) -> Path:
    # "ideas" in config.toml is optional, so existing files keep working.
    return workspace.get("ideas") or workspace["root"] / "Ideas"


def clean_name(value: Any) -> str:
    name = " ".join(str(value or "").split())
    if not name:
        raise ValueError("Give the idea a name.")
    if len(name) > 80 or name.startswith(".") or re.search(r"[/\\:\x00-\x1f\x7f]", name):
        raise ValueError("Use a shorter name without / \\ : or a dot at the start.")
    return name


def idea_folder(root: Path, name: Any) -> Path:
    folder = root / clean_name(name)
    if folder.is_symlink() or not (folder / IDEA_FILE).is_file():
        raise ValueError("Idea not found.")
    return folder


def _text(value: Any, limit: int, what: str) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"The {what} is not valid.")
    return value


def _number(value: Any, low: float, high: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"The {what} is not valid.")
    return value


def _word(value: Any, what: str) -> str:
    if not isinstance(value, str) or not WORD.fullmatch(value):
        raise ValueError(f"The {what} is not valid.")
    return value


def validate_idea(data: Any) -> dict[str, Any]:
    """Keeps only what an idea may contain, so a bad request cannot damage the file."""
    if not isinstance(data, dict):
        raise ValueError("The idea is not valid.")
    key = data.get("key") if isinstance(data.get("key"), dict) else {}
    if key.get("mode") not in SIGNATURES or key.get("tonic") not in SIGNATURES[key["mode"]]:
        raise ValueError("The key is not valid.")
    sections = data.get("sections")
    if not isinstance(sections, list) or not 1 <= len(sections) <= MAX_SECTIONS:
        raise ValueError(f"Use between 1 and {MAX_SECTIONS} sections.")
    clean_sections = []
    for section in sections:
        chords = section.get("chords") if isinstance(section, dict) else None
        if not isinstance(chords, list) or len(chords) > MAX_CHORDS:
            raise ValueError(f"Use {MAX_CHORDS} chords or fewer in one section.")
        clean_chords = []
        for item in chords:
            if not isinstance(item, dict) or not isinstance(item.get("chord"), str) or not CHORD.fullmatch(item["chord"]):
                raise ValueError("A chord is not valid.")
            if isinstance(item.get("beats"), bool) or item.get("beats") not in LENGTHS:
                raise ValueError("A chord length is not valid.")
            chord: dict[str, Any] = {"chord": item["chord"], "beats": item["beats"]}
            if item.get("shape") is not None:
                chord["shape"] = _text(item["shape"], 40, "guitar shape")
            if item.get("turn") is not None:
                chord["turn"] = int(_number(item["turn"], 0, 12, "piano position"))
            clean_chords.append(chord)
        clean_sections.append({"name": " ".join(_text(section.get("name"), 40, "section name").split()), "chords": clean_chords})
    tuning = data.get("tuning") if isinstance(data.get("tuning"), dict) else {}
    custom = data.get("custom_tuning") if isinstance(data.get("custom_tuning"), dict) else {}
    return {
        "version": VERSION,
        "key": {"tonic": key["tonic"], "mode": key["mode"]},
        "tempo": round(_number(data.get("tempo"), 40, 240, "tempo")),
        "style": _word(data.get("style"), "style"),
        "sound": _word(data.get("sound"), "sound"),
        "tuning": {name: _word(tuning.get(name, "standard"), "tuning") for name in ("guitar", "bass")},
        "custom_tuning": {name: _text(custom.get(name, ""), 40, "tuning") for name in ("guitar", "bass")},
        "sections": clean_sections,
        "notes": _text(data.get("notes", ""), 100_000, "note"),
    }


def _read(folder: Path) -> tuple[dict[str, Any], str]:
    raw = (folder / IDEA_FILE).read_bytes()
    try:
        idea = validate_idea(json.loads(raw))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("The idea file could not be read.") from exc
    return idea, hashlib.sha256(raw).hexdigest()[:16]


def _write(folder: Path, idea: dict[str, Any]) -> str:
    raw = json.dumps(idea, ensure_ascii=False, indent=2).encode("utf-8")
    temporary = folder / f".{IDEA_FILE}.partial"
    temporary.write_bytes(raw)
    os.replace(temporary, folder / IDEA_FILE)
    return hashlib.sha256(raw).hexdigest()[:16]


def _public(folder: Path, idea: dict[str, Any], revision: str) -> dict[str, Any]:
    return {"name": folder.name, "idea": idea, "revision": revision}


def list_ideas(root: Path) -> list[dict[str, Any]]:
    if not root.is_dir():
        return []
    found = []
    for folder in root.iterdir():
        if folder.is_symlink() or not (folder / IDEA_FILE).is_file():
            continue
        found.append({"name": folder.name, "changed": (folder / IDEA_FILE).stat().st_mtime})
    return sorted(found, key=lambda item: item["changed"], reverse=True)


def load_idea(root: Path, name: Any) -> dict[str, Any]:
    folder = idea_folder(root, name)
    return _public(folder, *_read(folder))


def _free_name(root: Path, name: str) -> str:
    taken = {path.name.casefold() for path in root.iterdir()} if root.is_dir() else set()
    if name.casefold() not in taken:
        return name
    base = re.sub(r" \d+$", "", name)[:74]
    return next(f"{base} {number}" for number in range(2, 10_000) if f"{base} {number}".casefold() not in taken)


def create_idea(root: Path, name: Any, data: Any) -> dict[str, Any]:
    """Saves a new idea. A name that is already used gets a number."""
    idea = validate_idea(data)
    wanted = clean_name(name)
    root.mkdir(parents=True, exist_ok=True)
    folder = root / _free_name(root, wanted)
    folder.mkdir()
    return _public(folder, idea, _write(folder, idea))


def save_idea(root: Path, name: Any, data: Any, revision: Any) -> dict[str, Any]:
    idea = validate_idea(data)
    try:
        folder = idea_folder(root, name)
    except ValueError as exc:
        raise IdeaConflict("This idea was renamed or removed in another window.") from exc
    if hashlib.sha256((folder / IDEA_FILE).read_bytes()).hexdigest()[:16] != revision:
        raise IdeaConflict("This idea was changed in another window.")
    return _public(folder, idea, _write(folder, idea))


def rename_idea(root: Path, name: Any, new_name: Any) -> dict[str, Any]:
    folder = idea_folder(root, name)
    target = root / clean_name(new_name)
    if target.exists() and not target.samefile(folder):
        raise ValueError("Another idea already has this name.")
    midi = folder / f"{folder.name}.mid"
    folder.rename(target)
    if (target / midi.name).is_file() and not (target / f"{target.name}.mid").exists():
        (target / midi.name).rename(target / f"{target.name}.mid")
    return _public(target, *_read(target))


def duplicate_idea(root: Path, name: Any) -> dict[str, Any]:
    folder = idea_folder(root, name)
    return create_idea(root, folder.name, _read(folder)[0])


def remove_idea(root: Path, name: Any) -> None:
    """Moves the whole folder to the Trash, with anything the user put in it."""
    move_to_trash(idea_folder(root, name))


def _plain(text: str) -> str:
    # MIDI text has no agreed encoding, so note signs are written with ordinary letters.
    return text.replace("♯", "#").replace("♭", "b").replace("°", "dim")


def _track(events: list[tuple[int, int, bytes]], name: str) -> bytes:
    title = _plain(name).encode("utf-8")
    data = bytearray(b"\x00\xff\x03" + _write_varlen(len(title)) + title)
    previous = 0
    for tick, _, message in sorted(events):
        data += _write_varlen(tick - previous) + message
        previous = tick
    data += b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def _note_events(notes: list[list[float]], channel: int) -> list[tuple[int, int, bytes]]:
    by_note: dict[int, list[tuple[int, int, int]]] = {}
    for beat, length, note, velocity in notes:
        start = round(beat * TICKS_PER_BEAT)
        by_note.setdefault(int(note), []).append((start, start + max(1, round(length * TICKS_PER_BEAT)), int(velocity)))
    events = []
    for note, hits in by_note.items():
        hits.sort()
        for index, (start, end, velocity) in enumerate(hits):
            # The same key cannot sound twice: end the first note where the next one begins.
            if index + 1 < len(hits):
                if hits[index + 1][0] == start:
                    continue
                end = min(end, hits[index + 1][0])
            events.append((start, 1, bytes((0x90 | channel, note, velocity))))
            events.append((end, 0, bytes((0x80 | channel, note, 0))))
    return events


def midi_file(idea: dict[str, Any], music: Any) -> bytes:
    """Format 1 MIDI: tempo, key, and markers first, then one track for each instrument."""
    if not isinstance(music, dict) or not isinstance(music.get("tracks"), list) or not 1 <= len(music["tracks"]) <= 8:
        raise ValueError("The music is not valid.")
    signature = SIGNATURES[idea["key"]["mode"]][idea["key"]["tonic"]]
    events = [
        (0, 0, b"\xff\x51\x03" + round(60e6 / idea["tempo"]).to_bytes(3, "big")),
        (0, 1, b"\xff\x58\x04\x04\x02\x18\x08"),
        (0, 2, b"\xff\x59\x02" + struct.pack("bB", signature, idea["key"]["mode"] == "minor")),
    ]
    markers = music.get("markers", [])
    if not isinstance(markers, list) or len(markers) > MAX_SECTIONS * MAX_CHORDS * 2:
        raise ValueError("The markers are not valid.")
    for marker in markers:
        beat, text = marker
        label = _plain(_text(text, 80, "marker")).encode("utf-8")
        events.append((round(_number(beat, 0, 10_000, "marker") * TICKS_PER_BEAT), 3, b"\xff\x06" + _write_varlen(len(label)) + label))
    tracks = [_track(events, "CoverForge")]
    count = 0
    for track in music["tracks"]:
        channel = int(_number(track.get("channel"), 0, 15, "channel"))
        notes = track.get("notes")
        if not isinstance(notes, list) or (count := count + len(notes)) > MAX_NOTES:
            raise ValueError("There are too many notes.")
        for note in notes:
            beat, length, pitch, velocity = note
            _number(beat, 0, 10_000, "note")
            _number(length, 0, 64, "note")
            _number(pitch, 0, 127, "note")
            _number(velocity, 1, 127, "note")
        track_events = _note_events(notes, channel)
        if channel != 9:
            program = int(_number(track.get("program", 0), 0, 127, "instrument"))
            track_events.append((0, -1, bytes((0xC0 | channel, program))))
        tracks.append(_track(track_events, _text(track.get("name"), 40, "track name")))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), TICKS_PER_BEAT) + b"".join(tracks)


def chord_chart(name: str, idea: dict[str, Any]) -> str:
    lines = [name, f"{idea['key']['tonic']} {idea['key']['mode']}, {idea['tempo']} BPM, 4/4", ""]
    for section in idea["sections"]:
        lines.append(section["name"] or "Section")
        bars: list[list[str]] = []
        beat = 0
        for item in section["chords"]:
            left, first = item["beats"], True
            while left:
                if beat % 4 == 0:
                    bars.append([])
                part = min(left, 4 - beat % 4)
                if first or beat % 4 == 0:
                    bars[-1].append(item["chord"] if first else "%")
                beat, left, first = beat + part, left - part, False
        lines += ["| " + " | ".join(" ".join(bar) for bar in bars[start:start + 4]) + " |" for start in range(0, len(bars), 4)]
        lines.append("")
    if idea["notes"].strip():
        lines += ["Notes", idea["notes"].strip(), ""]
    return "\n".join(lines)


def make_logic_file(root: Path, name: Any, music: Any) -> Path:
    """Writes <name>.mid and a chord chart next to the idea, replacing the previous ones."""
    folder = idea_folder(root, name)
    idea, _ = _read(folder)
    try:
        content = midi_file(idea, music)
    except (TypeError, AttributeError) as exc:
        raise ValueError("The music is not valid.") from exc
    target = folder / f"{folder.name}.mid"
    temporary = folder / ".midi.partial"
    temporary.write_bytes(content)
    os.replace(temporary, target)
    (folder / CHART_FILE).write_text(chord_chart(folder.name, idea), encoding="utf-8")
    return target


def open_logic_file(root: Path, name: Any, where: Any) -> None:
    folder = idea_folder(root, name)
    midi = folder / f"{folder.name}.mid"
    if not midi.is_file():
        raise ValueError("Create the Logic file first.")
    commands = {
        "finder": [["open", "-R", str(midi)]],
        "logic": [["open", "-b", LOGIC_BUNDLE, str(midi)], ["open", "-a", "Logic Pro", str(midi)]],
    }.get(where)
    if commands is None:
        raise ValueError("Choose Logic Pro or Finder.")
    for command in commands:
        if subprocess.run(command, capture_output=True, text=True, check=False).returncode == 0:
            return
    raise RuntimeError("Logic Pro did not open. Use Show in Finder and drag the file into Logic." if where == "logic" else "Finder could not show the file.")


def idea_request(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """One action from the Write page."""
    action, name = payload.get("action"), payload.get("name")
    if action == "create":
        return create_idea(root, name, payload.get("idea"))
    if action == "save":
        return save_idea(root, name, payload.get("idea"), payload.get("revision"))
    if action == "rename":
        return rename_idea(root, name, payload.get("new_name"))
    if action == "duplicate":
        return duplicate_idea(root, name)
    if action == "remove":
        remove_idea(root, name)
        return {"ok": True}
    if action == "logic-file":
        return {"path": str(make_logic_file(root, name, payload.get("music")))}
    if action == "open":
        open_logic_file(root, name, payload.get("where"))
        return {"ok": True}
    raise ValueError("Unknown action.")
