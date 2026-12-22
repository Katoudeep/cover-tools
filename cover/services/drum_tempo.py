"""Turn beat times or drum hits into one accurate tempo."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass


# A beat further than this from a constant grid means the performance breathes.
STEADY_TOLERANCE_SECONDS = 0.045


@dataclass(frozen=True)
class TempoFit:
    bpm: float
    steady: bool
    max_deviation: float


def fit_tempo(beats: list[float]) -> TempoFit | None:
    """Fit a constant tempo through all beats.

    Trackers place beats on a coarse frame grid (20 ms for Beat This), so any
    single interval can be 2% wrong. Fitting a line through every beat averages
    that error out over the whole song.
    """
    beats = sorted(set(beats))
    intervals = [later - earlier for earlier, later in zip(beats, beats[1:])]
    if not intervals:
        return None
    median = statistics.median(intervals)
    typical = [value for value in intervals if abs(value - median) <= 0.25 * median]
    period = statistics.mean(typical) if typical else median

    # Number the beats, stepping over missed ones and skipping extra ones.
    numbered = [(0, beats[0])]
    for beat in beats[1:]:
        steps = round((beat - numbered[-1][1]) / period)
        if steps >= 1:
            numbered.append((numbered[-1][0] + steps, beat))
    if len(numbered) < 2:
        return None

    slope, intercept = _line(numbered)
    # One retry without outliers, such as a few badly placed beats.
    kept = [
        point for point in numbered
        if abs(point[1] - intercept - slope * point[0]) <= 0.25 * period
    ]
    if len(kept) >= max(2, len(numbered) // 2):
        slope, intercept = _line(kept)
    if slope <= 0:
        return None
    deviations = sorted(abs(time - intercept - slope * index) for index, time in numbered)
    typical_worst = deviations[min(len(deviations) - 1, int(len(deviations) * 0.95))]
    bpm = 60 / slope

    # Most productions use a whole-number click. Prefer it when the difference
    # could not be heard over the length of the song.
    whole = round(bpm)
    span = numbered[-1][1] - numbered[0][1]
    if whole and span > 20 and span * abs(bpm / whole - 1) < 0.02:
        bpm = float(whole)
    return TempoFit(bpm, typical_worst <= STEADY_TOLERANCE_SECONDS, typical_worst)


def _line(points: list[tuple[int, float]]) -> tuple[float, float]:
    mean_x = sum(x for x, _ in points) / len(points)
    mean_y = sum(y for _, y in points) / len(points)
    spread = sum((x - mean_x) ** 2 for x, _ in points)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in points) / spread
    return slope, mean_y - slope * mean_x


def tempo_from_onsets(times: list[float]) -> TempoFit | None:
    """Estimate tempo from kick and snare times when no beat analysis exists."""
    times = sorted(times)
    if len(times) < 16 or times[-1] - times[0] < 8:
        return None

    def strength(bpm: float, points: list[float], division: int) -> float:
        turn = 2 * math.pi * bpm * division / 60
        return math.hypot(
            sum(math.cos(turn * value) for value in points),
            sum(math.sin(turn * value) for value in points),
        ) / len(points)

    # Coarse search on a short excerpt, where nearby tempos still look alike.
    excerpt = [value for value in times if value <= times[0] + 30][:160]
    if len(excerpt) < 12:
        excerpt = times[:160]

    def score(bpm: float) -> float:
        prior = math.exp(-0.5 * (math.log2(bpm / 115) / 0.6) ** 2)
        return prior * (
            strength(bpm, excerpt, 1) + strength(bpm, excerpt, 2) + strength(bpm, excerpt, 4)
        )

    bpm = max((60 + step * 0.25 for step in range(521)), key=score)
    period = 60 / bpm

    # Follow the eighth-note grid through the song and fit it like tracked beats.
    grid = period / 2
    phase = math.atan2(
        sum(math.sin(2 * math.pi * value / grid) for value in excerpt),
        sum(math.cos(2 * math.pi * value / grid) for value in excerpt),
    ) * grid / (2 * math.pi)
    anchor, followed, last_step = phase, [], None
    for value in times:
        steps = round((value - anchor) / grid)
        error = value - anchor - steps * grid
        if abs(error) > 0.2 * grid:
            continue
        # Re-anchor gradually so small tempo errors cannot accumulate.
        anchor += steps * grid + 0.2 * error
        index = steps if last_step is None else last_step + steps
        if last_step is None or index > last_step:
            followed.append((index, value))
        last_step = index
    if len(followed) < 12 or len(followed) < 0.3 * len(times):
        return None
    slope, intercept = _line(followed)
    fitted = 30 / slope
    if abs(fitted / bpm - 1) > 0.03:
        return None
    beats = [intercept + slope * 2 * step for step in range(round((times[-1] - times[0]) / slope / 2))]
    snapped = fit_tempo(beats)
    deviations = sorted(abs(time - intercept - slope * index) for index, time in followed)
    # Unrelated hits would spread evenly over the accepted 20% of the grid (mean 10%).
    if statistics.fmean(deviations) > 0.06 * grid:
        return None
    worst = deviations[int(len(deviations) * 0.95)]
    return TempoFit(snapped.bpm if snapped else fitted, worst <= STEADY_TOLERANCE_SECONDS, worst)
