import typer
from rich.console import Console

from cover.services.config import get_workspace_paths, get_tools
from cover.services.downloader import download_youtube_wav
from cover.services.filesystem import ensure_dirs, project_dirs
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

    workspace = get_workspace_paths()
    tools = get_tools()

    active_project = workspace["active"] / project_name
    source_audio_dir = workspace["source_audio"]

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

    source_wav = download_youtube_wav(
        yt_dlp=tools.get("yt_dlp", "yt-dlp"),
        url=url,
        output_dir=source_audio_dir,
        project_name=project_name,
    )

    # Copy/move reference into project folder by keeping source centralized for now
    console.print("\n[green]DONE[/green]")
    console.print(f"Source WAV: {source_wav}")
    console.print(f"Active project: {active_project}")

    console.print("\nSave your DAW project here:")
    console.print(active_project / "04_DAW_Project" / f"{project_name}_SHORTEDIT_v1")

    console.print("\nExport Short Master here:")
    console.print(active_project / "02_Short_Edit" / f"{project_name}_SHORT_MASTER_v1.wav")

    open_finder(active_project)