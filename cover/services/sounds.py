"""Downloads the instrument sounds for the Improvise page.

The sounds are kept out of Git so the repository stays small. Every download is
pinned to one version and checked before it is used.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

SOUNDS_ROOT = Path(__file__).resolve().parents[1] / "static" / "sounds"
PACK_VERSION = 1
MELODIC = (
    "https://raw.githubusercontent.com/gleitz/midi-js-soundfonts/"
    "044fab8e1456bfafc5776e86dfd6bb8697149aef/FluidR3_GM/"
)
DRUMS = (
    "https://raw.githubusercontent.com/paulrosen/midi-js-soundfonts/"
    "cbd6b6f6d1af89ebfb69402860741288f08ff8b7/FluidR3_GM/"
)
NOTE_NUMBERS = {
    name: number
    for number, name in enumerate(
        ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
    )
}


@dataclass(frozen=True)
class SoundPack:
    url: str
    sha256: str
    notes: tuple[int, ...]


PACKS = {
    "bass": SoundPack(
        MELODIC + "electric_bass_finger-mp3.js",
        "4b45ce5222c73a849fb6dcdf96e5cd489866a120d7cbf13498ac53a3a81e57e5",
        tuple(range(26, 57, 3)),
    ),
    "guitar": SoundPack(
        MELODIC + "electric_guitar_clean-mp3.js",
        "dd7d6049c1a6bc17231fb4bcc5120b00ab95dfbcd145b76c8bd201c061508d20",
        tuple(range(45, 79, 3)),
    ),
    "piano": SoundPack(
        MELODIC + "acoustic_grand_piano-mp3.js",
        "00eebe0214c12ff8f32c47c2f7ac92ef352800e868ab0f883b80854486ac4ca6",
        tuple(range(45, 82, 3)),
    ),
    "drums": SoundPack(
        DRUMS + "percussion-mp3.js",
        "1611fef301af820d1f1864bc8b356d4f3d9298fb9d79734b7121705af26046a6",
        (36, 37, 38, 42, 44, 45, 46, 48, 49, 51, 53),
    ),
}


class SoundError(RuntimeError):
    """The sounds could not be downloaded or did not match."""


def download(url: str, destination: Path) -> None:
    # curl ships with macOS and uses its certificates; some Python installs have none.
    completed = subprocess.run(
        ["curl", "-fsSL", "--max-time", "180", "-o", str(destination), url],
        capture_output=True, text=True, check=False,
    )
    if completed.returncode != 0:
        raise SoundError(f"Could not download {url}. {completed.stderr.strip()}")


def installed(name: str, root: Path = SOUNDS_ROOT) -> bool:
    try:
        pack = json.loads((root / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        pack.get("version") == PACK_VERSION
        and set(pack.get("notes", {})) == {str(note) for note in PACKS[name].notes}
    )


def missing_sounds(root: Path = SOUNDS_ROOT) -> list[str]:
    return [name for name in PACKS if not installed(name, root)]


def build_pack(source: str, notes: tuple[int, ...]) -> dict[str, object]:
    """Keep the listed notes from a midi-js-soundfonts file."""
    samples = {
        12 * (int(name[-1]) + 1) + NOTE_NUMBERS[name[:-1]]: data
        for name, data in re.findall(
            r'"([A-G]b?\d)":\s*"data:audio/mp3;base64,([A-Za-z0-9+/=]+)', source
        )
    }
    absent = [note for note in notes if note not in samples]
    if absent:
        raise SoundError(f"The download has no sound for notes {absent}.")
    return {
        "version": PACK_VERSION,
        "source": "FluidR3 GM, CC BY 3.0, see CREDITS.md",
        "notes": {str(note): samples[note] for note in notes},
    }


def install_sounds(
    force: bool = False,
    root: Path = SOUNDS_ROOT,
    fetch: Callable[[str, Path], None] = download,
) -> list[str]:
    """Download what is missing and return the names installed."""
    names = list(PACKS) if force else missing_sounds(root)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="coverforge-sounds-") as directory:
        for name in names:
            pack = PACKS[name]
            path = Path(directory) / f"{name}.js"
            fetch(pack.url, path)
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != pack.sha256:
                raise SoundError(f"The {name} download does not match the expected file.")
            payload = build_pack(content.decode("utf-8"), pack.notes)
            partial = root / f"{name}.json.tmp"
            partial.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            partial.replace(root / f"{name}.json")
    return names
