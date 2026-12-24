"""Chords and key set by the user. They live in their own file, so a new analysis keeps them."""

from __future__ import annotations

import json
import math
import re
from bisect import bisect_left
from pathlib import Path
from typing import Any


CORRECTION_FILE = "chords.correction.json"
SUFFIXES = ("", "m", "5", "7", "maj7", "m7", "sus2", "sus4", "6", "m6", "°", "+")
CHORD = re.compile(r"([A-G][♯♭]?)(.*)")
KEY = re.compile(r"[A-G][♯♭]? (major|minor)")
MAX_EDITS = 5_000


def correction_path(project_folder: Path) -> Path:
    return project_folder / "04_DAW_Project" / CORRECTION_FILE


def validate_correction(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("edits", []), list):
        raise ValueError("The chord correction must have a list of edits.")
    key = payload.get("key")
    if key is not None and not (isinstance(key, str) and KEY.fullmatch(key)):
        raise ValueError("The key must look like “E minor”.")
    if len(payload.get("edits", [])) > MAX_EDITS:
        raise ValueError("There are too many chord edits.")
    edits = []
    for edit in payload.get("edits", []):
        try:
            start, end = float(edit["start"]), float(edit["end"])
            match = CHORD.fullmatch(edit["chord"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A chord edit needs a start, an end, and a chord.") from exc
        if not match or match[2] not in SUFFIXES:
            raise ValueError(f"“{edit['chord']}” is not a chord name that can be used here.")
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= 36_000):
            raise ValueError("A chord must end after it starts.")
        edits.append({"start": round(start, 4), "end": round(end, 4), "chord": edit["chord"]})
    edits.sort(key=lambda edit: edit["start"])
    for earlier, later in zip(edits, edits[1:]):
        if later["start"] < earlier["end"] - 0.001:
            raise ValueError("Two chord edits overlap.")
    return {"key": key, "edits": edits}


def load_correction(project_folder: Path) -> dict[str, Any] | None:
    try:
        return validate_correction(json.loads(correction_path(project_folder).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def save_correction(project_folder: Path, correction: dict[str, Any] | None) -> None:
    path = correction_path(project_folder)
    correction = validate_correction(correction) if correction is not None else None
    if correction is None or not (correction["key"] or correction["edits"]):
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.partial")
    temporary.write_text(json.dumps(correction, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _overlay(chords: list[dict[str, Any]], edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The detected chords, cut where an edit takes their place."""
    result = [{**edit, "confidence": 1.0, "edited": True} for edit in edits]
    for chord in chords:
        start, end = float(chord["start"]), float(chord["end"])
        for edit in edits:
            if edit["end"] <= start or edit["start"] >= end:
                continue
            if edit["start"] > start:
                result.append({**chord, "start": start, "end": edit["start"]})
            start = edit["end"]
            if start >= end:
                break
        if start < end:
            result.append({**chord, "start": start, "end": end})
    return sorted(result, key=lambda chord: chord["start"])


def _on_beats(chords: list[dict[str, Any]], beats: list[float]) -> list[dict[str, Any]]:
    """Moves chord changes onto beats that the user has shifted a little since."""

    def snap(time: float) -> float:
        place = bisect_left(beats, time)
        near = min(beats[max(0, place - 1) : place + 1], key=lambda beat: abs(beat - time), default=time)
        return near if abs(near - time) <= 0.12 else time

    moved = [{**chord, "start": snap(chord["start"]), "end": snap(chord["end"])} for chord in chords]
    return [chord for chord in moved if chord["end"] - chord["start"] > 0.001]


def apply_correction(analysis: dict[str, Any], correction: dict[str, Any] | None) -> dict[str, Any]:
    """The analysis with the user's chords and key. The detected analysis is not changed."""
    detected = analysis.get("chords") or []
    beats = analysis.get("beat_times") or []
    if analysis.get("beat_corrected"):
        detected = _on_beats(detected, beats)
        analysis = {**analysis, "chords": detected}
    if correction is None:
        return analysis
    correction = validate_correction(correction)
    chords = _overlay(detected, correction["edits"])
    result = {**analysis, "detected_chords": detected, "detected_key": analysis.get("key")}
    result["chords"] = _on_beats(chords, beats)
    if correction["key"]:
        result["key"] = correction["key"]
    return result
