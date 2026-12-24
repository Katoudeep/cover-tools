"""Tuning, key, and chords from audio. Standard library only."""

from __future__ import annotations

import cmath
import math
import statistics
from dataclasses import dataclass


SAMPLE_RATE = 11_025
FRAME = 4096
HOP = 2048
NOTE_NAMES = ("C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B")
MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
# How well a chord fits a key: {(semitones above the tonic, is minor): weight}.
KEY_CHORDS = {
    "major": {
        (0, False): 1.0, (7, False): 0.8, (5, False): 0.7, (9, True): 0.6, (2, True): 0.5,
        (4, True): 0.35, (10, False): 0.25, (5, True): 0.15, (2, False): 0.15, (4, False): 0.15,
    },
    "minor": {
        (0, True): 1.0, (7, False): 0.7, (5, True): 0.65, (8, False): 0.65, (10, False): 0.65,
        (3, False): 0.6, (7, True): 0.5, (5, False): 0.3,
    },
}


@dataclass(frozen=True)
class Spectrum:
    """The strongest partials of each frame, as (MIDI pitch, strength)."""
    times: list[float]
    frames: list[list[tuple[float, float]]]


@dataclass(frozen=True)
class Harmony:
    key: str
    key_confidence: float
    tuning_cents: int
    chords: list[dict[str, object]]


def _fft(values: list[complex]) -> list[complex]:
    size = len(values)
    result = values[:]
    j = 0
    for i in range(1, size):
        bit = size >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            result[i], result[j] = result[j], result[i]
    length = 2
    while length <= size:
        half = length // 2
        turns = [cmath.exp(-2j * math.pi * index / length) for index in range(half)]
        for start in range(0, size, length):
            for offset, weight in enumerate(turns, start):
                odd = result[offset + half] * weight
                even = result[offset]
                result[offset] = even + odd
                result[offset + half] = even - odd
        length *= 2
    return result


