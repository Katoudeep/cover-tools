from __future__ import annotations

import json
import math
import operator
import shutil
import statistics
import subprocess
import tempfile
from array import array
from datetime import datetime, timezone
from pathlib import Path

from cover.commands.uvr import find_uvr_input
from cover.services.beat_grid import (
    BeatGrid,
    apply_correction,
    build_grid,
    grid_fields,
    load_correction,
)
from cover.services.chord_correction import apply_correction as apply_chord_correction
from cover.services.chord_correction import load_correction as load_chord_correction
from cover.services.count_in import apply_count_ins, load_count_ins
from cover.services.drum_tempo import fit_tempo
from cover.services.harmony import SAMPLE_RATE, analyze_harmony, analyze_spectrum


AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg"}
BEAT_MODEL_NAME = "beat-this-small0"


def decode_audio(path: Path, max_seconds: int | None = None) -> list[float]:
    command = [
        "ffmpeg", "-v", "error", "-i", str(path),
    ]
    if max_seconds is not None:
        command.extend(["-t", str(max_seconds)])
    command.extend(["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"])
    completed = subprocess.run(command, check=False, capture_output=True)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(message or "FFmpeg could not decode the source audio.")
    values = array("h")
    values.frombytes(completed.stdout)
    if not values:
        raise RuntimeError("The source audio contains no decodable samples.")
    return [value / 32768.0 for value in values]


ONSET_HOP = 128


def onset_strengths(
    samples: list[float], sample_rate: int = SAMPLE_RATE
) -> tuple[list[float], list[float], float]:
    """Attack strength per frame, for the full sound and for the bass range."""
    smoothing = 1 - math.exp(-2 * math.pi * 150 / sample_rate)
    low = 0.0
    full_energy, bass_energy = [], []
    for start in range(0, len(samples) - ONSET_HOP + 1, ONSET_HOP):
        full = bass = 0.0
        for value in samples[start : start + ONSET_HOP]:
            low += smoothing * (value - low)
            full += value * value
            bass += low * low
        full_energy.append(full / ONSET_HOP)
        bass_energy.append(bass / ONSET_HOP)

    def rises(energies: list[float]) -> list[float]:
        # Logarithmic levels let quiet passages count as much as loud ones.
        floor = max(energies, default=0.0) * 1e-4 + 1e-12
        levels = [math.log10(energy + floor) for energy in energies]
        rise = [0.0] * len(levels)
        for index in range(1, len(levels)):
            recent = levels[max(0, index - 4) : index]
            rise[index] = max(0.0, levels[index] - sum(recent) / len(recent))
        deviation = statistics.pstdev(rise) if len(rise) > 1 else 0.0
        return [value / deviation for value in rise] if deviation else rise

    return rises(full_energy), rises(bass_energy), sample_rate / ONSET_HOP


