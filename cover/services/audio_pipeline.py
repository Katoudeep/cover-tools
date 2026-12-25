from __future__ import annotations

import hashlib
import json
import math
import random
import re
import subprocess
import wave
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from cover.commands.uvr import find_source_audio
from cover.services.audio_probe import (
    ANALYZER_VERSION,
    analyze_audio_file,
    measure_loudness,
    probe_audio,
    sha256_file,
)
from cover.services.count_in import silent_ranges
from cover.services.song_analysis import load_analysis
from cover.services.loudness import TARGET_LUFS, volume_match


PIPELINE_SCHEMA = 1
PIPELINE_VERSION = "live-export-mvp-v2"
AUDIO_SUFFIXES = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".m4a", ".aac", ".ogg"}


def _analysis_root(project: Path) -> Path:
    return project / "04_DAW_Project" / "Analysis"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def _settings_hash(settings: dict[str, Any]) -> str:
    encoded = json.dumps(settings, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def analyze_cached(
    audio: Path,
    destination: Path,
    *,
    silence_threshold_db: float = -50.0,
    silence_minimum_seconds: float = 0.5,
    force: bool = False,
) -> tuple[dict[str, Any], bool]:
    settings = {
        "silence_threshold_db": silence_threshold_db,
        "silence_minimum_seconds": silence_minimum_seconds,
    }
    fingerprint = sha256_file(audio)
    settings_hash = _settings_hash(settings)
    if not force and destination.is_file():
        try:
            cached = json.loads(destination.read_text(encoding="utf-8"))
            if (
                cached.get("analyzer_version") == ANALYZER_VERSION
                and cached.get("fingerprint", {}).get("value") == fingerprint
                and cached.get("settings_hash") == settings_hash
            ):
                return cached, True
        except (OSError, json.JSONDecodeError):
            pass
    result = analyze_audio_file(
        audio,
        silence_threshold_db=silence_threshold_db,
        silence_minimum_seconds=silence_minimum_seconds,
    )
    result.update(
        {
            "schema_version": PIPELINE_SCHEMA,
            "settings": settings,
            "settings_hash": settings_hash,
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    _write_json(destination, result)
    return result, False


def analyze_project_source(project: Path, *, force: bool = False) -> dict[str, Any]:
    source = find_source_audio(project)
    if source is None:
        raise ValueError("No source WAV was found in 01_Source_Audio.")
    result, cached = analyze_cached(source, _analysis_root(project) / "source.analysis.json", force=force)
    return {**result, "cached": cached}


def find_stems(project: Path) -> list[Path]:
    folder = project / "03_Stems"
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES and "MIDI" not in path.parts
    ) if folder.is_dir() else []


def _safe_name(path: Path) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem).strip("_") or "stem"
    identity = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:8]
    return f"{clean}.{identity}.analysis.json"


def validate_project_stems(project: Path, *, force: bool = False) -> dict[str, Any]:
    stems = find_stems(project)
    if not stems:
        raise ValueError("No separated audio stems were found in 03_Stems.")
    reports: list[dict[str, Any]] = []
    for stem in stems:
        analysis, cached = analyze_cached(
            stem, _analysis_root(project) / "stems" / _safe_name(stem), force=force
        )
        reports.append({"name": stem.name, "path": str(stem), "cached": cached, **analysis})
    durations = [float(item["technical"]["duration_seconds"]) for item in reports]
    rates = sorted({item["technical"]["sample_rate"] for item in reports})
    difference = max(durations) - min(durations)
    warnings: list[str] = []
    if difference > 0.02:
        warnings.append(f"Stem durations differ by {difference:.3f} seconds; recording export will pad all stems to a common end.")
    if len(rates) > 1:
        warnings.append("Stem sample rates differ; recording export will convert all outputs consistently.")
    clipped = [
        (item["name"], item["loudness"].get("true_peak_dbtp"))
        for item in reports
        if item["loudness"]["potential_clipping"]
    ]
    for name, true_peak in clipped:
        measurement = "unknown" if true_peak is None else f"{float(true_peak):+.2f} dBTP"
        warnings.append(
            f"{name} reaches {measurement}; it may clip during conversion or mixing. "
            "The recording profile will preserve its gain and report a headroom recommendation."
        )
    result = {
        "schema_version": PIPELINE_SCHEMA,
        "pipeline_version": PIPELINE_VERSION,
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "timeline_origin_seconds": 0.0,
        "duration_seconds": max(durations),
        "duration_difference_seconds": round(difference, 6),
        "sample_rates": rates,
        "stems": reports,
        "status": "warning" if warnings else "ready",
        "warnings": warnings,
        "limitations": [
            "Container and duration validation cannot by itself detect content shifted inside a stem.",
            "No stem is independently trimmed; intentional late entries remain on the shared timeline.",
        ],
    }
    _write_json(_analysis_root(project) / "stems.validation.json", result)
    return result


