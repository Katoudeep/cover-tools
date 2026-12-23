import typer
from rich.console import Console

from cover.services.sounds import SOUNDS_ROOT, SoundError, install_sounds

console = Console()


def sounds(
    force: bool = typer.Option(False, "--force", help="Download again even if present"),
) -> None:
    """Download the instrument sounds for the Improvise page (about 8 MB)."""
    try:
        names = install_sounds(force=force)
    except (SoundError, OSError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    if names:
        console.print(f"Installed: {', '.join(names)}")
    else:
        console.print("All sounds are already installed.")
    console.print(f"Folder: {SOUNDS_ROOT}")
