from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from cover.services.audio_pipeline import (
    analyze_project_source,
    export_live_profile,
    export_recording_profile,
    validate_project_stems,
)
from cover.services.config import get_workspace_paths
from cover.services.loudness import volume_match


console = Console()


def _project(name: str) -> Path:
    folder = get_workspace_paths()["active"] / name
    if not folder.is_dir():
        raise ValueError(f"Project not found: {folder}")
    return folder


def analyze(
    project_name: str = typer.Option(..., "--name", "-n", help="Project name"),
    force: bool = typer.Option(False, "--force", help="Ignore reusable cached analysis"),
) -> None:
    """Measure the source without changing it."""
    try:
        result = analyze_project_source(_project(project_name), force=force)
    except (ValueError, RuntimeError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    technical, loudness, silence = result["technical"], result["loudness"], result["silence"]
    console.print("[green]Source analysis ready[/green]" + (" (cached)" if result["cached"] else ""))
    console.print(f"Duration: {technical['duration_seconds']:.2f}s · {technical['sample_rate']} Hz · {technical['channels']} ch")
    console.print(f"Loudness: {loudness['integrated_lufs']} LUFS · true peak {loudness['true_peak_dbtp']} dBTP")
    gain = volume_match(loudness)["gain_db"]
    if gain is not None:
        console.print(f"Volume matching: {gain:+.1f} dB")
    console.print(f"Reported silence: {silence['leading_seconds']:.2f}s leading · {silence['trailing_seconds']:.2f}s trailing")


def validate(
    project_name: str = typer.Option(..., "--name", "-n", help="Project name"),
    force: bool = typer.Option(False, "--force", help="Re-analyze every stem"),
) -> None:
    """Validate separated stems on their shared timeline."""
    try:
        result = validate_project_stems(_project(project_name), force=force)
    except (ValueError, RuntimeError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    color = "yellow" if result["warnings"] else "green"
    console.print(f"[{color}]Stem validation: {result['status']}[/{color}]")
    console.print(f"{len(result['stems'])} stems · shared duration {result['duration_seconds']:.3f}s")
    for warning in result["warnings"]:
        console.print(f"[yellow]WARNING:[/yellow] {warning}")


def prepare(
    project_name: str = typer.Option(..., "--name", "-n", help="Project name"),
    profile: str = typer.Option("recording", "--profile", help="Export profile"),
    sample_rate: int = typer.Option(48_000, "--sample-rate", help="Output sample rate"),
    instrumental: bool = typer.Option(True, "--instrumental/--no-instrumental"),
    match_volume: bool = typer.Option(
        False, "--match-volume/--no-match-volume",
        help="Give every song the same loudness with one fixed gain, without limiting",
    ),
    force: bool = typer.Option(False, "--force", help="Replace matching export package"),
    bpm: float = typer.Option(120.0, "--bpm", help="Live profile tempo"),
    meter: str = typer.Option("4/4", "--meter", help="Live profile time signature"),
    count_in: int = typer.Option(2, "--count-in", help="Live profile count-in bars"),
    vocals: bool = typer.Option(False, "--vocals/--no-vocals", help="Include vocals in PA backing"),
    guitars: bool = typer.Option(False, "--guitars/--no-guitars", help="Include guitars in PA backing"),
) -> None:
    """Create a non-destructive preparation package."""
    if profile not in {"recording", "live"}:
        console.print("[red]ERROR:[/red] Profile must be recording or live.")
        raise typer.Exit(code=2)
    if sample_rate not in {44_100, 48_000, 88_200, 96_000}:
        console.print("[red]ERROR:[/red] Sample rate must be 44100, 48000, 88200, or 96000.")
        raise typer.Exit(code=2)
    try:
        if profile == "recording":
            result = export_recording_profile(
                _project(project_name), sample_rate=sample_rate,
                include_instrumental=instrumental, match_volume=match_volume, force=force,
            )
        else:
            result = export_live_profile(
                _project(project_name), sample_rate=sample_rate, bpm=bpm, meter=meter,
                count_in_bars=count_in, include_vocals=vocals, include_guitars=guitars,
                match_volume=match_volume, force=force,
            )
    except (ValueError, RuntimeError) as exc:
        console.print(f"[red]ERROR:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    label = "Recording" if profile == "recording" else "Live performance"
    console.print(f"[green]{label} package ready[/green]" + (" (cached)" if result["cached"] else ""))
    console.print(f"Outputs: {len(result['outputs'])} · sample-aligned: {result['qa']['all_aligned']}")
    for warning in result["qa"].get("warnings", []):
        console.print(f"[yellow]WARNING:[/yellow] {warning}")
    matched = result.get("volume_match")
    if matched and matched["gain_db"] is not None:
        console.print(f"Volume matched: {matched['gain_db']:+.1f} dB")
        if not matched["reaches_target"]:
            console.print("[yellow]WARNING:[/yellow] Peaks keep this song below the common loudness.")
    if result["outputs"]:
        console.print(Path(result["outputs"][0]["path"]).parent)
