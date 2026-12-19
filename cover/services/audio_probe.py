from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Callable


ANALYZER_VERSION = "audio-probe-v1"
CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str], runner: CommandRunner = subprocess.run) -> subprocess.CompletedProcess[str]:
    completed = runner(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout).strip() or "Audio inspection failed.")
    return completed


def probe_audio(path: Path, runner: CommandRunner = subprocess.run) -> dict[str, Any]:
    completed = _run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries",
            "stream=codec_name,sample_fmt,sample_rate,channels,channel_layout,bits_per_sample,bits_per_raw_sample,duration,duration_ts,time_base:format=format_name,duration,size",
            "-of", "json", str(path),
        ],
        runner,
    )
    payload = json.loads(completed.stdout)
    streams = payload.get("streams") or []
    if not streams:
        raise RuntimeError(f"No audio stream found: {path}")
    stream, container = streams[0], payload.get("format") or {}

    def number(value: Any, kind: type[int] | type[float]) -> int | float | None:
        try:
            return kind(value)
        except (TypeError, ValueError):
            return None

    return {
        "duration_seconds": number(stream.get("duration") or container.get("duration"), float),
        "duration_samples": number(stream.get("duration_ts"), int),
        "time_base": stream.get("time_base"),
        "sample_rate": number(stream.get("sample_rate"), int),
        "channels": number(stream.get("channels"), int),
        "channel_layout": stream.get("channel_layout") or "unknown",
        "codec": stream.get("codec_name") or "unknown",
        "sample_format": stream.get("sample_fmt") or "unknown",
        "bits_per_sample": number(
            stream.get("bits_per_raw_sample") or stream.get("bits_per_sample"), int
        ),
        "container": container.get("format_name") or "unknown",
        "size_bytes": number(container.get("size"), int) or path.stat().st_size,
    }


def _last_json_object(text: str) -> dict[str, Any]:
    for match in reversed(list(re.finditer(r"\{[\s\S]*?\}", text))):
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
    raise RuntimeError("FFmpeg did not return loudness measurements.")


def measure_loudness(path: Path, runner: CommandRunner = subprocess.run) -> dict[str, Any]:
    completed = _run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
            "-af", "loudnorm=I=-23:LRA=7:TP=-2:print_format=json", "-f", "null", "-",
        ],
        runner,
    )
    raw = _last_json_object(completed.stderr)

    def value(name: str) -> float | None:
        try:
            parsed = float(raw[name])
            return parsed if parsed > -90 else None
        except (KeyError, TypeError, ValueError):
            return None

    integrated = value("input_i")
    true_peak = value("input_tp")
    return {
        "integrated_lufs": integrated,
        "loudness_range_lu": value("input_lra"),
        "true_peak_dbtp": true_peak,
        "threshold_lufs": value("input_thresh"),
        "potential_clipping": true_peak is not None and true_peak >= -0.1,
    }


def detect_silence(
    path: Path,
    duration: float | None,
    threshold_db: float = -50.0,
    minimum_seconds: float = 0.5,
    runner: CommandRunner = subprocess.run,
) -> dict[str, Any]:
    completed = _run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
            "-af", f"silencedetect=noise={threshold_db}dB:d={minimum_seconds}",
            "-f", "null", "-",
        ],
        runner,
    )
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", completed.stderr)]
    ends = [float(value) for value in re.findall(r"silence_end:\s*([0-9.]+)", completed.stderr)]
    intervals: list[dict[str, float]] = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else duration
        if end is not None and end >= start:
            intervals.append({"start": round(start, 6), "end": round(end, 6), "duration": round(end - start, 6)})
    leading = intervals[0]["end"] if intervals and intervals[0]["start"] <= 0.01 else 0.0
    trailing = 0.0
    if duration and intervals and intervals[-1]["end"] >= duration - 0.05:
        trailing = max(0.0, duration - intervals[-1]["start"])
    return {
        "threshold_db": threshold_db,
        "minimum_seconds": minimum_seconds,
        "leading_seconds": round(leading, 6),
        "trailing_seconds": round(trailing, 6),
        "intervals": intervals,
        "policy": "report_only",
    }


def analyze_audio_file(
    path: Path,
    *,
    silence_threshold_db: float = -50.0,
    silence_minimum_seconds: float = 0.5,
    runner: CommandRunner = subprocess.run,
) -> dict[str, Any]:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"Audio file not found: {path}")
    technical = probe_audio(path, runner)
    return {
        "analyzer_version": ANALYZER_VERSION,
        "path": str(path),
        "fingerprint": {"algorithm": "sha256", "value": sha256_file(path)},
        "technical": technical,
        "loudness": measure_loudness(path, runner),
        "silence": detect_silence(
            path,
            technical.get("duration_seconds"),
            silence_threshold_db,
            silence_minimum_seconds,
            runner,
        ),
    }
