import subprocess
from pathlib import Path

import typer
from rich.console import Console

from cover.services.config import get_workspace_paths
from cover.services.utils import open_finder

console = Console()


def find_short_master(project_folder: Path) -> Path | None:
    short_dir = project_folder / "02_Short_Edit"
    matches = sorted(short_dir.glob("*SHORT_MASTER*.wav"))
    if not matches:
        matches = sorted(short_dir.glob("*SHORTEDIT*.wav"))
    if not matches:
        matches = sorted(short_dir.glob("*SHORT*.wav"))

    if not matches:
        return None

    return matches[-1]


def copy_to_clipboard(text: str) -> None:
    subprocess.run(["pbcopy"], input=text, text=True, check=False)


def uvr(
    project_name: str = typer.Option(None, "--name", "-n", help="Project name"),
) -> None:
    if not project_name:
        project_name = typer.prompt("Project name")

    workspace = get_workspace_paths()
    project_folder = workspace["active"] / project_name

    if not project_folder.exists():
        console.print(f"[red]ERROR:[/red] Project not found: {project_folder}")
        raise typer.Exit(code=1)

    short_master = find_short_master(project_folder)

    if not short_master:
        console.print(f"[red]ERROR:[/red] No SHORT_MASTER wav found in:")
        console.print(project_folder / "02_Short_Edit")
        raise typer.Exit(code=1)

    stems_dir = project_folder / "03_Stems"
    stems_dir.mkdir(parents=True, exist_ok=True)

    copy_to_clipboard(str(short_master))

    console.print("\n[bold]UVR preparation complete[/bold]")
    console.print(f"Input SHORT_MASTER:")
    console.print(short_master)
    console.print("\nOutput folder:")
    console.print(stems_dir)

    console.print("\nCopied SHORT_MASTER path to clipboard.")
    console.print("Paste it into UVR as the input file.")
    console.print("\nRecommended UVR output folder:")
    console.print(stems_dir)

    open_finder(short_master.parent)
    open_finder(stems_dir)

    subprocess.run(["open", "-a", "Ultimate Vocal Remover"], check=False)