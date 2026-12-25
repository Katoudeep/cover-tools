"""Replacing or removing a song on disk, without losing work made by hand."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cover.services.song_analysis import load_detected_analysis


README = "README_PROJECT.md"
CURRENT_CHORD_MODEL = "key-and-bass-triads-v2"
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "music.youtube.com"}
# Everything below is written by CoverForge or UVR and can be made again.
MADE_AGAIN = (
    "01_Source_Audio/*", "03_Stems/*", "04_DAW_Project/Analysis", "04_DAW_Project/song.analysis.json",
    "04_DAW_Project/beat.correction.json", "04_DAW_Project/chords.correction.json", "04_DAW_Project/count-ins.json",
    "06_Exports/Recording/*", "06_Exports/Live/*", ".coverforge-cache", "coverforge.session.json",
)
# A project saved inside one of those folders is the user's work, and needs the audio next to it.
PROJECT_SUFFIXES = {".logicx", ".logic", ".band", ".als", ".ptx", ".rpp", ".cpr", ".drp"}
OWN_WORK = (
    ("02_Short_Edit", "short edit"), ("04_DAW_Project", "DAW project"), ("05_Performance", "lyrics"),
    ("05_Video", "video"), ("06_Exports", "own exports"), ("07_Final", "final files"),
)


def valid_youtube_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter a valid YouTube URL.")
    if (parsed.hostname or "").lower() not in YOUTUBE_HOSTS:
        raise ValueError("Only YouTube URLs are supported.")
    return url


def song_folder(active: Path, name: str) -> Path:
    """The folder of an existing song. Refuses anything that is not directly in Active."""
    if not name or name in {".", ".."} or Path(name).name != name:
        raise ValueError("Invalid project name.")
    folder = active / name
    if folder.is_symlink() or not folder.is_dir() or folder.resolve().parent != active.resolve():
        raise ValueError("Project not found.")
    return folder


def song_url(folder: Path) -> str | None:
    try:
        text = (folder / README).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    match = re.search(r"^- URL:\s*(\S+)", text, re.MULTILINE)
    try:
        return valid_youtube_url(match[1]) if match else None
    except ValueError:
        return None


def set_song_url(folder: Path, url: str) -> bool:
    """Updates the link and keeps the user's notes. False when there is no README to update."""
    path = folder / README
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    text, count = re.subn(r"^- URL:.*$", lambda _: f"- URL: {url}", text, count=1, flags=re.MULTILINE)
    if count:
        path.write_text(text, encoding="utf-8")
    return bool(count)


def size_of(path: Path) -> int:
    if path.is_symlink() or path.is_file():
        return path.lstat().st_size
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _holds_a_project(path: Path) -> bool:
    return path.suffix.lower() in PROJECT_SUFFIXES or (
        path.is_dir() and any(item.suffix.lower() in PROJECT_SUFFIXES for item in path.rglob("*"))
    )


def replaceable(folder: Path) -> list[Path]:
    """Files and folders that a new download makes out of date."""
    found = [path for pattern in MADE_AGAIN for path in sorted(folder.glob(pattern))]
    return [path for path in found if not _holds_a_project(path)]


def own_work(folder: Path) -> list[str]:
    """What the user made in this song, in words."""
    generated = set(replaceable(folder))

    def has_own(path: Path) -> bool:
        if path in generated or path.name == ".DS_Store":
            return False
        return any(has_own(item) for item in path.iterdir()) if path.is_dir() and not path.is_symlink() else True

    found = [label for name, label in OWN_WORK if (folder / name).exists() and has_own(folder / name)]
    known = {name for name, _ in OWN_WORK} | {README}
    if any(has_own(item) for item in folder.iterdir() if item.name not in known):
        found.append("other files")
    return found


def linked_files(workspace: dict[str, Path], name: str) -> list[Path]:
    """The second copy of the download, and the shortcut for Logic."""
    rips = workspace["source_audio"]
    found = [path for path in rips.iterdir() if path.is_file() and path.stem == f"{name}_SOURCE"] if rips.is_dir() else []
    shortcut = workspace["root"] / "ReadyForLogic" / name
    # Only the shortcut itself: a real folder there was made by the user.
    return found + ([shortcut] if shortcut.is_symlink() else [])


def archives(workspace: dict[str, Path], name: str) -> list[Path]:
    folder = workspace["ready_to_archive"]
    pattern = re.compile(re.escape(name) + r"_\d{8}_\d{4}\.zip")
    return sorted(path for path in folder.iterdir() if pattern.fullmatch(path.name)) if folder.is_dir() else []


