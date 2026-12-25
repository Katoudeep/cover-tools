"""Gives lyrics their times.

`line_up` moves lyrics that already have times, so that they fit this recording.
`time_lyrics` finds the time of every line by listening to the Vocals stem. The
listening is done by lyric-align, a separate program (see cover/GUI.md).
"""
from __future__ import annotations

import json
import math
import operator
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave
from array import array
from collections.abc import Callable
from pathlib import Path
from typing import Any

from cover.services.lyrics import clean_lyrics, format_lrc, load_lyrics, parse_lrc, save_lyrics

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg"}
RATE = 8_000
STEP = 0.05
FARTHEST_SHIFT = 90.0
# How sure a shift must be: how much louder the voice gets at the lines, and how far the next best is behind.
CLEAR_START = 0.15
CLEAR_LEAD = 0.2
MODELS = {"small": 0.5, "medium": 1.5}
LANGUAGES = {
    "en": "English", "es": "Spanish", "ja": "Japanese", "pt": "Portuguese", "fr": "French",
    "it": "Italian", "de": "German", "ko": "Korean", "zh": "Chinese",
}
INSTALL_COMMAND = 'uv tool install "lyric-align[asr]" --python 3.12'
CACHE_FILE = "lyrics.heard.json"


class LyricTimingError(RuntimeError):
    """The lyrics could not be timed."""


def find_vocal_stem(project: Path) -> Path | None:
    """The stem with the main voice, never an instrumental."""
    stems = project / "03_Stems"
    found = [
        path for path in sorted(stems.rglob("*"))
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES and "vocal" in path.name.lower()
        and not any(word in path.name.lower().replace("_", " ") for word in ("no vocal", "instrumental"))
    ] if stems.is_dir() else []
    return min(found, key=lambda path: ("back" in path.name.lower(), "lead" not in path.name.lower()), default=None)


