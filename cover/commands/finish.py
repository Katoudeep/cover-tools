import shutil
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console

from cover.services.config import get_workspace_paths
from cover.services.utils import open_finder

console = Console()


def finish(
    project_name: str = typer.Option(None, "--name", "-n", help="Project name to finish"),
    delete_active: bool = typer.Option(False, "--delete-active", help="Delete active project after zip"),
) -> None:
    if not project_name:
        project_name = typer.prompt("Project name to finish")

    workspace = get_workspace_paths()

    active_project = workspace["active"] / project_name
    ready_dir = workspace["ready_to_archive"]

    if not active_project.exists():
        console.print(f"[red]ERROR:[/red] Active project not found: {active_project}")
        raise typer.Exit(code=1)

    ready_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    archive_base = ready_dir / f"{project_name}_{timestamp}"

    console.print(f"\n[bold]Compressing project...[/bold]")
    console.print(f"From: {active_project}")
    console.print(f"To:   {archive_base}.zip")

    zip_path = shutil.make_archive(
        base_name=str(archive_base),
        format="zip",
        root_dir=active_project.parent,
        base_dir=active_project.name,
    )

    console.print(f"\n[green]Archive created:[/green] {zip_path}")

    if delete_active:
        shutil.rmtree(active_project)
        console.print(f"[yellow]Deleted active project:[/yellow] {active_project}")
    else:
        console.print("\nActive project was NOT deleted.")
        console.print("When you confirm the zip is OK, run:")
        console.print(f"cover finish -n {project_name} --delete-active")

    open_finder(ready_dir)