import shutil
from rich.console import Console
from rich.markup import escape

from cover.services.config import get_workspace_paths, get_archive_paths, get_tools
from cover.services.drums import DrumTranscriptionError, resolve_adtof_executable
from cover.services.lyric_timing import INSTALL_COMMAND, timing_program
from cover.services.song_analysis import beat_model_executable
from cover.services.sounds import missing_sounds

console = Console()


def doctor() -> None:
    console.print("[bold]CoverForge Doctor[/bold]")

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

    beat_model = beat_model_executable()
    if beat_model:
        console.print(f"✅ Beat This: {beat_model}")
    else:
        console.print("⚠️ Beat This: not installed (using basic beat fallback)")

    lyric_timer = timing_program()
    if lyric_timer:
        console.print(f"✅ lyric-align: {lyric_timer}")
    else:
        console.print(f"⚠️ lyric-align: not installed (only for timing lyrics from the vocals: {escape(INSTALL_COMMAND)})")

    absent = missing_sounds()
    if absent:
        console.print(f"⚠️ Improvise sounds: missing {', '.join(absent)} (run: cover sounds)")
    else:
        console.print("✅ Improvise sounds")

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
