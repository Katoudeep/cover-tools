from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LYRICS_SCHEMA_VERSION = 1
TIMESTAMP = re.compile(r"^\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\](.*)$")


def parse_lrc(text: str) -> list[dict[str, Any]]:
    """Parse line-level LRC while preserving untimed lyrics for later editing."""
    lines: list[dict[str, Any]] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not raw.strip():
            continue
        match = TIMESTAMP.match(raw)
        if not match:
            lines.append({"time": None, "text": raw.strip()})
            continue
        minutes, seconds, fraction, lyric = match.groups()
        if int(seconds) >= 60:
            lines.append({"time": None, "text": raw.strip()})
            continue
        fraction_seconds = 0.0
        if fraction:
            fraction_seconds = int(fraction) / (10 ** len(fraction))
        lines.append({
            "time": round(int(minutes) * 60 + int(seconds) + fraction_seconds, 3),
            "text": lyric.strip(),
        })
    return lines


def format_lrc(lines: list[dict[str, Any]]) -> str:
    rendered = []
    for item in lines:
        text = str(item.get("text", "")).strip()
        time = item.get("time")
        if time is None:
            rendered.append(text)
            continue
        value = max(0.0, float(time))
        minutes = int(value // 60)
        seconds = value - minutes * 60
        rendered.append(f"[{minutes:02d}:{seconds:05.2f}]{text}")
    return "\n".join(rendered) + ("\n" if rendered else "")


def _paths(project: Path) -> tuple[Path, Path]:
    root = project / "05_Performance"
    return root / "lyrics.lrc", root / "performance.json"


def load_lyrics(project: Path) -> dict[str, Any]:
    lrc_path, metadata_path = _paths(project)
    text = lrc_path.read_text(encoding="utf-8") if lrc_path.is_file() else ""
    metadata: dict[str, Any] = {}
    if metadata_path.is_file():
        try:
            decoded = json.loads(metadata_path.read_text(encoding="utf-8"))
            if isinstance(decoded, dict):
                metadata = decoded
        except (OSError, json.JSONDecodeError):
            metadata = {"warning": "Performance metadata could not be read."}
    return {
        "schema_version": LYRICS_SCHEMA_VERSION,
        "raw_lrc": text,
        "lines": parse_lrc(text),
        "settings": metadata.get("settings", {"font_scale": 1.0}),
        "updated_at": metadata.get("updated_at"),
        "paths": {"lyrics": str(lrc_path), "metadata": str(metadata_path)},
        **({"warning": metadata["warning"]} if "warning" in metadata else {}),
    }


def save_lyrics(project: Path, raw_lrc: Any, settings: Any = None) -> dict[str, Any]:
    if not isinstance(raw_lrc, str):
        raise ValueError("Lyrics must be text.")
    encoded = raw_lrc.encode("utf-8")
    if len(encoded) > 500_000:
        raise ValueError("Lyrics are too large.")
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError("Lyrics settings must be an object.")
    lrc_path, metadata_path = _paths(project)
    lrc_path.parent.mkdir(parents=True, exist_ok=True)
    normalized = format_lrc(parse_lrc(raw_lrc))
    lrc_temp = lrc_path.with_suffix(".lrc.partial")
    lrc_temp.write_text(normalized, encoding="utf-8")
    lrc_temp.replace(lrc_path)
    metadata = {
        "schema_version": LYRICS_SCHEMA_VERSION,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "settings": settings,
    }
    metadata_temp = metadata_path.with_suffix(".json.partial")
    metadata_temp.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    metadata_temp.replace(metadata_path)
    return load_lyrics(project)
