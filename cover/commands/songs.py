import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import typer
from rich.console import Console

from cover.commands.new import create_project_readme, listen_to_song
from cover.services.config import get_tools, get_workspace_paths
from cover.services.downloader import download_youtube_wav
from cover.services.filesystem import ensure_dirs, project_dirs
from cover.services.song_files import (
    archives,
    describe_song,
    move_to_trash,
    remove_song,
    replace_source,
    set_song_url,
    song_folder,
    song_url,
    valid_youtube_url,
)

console = Console()


def _megabytes(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"


def reload(
    project_name: str = typer.Option(..., "--name", "-n", help="Song to reload"),
    url: str = typer.Option(None, "--url", "-u", help="YouTube URL, when it is not in the project README"),
    keep_stems: bool = typer.Option(
        False, "--keep-stems", help="Do not download: only repeat the analysis and the drum MIDI"
    ),
    everything: bool = typer.Option(
        False, "--everything", help="Also replace your own files: short edit, DAW project, lyrics, video"
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask"),
) -> None:
    """Bring a song made with an older version up to date, in the same folder."""
    workspace = get_workspace_paths()
    try:
        folder = song_folder(workspace["active"], project_name)
        if keep_stems and (everything or url):
            raise ValueError("--keep-stems cannot be combined with --everything or --url.")
        if keep_stems:
            _update(folder, project_name)
            return
        link = url or song_url(folder)
        if not link:
            raise ValueError("The YouTube link of this song is not known. Add it with --url.")
        link = valid_youtube_url(link)
        own = describe_song(workspace, project_name)["own_work"]
        if not yes:
            console.print("The song is downloaded again. Stems, drum MIDI, analysis, and packages go to the Trash.")
            if own:
                console.print(f"Your own files ({', '.join(own)}) " + ("also go to the Trash." if everything else "stay."))
            typer.confirm("Continue?", abort=True)
        _download_again(workspace, folder, project_name, link, everything)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc


def _download_again(workspace: dict, folder: Path, name: str, url: str, everything: bool) -> None:
    ensure_dirs([workspace["source_audio"]])
    console.print("Downloading. The old files stay in place until this has finished...")
    with tempfile.TemporaryDirectory(prefix=".reload-", dir=workspace["source_audio"]) as directory:
        try:
            wav = download_youtube_wav(get_tools().get("yt_dlp", "yt-dlp"), url, Path(directory), name)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError("The download failed. Check the link and the connection. Nothing was changed.") from exc
        if not wav.is_file() or wav.stat().st_size < 1000:
            raise RuntimeError("The download did not produce audio. Nothing was changed.")
        old, source, _ = replace_source(workspace, name, wav, everything)
    ensure_dirs(project_dirs(folder))
    if not set_song_url(folder, url):
        create_project_readme(folder, name, url, source)
    listen_to_song(folder)
    try:
        old.discard(permanent=False)
        console.print("[green]DONE[/green] The old files are in the Trash.")
    except RuntimeError as exc:
        console.print(f"[green]DONE[/green] {exc} They are in {old.folder}")
    if not everything and any((folder / "02_Short_Edit").glob("*SHORT*.wav")):
        console.print("[yellow]NOTE:[/yellow] Your short edit was kept, so UVR will use it instead of the new download.")
    console.print("Next: check the beat, then separate the stems again.")


def _update(folder: Path, name: str) -> None:
    """Repeats every automatic step on the audio that is already there."""
    console.print("Repeating the analysis with the current version...")
    if not listen_to_song(folder, force=True):
        raise RuntimeError("The song could not be analyzed. Nothing else was changed.")
    midi = folder / "03_Stems" / "MIDI" / "drums.mid"
    if midi.is_file():
        console.print("Repeating the drum MIDI...")
        # The old MIDI may have been edited by hand, so a copy goes to the Trash.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / f"{name} drums (replaced).mid"
            shutil.copy2(midi, copy)
            command = [sys.executable, "-m", "cover", "drums", "--name", name, "--force"]
            if subprocess.run(command, check=False).returncode != 0:
                console.print("WARNING: The song was analyzed again, but the drum MIDI could not be repeated.")
                return
            move_to_trash(copy)
    console.print("[green]DONE[/green] Source and stems were kept. Create the export packages again if you use them.")


def remove(
    project_name: str = typer.Option(..., "--name", "-n", help="Song to remove"),
    permanent: bool = typer.Option(False, "--permanent", help="Free the space now, without using the Trash"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask"),
) -> None:
    """Remove a song and everything in it. ZIP archives are kept."""
    workspace = get_workspace_paths()
    try:
        song = describe_song(workspace, project_name)
        kept = len(archives(workspace, project_name))
        if not yes:
            console.print(f"{project_name}: {_megabytes(song['size'])}")
            if song["own_work"]:
                console.print(f"[yellow]This includes your own files:[/yellow] {', '.join(song['own_work'])}")
            typer.confirm(
                "Delete it permanently? This cannot be undone." if permanent else "Move it to the Trash?", abort=True
            )
        size = remove_song(workspace, project_name, permanent)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    if permanent:
        console.print(f"[green]DONE[/green] {_megabytes(size)} freed.")
    else:
        console.print(f"[green]DONE[/green] Moved to the Trash. Empty the Trash to free {_megabytes(size)}.")
    if kept:
        console.print(f"{kept} ZIP archive{'s' if kept > 1 else ''} of this song stayed in ReadyToArchive.")
