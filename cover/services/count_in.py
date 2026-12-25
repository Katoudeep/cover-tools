"""Hi-hat count-ins placed by the user, for songs whose intro does not follow the tempo.

Each one leads into a beat of the song. The pattern has one character for every beat
before it, `1` for a hit and `0` for a rest. They live in their own file, so a new
analysis keeps them.
"""

from __future__ import annotations

import json
import math
import re
from bisect import bisect_left
from pathlib import Path
from typing import Any


COUNT_IN_FILE = "count-ins.json"
PATTERN = re.compile(r"[01]{1,24}")
MAX_COUNT_INS = 20
# A count-in follows its beat when the user moves the grid by no more than this.
SNAP_SECONDS = 0.15
# A click this close to the counted beat belongs to it, and is not silenced.
BEAT_TOLERANCE = 0.06


def count_in_path(project_folder: Path) -> Path:
    return project_folder / "04_DAW_Project" / COUNT_IN_FILE


def validate_count_ins(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
        raise ValueError("The count-ins must be a list.")
    if len(payload.get("items", [])) > MAX_COUNT_INS:
        raise ValueError(f"A song can have up to {MAX_COUNT_INS} count-ins.")
    items: dict[float, dict[str, Any]] = {}
    for item in payload.get("items", []):
        try:
            time, pattern = float(item["time"]), item["pattern"]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A count-in needs a time and a pattern.") from exc
        if not (math.isfinite(time) and 0 < time <= 36_000):
            raise ValueError("A count-in must lead into a beat after the start of the song.")
        if not isinstance(pattern, str) or not PATTERN.fullmatch(pattern) or "1" not in pattern:
            raise ValueError("A count-in needs at least one hit, and at most 24 beats.")
        items[round(time, 4)] = {"time": round(time, 4), "pattern": pattern}
    return {"quiet_intro": payload.get("quiet_intro", True) is True, "items": [items[time] for time in sorted(items)]}


def load_count_ins(project_folder: Path) -> dict[str, Any] | None:
    try:
        return validate_count_ins(json.loads(count_in_path(project_folder).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def save_count_ins(project_folder: Path, count_ins: dict[str, Any] | None) -> None:
    path = count_in_path(project_folder)
    count_ins = validate_count_ins(count_ins) if count_ins is not None else None
    if count_ins is None or not count_ins["items"]:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.partial")
    temporary.write_text(json.dumps(count_ins, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _beat_length(beats: list[float], time: float, bpm: float) -> float:
    """The tempo the band starts in: that of the beats after the count-in, not of the intro."""
    place = bisect_left(beats, time - 0.001)
    after = beats[place : place + 5]
    return (after[-1] - after[0]) / (len(after) - 1) if len(after) > 1 else 60 / bpm


def apply_count_ins(analysis: dict[str, Any], count_ins: dict[str, Any] | None) -> dict[str, Any]:
    """The analysis with the time of every hit, on the song's current beat."""
    if count_ins is None:
        return analysis
    count_ins = validate_count_ins(count_ins)
    beats = [float(beat) for beat in analysis.get("beat_times") or []]
    bpm = float(analysis.get("bpm") or 120)
    items: dict[float, dict[str, Any]] = {}
    for item in count_ins["items"]:
        time, pattern = item["time"], item["pattern"]
        near = min(beats, key=lambda beat: abs(beat - time), default=time)
        if near > 0 and abs(near - time) <= SNAP_SECONDS:
            time = round(near, 4)
        period = _beat_length(beats, time, bpm)
        hits = [
            {"time": round(time - left * period, 4), "left": left}
            for left, mark in zip(range(len(pattern), 0, -1), pattern) if mark == "1"
        ]
        items[time] = {
            "time": time, "pattern": pattern, "start": round(max(0.0, time - len(pattern) * period), 4),
            "hits": [hit for hit in hits if hit["time"] >= 0],
        }
    return {**analysis, "count_ins": {"quiet_intro": count_ins["quiet_intro"], "items": [items[time] for time in sorted(items)]}}


def silent_ranges(count_ins: dict[str, Any] | None) -> list[tuple[float, float]]:
    """Where the normal click stays out of the way. `clickSilent` in beats.js does the same."""
    items = (count_ins or {}).get("items") or []
    return [
        (0.0 if index == 0 and count_ins["quiet_intro"] else item["start"] - BEAT_TOLERANCE, item["time"] - BEAT_TOLERANCE)
        for index, item in enumerate(items)
    ]