def _run_ffmpeg(command: list[str]) -> None:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "FFmpeg export failed.")


def _volume(gain_db: float) -> str:
    return f"volume={gain_db:.2f}dB," if gain_db else ""


def _apply_gain(path: Path, gain_db: float) -> None:
    if not gain_db:
        return
    temporary = path.with_suffix(".gain.partial.wav")
    _run_ffmpeg([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
        "-af", f"volume={gain_db:.2f}dB", "-c:a", "pcm_s24le", str(temporary),
    ])
    temporary.replace(path)


def _render_stem(
    source: Path, destination: Path, duration: float, sample_rate: int, gain_db: float = 0.0
) -> None:
    temporary = destination.with_suffix(".partial.wav")
    _run_ffmpeg(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
            "-map", "0:a:0", "-af", f"{_volume(gain_db)}apad,atrim=duration={duration:.9f}",
            "-ar", str(sample_rate), "-c:a", "pcm_s24le", str(temporary),
        ]
    )
    temporary.replace(destination)


def _render_mix(
    sources: list[Path],
    destination: Path,
    duration: float,
    sample_rate: int,
    gain_db: float | None = None,
) -> None:
    """Mix the stems. With a gain, the mix keeps the level the exported stems have together."""
    if not sources:
        return
    normalize = 1 if gain_db is None else 0
    temporary = destination.with_suffix(".partial.wav")
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for source in sources:
        command.extend(["-i", str(source)])
    inputs = "".join(f"[{index}:a]" for index in range(len(sources)))
    filters = (
        f"{inputs}amix=inputs={len(sources)}:duration=longest:normalize={normalize},"
        f"{_volume(gain_db or 0.0)}apad,atrim=duration={duration:.9f}[mix]"
    )
    command.extend(
        ["-filter_complex", filters, "-map", "[mix]", "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s24le", str(temporary)]
    )
    _run_ffmpeg(command)
    temporary.replace(destination)


def _render_delayed_mix(
    sources: list[Path], destination: Path, duration: float, sample_rate: int, pre_roll: float
) -> None:
    """Render a backing mix with silence inserted before the shared timeline."""
    if not sources:
        raise ValueError("No stems were selected for the PA backing mix.")
    temporary = destination.with_suffix(".partial.wav")
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for source in sources:
        command.extend(["-i", str(source)])
    delay_ms = round(pre_roll * 1000)
    delayed = "".join(f"[{index}:a]adelay={delay_ms}:all=1[d{index}];" for index in range(len(sources)))
    inputs = "".join(f"[d{index}]" for index in range(len(sources)))
    filters = (
        f"{delayed}{inputs}amix=inputs={len(sources)}:duration=longest:normalize=1,"
        f"apad,atrim=duration={duration + pre_roll:.9f}[mix]"
    )
    command.extend(
        ["-filter_complex", filters, "-map", "[mix]", "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s24le", str(temporary)]
    )
    _run_ffmpeg(command)
    temporary.replace(destination)


def live_song_start(first_downbeat: float, bar_seconds: float, count_in_bars: int) -> float:
    """When the audio starts, so that its beat 1 falls on beat 1 of the click.

    Music before the first downbeat plays during the end of the count-in, the way
    a band counts in a pickup.
    """
    into_bar = first_downbeat % bar_seconds
    if min(into_bar, bar_seconds - into_bar) < 0.001:
        into_bar = 0.0
    start = count_in_bars * bar_seconds - into_bar
    return start if start >= 0 else start + bar_seconds


def _stereo_24_bit(samples: list[float]) -> bytes:
    return b"".join(int(sample * 8_388_607).to_bytes(3, "little", signed=True) * 2 for sample in samples)


@lru_cache(maxsize=8)
def _click_sound(frequency: float, length: int, sample_rate: int) -> bytes:
    return _stereo_24_bit([
        0.55 * math.exp(-7.0 * index / length) * math.sin(2 * math.pi * frequency * index / sample_rate)
        for index in range(length)
    ])


def _hi_hat_sound(length: int) -> bytes:
    """A closed hi-hat: a short burst of noise without its low end. The same on every export."""
    chance = random.Random(42)
    noise = [chance.uniform(-1, 1) for _ in range(length + 2)]
    return _stereo_24_bit([
        0.2 * math.exp(-6.0 * index / length) * (noise[index + 2] - 2 * noise[index + 1] + noise[index])
        for index in range(length)
    ])


