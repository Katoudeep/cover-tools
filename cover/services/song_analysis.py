from __future__ import annotations

import json
import math
import subprocess
from array import array
from datetime import datetime, timezone
from pathlib import Path


SAMPLE_RATE = 11_025
MAX_SECONDS = 120
MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
NOTE_NAMES = ("C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B")
AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg"}


def decode_audio(path: Path) -> list[float]:
    command = [
        "ffmpeg", "-v", "error", "-i", str(path), "-t", str(MAX_SECONDS),
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-",
    ]
    completed = subprocess.run(command, check=False, capture_output=True)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(message or "FFmpeg could not decode the source audio.")
    values = array("h")
    values.frombytes(completed.stdout)
    if not values:
        raise RuntimeError("The source audio contains no decodable samples.")
    return [value / 32768.0 for value in values]


def onset_envelope(samples: list[float], sample_rate: int = SAMPLE_RATE) -> tuple[list[float], float]:
    hop = 512
    energies = []
    for start in range(0, len(samples) - hop, hop):
        block = samples[start : start + hop]
        energies.append(sum(value * value for value in block) / hop)
    if len(energies) < 16:
        return [], sample_rate / hop
    onsets = [0.0]
    for index in range(1, len(energies)):
        local = sum(energies[max(0, index - 8) : index]) / min(8, index)
        onsets.append(max(0.0, energies[index] - local))
    mean = sum(onsets) / len(onsets)
    onsets = [max(0.0, value - mean) for value in onsets]
    return onsets, sample_rate / hop


def estimate_bpm(samples: list[float], sample_rate: int = SAMPLE_RATE) -> tuple[float, float]:
    onsets, frame_rate = onset_envelope(samples, sample_rate)
    if not onsets:
        return 120.0, 0.0
    scores: list[tuple[float, float]] = []
    minimum_lag = max(1, math.floor(60 * frame_rate / 200))
    maximum_lag = math.ceil(60 * frame_rate / 60)
    for lag in range(minimum_lag, maximum_lag + 1):
        bpm = 60 * frame_rate / lag
        score = sum(onsets[i] * onsets[i - lag] for i in range(lag, len(onsets)))
        score /= max(1, len(onsets) - lag)
        scores.append((score, bpm))
    scores.sort(reverse=True)
    best_score, best_bpm = scores[0]
    alternatives = [score for score, bpm in scores[1:] if abs(bpm - best_bpm) > 3]
    second = max(alternatives, default=0.0)
    confidence = 0.0 if best_score <= 0 else max(0.0, min(1.0, (best_score - second) / best_score))
    return round(best_bpm, 1), round(confidence, 2)


def estimate_beat_times(
    samples: list[float], bpm: float, sample_rate: int = SAMPLE_RATE
) -> list[float]:
    onsets, frame_rate = onset_envelope(samples, sample_rate)
    if not onsets or bpm <= 0:
        return []
    base_lag = 60 * frame_rate / bpm
    integer_lag = max(1, round(base_lag))
    phase_scores = []
    for phase in range(integer_lag):
        score = sum(onsets[index] for index in range(phase, len(onsets), integer_lag))
        phase_scores.append((score, phase))
    _, first = max(phase_scores)
    beats = [first]
    current_lag = base_lag
    while True:
        expected = beats[-1] + current_lag
        radius = max(1, round(current_lag * 0.22))
        low = max(beats[-1] + 1, round(expected) - radius)
        high = min(len(onsets) - 1, round(expected) + radius)
        if low >= high:
            break
        best = max(
            range(low, high + 1),
            key=lambda index: onsets[index]
            * max(0.2, 1 - abs(index - expected) / (radius + 1)),
        )
        interval = best - beats[-1]
        current_lag = max(base_lag * 0.7, min(base_lag * 1.3, current_lag * 0.8 + interval * 0.2))
        beats.append(best)
    current_lag = base_lag
    while True:
        expected = beats[0] - current_lag
        radius = max(1, round(current_lag * 0.22))
        low = max(0, round(expected) - radius)
        high = min(beats[0] - 1, round(expected) + radius)
        if low >= high:
            break
        best = max(
            range(low, high + 1),
            key=lambda index: onsets[index]
            * max(0.2, 1 - abs(index - expected) / (radius + 1)),
        )
        interval = beats[0] - best
        current_lag = max(base_lag * 0.7, min(base_lag * 1.3, current_lag * 0.8 + interval * 0.2))
        beats.insert(0, best)
    return [round(frame / frame_rate, 4) for frame in beats]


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
        angle = -2 * math.pi / length
        step = complex(math.cos(angle), math.sin(angle))
        half = length // 2
        for start in range(0, size, length):
            weight = 1 + 0j
            for offset in range(half):
                even = result[start + offset]
                odd = result[start + offset + half] * weight
                result[start + offset] = even + odd
                result[start + offset + half] = even - odd
                weight *= step
        length *= 2
    return result


