import shlex
import tempfile
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from cover.services.config import get_tools, get_workspace_paths
from cover.services.drum_accuracy import DrumScore, make_test_song, score_hits, write_test_wav
from cover.services.drum_midi import read_midi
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
        None, "--bpm", min=1.0, help="Song BPM stored in the MIDI file; found automatically when omitted"
    ),
    refine: bool = typer.Option(
        True,
        "--refine/--no-refine",
        help="Use the audio for level, timing, velocity, open hats, ride, and tom pitch",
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
            project_folder=project_folder,
            refine=refine,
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
    source = {
        "user": "from --bpm",
        "song_analysis": "from the song analysis",
        "estimated_from_hits": "estimated from the drum hits; check it",
        "default": "not detected",
    }[result.tempo_source]
    console.print(f"Tempo: {result.bpm:.2f} BPM ({source})")
    console.print("In Logic, set the project to this tempo before importing the MIDI file.")
    for warning in result.warnings:
        console.print(f"[yellow]NOTE:[/yellow] {warning}")


def _print_scores(title: str, scores: dict[str, DrumScore]) -> None:
    table = Table(title=title)
    for heading in ("Drum", "Precision", "Recall", "F", "Hit", "Extra", "Missed", "Offset", "Error", "Same note"):
        table.add_column(heading, justify="left" if heading == "Drum" else "right")
    for name, score in scores.items():
        table.add_row(
            name,
            f"{score.precision:.0%}",
            f"{score.recall:.0%}",
            f"{score.f_measure:.0%}",
            str(score.matched),
            str(score.extra),
            str(score.missed),
            f"{score.bias_ms:+.1f} ms",
            f"{score.error_ms:.1f} ms",
            f"{score.exact_note / score.matched:.0%}" if score.matched else "-",
        )
    console.print(table)


def drums_check(
    reference: Optional[Path] = typer.Option(
        None, "--reference", "-r", help="Correct MIDI, such as a version you fixed by hand"
    ),
    midi: Optional[Path] = typer.Option(None, "--midi", "-m", help="Generated MIDI to score"),
    project_name: Optional[str] = typer.Option(
        None, "--name", "-n", help="Score this project's drums.mid"
    ),
    self_test: bool = typer.Option(
        False, "--self-test", help="Transcribe generated drums with known hits and score them"
    ),
    quiet_db: float = typer.Option(
        0.0, "--quiet-db", min=0.0, max=40.0, help="Self-test only: lower the test audio by this much"
    ),
    tolerance_ms: float = typer.Option(50.0, "--tolerance-ms", min=1.0, help="Largest accepted timing error"),
    adtof_command: Optional[str] = typer.Option(
        None, "--adtof-command", help="Self-test only: path to the ADTOF executable"
    ),
) -> None:
    """Measure drum MIDI accuracy per drum: extra hits, missed hits, and timing."""
    tolerance = tolerance_ms / 1000
    try:
        if self_test:
            _run_self_test(adtof_command, quiet_db, tolerance)
            return
        if midi is None and project_name:
            midi = get_workspace_paths()["active"] / project_name / "03_Stems" / "MIDI" / "drums.mid"
        if reference is None or midi is None:
            console.print("[red]ERROR:[/red] Provide --reference with --midi or --name, or use --self-test.")
            raise typer.Exit(code=2)
        expected, _ = read_midi(reference.expanduser())
        found, _ = read_midi(midi.expanduser())
        _print_scores(midi.name, score_hits(expected, found, tolerance))
    except (DrumTranscriptionError, OSError, ValueError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc


def _run_self_test(adtof_command: Optional[str], quiet_db: float, tolerance: float) -> None:
    executable = resolve_adtof_executable(adtof_command, get_tools().get("adtof"))
    bpm = 96.0
    console.print("Generating test drums...")
    samples, expected = make_test_song(bpm)
    scale = 0.9 / max(max(samples), -min(samples)) * 10 ** (-quiet_db / 20)
    with tempfile.TemporaryDirectory(prefix="coverforge-drum-test-") as directory:
        folder = Path(directory)
        audio = folder / "drums.wav"
        write_test_wav(audio, samples, scale)
        for title, refine in (("Model only (--no-refine)", False), ("CoverForge default", True)):
            result = transcribe_drums(
                audio,
                folder / f"{refine}.mid",
                folder / f"{refine}.json",
                executable=executable,
                refine=refine,
            )
            found, _ = read_midi(result.midi_output)
            _print_scores(title, score_hits(expected, found, tolerance))
            console.print(f"Tempo: {result.bpm:.2f} BPM (true value {bpm:.2f})")
            for warning in result.warnings:
                console.print(f"[yellow]NOTE:[/yellow] {warning}")
    console.print("These are synthetic drums: use this to compare versions, not to predict real songs.")