def describe_song(workspace: dict[str, Path], name: str) -> dict[str, Any]:
    folder = song_folder(workspace["active"], name)
    analysis = load_detected_analysis(folder)
    stems = folder / "03_Stems"
    return {
        "name": name,
        "size": size_of(folder) + sum(size_of(path) for path in linked_files(workspace, name)),
        "url": song_url(folder),
        "own_work": own_work(folder),
        "archives": len(archives(workspace, name)),
        "stems": stems.is_dir() and any(path.is_file() and path.name != ".DS_Store" for path in stems.iterdir()),
        "outdated": analysis is not None and analysis.get("chord_model") != CURRENT_CHORD_MODEL,
    }


def describe_songs(workspace: dict[str, Path]) -> list[dict[str, Any]]:
    active = workspace["active"]
    songs = []
    for path in sorted(active.iterdir(), key=lambda item: item.name.lower()) if active.is_dir() else []:
        try:
            songs.append(describe_song(workspace, path.name))
        except (OSError, ValueError):
            continue
    return songs


def move_to_trash(path: Path) -> None:
    """Moves to the macOS Trash. Never deletes: when this fails, the files stay where they are."""
    command = Path("/usr/bin/trash")
    if command.is_file():
        completed = subprocess.run([str(command), str(path)], capture_output=True, text=True, check=False)
        if completed.returncode == 0 and not path.exists():
            return
    target = Path.home() / ".Trash" / f"{path.name} {datetime.now():%H%M%S%f}"
    try:
        path.rename(target)
    except OSError as exc:
        raise RuntimeError("The files could not be moved to the Trash.") from exc


@dataclass
class Aside:
    """Files moved out of the way together, so that they can be put back or thrown away."""
    folder: Path
    moved: list[tuple[Path, Path]]

    def put_back(self) -> None:
        for original, stored in reversed(self.moved):
            original.parent.mkdir(parents=True, exist_ok=True)
            stored.rename(original)
        shutil.rmtree(self.folder)

    def discard(self, permanent: bool, trash: Callable[[Path], None] | None = None) -> None:
        if permanent:
            shutil.rmtree(self.folder)
        else:
            (trash or move_to_trash)(self.folder)


def set_aside(workspace: dict[str, Path], name: str, paths: list[Path], label: str) -> Aside:
    """Moves files within the workspace, which is instant and can be undone."""
    root = workspace["root"]
    folder = root / f"{name} ({label} {datetime.now():%Y-%m-%d %H.%M.%S})"
    folder.mkdir(parents=True)
    aside = Aside(folder, [])
    try:
        for path in paths:
            inside = path.relative_to(root) if path.is_relative_to(root) else Path(path.name)
            stored = folder / inside
            stored.parent.mkdir(parents=True, exist_ok=True)
            path.rename(stored)
            aside.moved.append((path, stored))
    except OSError:
        aside.put_back()
        raise
    return aside


def _is_inside(path: Path, places: list[Path]) -> bool:
    return any(path.is_relative_to(place.resolve()) for place in places)


def replace_source(
    workspace: dict[str, Path], name: str, download: Path, everything: bool
) -> tuple[Aside, Path, Path]:
    """Puts a finished download in place of the old song. Returns the old files and both new copies."""
    folder = song_folder(workspace["active"], name)
    old = [path for path in folder.iterdir()] if everything else replaceable(folder)
    # A shortcut to a package that stays must stay as well.
    linked = [
        path for path in linked_files(workspace, name)
        if not path.is_symlink() or not path.exists() or _is_inside(path.resolve(), old)
    ]
    aside = set_aside(workspace, name, old + linked, "replaced")
    source = folder / "01_Source_Audio" / f"{name}_SOURCE.wav"
    rip = workspace["source_audio"] / f"{name}_SOURCE.wav"
    try:
        source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(download, source)
        download.replace(rip)
    except OSError:
        source.unlink(missing_ok=True)
        rip.unlink(missing_ok=True)
        aside.put_back()
        raise
    return aside, source, rip


def remove_song(
    workspace: dict[str, Path], name: str, permanent: bool, trash: Callable[[Path], None] | None = None
) -> int:
    """Removes the song folder and its linked files. ZIP archives stay. Returns the bytes removed."""
    folder = song_folder(workspace["active"], name)
    paths = [folder, *linked_files(workspace, name)]
    size = sum(size_of(path) for path in paths)
    aside = set_aside(workspace, name, paths, "removed")
    try:
        aside.discard(permanent, trash)
    except RuntimeError as exc:
        aside.put_back()
        raise RuntimeError(f"{exc} The song was not removed.") from exc
    return size