def analyze_spectrum(samples: list[float], sample_rate: int = SAMPLE_RATE) -> Spectrum:
    window = [0.5 - 0.5 * math.cos(2 * math.pi * index / (FRAME - 1)) for index in range(FRAME)]
    starts = list(range(0, len(samples) - FRAME + 1, HOP))
    low = max(2, math.floor(38 * FRAME / sample_rate))
    high = min(FRAME // 2 - 2, math.ceil(2000 * FRAME / sample_rate))
    frames: list[list[tuple[float, float]]] = []

    def partials(powers: list[float]) -> list[tuple[float, float]]:
        loudest = max(powers)
        if loudest < 1e-4:
            return []
        found = []
        for index in range(1, len(powers) - 1):
            value = powers[index]
            if value < loudest * 4e-4 or value < powers[index - 1] or value <= powers[index + 1]:
                continue
            left, centre, right = (math.log(max(item, 1e-12)) for item in powers[index - 1 : index + 2])
            curve = left - 2 * centre + right
            shift = 0.5 * (left - right) / curve if curve else 0.0
            frequency = (low + index + shift) * sample_rate / FRAME
            found.append((69 + 12 * math.log2(frequency / 440), math.sqrt(value)))
        return found

    # Two real frames fit in one complex transform.
    for pair in range(0, len(starts), 2):
        first = starts[pair]
        second = starts[pair + 1] if pair + 1 < len(starts) else None
        spectrum = _fft([
            complex(samples[first + index] * weight, samples[second + index] * weight if second is not None else 0)
            for index, weight in enumerate(window)
        ])
        one, two = [], []
        for index in range(low, high + 1):
            value, mirror = spectrum[index], spectrum[FRAME - index].conjugate()
            left, right = value + mirror, value - mirror
            one.append((left.real**2 + left.imag**2) / 4)
            two.append((right.real**2 + right.imag**2) / 4)
        frames.append(partials(one))
        if second is not None:
            frames.append(partials(two))
    return Spectrum([(start + FRAME / 2) / sample_rate for start in starts], frames)


def estimate_tuning(spectrum: Spectrum) -> float:
    """How far the recording is from A = 440 Hz, in semitones from -0.5 to 0.5."""
    total, weight = 0j, 0.0
    for frame in spectrum.frames:
        for pitch, strength in frame:
            if 45 <= pitch <= 88:
                total += strength * cmath.exp(2j * math.pi * pitch)
                weight += strength
    # Without agreement between the notes there is no tuning to speak of.
    if not weight or abs(total) / weight < 0.15:
        return 0.0
    return cmath.phase(total) / (2 * math.pi)


def _chroma(frame: list[tuple[float, float]], tuning: float, centre: float, width: float) -> list[float]:
    chroma = [0.0] * 12
    for pitch, strength in frame:
        weight = math.exp(-0.5 * ((pitch - centre) / width) ** 2)
        chroma[round(pitch - tuning) % 12] += weight * math.sqrt(strength)
    total = sum(chroma)
    return [value / total for value in chroma] if total else chroma


def _average(chromas: list[list[float]]) -> list[float]:
    return [statistics.fmean(chroma[note] for chroma in chromas) for note in range(12)]


def _correlation(first: list[float], second: list[float] | tuple[float, ...]) -> float:
    mean_first, mean_second = sum(first) / 12, sum(second) / 12
    top = sum((a - mean_first) * (b - mean_second) for a, b in zip(first, second))
    bottom = math.sqrt(
        sum((a - mean_first) ** 2 for a in first) * sum((b - mean_second) ** 2 for b in second)
    )
    return top / bottom if bottom else 0.0


def _templates() -> list[list[float]]:
    """What the 12 major and 12 minor triads look like, including their overtones."""
    templates = []
    for minor in (False, True):
        for root in range(12):
            template = [0.0] * 12
            for step, weight in ((0, 1.0), (3 if minor else 4, 0.85), (7, 0.9)):
                for overtone, share in ((0, 1.0), (7, 0.25), (4, 0.1)):
                    template[(root + step + overtone) % 12] += weight * share
            templates.append(template)
    return templates


TEMPLATES = _templates()


def _per_beat(
    spectrum: Spectrum, beats: list[float], end: float, tuning: float, centre: float, width: float
) -> list[list[float]]:
    result = []
    for number, start in enumerate(beats):
        stop = beats[number + 1] if number + 1 < len(beats) else end
        # Keep clear of the edges, where the neighboring chords still sound.
        margin = min(0.09, 0.2 * (stop - start))
        inside = [
            index for index in _between(spectrum.times, start + margin, stop - margin / 2)
        ]
        if not inside and spectrum.times:
            middle = (start + stop) / 2
            guess = round((middle - spectrum.times[0]) / (HOP / SAMPLE_RATE))
            inside = [max(0, min(len(spectrum.times) - 1, guess))]
        chromas = [_chroma(spectrum.frames[index], tuning, centre, width) for index in inside]
        result.append(_average(chromas) if chromas else [0.0] * 12)
    return result


def _between(times: list[float], start: float, stop: float) -> range:
    if len(times) < 2:
        return range(0)
    step = times[1] - times[0]
    first = max(0, math.ceil((start - times[0]) / step))
    last = min(len(times) - 1, math.floor((stop - times[0]) / step))
    return range(first, last + 1)


def _decode(
    chroma: list[list[float]],
    bass: list[list[float]],
    positions: list[int] | None,
    beats_per_bar: int,
    prior: list[float],
) -> tuple[list[int], list[list[float]]]:
    """The chord sequence that best explains all beats together."""
    scores = []
    for full, low in zip(chroma, bass):
        row = []
        for state, template in enumerate(TEMPLATES):
            root, third = state % 12, 3 if state >= 12 else 4
            score = _correlation(full, template) + prior[state]
            score += 0.45 * low[root] + 0.12 * low[(root + third) % 12] + 0.15 * low[(root + 7) % 12]
            row.append(score)
        scores.append(row)

    def change_cost(beat: int) -> float:
        # Harmony mostly changes on beat 1, sometimes in the middle of a bar.
        if not positions:
            return 0.5
        if positions[beat] == 1:
            return 0.3
        if beats_per_bar % 2 == 0 and positions[beat] == beats_per_bar // 2 + 1:
            return 0.55
        return 1.0

    totals, history = scores[0][:], []
    for beat in range(1, len(scores)):
        best = max(range(24), key=totals.__getitem__)
        moved = totals[best] - change_cost(beat)
        previous = [state if totals[state] >= moved else best for state in range(24)]
        totals = [max(totals[state], moved) + scores[beat][state] for state in range(24)]
        history.append(previous)
    state = max(range(24), key=totals.__getitem__)
    path = [state]
    for previous in reversed(history):
        state = previous[state]
        path.append(state)
    return path[::-1], scores


def _rank_keys(chroma: list[float], states: list[int]) -> list[tuple[float, int, str]]:
    ranked = []
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            score = _correlation(chroma, [profile[(note - tonic) % 12] for note in range(12)])
            if states:
                weights = KEY_CHORDS[mode]
                score += statistics.fmean(
                    weights.get(((state - tonic) % 12, state >= 12), 0.0) for state in states
                )
                home = tonic + (12 if mode == "minor" else 0)
                score += 0.06 * (states[0] == home) + 0.08 * (states[-1] == home)
            ranked.append((score, tonic, mode))
    return sorted(ranked, reverse=True)


def _name_key(ranked: list[tuple[float, int, str]]) -> tuple[str, float]:
    best, tonic, mode = ranked[0]
    confidence = max(0.0, min(1.0, (best - ranked[1][0]) * 4))
    return f"{NOTE_NAMES[tonic]} {mode}", round(confidence, 2)


def analyze_harmony(
    chord_spectrum: Spectrum,
    beats: list[float],
    duration: float,
    positions: list[int] | None = None,
    bass_spectrum: Spectrum | None = None,
    mix_spectrum: Spectrum | None = None,
) -> Harmony:
    """Key and chords together: each one helps to decide the other."""
    mix = mix_spectrum or chord_spectrum
    tuning = estimate_tuning(mix)
    whole = [_chroma(frame, tuning, 60, 14) for frame in mix.frames if frame]
    overall = _average(whole) if whole else [0.0] * 12
    beats = [beat for beat in beats if beat < duration]
    if not any(overall):
        return Harmony("Unknown", 0.0, 0, [])
    cents = round(tuning * 100)
    if len(beats) < 2:
        return Harmony(*_name_key(_rank_keys(overall, [])), cents, [])

    chroma = _per_beat(chord_spectrum, beats, duration, tuning, 57, 11)
    bass = _per_beat(bass_spectrum or mix, beats, duration, tuning, 38, 6)
    positions = positions[: len(beats)] if positions and len(positions) >= len(beats) else None
    count = max(positions) if positions else 4
    states, _ = _decode(chroma, bass, positions, count, [0.0] * 24)
    for _ in range(2):
        ranked = _rank_keys(overall, states)
        _, tonic, mode = ranked[0]
        weights = KEY_CHORDS[mode]
        # A gentle push: chords outside the key still win when they are clearly heard.
        prior = [0.0 if ((s - tonic) % 12, s >= 12) in weights else -0.12 for s in range(24)]
        prior = [value + 0.08 * weights.get(((s - tonic) % 12, s >= 12), 0) for s, value in enumerate(prior)]
        states, scores = _decode(chroma, bass, positions, count, prior)
    ranked = _rank_keys(overall, states)

    segments: list[dict[str, object]] = []
    margins: list[float] = []
    for beat, state in enumerate(states):
        margin = scores[beat][state] - max(score for other, score in enumerate(scores[beat]) if other != state)
        end = beats[beat + 1] if beat + 1 < len(beats) else duration
        if beat and states[beat - 1] == state:
            segments[-1]["end"] = round(end, 4)
            margins.append(margin)
        else:
            margins = [margin]
            segments.append({"start": round(beats[beat], 4), "chord": NOTE_NAMES[state % 12] + ("m" if state >= 12 else "")})
            segments[-1]["end"] = round(end, 4)
        segments[-1]["confidence"] = round(1 / (1 + math.exp(-8 * statistics.fmean(margins))), 2)
    return Harmony(*_name_key(ranked), cents, segments)
