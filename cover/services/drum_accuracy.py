"""Measure drum MIDI against known hits: a reference MIDI or generated test audio."""

from __future__ import annotations

import math
import random
import statistics
import sys
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path

from cover.services.drum_midi import DrumHit
from cover.services.drum_refine import BASE_NOTES, CLASS_BY_NOTE, SAMPLE_RATE


@dataclass
class DrumScore:
    matched: int = 0
    extra: int = 0
    missed: int = 0
    exact_note: int = 0
    offsets: list[float] = field(default_factory=list)

    @property
    def precision(self) -> float:
        return self.matched / (self.matched + self.extra) if self.matched else 0.0

    @property
    def recall(self) -> float:
        return self.matched / (self.matched + self.missed) if self.matched else 0.0

    @property
    def f_measure(self) -> float:
        return 2 * self.matched / (2 * self.matched + self.extra + self.missed) if self.matched else 0.0

    @property
    def bias_ms(self) -> float:
        """Median offset; positive means the MIDI is late."""
        return statistics.median(self.offsets) * 1000 if self.offsets else 0.0

    @property
    def error_ms(self) -> float:
        return statistics.fmean(map(abs, self.offsets)) * 1000 if self.offsets else 0.0


def score_hits(
    reference: list[DrumHit], estimate: list[DrumHit], tolerance: float = 0.05
) -> dict[str, DrumScore]:
    """Match hits one to one per drum group within `tolerance` seconds, plus a total."""
    scores: dict[str, DrumScore] = {}
    total = DrumScore()
    for name in BASE_NOTES:
        score = scores[name] = DrumScore()
        expected, found = (
            sorted((hit for hit in hits if CLASS_BY_NOTE.get(hit.note) == name), key=lambda h: h.time)
            for hits in (reference, estimate)
        )
        left = right = 0
        while left < len(expected) and right < len(found):
            offset = found[right].time - expected[left].time
            if abs(offset) <= tolerance + 1e-9:
                score.matched += 1
                score.offsets.append(offset)
                same = {35: 36}.get(expected[left].note, expected[left].note)
                score.exact_note += same == {35: 36}.get(found[right].note, found[right].note)
                left += 1
                right += 1
            elif offset < 0:
                right += 1
            else:
                left += 1
        score.missed = len(expected) - score.matched
        score.extra = len(found) - score.matched
        total.matched += score.matched
        total.missed += score.missed
        total.extra += score.extra
        total.exact_note += score.exact_note
        total.offsets += score.offsets
    scores["total"] = total
    return scores


def _voice(note: int, velocity: float, rng: random.Random) -> list[float]:
    """Synthesize one drum hit. Simple, but each group sits in a realistic range."""
    def noise(seconds: float, decay: float, smooth: float) -> list[float]:
        # The difference from a running average keeps mostly high frequencies.
        values, average = [], 0.0
        for index in range(int(seconds * SAMPLE_RATE)):
            value = rng.uniform(-1, 1)
            average += smooth * (value - average)
            values.append((value - average) * math.exp(-index / (decay * SAMPLE_RATE)))
        return values

    def tone(seconds: float, decay: float, start: float, end: float, glide: float) -> list[float]:
        values, phase = [], 0.0
        for index in range(int(seconds * SAMPLE_RATE)):
            time = index / SAMPLE_RATE
            phase += 2 * math.pi * (end + (start - end) * math.exp(-time / glide)) / SAMPLE_RATE
            values.append(math.sin(phase) * math.exp(-time / decay))
        return values

    def mix(*parts: tuple[float, list[float]]) -> list[float]:
        output = [0.0] * max(len(values) for _, values in parts)
        for gain, values in parts:
            for index, value in enumerate(values):
                output[index] += gain * value * velocity
        return output

    if note == 36:
        return mix((0.6, tone(0.35, 0.09, 160, 52, 0.02)), (0.12, noise(0.01, 0.003, 0.3)))
    if note == 38:
        return mix((0.25, tone(0.2, 0.05, 240, 185, 0.02)), (0.3, noise(0.25, 0.06, 0.1)))
    if note == 42:
        return mix((0.14, noise(0.1, 0.02, 0.75)))
    if note == 46:
        return mix((0.14, noise(0.5, 0.2, 0.75)))
    if note in (49, 51):
        # Cymbals ring with many inharmonic partials; a crash has more mids and wash.
        crash = note == 49
        low, high, decay = (350, 9_000, 0.9) if crash else (2_400, 9_500, 0.35)
        length = 1.6 if crash else 0.9
        partials = [
            (0.02, tone(length, decay * rng.uniform(0.6, 1.2), pitch, pitch, 1))
            for pitch in (low * (high / low) ** rng.random() for _ in range(9))
        ]
        wash = (0.2, noise(length, 0.45, 0.25)) if crash else (0.05, noise(length, 0.1, 0.5))
        return mix(wash, *partials)
    pitch = {45: 85, 47: 120, 50: 165}[note]
    return mix(
        (0.5, tone(0.7, 0.22, pitch * 1.15, pitch, 0.05)),
        (0.12, tone(0.4, 0.1, pitch * 1.6, pitch * 1.55, 0.05)),
        (0.08, noise(0.04, 0.01, 0.15)),
    )


def write_test_wav(path: Path, samples: array, scale: float) -> None:
    values = array("h", (max(-32768, min(32767, round(value * scale * 32767))) for value in samples))
    if sys.byteorder == "big":
        values.byteswap()
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(values.tobytes())


def make_test_song(bpm: float = 96, bars: int = 16, seed: int = 1) -> tuple[array, list[DrumHit]]:
    """Generate drum audio and its exact hits: hats, ride, open hats, ghosts, and fills."""
    rng = random.Random(seed)
    beat = 60 / bpm
    events: list[tuple[float, int, float]] = []
    for bar in range(bars):
        start = bar * 4
        ride = (bar // 4) % 2 == 1
        fill = bar % 4 == 3
        crash = bar % 4 == 0
        if crash:
            events.append((start, 49, 0.95))
        for eighth in range(4 if fill else 8):
            if crash and eighth == 0:
                continue
            opened = not ride and bar % 2 == 1 and eighth == 3
            events.append((start + eighth / 2, 51 if ride else 46 if opened else 42, 0.8 - 0.25 * (eighth % 2)))
        events += [(start, 36, 0.9), (start + 1, 38, 0.95), (start + 1.75, 38, 0.3)]
        if fill:
            events += [
                (start + 2 + step / 4, note, 0.8)
                for step, note in enumerate((38, 38, 50, 50, 47, 47, 45, 45))
            ]
        else:
            events += [(start + 2, 36, 0.85), (start + 2.5, 36, 0.8), (start + 3, 38, 0.95)]

    samples = array("f", bytes(4 * int(((bars * 4 + 4) * beat + 0.5) * SAMPLE_RATE)))
    hits = []
    for position, note, velocity in events:
        time = 0.5 + position * beat + rng.gauss(0, 0.004)
        first = round(time * SAMPLE_RATE)
        for index, value in enumerate(_voice(note, velocity, rng), first):
            if index >= len(samples):
                break
            samples[index] += value
        hits.append(DrumHit(first / SAMPLE_RATE, note, round(velocity * 127)))
    return samples, sorted(hits, key=lambda hit: (hit.time, hit.note))
