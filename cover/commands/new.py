import shutil
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console

from cover.services.audio_pipeline import analyze_project_source
from cover.services.config import get_workspace_paths, get_tools
from cover.services.downloader import download_youtube_wav
from cover.services.song_analysis import analyze_project
from cover.services.filesystem import ensure_dirs, project_dirs
from cover.services.utils import open_finder

console = Console()


def create_project_readme(
    project_folder: Path,
    project_name: str,
    url: str,
    source_wav: Path,
) -> None:
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    readme_path = project_folder / "README_PROJECT.md"

    readme_content = f"""# {project_name}

## Project Info

- Project name: `{project_name}`
- Created: {created_at}
- Source: YouTube
- URL: {url}

## Files

- Source WAV: `{source_wav.name}`

## Workflow Status

- [x] Project created
- [x] Source downloaded
- [ ] Short edit created
- [ ] UVR stems created
- [ ] Instruments recorded
- [ ] Vocals recorded
- [ ] Mix exported
- [ ] Video edited
- [ ] Final export completed
- [ ] Ready to archive

## Notes

-
"""

    readme_path.write_text(readme_content, encoding="utf-8")


def listen_to_song(folder: Path, force: bool = False) -> bool:
    """Measures loudness, beat, key, and chords. A failure is reported and can be repeated later."""
    complete = True
    # Volume matching needs this. A failure only delays it until the song is opened.
    try:
        loudness = analyze_project_source(folder, force=force)["loudness"]
        console.print(f"Loudness: {loudness['integrated_lufs']} LUFS")
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[yellow]Loudness was not measured:[/yellow] {exc}")
        complete = False

    console.print("Listening for the beat, key, and chords...")
    try:
        song = analyze_project(folder)
        console.print(f"Beat: {song['bpm']} BPM, {song['meter']}, first beat 1 at {song['downbeat_offset']:.2f}s")
        if song.get("beat_check"):
            console.print(f"[yellow]{song['beat_check']} Check the beat in Prepare.[/yellow]")
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[yellow]The beat was not detected:[/yellow] {exc}")
        complete = False
    return complete


def new(
    project_name: str = typer.Option(None, "--name", "-n", help="Clean project name"),
    url: str = typer.Option(None, "--url", "-u", help="YouTube URL"),
) -> None:
    if not project_name:
        project_name = typer.prompt("Project name clean")

    if not url:
        url = typer.prompt("YouTube URL")

    workspace = get_workspace_paths()
    tools = get_tools()

    active_project = workspace["active"] / project_name
    global_source_audio_dir = workspace["source_audio"]
    project_source_audio_dir = active_project / "01_Source_Audio"

    if any(project_source_audio_dir.glob("*_SOURCE.*")):
        console.print(f"[red]ERROR:[/red] {project_name} already exists. Use Manage songs or: cover reload -n \"{project_name}\"")
        raise typer.Exit(code=1)

    folders = [
        workspace["root"],
        workspace["active"],
        workspace["source_audio"],
        workspace["cd_audio"],
        workspace["temp_exports"],
        workspace["templates"],
        active_project,
        *project_dirs(active_project),
    ]

    ensure_dirs(folders)

    console.print("\n[bold]Downloading source audio to local SSD...[/bold]")

    global_source_wav = download_youtube_wav(
        yt_dlp=tools.get("yt_dlp", "yt-dlp"),
        url=url,
        output_dir=global_source_audio_dir,
        project_name=project_name,
    )

    project_source_wav = project_source_audio_dir / f"{project_name}_SOURCE.wav"

    shutil.copy2(global_source_wav, project_source_wav)

    listen_to_song(active_project)

    create_project_readme(
        project_folder=active_project,
        project_name=project_name,
        url=url,
        source_wav=project_source_wav,
    )

    console.print("\n[green]DONE[/green]")
    console.print(f"Global source WAV: {global_source_wav}")
    console.print(f"Project source WAV: {project_source_wav}")
    console.print(f"Active project: {active_project}")

    console.print("\nSave your DAW project here:")
    console.print(active_project / "04_DAW_Project" / f"{project_name}_SHORTEDIT_v1")

    console.print("\nExport Short Master here:")
    console.print(active_project / "02_Short_Edit" / f"{project_name}_SHORT_MASTER_v1.wav")

    console.print("\nProject README:")
    console.print(active_project / "README_PROJECT.md")

    open_finder(active_project)
