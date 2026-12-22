import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cover.services.drum_midi import DrumHit, read_midi, write_midi
from cover.services.drums import (
    DrumAudioError,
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

    @patch("cover.services.drums.load_mono", side_effect=DrumAudioError("no decoder"))
    @patch("cover.services.drums.subprocess.run")
    def test_success_writes_metadata_without_altering_input(self, run_mock, _) -> None:
        run_mock.return_value = subprocess.CompletedProcess([], 0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "drums.wav"
            source.write_bytes(b"unchanged audio")
            midi = root / "MIDI" / "drums.mid"
            metadata = root / "MIDI" / "drums.analysis.json"

            def create_midi(*args, **kwargs):
                output = Path(args[0][args[0].index("--out") + 1])
                write_midi(output, [DrumHit(1.0, 35)], 120)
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

    def _transcribe(self, root: Path, hits: list[DrumHit], **options):
        """Run the pipeline with a stand-in for ADTOF that reports `hits`."""
        source = root / "drums.wav"
        source.write_bytes(b"audio")

        def worker(command, **_):
            write_midi(Path(command[command.index("--out") + 1]), hits, 120)
            return subprocess.CompletedProcess(command, 0)

        with (
            patch("cover.services.drums.load_mono", side_effect=DrumAudioError("no decoder")),
            patch("cover.services.drums.subprocess.run", side_effect=worker),
        ):
            return transcribe_drums(
                source, root / "drums.mid", root / "drums.json", executable="adtof", **options
            )

    def test_bpm_is_stored_in_midi_without_moving_hits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._transcribe(
                Path(directory), [DrumHit(1.0, 35), DrumHit(200.0, 38)], bpm=96
            )
            hits, bpm = read_midi(result.midi_output)

        self.assertAlmostEqual(bpm, 96, places=3)
        self.assertEqual([hit.note for hit in hits], [36, 38])
        self.assertAlmostEqual(hits[0].time, 1.0, delta=0.002)
        self.assertAlmostEqual(hits[1].time, 200.0, delta=0.002)

    def test_tempo_comes_from_song_analysis_when_bpm_is_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            analysis = root / "04_DAW_Project" / "song.analysis.json"
            analysis.parent.mkdir()
            beats = [round(index * 60 / 128 * 50) / 50 for index in range(200)]
            analysis.write_text(json.dumps({"beat_times": beats, "beat_model": "beat-this-small0"}))
            result = self._transcribe(root, [DrumHit(1.0, 35)], project_folder=root)

        self.assertEqual(result.tempo_source, "song_analysis")
        self.assertAlmostEqual(result.bpm, 128, places=2)

    def test_unknown_tempo_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._transcribe(Path(directory), [DrumHit(1.0, 35)])

        self.assertEqual((result.bpm, result.tempo_source), (120.0, "default"))
        self.assertTrue(any("--bpm" in warning for warning in result.warnings))

    def test_failed_run_keeps_previous_midi(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "drums.wav").write_bytes(b"audio")
            midi = root / "drums.mid"
            midi.write_bytes(b"previous")
            failed = subprocess.CompletedProcess([], 1)
            with (
                patch("cover.services.drums.load_mono", side_effect=DrumAudioError("no decoder")),
                patch("cover.services.drums.subprocess.run", return_value=failed),
                self.assertRaisesRegex(DrumTranscriptionError, "exit code 1"),
            ):
                transcribe_drums(
                    root / "drums.wav", midi, root / "drums.json", executable="adtof", force=True
                )
            self.assertEqual(midi.read_bytes(), b"previous")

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
