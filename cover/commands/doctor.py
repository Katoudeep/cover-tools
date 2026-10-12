import shutil
from rich.console import Console

from cover.services.config import get_workspace_paths, get_archive_paths, get_tools
from cover.services.drums import DrumTranscriptionError, resolve_adtof_executable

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

    console.print("\n[bold]Optional transcription[/bold]")
    try:
        adtof = resolve_adtof_executable(None, tools.get("adtof"))
        console.print(f"✅ adtof: {adtof}")
    except DrumTranscriptionError:
        console.print("⚠️ adtof: not installed (required only for cover drums)")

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
