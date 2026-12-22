"""Use the drum audio itself to improve hits found by the ADTOF model.

ADTOF reports five drum groups on a 10 ms grid with one fixed velocity. This
module prepares the stem for the model, then measures the audio around each hit
to recover timing, loudness, and the articulation inside each group.
"""

from __future__ import annotations

import math
import shutil
import statistics
import struct
import subprocess
import sys
import wave
from array import array
from bisect import bisect_right
from pathlib import Path

from cover.services.drum_midi import DrumHit


SAMPLE_RATE = 44_100
TARGET_PEAK = 0.97
MAX_SECTION_BOOST = 4.0  # 12 dB
SECTION_FLOOR = 10 ** (-30 / 20)

CLASS_BY_NOTE = {
    35: "kick", 36: "kick",
    37: "snare", 38: "snare", 40: "snare",
    41: "toms", 43: "toms", 45: "toms", 47: "toms", 48: "toms", 50: "toms",
    42: "hihat", 44: "hihat", 46: "hihat",
    49: "cymbals", 51: "cymbals", 52: "cymbals", 53: "cymbals",
    55: "cymbals", 57: "cymbals", 59: "cymbals",
}
BASE_NOTES = {"kick": 36, "snare": 38, "toms": 47, "hihat": 42, "cymbals": 49}
OPEN_HIHAT, RIDE = 46, 51
LOW_TOM, MID_TOM, HIGH_TOM = 45, 47, 50
TOM_GAP_OCTAVES = 1.7 / 12

# Frequency range (Hz) in which each group is loudest relative to the others.
CLASS_BANDS = {
    "kick": (35, 130),
    "snare": (1_000, 5_000),
    "toms": (70, 400),
    "hihat": (7_000, 16_000),
    "cymbals": (4_000, 16_000),
}


class DrumAudioError(RuntimeError):
    """Raised when the stem cannot be decoded for refinement."""


