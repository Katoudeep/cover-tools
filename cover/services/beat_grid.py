"""Turn raw detected beats into a dependable grid, and apply manual corrections.

Beat trackers miss beats, add extra ones, round times to a coarse frame, and
sometimes accent the wrong beat. This module uses the whole song to repair that.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cover.services.drum_tempo import STEADY_TOLERANCE_SECONDS, fit_tempo


CORRECTION_FILE = "beat.correction.json"
METERS = ("2/4", "3/4", "4/4", "5/4", "6/8", "7/8")
# How many downbeats must agree before a bar may have an unusual length.
IRREGULAR_BAR_COST = 4.0


@dataclass(frozen=True)
class BeatGrid:
    beats: list[float]
    positions: list[int]
    bpm: float
    beats_per_bar: int
    steady: bool
    # 0 to 1: how well the detected downbeats agree with the final beat 1.
    downbeat_agreement: float

    @property
    def meter(self) -> str:
        return meter_name(self.beats_per_bar)


def meter_name(beats_per_bar: int) -> str:
    return f"{beats_per_bar}/{8 if beats_per_bar in (6, 7) else 4}"


def meter_beats(meter: str) -> int:
    if meter not in METERS:
        raise ValueError("Unsupported meter.")
    return int(meter.split("/")[0])


def repair_beats(beats: list[float]) -> list[float]:
    """Drop doubled beats and fill in missed ones."""
    beats = sorted(set(beats))
    if len(beats) < 8:
        return beats
    intervals = [later - earlier for earlier, later in zip(beats, beats[1:])]
    overall = statistics.median(intervals)
    repaired = [beats[0]]

    def fits(start: float, period: float, upcoming: list[float]) -> int:
        distances = [(later - start) / period for later in upcoming]
        return sum(value > 0.5 and abs(value - round(value)) <= 0.2 for value in distances)

    for number, beat in enumerate(beats[1:], 1):
        recent = [later - earlier for earlier, later in zip(repaired[-9:], repaired[-8:])]
        period = statistics.median(recent) if len(recent) >= 4 else overall
        if not 0.7 * overall <= period <= 1.4 * overall:
            period = overall
        gap = beat - repaired[-1]
        steps = round(gap / period)
        if steps < 1:
            continue
        if abs(gap / period - steps) > 0.2:
            # Off the pulse. It is an extra beat unless the music continues from it.
            upcoming = beats[number + 1 : number + 6]
            if fits(repaired[-1], period, upcoming) >= fits(beat, period, upcoming):
                continue
        start = repaired[-1]
        repaired.extend(start + gap * step / steps for step in range(1, steps + 1))
    return repaired


def robust_line(beats: list[float]) -> tuple[float, float]:
    """Period and first beat of a steady grid, ignoring stretches that are off."""
    half = max(1, len(beats) // 2)
    period = statistics.median(
        (beats[index + half] - beats[index]) / half for index in range(len(beats) - half)
    )
    start = statistics.median(beat - period * index for index, beat in enumerate(beats))
    for _ in range(3):
        kept = [
            (index, beat) for index, beat in enumerate(beats)
            if abs(beat - start - period * index) <= 0.15 * period
        ]
        if len(kept) < max(4, len(beats) // 2):
            break
        mean_x = statistics.fmean(index for index, _ in kept)
        mean_y = statistics.fmean(beat for _, beat in kept)
        spread = sum((index - mean_x) ** 2 for index, _ in kept)
        period = sum((index - mean_x) * (beat - mean_y) for index, beat in kept) / spread
        start = mean_y - period * mean_x
    return period, start


def _is_steady(beats: list[float], period: float, start: float) -> bool:
    """True for a constant tempo, even when a passage was tracked on the off-beat."""
    on_grid = on_half = 0
    for index, beat in enumerate(beats):
        error = abs(beat - start - period * index)
        on_grid += error <= STEADY_TOLERANCE_SECONDS
        remainder = error % (period / 2)
        on_half += min(remainder, period / 2 - remainder) <= STEADY_TOLERANCE_SECONDS
    return on_grid >= 0.75 * len(beats) and on_half >= 0.93 * len(beats)


def _smooth(beats: list[float], reach: int = 3) -> list[float]:
    """Remove frame rounding from a performance whose tempo moves."""
    smoothed = []
    for index in range(len(beats)):
        low, high = max(0, index - reach), min(len(beats), index + reach + 1)
        count = high - low
        mean_x = (low + high - 1) / 2
        mean_y = statistics.fmean(beats[low:high])
        spread = sum((x - mean_x) ** 2 for x in range(low, high))
        slope = sum((x - mean_x) * (beats[x] - mean_y) for x in range(low, high)) / spread
        smoothed.append(mean_y + slope * (index - mean_x) if count >= 3 else beats[index])
    return smoothed


def nearest_index(beats: list[float], time: float) -> int:
    return min(range(len(beats)), key=lambda index: abs(beats[index] - time))


def _bar_length(votes: list[float]) -> int:
    marked = [index for index, vote in enumerate(votes) if vote >= 1]
    lengths = [later - earlier for earlier, later in zip(marked, marked[1:])]
    lengths = [length for length in lengths if 2 <= length <= 7]
    if len(lengths) < 2:
        return 4
    most = statistics.mode(lengths)
    # Bars of two are nearly always halves of a 4/4 bar.
    return 4 if most == 2 else most


def assign_positions(votes: list[float], beats_per_bar: int) -> list[int]:
    """Number beats within bars so that beat 1 agrees with the whole song.

    Following one detected downbeat would copy its mistakes. A best path over all
    votes ignores isolated errors but still allows a real extra beat.
    """
    if not votes:
        return []
    scores = [2 * votes[0] - 1] + [-votes[0]] * (beats_per_bar - 1)
    history: list[list[int]] = []
    for vote in votes[1:]:
        best = max(range(beats_per_bar), key=scores.__getitem__)
        previous, following = [], []
        for position in range(beats_per_bar):
            regular = (position - 1) % beats_per_bar
            if position == 0 and scores[best] - IRREGULAR_BAR_COST > scores[regular]:
                source, score = best, scores[best] - IRREGULAR_BAR_COST
            else:
                source, score = regular, scores[regular]
            previous.append(source)
            following.append(score + (2 * vote - 1 if position == 0 else -vote))
        history.append(previous)
        scores = following
    position = max(range(beats_per_bar), key=scores.__getitem__)
    path = [position]
    for previous in reversed(history):
        position = previous[position]
        path.append(position)
    return [position + 1 for position in reversed(path)]


def build_grid(
    beats: list[float],
    downbeats: list[float],
    chord_changes: list[float] = (),
    accents: list[float] | None = None,
) -> BeatGrid:
    """Build the grid from detected beats.

    chord_changes help to find beat 1, since harmony usually changes there.
    accents are bass strengths per beat (0 to 1), used when no downbeats exist.
    """
    raw = sorted(set(beats))
    if len(raw) < 8:
        fit = fit_tempo(raw)
        votes = [1.0 if any(abs(beat - mark) < 0.07 for mark in downbeats) else 0.0 for beat in raw]
        positions = assign_positions(votes, 4)
        return BeatGrid(raw, positions, round(fit.bpm, 2) if fit else 120.0, 4, True, 0.0)

    repaired = repair_beats(raw)
    if accents is not None and len(accents) == len(raw):
        strength = dict(zip(raw, accents))
        accents = [strength.get(beat, 0.0) for beat in repaired]
    else:
        accents = None
    period, start = robust_line(repaired)
    steady = _is_steady(repaired, period, start)
    fit = fit_tempo(repaired)
    if steady:
        bpm = 60 / period
        whole = round(bpm)
        # Productions mostly use a whole-number click. Prefer it if nobody could hear it.
        if abs(bpm / whole - 1) * (repaired[-1] - repaired[0]) < 0.02:
            centre = start + period * (len(repaired) - 1) / 2
            period = 60 / whole
            start = centre - period * (len(repaired) - 1) / 2
            bpm = float(whole)
        grid = [start + period * index for index in range(len(repaired))]
        while grid and grid[0] < 0:
            grid.pop(0)
            accents = accents[1:] if accents else accents
    else:
        grid = _smooth(repaired)
        bpm = fit.bpm if fit else 60 / period

    votes = [0.0] * len(grid)
    for mark in downbeats:
        index = nearest_index(grid, mark)
        if abs(grid[index] - mark) < 0.3 * period:
            votes[index] = 1.0
    beats_per_bar = _bar_length(votes)
    detected = {index for index, vote in enumerate(votes) if vote}
    for mark in chord_changes:
        index = nearest_index(grid, mark)
        if abs(grid[index] - mark) < 0.3 * period:
            votes[index] += 0.35
    if detected:
        positions = assign_positions(votes, beats_per_bar)
        ones = {index for index, position in enumerate(positions) if position == 1}
        agreement = 2 * len(ones & detected) / max(1, len(ones) + len(detected))
    else:
        if accents:
            votes = [vote + 0.5 * accent for vote, accent in zip(votes, accents)]
        totals = [statistics.fmean(votes[phase::beats_per_bar] or [0.0]) for phase in range(beats_per_bar)]
        first = max(range(beats_per_bar), key=totals.__getitem__)
        positions = [(index - first) % beats_per_bar + 1 for index in range(len(grid))]
        ranked = sorted(totals, reverse=True)
        agreement = (ranked[0] - ranked[1]) / ranked[0] if ranked[0] > 0 else 0.0
    return BeatGrid(
        [round(max(0.0, beat), 4) for beat in grid], positions, round(bpm, 2),
        beats_per_bar, steady, round(agreement, 2),
    )


def grid_fields(grid: BeatGrid) -> dict[str, Any]:
    """The part of song.analysis.json that describes the beat."""
    downbeats = [beat for beat, position in zip(grid.beats, grid.positions) if position == 1]
    return {
        "bpm": grid.bpm,
        "meter": grid.meter,
        "beat_times": grid.beats,
        "beat_positions": grid.positions,
        "downbeat_times": downbeats,
        "downbeat_offset": downbeats[0] if downbeats else 0.0,
        "beat_steady": grid.steady,
        "downbeat_agreement": grid.downbeat_agreement,
    }


# Manual corrections. They live in their own file, so a new analysis keeps them.


def correction_path(project_folder: Path) -> Path:
    return project_folder / "04_DAW_Project" / CORRECTION_FILE


def validate_correction(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("The beat correction must be an object.")

    def number(name: str, low: float, high: float, default: float | None = None) -> float:
        try:
            value = float(payload.get(name, default))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} must be a number.") from exc
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{name.replace('_', ' ').capitalize()} must be between {low:g} and {high:g}.")
        return value

    mode = payload.get("mode")
    result: dict[str, Any] = {
        "mode": mode,
        "meter": str(payload.get("meter", "4/4")),
        "first_beat": round(number("first_beat", 0, 36_000), 4),
    }
    meter_beats(result["meter"])
    if mode == "steady":
        result["bpm"] = round(number("bpm", 30, 300), 4)
        result["duration"] = round(number("duration", 1, 36_000), 3)
    elif mode == "follow":
        result["speed"] = number("speed", 0.5, 2, 1)
        if result["speed"] not in (0.5, 1, 2):
            raise ValueError("Speed must be 0.5, 1, or 2.")
        result["shift"] = round(number("shift", -1, 1, 0), 4)
    else:
        raise ValueError("Choose a steady tempo or follow the recording.")
    return result


def load_correction(project_folder: Path) -> dict[str, Any] | None:
    try:
        return validate_correction(json.loads(correction_path(project_folder).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def save_correction(project_folder: Path, correction: dict[str, Any] | None) -> None:
    path = correction_path(project_folder)
    if correction is None:
        path.unlink(missing_ok=True)
        return
    correction = validate_correction(correction)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.partial")
    temporary.write_text(json.dumps(correction, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def apply_correction(analysis: dict[str, Any], correction: dict[str, Any] | None) -> dict[str, Any]:
    """The analysis with the corrected beat. The detected analysis is not changed."""
    if correction is None:
        return analysis
    correction = validate_correction(correction)
    count = meter_beats(correction["meter"])
    first = correction["first_beat"]
    if correction["mode"] == "steady":
        period = 60 / correction["bpm"]
        before = math.floor(first / period + 1e-6)
        after = math.floor((correction["duration"] - first) / period + 1e-6)
        steps = range(-before, after + 1)
        beats = [round(max(0.0, first + step * period), 4) for step in steps]
        positions = [step % count + 1 for step in steps]
        bpm, steady = correction["bpm"], True
    else:
        beats = [float(beat) for beat in analysis.get("beat_times") or []]
        if len(beats) < 2:
            raise ValueError("No beats were detected to follow. Use a steady tempo instead.")
        speed = correction["speed"]
        if speed == 2:
            beats = [
                time for earlier, later in zip(beats, beats[1:]) for time in (earlier, (earlier + later) / 2)
            ] + [beats[-1]]
        beats = [beat + correction["shift"] for beat in beats]
        anchor = nearest_index(beats, first)
        if speed == 0.5:
            beats = beats[anchor % 2::2]
            anchor //= 2
        kept = [(index, beat) for index, beat in enumerate(beats) if beat >= 0]
        old = analysis.get("beat_positions") or []
        if speed == 1 and correction["meter"] == analysis.get("meter") and len(old) == len(beats):
            # Turn the detected bars, so real extra beats survive.
            turn = old[anchor] - 1
            positions = [(old[index] - 1 - turn) % count + 1 for index, _ in kept]
        else:
            positions = [(index - anchor) % count + 1 for index, _ in kept]
        beats = [round(beat, 4) for _, beat in kept]
        bpm = round(float(analysis.get("bpm") or 120) * speed, 2)
        steady = bool(analysis.get("beat_steady", True))
    downbeats = [beat for beat, position in zip(beats, positions) if position == 1]
    return {
        **analysis,
        "bpm": round(bpm, 2),
        "meter": correction["meter"],
        "beat_times": beats,
        "beat_positions": positions,
        "downbeat_times": downbeats,
        "downbeat_offset": downbeats[0] if downbeats else 0.0,
        "beat_steady": steady,
        "beat_corrected": True,
        "beat_check": None,
    }
