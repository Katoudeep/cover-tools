import typer
from rich.console import Console

from cover.services.config import get_paths, get_tools
from cover.services.downloader import download_youtube_wav
from cover.services.filesystem import ensure_dirs, song_dirs
from cover.services.utils import open_finder

console = Console()


def new(
    project_name: str = typer.Option(None, "--name", "-n", help="Clean project name"),
    url: str = typer.Option(None, "--url", "-u", help="YouTube URL"),
) -> None:
    if not project_name:
        project_name = typer.prompt("Project name clean")

    if not url:
        url = typer.prompt("YouTube URL")

    paths = get_paths()
    tools = get_tools()

    active_project = paths["active"] / f"{project_name}_ShortEdit_v1"
    song_folder = paths["songs"] / project_name

    folders = [
        paths["library"],
        paths["source_audio"],
        paths["songs"],
        paths["active"],
        paths["temp_exports"],
        active_project,
        *song_dirs(song_folder),
    ]

    ensure_dirs(folders)

    console.print("\n[bold]Downloading source audio...[/bold]")

    source_wav = download_youtube_wav(
        yt_dlp=tools.get("yt_dlp", "yt-dlp"),
        url=url,
        output_dir=paths["source_audio"],
        project_name=project_name,
    )

    console.print("\n[green]DONE[/green]")
    console.print(f"Source WAV: {source_wav}")
    console.print(f"Active project: {active_project}")
    console.print(f"Song folder: {song_folder}")

    console.print("\nOpen your DAW and save the project as:")
    console.print(active_project / f"{project_name}_SHORTEDIT_v1")

    open_finder(active_project)
    open_finder(song_folder)