def _tempo(onsets: list[float], frame_rate: float) -> tuple[float, float]:
    if len(onsets) < 4 * frame_rate or not any(onsets):
        return 120.0, 0.0
    mean = statistics.fmean(onsets)
    centred = [value - mean for value in onsets]
    longest = min(len(centred) - 1, math.ceil(4 * 60 * frame_rate / 55) + 2)
    # Two minutes from the middle are enough for the tempo.
    span = round(120 * frame_rate)
    begin = max(0, (len(centred) - span) // 2)
    part = centred[begin : begin + span]
    longest = min(longest, len(part) - 1)
    similarity = [
        sum(map(operator.mul, part, part[lag:])) / (len(part) - lag) for lag in range(longest + 1)
    ]

    def at(lag: float) -> float:
        index = int(lag)
        if index + 1 > longest:
            return 0.0
        return similarity[index] * (index + 1 - lag) + similarity[index + 1] * (lag - index)

    scores = []
    for step in range(521):
        bpm = 60 + step * 0.25
        lag = 60 * frame_rate / bpm
        prior = math.exp(-0.5 * (math.log2(bpm / 115) / 0.7) ** 2)
        scores.append((prior * (at(lag) + 0.6 * at(2 * lag) + 0.4 * at(4 * lag)), bpm))
    best_score, best = max(scores)
    if best_score <= 0:
        return 120.0, 0.0
    second = max((score for score, bpm in scores if abs(bpm / best - 1) > 0.06), default=0.0)
    return best, max(0.0, min(1.0, (best_score - second) / best_score))


def _follow(onsets: list[float], frame_rate: float, bpm: float) -> list[int]:
    """The chain of beats that best fits both the attacks and an even tempo."""
    period = 60 * frame_rate / bpm
    # Each beat may move, but the further from the tempo, the higher the cost.
    steps = [
        (step, 80 * math.log(step / period) ** 2)
        for step in range(max(1, round(period * 0.6)), round(period * 1.6) + 1)
    ]
    totals, previous = [], []
    for index, onset in enumerate(onsets):
        best, source = 0.0, -1
        for step, cost in steps:
            if step > index:
                break
            candidate = totals[index - step] - cost
            if candidate > best:
                best, source = candidate, index - step
        totals.append(onset + best)
        previous.append(source)
    if not totals:
        return []
    tail = range(max(0, len(totals) - math.ceil(period * 1.5)), len(totals))
    index = max(tail, key=totals.__getitem__)
    beats = []
    while index >= 0:
        beats.append(index)
        index = previous[index]
    return beats[::-1]


def estimate_bpm(samples: list[float], sample_rate: int = SAMPLE_RATE) -> tuple[float, float]:
    onsets, _, frame_rate = onset_strengths(samples, sample_rate)
    bpm, confidence = _tempo(onsets, frame_rate)
    return round(bpm, 1), round(confidence, 2)


def track_beats_from_onsets(
    samples: list[float], sample_rate: int = SAMPLE_RATE
) -> tuple[list[float], list[float], float]:
    """Built-in tracker: beat times, bass strength at each beat, and confidence."""
    onsets, bass, frame_rate = onset_strengths(samples, sample_rate)
    bpm, confidence = _tempo(onsets, frame_rate)
    if not confidence and not any(onsets):
        return [], [], 0.0
    frames = _follow(onsets, frame_rate, bpm)
    if bpm >= 110 and len(frames) >= 16:
        # If every other beat is much quieter, those are the "and" between slower beats.
        def loudness(frame: int, frames_long: int = 5) -> float:
            part = samples[frame * ONSET_HOP : (frame + frames_long) * ONSET_HOP]
            return math.sqrt(math.fsum(value * value for value in part) / max(1, len(part)))

        attack = [max(0.0, loudness(frame) - loudness(max(0, frame - 4), 3)) for frame in frames]
        even, odd = statistics.median(attack[::2]), statistics.median(attack[1::2])
        if min(even, odd) < 0.35 * max(even, odd):
            frames = frames[::2] if even > odd else frames[1::2]
    strengths = [max(bass[max(0, frame - 2) : frame + 3]) for frame in frames]
    loudest = max(strengths, default=0.0) or 1.0
    times = [round((frame + 0.5) / frame_rate, 4) for frame in frames]
    return times, [value / loudest for value in strengths], round(confidence, 2)


def estimate_beat_times(
    samples: list[float], bpm: float, sample_rate: int = SAMPLE_RATE
) -> list[float]:
    onsets, _, frame_rate = onset_strengths(samples, sample_rate)
    if not any(onsets) or bpm <= 0:
        return []
    return [round((frame + 0.5) / frame_rate, 4) for frame in _follow(onsets, frame_rate, bpm)]


def beat_model_executable() -> Path | None:
    found = shutil.which("beat_this")
    candidates = [Path(found)] if found else []
    candidates.append(Path.home() / ".local" / "bin" / "beat_this")
    return next((path for path in candidates if path.is_file()), None)


def track_beats_with_model(path: Path) -> tuple[list[float], list[float], list[int]]:
    executable = beat_model_executable()
    if executable is None:
        raise RuntimeError("Beat This is not installed.")
    with tempfile.TemporaryDirectory(prefix="coverforge-beats-") as directory:
        output = Path(directory) / "track.beats"
        completed = subprocess.run(
            [
                str(executable),
                str(path),
                "--model", "small0",
                "--gpu", "-1",
                "--output", str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0 or not output.is_file():
            message = (completed.stderr or completed.stdout).strip()
            raise RuntimeError(message or "Beat This could not analyze the track.")
        beats: list[float] = []
        positions: list[int] = []
        for line in output.read_text(encoding="utf-8").splitlines():
            columns = line.split()
            if not columns:
                continue
            beats.append(float(columns[0]))
            positions.append(int(columns[1]) if len(columns) > 1 else 0)
        if len(beats) < 2:
            raise RuntimeError("Beat This returned too few beats.")
        downbeats = [beat for beat, position in zip(beats, positions) if position == 1]
        return beats, downbeats, positions


def bpm_from_beats(beats: list[float]) -> float:
    fit = fit_tempo(beats)
    return round(fit.bpm, 2) if fit else 120.0


def meter_from_positions(positions: list[int]) -> str:
    bar_lengths: list[int] = []
    current = 0
    for position in positions:
        if position == 1 and current:
            if 2 <= current <= 7:
                bar_lengths.append(current)
            current = 1
        else:
            current += 1
    if len(bar_lengths) < 2:
        return "4/4"
    numerator = statistics.mode(bar_lengths)
    return "6/8" if numerator == 6 else f"{numerator}/4"


def analysis_path(project_folder: Path) -> Path:
    return project_folder / "04_DAW_Project" / "song.analysis.json"


def load_analysis(project_folder: Path) -> dict[str, object] | None:
    """The song analysis, with the beat, count-ins, chords, and key as set by the user."""
    analysis = load_detected_analysis(project_folder)
    if analysis is None:
        return None
    try:
        analysis = apply_correction(analysis, load_correction(project_folder))
    except ValueError:
        pass
    analysis = apply_count_ins(analysis, load_count_ins(project_folder))
    return apply_chord_correction(analysis, load_chord_correction(project_folder))


def load_detected_analysis(project_folder: Path) -> dict[str, object] | None:
    path = analysis_path(project_folder)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def mix_audio(project_folder: Path) -> Path | None:
    """The full mix on the same timeline as the stems: what UVR received."""
    path, _ = find_uvr_input(project_folder)
    if path is not None:
        return path
    source_dir = project_folder / "01_Source_Audio"
    return next(
        (
            path for path in sorted(source_dir.rglob("*"))
            if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES
        ),
        None,
    )


def _find_stem(project_folder: Path, word: str) -> Path | None:
    return next(
        (
            path for path in sorted((project_folder / "03_Stems").rglob("*"))
            if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES and word in path.stem.lower()
        ),
        None,
    )


def beat_check(grid: BeatGrid, model: str) -> str | None:
    """Why a person should check the beat, or None when it looks dependable."""
    if len(grid.beats) < 8:
        return "Very few beats were found."
    if model == "onset-fallback":
        return "Beat This was not available, so a simpler method was used."
    if grid.downbeat_agreement < 0.75:
        return "Beat 1 was not clear."
    return None


def analyze_project(project_folder: Path) -> dict[str, object]:
    drums = _find_stem(project_folder, "drum")
    mix = mix_audio(project_folder)
    if mix is None and drums is None:
        raise ValueError("No source audio was found. Download a song first.")
    # The full mix first: beat 1 is heard in the harmony, which a drum stem lacks,
    # and a drum stem is silent when only other instruments play.
    rhythm_source = mix or drums
    harmonic_source = mix or drums
    chord_source = _find_stem(project_folder, "other") or harmonic_source
    bass_source = _find_stem(project_folder, "bass")
    model_error = None
    beats: list[float] = []
    downbeats: list[float] = []
    accents: list[float] | None = None
    tempo_confidence = None
    harmonic_samples: list[float] | None = None
    try:
        beats, downbeats, _ = track_beats_with_model(rhythm_source)
        beat_model = BEAT_MODEL_NAME
        if drums is not None and drums != rhythm_source:
            first = build_grid(beats, downbeats)
            if not first.steady or first.downbeat_agreement < 0.75:
                # Unclear in the mix. Use the drums only if they are clearly better.
                try:
                    drum_beats, drum_downbeats, _ = track_beats_with_model(drums)
                    second = build_grid(drum_beats, drum_downbeats)
                    if (second.steady, second.downbeat_agreement) > (first.steady, first.downbeat_agreement + 0.1):
                        beats, downbeats, rhythm_source = drum_beats, drum_downbeats, drums
                except RuntimeError:
                    pass
    except RuntimeError as exc:
        model_error = str(exc)
        beat_model = "onset-fallback"
        # Without the model, drums are easier to follow than the mix.
        rhythm_source = drums or mix
        rhythm_samples = decode_audio(rhythm_source, None)
        if rhythm_source == harmonic_source:
            harmonic_samples = rhythm_samples
        beats, accents, tempo_confidence = track_beats_from_onsets(rhythm_samples)
    if harmonic_samples is None:
        harmonic_samples = decode_audio(harmonic_source, None)
    mix_sound = analyze_spectrum(harmonic_samples)
    duration = len(harmonic_samples) / SAMPLE_RATE
    del harmonic_samples
    chord_sound = mix_sound if chord_source == harmonic_source else analyze_spectrum(decode_audio(chord_source, None))
    bass_sound = analyze_spectrum(decode_audio(bass_source, None)) if bass_source else None
    grid = build_grid(beats, downbeats, accents=accents)
    harmony = analyze_harmony(chord_sound, grid.beats, duration, None, bass_sound, mix_sound)
    changes = [float(chord["start"]) for chord in harmony.chords[1:]]
    # Same beats, but now the harmony also has a say in where beat 1 is.
    grid = build_grid(beats, downbeats, changes, accents)
    # Chords mostly change on beat 1, so listen again with the bars known.
    beat = grid_fields(grid)
    try:
        beat = apply_correction(beat, load_correction(project_folder))
    except ValueError:
        pass
    harmony = analyze_harmony(
        chord_sound, beat["beat_times"], duration, beat["beat_positions"], bass_sound, mix_sound
    )
    result = {
        **grid_fields(grid),
        "tempo_confidence": tempo_confidence,
        "key": harmony.key,
        "key_confidence": harmony.key_confidence,
        "tuning_cents": harmony.tuning_cents,
        "beat_model": beat_model,
        "beat_model_error": model_error,
        "beat_check": beat_check(grid, beat_model),
        "chords": harmony.chords,
        "chord_source": chord_source.name,
        "chord_model": "key-and-bass-triads-v2",
        "rhythm_source": rhythm_source.name,
        "source": harmonic_source.name,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
    destination = analysis_path(project_folder)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".json.partial")
    temporary.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return load_analysis(project_folder) or result
