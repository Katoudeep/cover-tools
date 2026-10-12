import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".m4a"}

# ADTOF's five output classes mapped to conservative General MIDI drum notes.
GM_DRUM_MAPPING = {
    "kick": 36,
    "snare": 38,
    "toms": 47,
    "hihat": 42,
    "cymbals": 49,
}


class DrumTranscriptionError(RuntimeError):
    """Raised when drum transcription cannot safely continue."""


@dataclass(frozen=True)
class DrumTranscriptionResult:
    input_audio: Path
    midi_output: Path
    metadata_output: Path
    command: tuple[str, ...]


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


def write_metadata(
    result: DrumTranscriptionResult,
    thresholds: str | None,
    bpm: float | None,
) -> None:
    payload = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_audio": str(result.input_audio),
        "midi_output": str(result.midi_output),
        "transcription": {
            "backend": "adtof-pytorch",
            "device": "cpu",
            "classes": list(GM_DRUM_MAPPING),
            "gm_mapping": GM_DRUM_MAPPING,
            "thresholds": thresholds,
            "limitations": [
                "Hi-hat output does not distinguish open and closed articulations.",
                "Tom output does not distinguish individual tom pitches.",
                "Cymbal output does not distinguish crash and ride.",
                "The upstream exporter currently writes fixed MIDI velocity 100.",
            ],
        },
        "tempo": {
            "bpm": bpm,
            "source": "user" if bpm is not None else "not_supplied",
            "note": "No automatic tempo map is generated; preserve absolute onset timing.",
        },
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

    midi_output.parent.mkdir(parents=True, exist_ok=True)
    worker_environment = os.environ.copy()
    worker_environment.setdefault(
        "NUMBA_CACHE_DIR",
        str(Path(tempfile.gettempdir()) / "cover-tools-numba-cache"),
    )
    completed = subprocess.run(command, check=False, env=worker_environment)
    if completed.returncode != 0:
        raise DrumTranscriptionError(
            f"ADTOF failed with exit code {completed.returncode}. No metadata was written."
        )
    if not midi_output.is_file() or midi_output.stat().st_size == 0:
        raise DrumTranscriptionError(f"ADTOF did not create a valid MIDI file: {midi_output}")

    metadata_output.parent.mkdir(parents=True, exist_ok=True)
    write_metadata(result, thresholds=thresholds, bpm=bpm)
    return result
