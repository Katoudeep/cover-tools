import typer
from rich.console import Console
from rich.markup import escape

from cover.services.config import get_workspace_paths
from cover.services.lyric_timing import LANGUAGES, MODELS, LyricTimingError, time_lyrics
from cover.services.song_files import song_folder

console = Console()


def lyrics(
    project_name: str = typer.Option(..., "--name", "-n", help="Project name"),
    language: str = typer.Option("en", "--language", "-l", help=f"Language of the words: {', '.join(LANGUAGES)}"),
    model: str = typer.Option("medium", "--model", "-m", help=f"Speech model: {', '.join(MODELS)}"),
) -> None:
    """Give the saved lyrics their times by listening to the Vocals stem."""
    try:
        folder = song_folder(get_workspace_paths()["active"], project_name)
        result = time_lyrics(folder, language, model, report=lambda text: console.print(escape(text), soft_wrap=True))
    except (LyricTimingError, OSError, ValueError) as exc:
        console.print(f"[red]ERROR:[/red] {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(code=1) from exc
    lines, unsure = result["lines"], result["unsure"]
    console.print(f"{lines - unsure} of {lines} lines were found in the vocals." + (f" {unsure} still {'need' if unsure > 1 else 'needs'} a check." if unsure else ""), soft_wrap=True)
