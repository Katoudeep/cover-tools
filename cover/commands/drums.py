import shlex
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from cover.services.config import get_tools, get_workspace_paths
from cover.services.drums import (
    DrumTranscriptionError,
    default_output_paths,
    find_drum_stem,
    resolve_adtof_executable,
    transcribe_drums,
)

console = Console()


def drums(
    project_name: Optional[str] = typer.Option(None, "--name", "-n", help="Project name"),
    input_audio: Optional[Path] = typer.Option(
        None, "--input", "-i", help="Existing drum stem; skips project stem discovery"
    ),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="MIDI output path"),
    adtof_command: Optional[str] = typer.Option(
        None, "--adtof-command", help="Path to the isolated ADTOF-PyTorch executable"
    ),
    thresholds: Optional[str] = typer.Option(
        None,
        "--thresholds",
        help="Five comma-separated ADTOF thresholds: kick,snare,toms,hihat,cymbals",
    ),
    bpm: Optional[float] = typer.Option(
        None, "--bpm", min=1.0, help="User-confirmed BPM recorded in analysis metadata"
    ),
    force: bool = typer.Option(False, "--force", help="Replace existing MIDI and metadata"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the planned command only"),
) -> None:
    """Transcribe an existing drum stem to editable General MIDI."""
    if not project_name and input_audio is None:
        console.print("[red]ERROR:[/red] Provide --name or --input.")
        raise typer.Exit(code=2)

    try:
        project_folder: Optional[Path] = None
        if project_name:
            project_folder = get_workspace_paths()["active"] / project_name
            if not project_folder.is_dir():
                raise DrumTranscriptionError(f"Project not found: {project_folder}")

        if input_audio is not None:
            selected_input = input_audio
        elif project_folder is not None:
            selected_input = find_drum_stem(project_folder)
        else:
            raise DrumTranscriptionError("Provide --name or --input.")
        default_midi, metadata_output = default_output_paths(selected_input, project_folder)
        midi_output = output or default_midi
        if output is not None:
            metadata_output = output.with_suffix(".analysis.json")

        tools = get_tools()
        executable = resolve_adtof_executable(adtof_command, tools.get("adtof"))
        result = transcribe_drums(
            input_audio=selected_input,
            midi_output=midi_output,
            metadata_output=metadata_output,
            executable=executable,
            thresholds=thresholds,
            bpm=bpm,
            force=force,
            dry_run=dry_run,
        )
    except DrumTranscriptionError as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if dry_run:
        console.print("[bold]Dry run — no files created[/bold]")
        console.print(shlex.join(result.command))
        console.print(f"MIDI: {result.midi_output}")
        console.print(f"Metadata: {result.metadata_output}")
        return

    console.print("\n[green]Drum transcription complete[/green]")
    console.print(f"Input: {result.input_audio}")
    console.print(f"MIDI: {result.midi_output}")
    console.print(f"Metadata: {result.metadata_output}")
