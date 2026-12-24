import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from cover.services.drum_midi import DEFAULT_BPM, DrumHit, read_midi, write_midi
from cover.services.drum_refine import (
    BASE_NOTES,
    CLASS_BY_NOTE,
    DrumAudioError,
    level_for_model,
    load_mono,
    refine_hits,
    write_float_wav,
)
from cover.services.drum_tempo import fit_tempo, tempo_from_onsets
from cover.services.song_analysis import load_analysis


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".m4a"}

# ADTOF's five output classes mapped to conservative General MIDI drum notes.
GM_DRUM_MAPPING = BASE_NOTES


class DrumTranscriptionError(RuntimeError):
    """Raised when drum transcription cannot safely continue."""


@dataclass(frozen=True)
class DrumTranscriptionResult:
    input_audio: Path
    midi_output: Path
    metadata_output: Path
    command: tuple[str, ...]
    bpm: float | None = None
    tempo_source: str = "not_supplied"
    tempo_steady: bool = True
    refined: bool = False
    note_counts: dict[int, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


def find_drum_stem(project_folder: Path) -> Path:
    stems_dir = project_folder / "03_Stems"
    if not stems_dir.is_dir():
        raise DrumTranscriptionError(f"Stems folder not found: {stems_dir}")

    matches = sorted(
        path
        for path in stems_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_AUDIO_SUFFIXES
        and "drum" in path.stem.lower()
        and "MIDI" not in path.parts
    )

    if not matches:
        raise DrumTranscriptionError(
            f"No drum audio stem found below {stems_dir}. "
            "Use --input to select it explicitly."
        )

    exact = [path for path in matches if path.stem.lower() in {"drum", "drums"}]
    if len(exact) == 1:
        return exact[0]
    if len(matches) == 1:
        return matches[0]

    choices = "\n".join(f"  - {path}" for path in matches)
    raise DrumTranscriptionError(
        "Multiple possible drum stems found. Use --input to choose one:\n" + choices
    )


def default_output_paths(input_audio: Path, project_folder: Path | None) -> tuple[Path, Path]:
    output_dir = (
        project_folder / "03_Stems" / "MIDI"
        if project_folder is not None
        else input_audio.parent / "MIDI"
    )
    midi_output = output_dir / "drums.mid"
    metadata_output = output_dir / "drums.analysis.json"
    return midi_output, metadata_output


def resolve_adtof_executable(explicit: str | None, configured: str | None) -> str:
    candidate = explicit or os.environ.get("COVER_ADTOF_COMMAND") or configured or "adtof"
    resolved = shutil.which(candidate)
    if resolved is None and candidate == "adtof":
        uv_tool_path = Path.home() / ".local" / "bin" / "adtof"
        if uv_tool_path.is_file() and os.access(uv_tool_path, os.X_OK):
            resolved = str(uv_tool_path)
    if resolved is None:
        raise DrumTranscriptionError(
            f"ADTOF executable not found: {candidate}. Install ADTOF-PyTorch in a "
            "separate environment, then set tools.adtof in config.toml, export "
            "COVER_ADTOF_COMMAND, or pass --adtof-command."
        )
    return resolved


def build_adtof_command(
    executable: str,
    input_audio: Path,
    midi_output: Path,
    thresholds: str | None = None,
) -> list[str]:
    command = [
        executable,
        "--audio",
        str(input_audio),
        "--out",
        str(midi_output),
        "--device",
        "cpu",
    ]
    if thresholds:
        command.extend(["--thresholds", thresholds])
    return command


def validate_thresholds(thresholds: str | None) -> str | None:
    if thresholds is None:
        return None
    try:
        values = [float(value.strip()) for value in thresholds.split(",")]
    except ValueError as exc:
        raise DrumTranscriptionError("Thresholds must be five comma-separated numbers.") from exc
    if len(values) != 5 or any(value < 0 or value > 1 for value in values):
        raise DrumTranscriptionError(
            "Thresholds must be five values between 0 and 1: "
            "kick,snare,toms,hihat,cymbals."
        )
    return ",".join(str(value) for value in values)


def choose_tempo(
    bpm: float | None, project_folder: Path | None, hits: list[DrumHit]
) -> tuple[float, str, bool]:
    """Pick the tempo stored in the MIDI file: user, song analysis, then the hits."""
    if bpm is not None:
        return bpm, "user", True
    analysis = load_analysis(project_folder) if project_folder is not None else None
    if analysis and analysis.get("beat_corrected") and analysis.get("beat_steady"):
        return float(analysis["bpm"]), "corrected_beat", True
    # The built-in fallback tracker is weaker than timing the transcribed hits.
    if analysis and analysis.get("beat_model") != "onset-fallback":
        beats = analysis.get("beat_times")
        if isinstance(beats, list) and len(beats) >= 8:
            fit = fit_tempo([float(beat) for beat in beats])
            if fit is not None:
                return fit.bpm, "song_analysis", fit.steady
    fit = tempo_from_onsets([hit.time for hit in hits if hit.note in (36, 38)])
    if fit is not None:
        return fit.bpm, "estimated_from_hits", fit.steady
    return DEFAULT_BPM, "default", True


def write_metadata(result: DrumTranscriptionResult, thresholds: str | None) -> None:
    payload = {
        "schema_version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_audio": str(result.input_audio),
        "midi_output": str(result.midi_output),
        "transcription": {
            "backend": "adtof-pytorch",
            "device": "cpu",
            "classes": list(GM_DRUM_MAPPING),
            "gm_mapping": GM_DRUM_MAPPING,
            "thresholds": thresholds,
            "refined_from_audio": result.refined,
            "note_counts": {str(note): count for note, count in result.note_counts.items()},
            "limitations": [
                "Open hi-hat, ride, and individual toms are estimated from the audio.",
                "Hits the model misses or invents are not corrected.",
            ]
            if result.refined
            else [
                "Hi-hat output does not distinguish open and closed articulations.",
                "Tom output does not distinguish individual tom pitches.",
                "Cymbal output does not distinguish crash and ride.",
                "MIDI velocity is fixed at 100.",
            ],
        },
        "tempo": {
            "bpm": round(result.bpm, 3) if result.bpm is not None else None,
            "source": result.tempo_source,
            "steady": result.tempo_steady,
            "note": "One constant tempo is stored; notes keep their absolute time.",
        },
        "warnings": list(result.warnings),
        "command": list(result.command),
    }
    result.metadata_output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def transcribe_drums(
    input_audio: Path,
    midi_output: Path,
    metadata_output: Path,
    executable: str,
    thresholds: str | None = None,
    bpm: float | None = None,
    force: bool = False,
    dry_run: bool = False,
    project_folder: Path | None = None,
    refine: bool = True,
) -> DrumTranscriptionResult:
    input_audio = input_audio.expanduser().resolve()
    midi_output = midi_output.expanduser().resolve()
    metadata_output = metadata_output.expanduser().resolve()

    if not input_audio.is_file():
        raise DrumTranscriptionError(f"Input audio not found: {input_audio}")
    if input_audio.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
        raise DrumTranscriptionError(f"Unsupported audio format: {input_audio.suffix}")
    if bpm is not None and bpm <= 0:
        raise DrumTranscriptionError("BPM must be greater than zero.")
    thresholds = validate_thresholds(thresholds)
    if not force and (midi_output.exists() or metadata_output.exists()):
        raise DrumTranscriptionError(
            f"Output already exists below {midi_output.parent}. Use --force to replace it."
        )

    command = build_adtof_command(executable, input_audio, midi_output, thresholds)
    result = DrumTranscriptionResult(
        input_audio=input_audio,
        midi_output=midi_output,
        metadata_output=metadata_output,
        command=tuple(command),
    )
    if dry_run:
        return result

    warnings: list[str] = []
    samples = None
    if refine:
        try:
            samples = load_mono(input_audio)
        except DrumAudioError as exc:
            warnings.append(f"Audio refinement skipped: {exc}")

    midi_output.parent.mkdir(parents=True, exist_ok=True)
    worker_environment = os.environ.copy()
    worker_environment.setdefault(
        "NUMBA_CACHE_DIR",
        str(Path(tempfile.gettempdir()) / "cover-tools-numba-cache"),
    )
    # Work in a temporary folder so a failed run never damages existing output.
    with tempfile.TemporaryDirectory(prefix="coverforge-drums-") as directory:
        raw_midi = Path(directory) / "drums.mid"
        model_input = input_audio
        if samples is not None:
            try:
                leveled = level_for_model(samples)
            except DrumAudioError as exc:
                raise DrumTranscriptionError(str(exc)) from exc
            model_input = Path(directory) / "drums.wav"
            write_float_wav(model_input, leveled)
        completed = subprocess.run(
            build_adtof_command(executable, model_input, raw_midi, thresholds),
            check=False,
            env=worker_environment,
        )
        if completed.returncode != 0:
            raise DrumTranscriptionError(
                f"ADTOF failed with exit code {completed.returncode}. No output was written."
            )
        if not raw_midi.is_file() or raw_midi.stat().st_size == 0:
            raise DrumTranscriptionError("ADTOF did not create a valid MIDI file.")
        try:
            raw_hits, _ = read_midi(raw_midi)
        except ValueError as exc:
            raise DrumTranscriptionError(f"ADTOF wrote an unreadable MIDI file: {exc}") from exc

    if samples is not None:
        hits = refine_hits(samples, raw_hits)
    else:
        hits = [
            replace(hit, note=BASE_NOTES.get(CLASS_BY_NOTE.get(hit.note, ""), hit.note))
            for hit in raw_hits
        ]
    if not hits:
        warnings.append("No drum hits were found. Check that the right stem was used.")
    tempo, tempo_source, steady = choose_tempo(bpm, project_folder, hits)
    if tempo_source == "default":
        warnings.append("No tempo was found, so the MIDI file uses 120 BPM. Set --bpm to fix this.")
    if not steady:
        warnings.append(
            "The tempo of this song varies. Accept the tempo when importing the MIDI file, "
            "or use Smart Tempo in Logic; otherwise notes will drift."
        )

    result = replace(
        result,
        bpm=tempo,
        tempo_source=tempo_source,
        tempo_steady=steady,
        refined=samples is not None,
        note_counts=dict(sorted(Counter(hit.note for hit in hits).items())),
        warnings=tuple(warnings),
    )
    write_midi(midi_output, hits, tempo)
    metadata_output.parent.mkdir(parents=True, exist_ok=True)
    write_metadata(result, thresholds=thresholds)
    return result