def load_voice(path: Path) -> tuple[array, int]:
    """The audio in mono, at a low rate that is enough to hear when someone sings."""
    samples = array("h")
    if shutil.which("ffmpeg"):
        completed = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
            capture_output=True, check=False,
        )
        if completed.returncode != 0:
            raise LyricTimingError(completed.stderr.decode("utf-8", errors="replace").strip() or "The vocals could not be read.")
        samples.frombytes(completed.stdout[: len(completed.stdout) // 2 * 2])
        rate = RATE
    else:
        try:
            with wave.open(str(path), "rb") as source:
                if source.getsampwidth() != 2:
                    raise LyricTimingError("FFmpeg is needed to read this audio format.")
                channels, rate = source.getnchannels(), source.getframerate()
                samples.frombytes(source.readframes(source.getnframes()))
        except (wave.Error, EOFError, OSError) as exc:
            raise LyricTimingError("FFmpeg is needed to read this audio format.") from exc
        samples = samples[::channels]
    if sys.byteorder == "big":
        samples.byteswap()
    return samples, rate


def voice_level(samples: array, rate: int) -> list[float]:
    """How loud the voice is in every STEP, from 0 (silent) to 1 (the loudest parts)."""
    size = max(1, round(rate * STEP))
    levels = []
    for start in range(0, len(samples) - size + 1, size):
        block = samples[start : start + size]
        levels.append(20 * math.log10(max(1.0, math.sqrt(sum(map(operator.mul, block, block)) / size))))
    if not levels:
        return []
    top = sorted(levels)[int(len(levels) * 0.98)]
    if top < 20:
        return [0.0] * len(levels)
    return [min(1.0, max(0.0, (level - top + 35) / 35)) for level in levels]


def find_shift(times: list[float], levels: list[float]) -> float | None:
    """Seconds to add so that lines start where the voice starts, or None when that is not clear."""
    times = sorted(set(times))
    if len(times) < 5 or not any(levels):
        return None
    total = [0.0]
    for level in levels:
        total.append(total[-1] + level)
    last = len(levels)

    def mean(start: int, end: int) -> float:
        start, end = min(last, max(0, start)), min(last, max(0, end))
        return (total[end] - total[start]) / (end - start) if end > start else 0.0

    frames = [round(time / STEP) for time in times]
    half, long = round(0.4 / STEP), round(1.5 / STEP)
    # What the voice does around every moment: a line starts loud after a quieter breath.
    starts = [mean(at, at + half) - mean(at - half, at) if at >= half else 0.0 for at in range(last)]
    fit = [start + 0.5 * mean(at, at + long) for at, start in enumerate(starts)]
    farthest = round(FARTHEST_SHIFT / STEP)
    scores = {}
    for shift in range(-farthest, farthest + 1):
        inside = [frame + shift for frame in frames if 0 <= frame + shift < last]
        # A shift that pushes lines outside the recording does not fit it.
        if len(inside) >= 0.9 * len(frames):
            scores[shift] = sum(fit[at] for at in inside) / len(frames)
    if len(scores) < 2 / STEP:
        return None
    best = max(scores, key=lambda shift: (scores[shift], -abs(shift)))
    usual = statistics.median(scores.values())
    other = max((score for shift, score in scores.items() if abs(shift - best) > round(1 / STEP)), default=usual)
    begins = [starts[frame + best] for frame in frames if 0 <= frame + best < last]
    if sum(begins) / len(frames) < CLEAR_START or scores[best] - other < CLEAR_LEAD * (scores[best] - usual):
        return None
    return round(best * STEP, 2)


def line_up(project: Path, raw_lrc: Any) -> dict[str, Any]:
    """Moves all times together so that they fit the vocals of this project."""
    if not isinstance(raw_lrc, str):
        raise ValueError("Lyrics must be text.")
    lines = parse_lrc(raw_lrc)
    times = [line["time"] for line in lines if line["time"] is not None and line["text"]]
    answer = {"raw_lrc": format_lrc(lines), "shift": 0.0, "checked": False}
    stem = find_vocal_stem(project)
    if not times or stem is None:
        return {**answer, "reason": "no-vocals" if times else "no-times"}
    try:
        shift = find_shift(times, voice_level(*load_voice(stem)))
    except LyricTimingError:
        return {**answer, "reason": "unreadable"}
    if shift is None:
        return {**answer, "reason": "unclear"}
    if abs(shift) < 0.2:
        shift = 0.0
    for line in lines:
        if line["time"] is not None:
            line["time"] = max(0.0, line["time"] + shift)
    return {"raw_lrc": format_lrc(lines), "shift": shift, "checked": True}


def timing_program() -> Path | None:
    found = shutil.which("lyric-align")
    candidates = ([Path(found)] if found else []) + [Path.home() / ".local" / "bin" / "lyric-align"]
    return next((path for path in candidates if path.is_file()), None)


def model_ready(model: str) -> bool:
    cache = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub")
    return any(cache.glob(f"models--Systran--faster-whisper-{model}/snapshots/*/model.bin"))


def timing_status(project: Path) -> dict[str, Any]:
    stem = find_vocal_stem(project)
    return {
        "installed": timing_program() is not None,
        "install_command": INSTALL_COMMAND,
        "vocals": stem.name if stem else None,
        "languages": LANGUAGES,
        "models": [{"name": name, "gigabytes": size, "ready": model_ready(name)} for name, size in MODELS.items()],
    }


def run_program(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    program = timing_program()
    if program is None:
        raise LyricTimingError(f"lyric-align is not installed. Run: {INSTALL_COMMAND}")
    return subprocess.run(
        [str(program), *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace",
        # It reads and writes text files with the system's encoding.
        env={**os.environ, "PYTHONUTF8": "1"}, check=False,
    )


Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def in_order(times: list[float | None]) -> list[float | None]:
    """Keeps the longest run of times that only goes forward; the rest are wrong."""
    known = [index for index, time in enumerate(times) if time is not None]
    length: dict[int, int] = {}
    before: dict[int, int | None] = {}
    for position, index in enumerate(known):
        earlier = [item for item in known[:position] if times[item] < times[index]]
        before[index] = max(earlier, key=lambda item: length[item], default=None)
        length[index] = 1 + (length[before[index]] if before[index] is not None else 0)
    keep: set[int] = set()
    # Of two equal runs, the one that ends earlier: a single line far ahead is the usual mistake.
    index = max(known, key=lambda item: (length[item], -times[item]), default=None)
    while index is not None:
        keep.add(index)
        index = before[index]
    return [time if index in keep else None for index, time in enumerate(times)]


def fill_gaps(times: list[float | None]) -> list[float]:
    """A guess for every line without a time, spread between the lines around it."""
    known = [index for index, time in enumerate(times) if time is not None]
    filled = []
    for index, time in enumerate(times):
        if time is None:
            left = max((item for item in known if item < index), default=None)
            right = min((item for item in known if item > index), default=None)
            if left is None:
                time = times[right] - min(3, times[right] / (right + 1)) * (right - index)
            elif right is None:
                time = times[left] + 3 * (index - left)
            else:
                time = times[left] + (times[right] - times[left]) * (index - left) / (right - left)
        filled.append(round(time, 2))
    return filled


def time_lyrics(
    project: Path, language: str, model: str = "medium", run: Runner = run_program,
    report: Callable[[str], None] = lambda text: None,
) -> dict[str, Any]:
    """Times the saved lyrics of a project and saves them. Lines that need a check are listed in the settings."""
    if language not in LANGUAGES or model not in MODELS:
        raise LyricTimingError("Unknown language or model.")
    stem = find_vocal_stem(project)
    if stem is None:
        raise LyricTimingError("No Vocals stem was found. Separate the song first.")
    before = load_lyrics(project)
    words = [line["text"] for line in parse_lrc(clean_lyrics(before["raw_lrc"])["text"]) if line["text"]]
    # lyric-align skips lines that look like notes, such as "(ooh)" or "#1". Give it only the words.
    spoken = [" ".join(word.translate(str.maketrans("[]()（）#", "       ")).split()) for word in words]
    asked = [index for index, text in enumerate(spoken) if any(letter.isalnum() for letter in text)]
    if not asked:
        raise LyricTimingError("There are no lyrics yet. Paste the words first.")

    cache = project / ".coverforge-cache" / CACHE_FILE
    facts = stem.stat()
    key = {"stem": stem.name, "size": facts.st_size, "changed": facts.st_mtime_ns, "language": language, "model": model}
    with tempfile.TemporaryDirectory(prefix="coverforge-lyrics-") as directory:
        folder = Path(directory)
        lyrics, heard = folder / "lyrics.txt", folder / "heard.json"
        lyrics.write_text("\n".join(spoken[index] for index in asked) + "\n", encoding="utf-8")

        def attempt(arguments: list[str]) -> list[dict[str, Any]]:
            output = folder / "timed.json"
            output.unlink(missing_ok=True)
            completed = run([*arguments, str(lyrics), "--language", language, "-f", "json", "-o", str(output)])
            if completed.returncode != 0 or not output.is_file():
                message = completed.stderr.strip().splitlines()
                raise LyricTimingError(message[-1].removeprefix("error: ") if message else "The vocals could not be understood.")
            found = json.loads(output.read_text(encoding="utf-8"))
            if not isinstance(found, list) or len(found) != len(asked):
                raise LyricTimingError("lyric-align returned a different number of lines. Update it and try again.")
            return found

        def placed(found: list[dict[str, Any]]) -> int:
            return sum(1 for item in found if item.get("matched") and item.get("start") is not None)

        segments = _read_cache(cache, key)
        if segments is not None:
            report("Using what was heard last time.")
            heard.write_text(json.dumps(segments, ensure_ascii=False), encoding="utf-8")
            result = attempt(["--segments", str(heard)])
        else:
            if not model_ready(model):
                report(f"Downloading the speech model once, about {MODELS[model]} GB.")
            report(f"Listening to {stem.name}. This can take several minutes.")
            listen = [str(stem), "--model", model, "--dump-segments", str(heard)]
            result = attempt(listen)
            segments = json.loads(heard.read_text(encoding="utf-8"))
            if placed(result) < len(asked) * 0.6:
                # Its filter for silence can mistake long notes for silence.
                report("Few lines were found. Listening again for long notes.")
                try:
                    second = attempt([*listen, "--no-vad"])
                except LyricTimingError:
                    second = []
                if placed(second) > placed(result):
                    result, segments = second, json.loads(heard.read_text(encoding="utf-8"))
            cache.parent.mkdir(exist_ok=True)
            cache.write_text(json.dumps({"key": key, "segments": segments}, ensure_ascii=False), encoding="utf-8")

    times: list[float | None] = [None] * len(words)
    for index, item in zip(asked, result):
        if item.get("matched") and item.get("start") is not None:
            times[index] = round(float(item["start"]), 2)
    times = in_order(times)
    if not any(time is not None for time in times):
        raise LyricTimingError("The words were not recognized in the vocals. Check the language, or tap the times.")
    filled = fill_gaps(times)
    unsure = [filled[index] for index, time in enumerate(times) if time is None]
    if load_lyrics(project)["raw_lrc"] != before["raw_lrc"]:
        raise LyricTimingError("The lyrics were changed in the meantime. Start again; the second time is quick.")
    settings = {**before["settings"], "practice_offset_seconds": 0, "unsure": unsure}
    save_lyrics(project, format_lrc([{"time": time, "text": text} for time, text in zip(filled, words)]), settings)
    return {"lines": len(words), "unsure": len(unsure)}


def _read_cache(path: Path, key: dict[str, Any]) -> list[Any] | None:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return saved["segments"] if saved["key"] == key else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
