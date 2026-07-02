import shutil
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console

from cover.services.config import get_workspace_paths, get_tools
from cover.services.downloader import download_youtube_wav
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