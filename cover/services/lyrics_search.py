"""Finds lyrics in LRCLIB, a free and open lyrics database that apps may use without an account.

Only the title and artist are sent, and only when the user asks for a search.
"""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from typing import Any

SEARCH_URL = "https://lrclib.net/api/search"
# LRCLIB asks apps to name themselves.
USER_AGENT = "CoverForge/1.0 (local practice app)"
SAME_LENGTH_SECONDS = 3.0


class LyricsSearchError(RuntimeError):
    """The search could not be completed."""


def fetch(title: str, artist: str) -> str:
    # curl ships with macOS and uses its certificates; some Python installs have none.
    command = ["curl", "-sS", "--get", "--proto", "=https", "--max-time", "25", "-A", USER_AGENT,
               "-w", "\n%{http_code}", "--data-urlencode", f"track_name={title}"]
    if artist:
        command += ["--data-urlencode", f"artist_name={artist}"]
    completed = subprocess.run(command + [SEARCH_URL], capture_output=True, text=True, encoding="utf-8", check=False)
    if completed.returncode != 0:
        raise LyricsSearchError("LRCLIB could not be reached. Check the internet connection and try again.")
    body, _, code = completed.stdout.rpartition("\n")
    if code == "429":
        raise LyricsSearchError("LRCLIB is receiving too many searches. Wait a minute and try again.")
    if code != "200":
        raise LyricsSearchError(f"LRCLIB did not answer correctly (code {code}). Try again later.")
    return body


def search_lyrics(
    title: Any, artist: Any, seconds: float | None = None, request: Callable[[str, str], str] = fetch
) -> list[dict[str, Any]]:
    """Results with lyrics: timed ones first, then the closest length to the recording."""
    if not isinstance(title, str) or not isinstance(artist, str):
        raise ValueError("Enter the title as text.")
    title, artist = " ".join(title.split()), " ".join(artist.split())
    if not title:
        raise ValueError("Enter the title of the song.")
    if len(title) > 200 or len(artist) > 200:
        raise ValueError("The title or artist is too long.")
    try:
        records = json.loads(request(title, artist))
    except json.JSONDecodeError as exc:
        raise LyricsSearchError("LRCLIB did not answer correctly. Try again later.") from exc
    results = []
    for record in records if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        timed, plain = record.get("syncedLyrics"), record.get("plainLyrics")
        text = timed or plain
        if not isinstance(text, str) or not text.strip():
            continue
        length = record.get("duration")
        length = float(length) if isinstance(length, (int, float)) and length > 0 else None
        difference = round(length - seconds, 1) if length and seconds else None
        results.append({
            "title": str(record.get("trackName") or ""),
            "artist": str(record.get("artistName") or ""),
            "album": str(record.get("albumName") or ""),
            "seconds": length,
            "difference": difference,
            "same_length": difference is not None and abs(difference) <= SAME_LENGTH_SECONDS,
            "timed": bool(timed),
            "text": text,
        })
    return sorted(results, key=lambda item: (
        not item["timed"], abs(item["difference"]) if item["difference"] is not None else 0.0,
    ))