def estimate_key(samples: list[float], sample_rate: int = SAMPLE_RATE) -> tuple[str, float]:
    size = 4096
    window = [0.5 - 0.5 * math.cos(2 * math.pi * i / (size - 1)) for i in range(size)]
    chroma = [0.0] * 12
    max_frames = min(len(samples) // size, 260)
    for frame_index in range(max_frames):
        start = frame_index * size
        spectrum = _fft([complex(samples[start + i] * window[i], 0) for i in range(size)])
        for bin_index in range(max(1, round(55 * size / sample_rate)), min(size // 2, round(1760 * size / sample_rate))):
            frequency = bin_index * sample_rate / size
            midi_note = round(69 + 12 * math.log2(frequency / 440.0))
            magnitude = abs(spectrum[bin_index])
            chroma[midi_note % 12] += magnitude * magnitude
    total = sum(chroma)
    if total <= 0:
        return "Unknown", 0.0
    chroma = [value / total for value in chroma]
    candidates: list[tuple[float, int, str]] = []
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            score = sum(chroma[(tonic + i) % 12] * profile[i] for i in range(12))
            candidates.append((score, tonic, mode))
    candidates.sort(reverse=True)
    best, tonic, mode = candidates[0]
    second = candidates[1][0]
    confidence = max(0.0, min(1.0, (best - second) / best * 4)) if best else 0.0
    return f"{NOTE_NAMES[tonic]} {mode}", round(confidence, 2)


def analyze_audio(path: Path) -> dict[str, object]:
    samples = decode_audio(path)
    bpm, tempo_confidence = estimate_bpm(samples)
    beat_times = estimate_beat_times(samples, bpm)
    key, key_confidence = estimate_key(samples)
    return {
        "bpm": bpm,
        "tempo_confidence": tempo_confidence,
        "key": key,
        "key_confidence": key_confidence,
        "meter": "4/4",
        "downbeat_offset": beat_times[0] if beat_times else 0.0,
        "beat_times": beat_times,
        "source": path.name,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }


def analysis_path(project_folder: Path) -> Path:
    return project_folder / "04_DAW_Project" / "song.analysis.json"


def load_analysis(project_folder: Path) -> dict[str, object] | None:
    path = analysis_path(project_folder)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def analyze_project(project_folder: Path) -> dict[str, object]:
    source_dir = project_folder / "01_Source_Audio"
    source_candidates = sorted(
        path
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES
    )
    stems_dir = project_folder / "03_Stems"
    drum_candidates = sorted(
        path
        for path in stems_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in AUDIO_SUFFIXES
        and "drum" in path.stem.lower()
    )
    if not source_candidates and not drum_candidates:
        raise ValueError("No source audio was found. Download a song first.")
    rhythm_source = drum_candidates[0] if drum_candidates else source_candidates[0]
    harmonic_source = source_candidates[0] if source_candidates else rhythm_source
    rhythm_samples = decode_audio(rhythm_source)
    bpm, tempo_confidence = estimate_bpm(rhythm_samples)
    beat_times = estimate_beat_times(rhythm_samples, bpm)
    harmonic_samples = rhythm_samples if harmonic_source == rhythm_source else decode_audio(harmonic_source)
    key, key_confidence = estimate_key(harmonic_samples)
    result = {
        "bpm": bpm,
        "tempo_confidence": tempo_confidence,
        "key": key,
        "key_confidence": key_confidence,
        "meter": "4/4",
        "downbeat_offset": beat_times[0] if beat_times else 0.0,
        "beat_times": beat_times,
        "rhythm_source": rhythm_source.name,
        "source": harmonic_source.name,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
    destination = analysis_path(project_folder)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
