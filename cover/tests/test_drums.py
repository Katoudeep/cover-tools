import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cover.services.drums import (
    DrumTranscriptionError,
    build_adtof_command,
    default_output_paths,
    find_drum_stem,
    transcribe_drums,
    validate_thresholds,
)


class DrumServiceTests(unittest.TestCase):
    def test_finds_single_drum_stem(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            stems = project / "03_Stems"
            stems.mkdir()
            expected = stems / "Example_(Drums).wav"
            expected.touch()
            (stems / "Vocals.wav").touch()

            self.assertEqual(find_drum_stem(project), expected)

    def test_requires_explicit_input_when_stems_are_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            stems = project / "03_Stems"
            stems.mkdir()
            (stems / "song_drums.wav").touch()
            (stems / "song_drums_alt.wav").touch()

            with self.assertRaisesRegex(DrumTranscriptionError, "Multiple"):
                find_drum_stem(project)

    def test_project_outputs_preserve_existing_layout(self) -> None:
        project = Path("/projects/song")
        midi, metadata = default_output_paths(project / "03_Stems/Drums.wav", project)

        self.assertEqual(midi, project / "03_Stems/MIDI/drums.mid")
        self.assertEqual(metadata, project / "03_Stems/MIDI/drums.analysis.json")

    def test_thresholds_require_five_probabilities(self) -> None:
        self.assertEqual(validate_thresholds(".1,.2,.3,.4,.5"), "0.1,0.2,0.3,0.4,0.5")
        for invalid in (".1,.2", "a,b,c,d,e", "0,0,0,0,2"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(DrumTranscriptionError):
                    validate_thresholds(invalid)

    def test_adtof_command_forces_cpu_and_preserves_paths(self) -> None:
        command = build_adtof_command(
            "/worker/bin/adtof",
            Path("/audio/My Drums.wav"),
            Path("/output/drums.mid"),
            "0.1,0.2,0.3,0.4,0.5",
        )

        self.assertEqual(command[0], "/worker/bin/adtof")
        self.assertIn("/audio/My Drums.wav", command)
        self.assertEqual(command[-2:], ["--thresholds", "0.1,0.2,0.3,0.4,0.5"])
        self.assertEqual(command[command.index("--device") + 1], "cpu")

    @patch("cover.services.drums.subprocess.run")
    def test_success_writes_metadata_without_altering_input(self, run_mock) -> None:
        run_mock.return_value = subprocess.CompletedProcess([], 0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "drums.wav"
            source.write_bytes(b"unchanged audio")
            midi = root / "MIDI" / "drums.mid"
            metadata = root / "MIDI" / "drums.analysis.json"

            def create_midi(*args, **kwargs):
                midi.parent.mkdir(parents=True, exist_ok=True)
                midi.write_bytes(b"MThd-test")
                return subprocess.CompletedProcess(args[0], 0)

            run_mock.side_effect = create_midi
            transcribe_drums(
                source,
                midi,
                metadata,
                executable="/worker/bin/adtof",
                bpm=120,
            )

            payload = json.loads(metadata.read_text(encoding="utf-8"))
            self.assertEqual(source.read_bytes(), b"unchanged audio")
            self.assertEqual(payload["transcription"]["gm_mapping"]["kick"], 36)
            self.assertEqual(payload["tempo"]["bpm"], 120)
            self.assertEqual(payload["tempo"]["source"], "user")
            self.assertIn("NUMBA_CACHE_DIR", run_mock.call_args.kwargs["env"])

    def test_existing_output_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "drums.wav"
            source.touch()
            midi = root / "drums.mid"
            midi.touch()

            with self.assertRaisesRegex(DrumTranscriptionError, "already exists"):
                transcribe_drums(
                    source,
                    midi,
                    root / "drums.analysis.json",
                    executable="adtof",
                )


if __name__ == "__main__":
    unittest.main()
