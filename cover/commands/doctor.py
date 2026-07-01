import shutil
from rich.console import Console

from cover.services.config import get_workspace_paths, get_archive_paths, get_tools

console = Console()


def doctor() -> None:
    console.print("[bold]Cover Tools Doctor[/bold]")

    tools = get_tools()
    workspace = get_workspace_paths()
    archive = get_archive_paths()

    console.print("\n[bold]Tools[/bold]")
    for name, command in tools.items():
        exists = shutil.which(command) is not None
        status = "✅" if exists else "❌"
        console.print(f"{status} {name}: {command}")

    console.print("\n[bold]Workspace - Mac SSD[/bold]")
    for name, path in workspace.items():
        exists = path.exists()
        status = "✅" if exists else "❌"
        console.print(f"{status} {name}: {path}")

    console.print("\n[bold]Archive - External HDD[/bold]")
    for name, path in archive.items():
        exists = path.exists()
        status = "✅" if exists else "⚠️"
        console.print(f"{status} {name}: {path}")

    console.print("\nDone.")