def _write_click_track(
    destination: Path,
    *,
    track_duration: float,
    sample_rate: int,
    bpm: float,
    beats_per_bar: int,
    count_in_bars: int,
    song_start: float | None = None,
    count_ins: dict[str, Any] | None = None,
) -> tuple[float, int]:
    """Create a 24-bit PCM click whose first song downbeat follows the count-in.

    `count_ins` adds hi-hat hits at times of the song, and silences the click around them.
    """
    beat_seconds = 60.0 / bpm
    pre_roll = count_in_bars * beats_per_bar * beat_seconds if song_start is None else song_start
    total_duration = track_duration + pre_roll
    total_samples = round(total_duration * sample_rate)
    pulse_samples = max(1, round(0.045 * sample_rate))
    silent = [(start + pre_roll, end + pre_roll) for start, end in silent_ranges(count_ins)]
    sounds: dict[int, bytes] = {}
    for beat_index in range(math.ceil(total_duration / beat_seconds)):
        time = beat_index * beat_seconds
        if not any(start <= time < end for start, end in silent):
            sounds[round(time * sample_rate)] = _click_sound(
                1760.0 if beat_index % beats_per_bar == 0 else 1180.0, pulse_samples, sample_rate
            )
    hat = _hi_hat_sound(pulse_samples)
    for item in (count_ins or {}).get("items") or []:
        for hit in item["hits"]:
            sounds[round((hit["time"] + pre_roll) * sample_rate)] = hat
    starts = sorted(start for start in sounds if start < total_samples)
    temporary = destination.with_suffix(".partial.wav")
    with wave.open(str(temporary), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(3)
        output.setframerate(sample_rate)
        cursor = 0
        for start, following in zip(starts, starts[1:] + [total_samples]):
            if start > cursor:
                output.writeframesraw(b"\0" * ((start - cursor) * 6))
            length = min(pulse_samples, following - start)
            output.writeframesraw(sounds[start][: length * 6])
            cursor = start + length
        if cursor < total_samples:
            output.writeframesraw(b"\0" * ((total_samples - cursor) * 6))
    temporary.replace(destination)
    return pre_roll, total_samples


def _stem_role(path: Path) -> str:
    name = path.stem.lower()
    if "vocal" in name:
        return "vocals"
    if any(word in name for word in ("guitar", "gtr")):
        return "guitars"
    return "backing"


def export_live_profile(
    project: Path,
    *,
    bpm: float,
    meter: str = "4/4",
    count_in_bars: int = 2,
    sample_rate: int = 48_000,
    include_vocals: bool = False,
    include_guitars: bool = False,
    click_level_db: float = -9.0,
    match_volume: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Create synchronized PA, click, and monitoring assets for Logic Pro."""
    if not 30 <= bpm <= 300:
        raise ValueError("Live export BPM must be between 30 and 300.")
    match = re.fullmatch(r"([2-9])/([48])", meter)
    if not match:
        raise ValueError("Meter must use 2–9 beats with a quarter- or eighth-note denominator.")
    if count_in_bars not in {0, 1, 2, 4}:
        raise ValueError("Count-in must be 0, 1, 2, or 4 bars.")
    validation = validate_project_stems(project)
    stems = [Path(item["path"]) for item in validation["stems"]]
    selected = [
        stem for stem in stems
        if _stem_role(stem) == "backing"
        or (_stem_role(stem) == "vocals" and include_vocals)
        or (_stem_role(stem) == "guitars" and include_guitars)
    ]
    if not selected:
        raise ValueError("No stems match the selected live backing options.")
    beats_per_bar = int(match.group(1))
    rate_label = "44k1" if sample_rate == 44_100 else f"{sample_rate // 1000}k"
    output = project / "06_Exports" / "Live" / f"logic-live-{rate_label}"
    manifest_path = output / "manifest.json"
    analysis = load_analysis(project) or {}
    first_downbeat = float(analysis.get("downbeat_offset") or 0.0)
    warnings = list(validation["warnings"])
    if not analysis:
        warnings.append("The song was not analyzed, so the click assumes that the audio starts on beat 1.")
    else:
        if abs(float(analysis.get("bpm") or bpm) / bpm - 1) > 0.002:
            warnings.append(f"The song was analyzed at {analysis.get('bpm')} BPM, but the click uses {bpm:g} BPM.")
        if analysis.get("beat_steady") is False:
            warnings.append("The tempo of this song moves, so a constant click will drift away from it.")
        if analysis.get("beat_check"):
            warnings.append(f"{analysis['beat_check']} Check the beat in Prepare before using this click.")
    settings = {
        "profile": "live_performance", "first_downbeat_seconds": first_downbeat, "sample_rate": sample_rate, "bit_depth": 24,
        "bpm": bpm, "meter": meter, "count_in_bars": count_in_bars,
        "include_vocals": include_vocals, "include_guitars": include_guitars,
        "click_level_db": click_level_db,
    }
    if match_volume:
        settings["match_volume_lufs"] = TARGET_LUFS
    count_ins = analysis.get("count_ins")
    if count_ins:
        settings["count_ins"] = count_ins
    fingerprints = {item["name"]: item["fingerprint"]["value"] for item in validation["stems"]}
    cache_key = _settings_hash({"version": PIPELINE_VERSION, "settings": settings, "inputs": fingerprints})
    if not force and manifest_path.is_file():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing.get("cache_key") == cache_key and all(Path(item["path"]).is_file() for item in existing.get("outputs", [])):
                return {**existing, "cached": True}
        except (OSError, json.JSONDecodeError):
            pass
    output.mkdir(parents=True, exist_ok=True)
    duration = float(validation["duration_seconds"])
    pre_roll = live_song_start(first_downbeat, beats_per_bar * 60.0 / bpm, count_in_bars)
    backing = output / "01_PA_backing.wav"
    click = output / "02_click.wav"
    monitor = output / "03_monitor_reference.wav"
    _render_delayed_mix(selected, backing, duration, sample_rate, pre_roll)
    matched = None
    if match_volume:
        # Measure the backing itself: it sounds different without vocals or guitars.
        matched = volume_match(measure_loudness(backing))
        _apply_gain(backing, matched["gain_db"] or 0.0)
    _write_click_track(click, track_duration=duration, sample_rate=sample_rate, bpm=bpm, beats_per_bar=beats_per_bar, count_in_bars=count_in_bars, song_start=pre_roll, count_ins=count_ins)
    temporary_monitor = monitor.with_suffix(".partial.wav")
    _run_ffmpeg([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(backing), "-i", str(click),
        "-filter_complex", f"[0:a]volume=-3dB[b];[1:a]volume={click_level_db}dB[c];[b][c]amix=inputs=2:duration=longest:normalize=0[m]",
        "-map", "[m]", "-ar", str(sample_rate), "-c:a", "pcm_s24le", str(temporary_monitor),
    ])
    temporary_monitor.replace(monitor)
    total_duration = duration + pre_roll
    expected_samples = round(total_duration * sample_rate)
    reports = []
    for path, purpose in ((backing, "pa_backing"), (click, "private_click"), (monitor, "monitor_reference")):
        technical = probe_audio(path)
        samples = round(float(technical["duration_seconds"]) * sample_rate)
        reports.append({
            "name": path.name, "path": str(path), "purpose": purpose, "sha256": sha256_file(path),
            "sample_rate": technical["sample_rate"], "duration_seconds": technical["duration_seconds"],
            "sample_count": samples, "alignment_ok": abs(samples - expected_samples) <= 1,
        })
    manifest = {
        "schema_version": PIPELINE_SCHEMA, "pipeline_version": PIPELINE_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(), "cache_key": cache_key, "cached": False,
        "settings": settings, "package_path": str(output),
        "timeline": {"origin_seconds": 0.0, "song_start_seconds": pre_roll, "duration_seconds": total_duration},
        "selected_stems": [stem.name for stem in selected], "outputs": reports,
        "volume_match": matched,
        "qa": {"all_aligned": all(item["alignment_ok"] for item in reports), "expected_sample_count": expected_samples,
               "click_is_separate_from_pa": True, "originals_modified": False, "warnings": warnings},
        "limitations": [
            "This first live profile uses a constant validated BPM and meter; tempo maps are not generated yet.",
            "In four-stem UVR output, guitars may remain inside the Other stem and cannot be excluded independently.",
        ],
    }
    _write_json(manifest_path, manifest)
    return manifest


def update_ready_for_logic_shortcut(project: Path, package: Path) -> dict[str, Any]:
    shortcut_root = project.parent.parent / "ReadyForLogic"
    shortcut_root.mkdir(parents=True, exist_ok=True)
    shortcut = shortcut_root / project.name
    if shortcut.is_symlink():
        if shortcut.resolve(strict=False) != package.resolve():
            shortcut.unlink()
        else:
            return {"path": str(shortcut), "target": str(package), "status": "current"}
    elif shortcut.exists():
        return {
            "path": str(shortcut),
            "target": str(package),
            "status": "blocked",
            "warning": "A real file or folder already uses this shortcut name; it was not replaced.",
        }
    shortcut.symlink_to(package, target_is_directory=True)
    return {"path": str(shortcut), "target": str(package), "status": "created"}


def export_recording_profile(
    project: Path,
    *,
    sample_rate: int = 48_000,
    include_instrumental: bool = True,
    match_volume: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    validation = validate_project_stems(project)
    rate_label = "44k1" if sample_rate == 44_100 else f"{sample_rate // 1000}k"
    output = project / "06_Exports" / "Recording" / f"logic-{rate_label}-24bit"
    manifest_path = output / "manifest.json"
    settings = {
        "profile": "cover_recording",
        "sample_rate": sample_rate,
        "bit_depth": 24,
        "include_instrumental": include_instrumental,
        "normalization": "none",
        "limiting": "none",
        "silence_policy": "preserve_shared_timeline",
    }
    matched = None
    if match_volume:
        source = analyze_project_source(project)
        matched = volume_match(
            source["loudness"], [item["loudness"].get("true_peak_dbtp") for item in validation["stems"]]
        )
        if matched["gain_db"] is None:
            raise ValueError("The loudness of the source could not be measured, so its volume cannot be matched.")
        settings["normalization"] = {"one_gain_for_all_stems_db": matched["gain_db"], "target_lufs": TARGET_LUFS}
    gain = matched["gain_db"] if matched else None
    input_fingerprints = {item["name"]: item["fingerprint"]["value"] for item in validation["stems"]}
    cache_key = _settings_hash({"version": PIPELINE_VERSION, "settings": settings, "inputs": input_fingerprints})
    if not force and manifest_path.is_file():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing.get("cache_key") == cache_key and all(Path(item["path"]).is_file() for item in existing.get("outputs", [])):
                existing["package_path"] = str(output)
                existing["ready_for_logic"] = update_ready_for_logic_shortcut(project, output)
                _write_json(manifest_path, existing)
                return {**existing, "cached": True}
        except (OSError, json.JSONDecodeError):
            pass
    output.mkdir(parents=True, exist_ok=True)
    duration = float(validation["duration_seconds"])
    stems = [Path(item["path"]) for item in validation["stems"]]
    rendered: list[Path] = []
    for index, source in enumerate(stems, 1):
        destination = output / f"{index:02d}_{source.stem}.wav"
        _render_stem(source, destination, duration, sample_rate, gain or 0.0)
        rendered.append(destination)
    reference = output / "reference_mix.wav"
    _render_mix(stems, reference, duration, sample_rate, gain)
    rendered.append(reference)
    if include_instrumental:
        instrumental_sources = [source for source in stems if "vocal" not in source.stem.lower()]
        instrumental = output / "instrumental_mix.wav"
        _render_mix(instrumental_sources, instrumental, duration, sample_rate, gain)
        if instrumental.is_file():
            rendered.append(instrumental)
    output_reports = []
    expected_samples = round(duration * sample_rate)
    for path in rendered:
        technical = probe_audio(path)
        actual_samples = round(float(technical["duration_seconds"]) * sample_rate)
        output_reports.append(
            {
                "name": path.name,
                "path": str(path),
                "sha256": sha256_file(path),
                "sample_rate": technical["sample_rate"],
                "duration_seconds": technical["duration_seconds"],
                "sample_count": actual_samples,
                "alignment_ok": abs(actual_samples - expected_samples) <= 1,
            }
        )
    gains = []
    for item in validation["stems"]:
        peak = item["loudness"].get("true_peak_dbtp")
        gains.append({"stem": item["name"], "suggested_gain_db_for_6db_headroom": None if peak is None else round(-6.0 - float(peak) - (gain or 0.0), 2)})
    manifest = {
        "schema_version": PIPELINE_SCHEMA,
        "pipeline_version": PIPELINE_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "cache_key": cache_key,
        "cached": False,
        "settings": settings,
        "package_path": str(output),
        "timeline": {"origin_seconds": 0.0, "duration_seconds": duration, "pre_roll_seconds": 0.0},
        "inputs": input_fingerprints,
        "gain_recommendations": gains,
        "volume_match": matched,
        "outputs": output_reports,
        "qa": {
            "all_aligned": all(item["alignment_ok"] for item in output_reports),
            "expected_sample_count": expected_samples,
            "originals_modified": False,
            "warnings": validation["warnings"],
        },
    }
    manifest["ready_for_logic"] = update_ready_for_logic_shortcut(project, output)
    _write_json(manifest_path, manifest)
    return manifest
