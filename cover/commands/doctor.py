import shutil
import typer
from rich.console import Console

from cover.services.config import get_paths, get_tools

console = Console()


def doctor() -> None:
    console.print("[bold]Cover Tools Doctor[/bold]")

    paths = get_paths()
    tools = get_tools()

    console.print("\n[bold]Tools[/bold]")
    for name, command in tools.items():
        exists = shutil.which(command) is not None
        status = "✅" if exists else "❌"
        console.print(f"{status} {name}: {command}")

    console.print("\n[bold]Paths[/bold]")
    for name, path in paths.items():
        exists = path.exists()
        status = "✅" if exists else "❌"
        console.print(f"{status} {name}: {path}")

    console.print("\nDone.")