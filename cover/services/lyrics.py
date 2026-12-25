from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LYRICS_SCHEMA_VERSION = 1
TIMESTAMP = re.compile(r"\[(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?\]\s*")
WORD_TIME = re.compile(r"<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>\s?")
# Information about the file, such as [ar:Artist]. Only the offset changes anything.
FILE_TAG = re.compile(r"^\[(ar|ti|al|au|by|re|ve|length|offset|la|id|#)\s*:([^\]]*)\]$", re.IGNORECASE)
_PART = (
    r"(?:pre|post)?[\s-]*(?:intro|verse|chorus|bridge|outro|hook|refrain|interlude|instrumental|solo|breakdown|break|"
    r"coda|verso|estrofa|coro|estribillo|puente|pre[\s-]*coro|couplet|strophe|refr[aã]o|サビ|[ABC]メロ|間奏)"
)
SECTION_LABEL = re.compile(rf"^(?:\[[^\]]*\]|[(（]?\s*{_PART}(?:\s*\d+)?(?:\s*[x×]\s*\d)?\s*[)）]?\s*:?)$", re.IGNORECASE)
# Text that lyrics pages put between the words.
PAGE_TEXT = re.compile(
    r"^(?:you might also like|\d+ contributors?.*|see .+ live|get tickets.*|\d*\s*embed|translations?|submit corrections|"
    r"writers?\s*(?:\(s\))?\s*:.*|songwriters?\s*(?:\(s\))?\s*:.*|lyrics (?:powered|licensed|provided) .*|"
    r"(?:copyright|©|℗).*|print|share|copy|advertisement)$",
    re.IGNORECASE,
)
REPEAT = re.compile(r"\s*[(\[（]?\s*(?:[x×]\s*([2-8])|([2-8])\s*[x×])\s*[)\]）]?$", re.IGNORECASE)


def parse_lrc(text: str) -> list[dict[str, Any]]:
    """Parse line-level LRC while preserving untimed lyrics for later editing."""
    lines: list[dict[str, Any]] = []
    earlier = 0.0
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").split("\n"):
        rest = raw.strip()
        tag = FILE_TAG.match(rest)
        if tag:
            if tag[1].lower() == "offset":
                try:
                    earlier = int(tag[2]) / 1000
                except ValueError:
                    pass
            continue
        if not rest:
            continue
        times = []
        while match := TIMESTAMP.match(rest):
            minutes, seconds, fraction = match.groups()
            times.append(int(minutes) * 60 + int(seconds) + (int(fraction) / 10 ** len(fraction) if fraction else 0.0))
            rest = rest[match.end():]
        if not times:
            lines.append({"time": None, "text": rest})
            continue
        words = WORD_TIME.sub("", rest).strip()
        lines.extend({"time": round(time, 3), "text": words} for time in times)
    if earlier:
        for line in lines:
            if line["time"] is not None:
                line["time"] = round(max(0.0, line["time"] - earlier), 3)
    # One line can carry several times, for a repeated chorus. Then the list has to be put in order.
    if all(line["time"] is not None for line in lines):
        lines.sort(key=lambda line: line["time"])
    return lines


def clean_lyrics(text: Any) -> dict[str, Any]:
    """Keeps only the sung words: no [Chorus] labels, no text of the web page, and "(x2)" written out."""
    if not isinstance(text, str):
        raise ValueError("Lyrics must be text.")
    if len(text.encode("utf-8")) > 500_000:
        raise ValueError("Lyrics are too large.")
    kept, removed = [], 0
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").replace("\u200b", "").replace("\xa0", " ").split("\n"):
        line = raw.strip()
        if TIMESTAMP.match(line) or FILE_TAG.match(line) or not line:
            kept.append(line)
            continue
        if SECTION_LABEL.match(line) or PAGE_TEXT.match(line):
            removed += 1
            continue
        repeat = REPEAT.search(line)
        words = line[: repeat.start()].strip() if repeat else line
        kept.extend([words] * int(repeat[1] or repeat[2]) if repeat and words else [line])
    return {"text": re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip() + ("\n" if any(kept) else ""), "removed": removed}


def format_lrc(lines: list[dict[str, Any]]) -> str:
    rendered = []
    for item in lines:
        text = str(item.get("text", "")).strip()
        time = item.get("time")
        if time is None:
            rendered.append(text)
            continue
        hundredths = round(max(0.0, float(time)) * 100)
        rendered.append(f"[{hundredths // 6000:02d}:{hundredths % 6000 / 100:05.2f}]{text}")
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