def load_mono(path: Path) -> array:
    """Decode audio to 44.1 kHz mono floats with FFmpeg, or directly for simple WAVs."""
    samples = array("f")
    if shutil.which("ffmpeg"):
        completed = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", str(path), "-ac", "1",
                "-ar", str(SAMPLE_RATE), "-f", "f32le", "-",
            ],
            check=False,
            capture_output=True,
        )
        if completed.returncode != 0:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            raise DrumAudioError(message or f"FFmpeg could not decode {path}")
        samples.frombytes(completed.stdout[: len(completed.stdout) // 4 * 4])
        if sys.byteorder == "big":
            samples.byteswap()
    else:
        try:
            with wave.open(str(path), "rb") as source:
                if source.getsampwidth() != 2 or source.getframerate() != SAMPLE_RATE:
                    raise DrumAudioError("FFmpeg is needed to decode this audio format.")
                channels = source.getnchannels()
                values = array("h")
                values.frombytes(source.readframes(source.getnframes()))
        except (wave.Error, EOFError, OSError) as exc:
            raise DrumAudioError("FFmpeg is needed to decode this audio format.") from exc
        if sys.byteorder == "big":
            values.byteswap()
        scale = 1 / (32768 * channels)
        if channels == 1:
            samples.extend(value * scale for value in values)
        else:
            samples.extend(
                sum(values[index : index + channels]) * scale
                for index in range(0, len(values) - channels + 1, channels)
            )
    if not samples:
        raise DrumAudioError("The drum stem contains no audio.")
    return samples


def level_for_model(samples: array) -> array:
    """Bring the stem to the level the model expects.

    The model hears absolute level, so quiet stems and quiet sections lose hits.
    Sections are lifted by at most 12 dB; near-silence is not lifted at all.
    """
    second = SAMPLE_RATE
    peaks = [
        max(max(block), -min(block))
        for block in (samples[start : start + second] for start in range(0, len(samples), second))
    ]
    top = max(peaks)
    if top <= 1e-4:
        raise DrumAudioError("The drum stem is silent.")
    gains = []
    for index in range(len(peaks)):
        local = max(peaks[max(0, index - 3) : index + 4])
        gains.append(min(top / local, MAX_SECTION_BOOST) if local > top * SECTION_FLOOR else 1.0)
    smooth = [
        statistics.fmean(gains[min(len(gains) - 1, max(0, index + offset))] for offset in range(-2, 3))
        for index in range(len(gains))
    ]
    base = TARGET_PEAK / top
    if max(smooth) - min(smooth) < 1e-6:
        scale = base * smooth[0]
        return array("f", (value * scale for value in samples))

    # Interpolate between the centers of the seconds in 10 ms steps.
    leveled = array("f")
    step = SAMPLE_RATE // 100
    for start in range(0, len(samples), step):
        position = start / second - 0.5
        left = min(len(smooth) - 1, max(0, math.floor(position)))
        right = min(len(smooth) - 1, left + 1)
        fraction = min(1.0, max(0.0, position - left))
        scale = base * (smooth[left] * (1 - fraction) + smooth[right] * fraction)
        leveled.extend(value * scale for value in samples[start : start + step])
    return leveled


def write_float_wav(path: Path, samples: array) -> None:
    """Write 32-bit float mono so leveled peaks above full scale are not clipped."""
    payload = samples
    if sys.byteorder == "big":
        payload = array("f", samples)
        payload.byteswap()
    size = len(payload) * 4
    with path.open("wb") as output:
        output.write(
            b"RIFF" + struct.pack("<I", 50 + size) + b"WAVE"
            + b"fmt " + struct.pack("<IHHIIHHH", 18, 3, 1, SAMPLE_RATE, SAMPLE_RATE * 4, 4, 32, 0)
            + b"fact" + struct.pack("<II", 4, len(payload))
            + b"data" + struct.pack("<I", size)
        )
        payload.tofile(output)


_TWIDDLES: dict[int, list[complex]] = {}


def _fft(values: list[complex]) -> list[complex]:
    size = len(values)
    if size == 1:
        return values
    if size == 2:
        return [values[0] + values[1], values[0] - values[1]]
    half = size // 2
    if size not in _TWIDDLES:
        _TWIDDLES[size] = [
            complex(math.cos(2 * math.pi * k / size), -math.sin(2 * math.pi * k / size))
            for k in range(half)
        ]
    even, odd = _fft(values[::2]), _fft(values[1::2])
    turned = [factor * value for factor, value in zip(_TWIDDLES[size], odd)]
    return [a + b for a, b in zip(even, turned)] + [a - b for a, b in zip(even, turned)]


_WINDOWS: dict[int, list[float]] = {}


def power_spectrum(samples: array, start: int, size: int) -> list[float]:
    """Hann-windowed power per bin; positions outside the audio count as silence."""
    if size not in _WINDOWS:
        _WINDOWS[size] = [0.5 - 0.5 * math.cos(2 * math.pi * k / size) for k in range(size)]
    block = list(samples[max(0, start) : max(0, start + size)])
    if start < 0:
        block = [0.0] * min(size, -start) + block
    block += [0.0] * (size - len(block))
    spectrum = _fft([complex(a * b) for a, b in zip(block, _WINDOWS[size])])
    return [value.real * value.real + value.imag * value.imag for value in spectrum[: size // 2]]


def band_power(spectrum: list[float], low: float, high: float) -> float:
    width = SAMPLE_RATE / (2 * len(spectrum))
    first = max(1, round(low / width))
    return sum(spectrum[first : max(first + 1, round(high / width))]) + 1e-12


def refine_time(samples: array, time: float) -> float:
    """Move a hit from the model's 10 ms grid to the attack in the audio."""
    block = 44  # 1 ms
    first = round(time * SAMPLE_RATE) - 20 * block
    if first < 8 * block or first + 50 * block > len(samples):
        return time
    # The sample-to-sample difference favors the attack over ringing low drums.
    region = samples[first - 1 : first + 48 * block]
    energy = [
        sum(
            (region[index + 1] - region[index]) ** 2
            for index in range(start, start + block)
        ) + 1e-12
        for start in range(0, 48 * block, block)
    ]
    # Largest jump between the 3 ms after and the 6 ms before each point.
    best, best_index = 0.0, None
    for index in range(6, 44):
        after = sum(energy[index : index + 3]) / 3
        before = sum(energy[index - 6 : index]) / 6
        if after < 4 * before:
            continue
        distance = abs(index - 24.5) / 20  # attacks usually fall ~4.5 ms after the grid time
        gain = (after - before) * (1 - 0.5 * min(1.0, distance))
        if gain > best:
            best, best_index = gain, index
    if best_index is None:
        return time + 0.0045
    return (first + best_index * block) / SAMPLE_RATE


def _velocities(levels: list[float]) -> list[int]:
    """Map levels in dB to velocities, relative to the loud hits of the same drum."""
    if not levels:
        return []
    ordered = sorted(levels)
    loud = ordered[int((len(ordered) - 1) * 0.8)]
    # 6 dB is about 25% less velocity, close to common sampler curves.
    return [
        max(20, min(127, round(108 * 10 ** ((level - loud) / 48)))) for level in levels
    ]


def _tom_pitch(samples: array, time: float) -> float:
    """Fundamental of a tom hit in octaves, interpolated between FFT bins."""
    spectrum = power_spectrum(samples, round((time + 0.02) * SAMPLE_RATE), 8192)
    width = SAMPLE_RATE / 8192
    first, last = round(60 / width), round(320 / width)
    peak = max(range(first, last), key=spectrum.__getitem__)
    left, center, right = (math.log(spectrum[peak + step] + 1e-12) for step in (-1, 0, 1))
    curve = left - 2 * center + right
    offset = 0.5 * (left - right) / curve if curve < 0 else 0.0
    return math.log2((peak + max(-0.5, min(0.5, offset))) * width)


def _split_toms(samples: array, hits: list[DrumHit]) -> list[int]:
    if len(hits) < 2:
        return [MID_TOM] * len(hits)
    pitches = [_tom_pitch(samples, hit.time) for hit in hits]
    order = sorted(range(len(pitches)), key=pitches.__getitem__)
    # Separate wherever the sorted pitches leave a clear gap.
    gaps = sorted(
        (
            (pitches[later] - pitches[earlier], place + 1)
            for place, (earlier, later) in enumerate(zip(order, order[1:]))
        ),
        reverse=True,
    )
    cuts = sorted(place for gap, place in gaps[:2] if gap >= TOM_GAP_OCTAVES)
    names = {0: [MID_TOM], 1: [LOW_TOM, HIGH_TOM], 2: [LOW_TOM, MID_TOM, HIGH_TOM]}[len(cuts)]
    notes = [MID_TOM] * len(pitches)
    for place, index in enumerate(order):
        notes[index] = names[sum(place >= cut for cut in cuts)]
    return notes


def _brightness(samples: array, time: float) -> float:
    spectrum = power_spectrum(samples, round(time * SAMPLE_RATE), 1024)
    return 10 * math.log10(band_power(spectrum, 7_000, 16_000))


def _ring(samples: array, time: float, delay: float) -> tuple[float, float]:
    """High-frequency level `delay` after a hit, against its attack and against before it."""
    later = _brightness(samples, time + delay)
    before = _brightness(samples, time - 0.03)
    return later - _brightness(samples, time), later - before


def _room_after(time: float, bright_times: list[float]) -> float:
    position = bisect_right(bright_times, time + 0.03)
    following = bright_times[position] if position < len(bright_times) else math.inf
    return following - time - 0.025


def _split_hihats(
    samples: array, hits: list[DrumHit], bright_times: list[float], masking_times: list[float]
) -> list[int]:
    """An open hat still rings after 110 ms, and that ring was not there before the hit."""
    notes = []
    for hit in hits:
        opened = False
        # A snare or cymbal in the same moment masks the decay, and so does a bright
        # hit that follows closely. Keep the conservative closed hat in both cases.
        masked = any(abs(time - hit.time) <= 0.03 for time in masking_times)
        if not masked and _room_after(hit.time, bright_times) >= 0.11:
            sustained, risen = _ring(samples, hit.time, 0.11)
            opened = sustained > -18 and risen > 6
        notes.append(OPEN_HIHAT if opened else BASE_NOTES["hihat"])
    return notes


def _unmask(
    hits: list[DrumHit], levels: list[float], masking_times: list[float], pick=statistics.median
) -> list[float]:
    """Limit levels measured under a simultaneous snare to those of nearby clean hits.

    A snare is as bright as a cymbal, so its energy would be credited to the hat or ride.
    """
    masked = [any(abs(time - hit.time) <= 0.03 for time in masking_times) for hit in hits]
    result = levels[:]
    for index in range(len(hits)):
        if masked[index]:
            clean = [
                levels[other] for other in range(max(0, index - 6), min(len(hits), index + 7))
                if not masked[other] and abs(hits[other].time - hits[index].time) <= 4
            ]
            if clean:
                result[index] = min(levels[index], pick(clean))
    return result


def _split_cymbals(
    samples: array, hits: list[DrumHit], levels: list[float], bright_times: list[float]
) -> list[int]:
    """Steady repeated hits are a ride; isolated, much louder, or long-ringing ones a crash."""
    notes = []
    for index, hit in enumerate(hits):
        near = [
            other for other in range(max(0, index - 6), min(len(hits), index + 7))
            if other != index and abs(hits[other].time - hit.time) <= 2.0
        ]
        crash = len(near) < 2
        if not crash:
            louder = levels[index] - statistics.median(levels[other] for other in near)
            crash = louder > 7
            if not crash and louder > 2.5 and _room_after(hit.time, bright_times) >= 0.11:
                delay = min(0.2, _room_after(hit.time, bright_times))
                sustained, risen = _ring(samples, hit.time, delay)
                crash = sustained > -45 * delay and risen > 6
        notes.append(BASE_NOTES["cymbals"] if crash else RIDE)
    return notes


def refine_hits(samples: array, hits: list[DrumHit], articulations: bool = True) -> list[DrumHit]:
    """Return the same hits with measured timing, velocity, and articulation."""
    groups: dict[str, list[DrumHit]] = {name: [] for name in BASE_NOTES}
    others: list[DrumHit] = []
    refined_times: dict[float, float] = {}
    for hit in sorted(hits, key=lambda item: item.time):
        name = CLASS_BY_NOTE.get(hit.note)
        if name is None:
            others.append(hit)
            continue
        if hit.time not in refined_times:
            refined_times[hit.time] = refine_time(samples, hit.time)
        groups[name].append(DrumHit(refined_times[hit.time], BASE_NOTES[name], hit.velocity))

    spectra: dict[float, list[float]] = {}

    def level(name: str, hit: DrumHit) -> float:
        if hit.time not in spectra:
            spectra[hit.time] = power_spectrum(samples, round((hit.time - 0.002) * SAMPLE_RATE), 2048)
        return 10 * math.log10(band_power(spectra[hit.time], *CLASS_BANDS[name]))

    bright = sorted(hit.time for name in ("hihat", "cymbals", "snare") for hit in groups[name])
    masking = [hit.time for name in ("snare", "cymbals") for hit in groups[name]]
    result = list(others)
    for name, group in groups.items():
        # Two hits of one drum can be pulled onto the same attack: keep one.
        group.sort(key=lambda item: item.time)
        unique: list[DrumHit] = []
        for hit in group:
            if not unique or hit.time - unique[-1].time > 0.02:
                unique.append(hit)
        levels = [level(name, hit) for hit in unique]
        typical = levels
        if name in ("hihat", "cymbals"):
            snares = [hit.time for hit in groups["snare"]]
            typical = _unmask(unique, levels, snares)
            levels = _unmask(unique, levels, snares, max)
        notes = [BASE_NOTES[name]] * len(unique)
        if articulations and name == "toms":
            notes = _split_toms(samples, unique)
        elif articulations and name == "hihat":
            notes = _split_hihats(samples, unique, bright, masking)
        elif articulations and name == "cymbals":
            notes = _split_cymbals(samples, unique, typical, bright)
        result += [
            DrumHit(hit.time, note, velocity)
            for hit, note, velocity in zip(unique, notes, _velocities(levels))
        ]
    return sorted(result, key=lambda item: (item.time, item.note))
