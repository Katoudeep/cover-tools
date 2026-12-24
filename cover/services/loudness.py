"""One volume setting per song, so songs from different uploads play equally loud.

A song is matched with a single fixed gain. There is no compressor or limiter, so
its dynamics and the balance between its stems do not change.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

# The ReplayGain 2.0 reference. Most released music is louder, so songs are nearly
# always turned down, which cannot cause clipping. A louder target would need a
# limiter for quiet, dynamic songs.
TARGET_LUFS = -18.0
PEAK_CEILING_DBTP = -1.0


def match_gain_db(loudness: dict[str, Any], peaks: Iterable[float | None] = ()) -> float | None:
    """Gain that brings audio to the target, or as close as its peaks allow."""
    integrated = loudness.get("integrated_lufs")
    if integrated is None:
        return None
    measured = [peak for peak in (loudness.get("true_peak_dbtp"), *peaks) if peak is not None]
    gain = TARGET_LUFS - float(integrated)
    if measured:
        gain = min(gain, PEAK_CEILING_DBTP - max(measured))
    return round(gain, 2)


def volume_match(loudness: dict[str, Any], peaks: Iterable[float | None] = ()) -> dict[str, Any]:
    """The gain with the measurements behind it, for the page and for manifests."""
    gain = match_gain_db(loudness, peaks)
    integrated = loudness.get("integrated_lufs")
    return {
        "target_lufs": TARGET_LUFS,
        "measured_lufs": integrated,
        "true_peak_dbtp": loudness.get("true_peak_dbtp"),
        "gain_db": gain,
        # False when peaks stop a quiet song from reaching the target.
        "reaches_target": gain is not None and abs(TARGET_LUFS - float(integrated) - gain) < 0.05,
    }
