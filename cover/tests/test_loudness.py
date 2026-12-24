import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cover.services import audio_pipeline, gui
from cover.services.gui import build_command, project_volume
from cover.services.loudness import match_gain_db, volume_match


def loudness(integrated, peak):
    return {"integrated_lufs": integrated, "true_peak_dbtp": peak}


class MatchGainTests(unittest.TestCase):
    def test_loud_and_quiet_uploads_reach_the_same_loudness(self) -> None:
        for integrated, peak in ((-7.5, 0.8), (-14.0, -1.0), (-21.0, -9.0)):
            with self.subTest(integrated=integrated):
                self.assertAlmostEqual(integrated + match_gain_db(loudness(integrated, peak)), -18.0)

    def test_a_quiet_song_is_never_pushed_into_clipping(self) -> None:
        result = volume_match(loudness(-24.0, -3.0))
        self.assertEqual(result["gain_db"], 2.0)
        self.assertFalse(result["reaches_target"])
        self.assertEqual(match_gain_db(loudness(-24.0, -10.0), [-1.5, None]), 0.5)

    def test_silence_has_no_gain(self) -> None:
        self.assertIsNone(volume_match(loudness(None, None))["gain_db"])


class PlaybackVolumeTests(unittest.TestCase):
    def measure(self, integrated, peak):
        analysis = {"loudness": loudness(integrated, peak)}
        with mock.patch.object(gui, "_project_folder", return_value=Path("song")), \
             mock.patch.object(gui, "analyze_project_source", return_value=analysis):
            return project_volume("song")

    def test_playback_only_turns_songs_down(self) -> None:
        self.assertEqual(self.measure(-9.0, 0.0)["gain_db"], -9.0)
        quiet = self.measure(-24.0, -12.0)
        self.assertEqual(quiet["gain_db"], 0.0)
        self.assertFalse(quiet["reaches_target"])


class ExportVolumeTests(unittest.TestCase):
    """Checks the FFmpeg commands. FFmpeg itself is not run."""

    def export(self, profile, **options):
        commands = []

        def run(command):
            commands.append(" ".join(command))
            Path(command[-1]).write_bytes(b"audio")

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "Active" / "song"
            stems = [project / "03_Stems" / name for name in ("Bass.wav", "Drums.wav", "Vocals.wav")]
            validation = {
                "duration_seconds": 2.0,
                "warnings": [],
                "stems": [
                    {"name": stem.name, "path": str(stem), "fingerprint": {"value": stem.name},
                     "loudness": loudness(-16.0, -2.0)}
                    for stem in stems
                ],
            }
            technical = {"duration_seconds": 2.0, "sample_rate": 48_000}
            with mock.patch.object(audio_pipeline, "validate_project_stems", return_value=validation), \
                 mock.patch.object(audio_pipeline, "analyze_project_source",
                                   return_value={"loudness": loudness(-8.0, 0.5)}), \
                 mock.patch.object(audio_pipeline, "measure_loudness", return_value=loudness(-26.0, -10.0)), \
                 mock.patch.object(audio_pipeline, "probe_audio", return_value=technical), \
                 mock.patch.object(audio_pipeline, "_run_ffmpeg", side_effect=run):
                manifest = profile(project, **options)
            json.dumps(manifest)
        return manifest, commands

    def test_recording_gives_every_stem_the_same_gain(self) -> None:
        manifest, commands = self.export(audio_pipeline.export_recording_profile, match_volume=True)
        self.assertEqual(len(commands), 5)
        self.assertTrue(all("volume=-10.00dB," in command for command in commands))
        self.assertTrue(all("normalize=0" in command for command in commands[3:]))
        self.assertEqual(manifest["volume_match"]["gain_db"], -10.0)

    def test_live_matches_the_backing_that_is_played(self) -> None:
        manifest, commands = self.export(audio_pipeline.export_live_profile, bpm=120, match_volume=True)
        self.assertIn("volume=8.00dB", commands[1])
        self.assertEqual(manifest["volume_match"]["gain_db"], 8.0)

    def test_exports_are_unchanged_without_the_option(self) -> None:
        manifest, commands = self.export(audio_pipeline.export_recording_profile)
        self.assertFalse(any("volume=" in command for command in commands))
        self.assertEqual(manifest["settings"]["normalization"], "none")
        manifest, commands = self.export(audio_pipeline.export_live_profile, bpm=120)
        self.assertEqual(len(commands), 2)
        self.assertNotIn("match_volume_lufs", manifest["settings"])

    def test_page_passes_the_option(self) -> None:
        for action in ("prepare-recording", "prepare-live"):
            self.assertIn("--match-volume", build_command(action, {"name": "song", "match_volume": True})[0])
            self.assertIn("--no-match-volume", build_command(action, {"name": "song"})[0])


if __name__ == "__main__":
    unittest.main()
