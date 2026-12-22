import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cover.services.song_analysis import (
    analyze_project,
    bpm_from_beats,
    estimate_beat_times,
    estimate_bpm,
    estimate_chords,
    estimate_key,
    load_analysis,
    meter_from_positions,
)


class SongAnalysisTests(unittest.TestCase):
    def test_estimates_click_track_tempo(self) -> None:
        sample_rate = 11_025
        samples = [0.0] * (sample_rate * 20)
        for beat in range(40):
            start = round(beat * 0.5 * sample_rate)
            for offset in range(220):
                samples[start + offset] = (1 - offset / 220) * math.sin(
                    2 * math.pi * 100 * offset / sample_rate
                )

        bpm, _ = estimate_bpm(samples, sample_rate)

        self.assertAlmostEqual(bpm, 120, delta=3)

        beats = estimate_beat_times(samples, bpm, sample_rate)
        self.assertGreater(len(beats), 30)
        self.assertAlmostEqual(beats[2] - beats[1], 0.5, delta=0.08)

    def test_estimates_c_major_triad(self) -> None:
        sample_rate = 11_025
        samples = []
        for index in range(sample_rate * 4):
            time = index / sample_rate
            samples.append(
                0.25
                * sum(
                    math.sin(2 * math.pi * frequency * time)
                    for frequency in (261.63, 329.63, 392.0)
                )
            )

        key, _ = estimate_key(samples, sample_rate)

        self.assertEqual(key, "C major")

    def test_estimates_beat_synchronized_c_major_chords(self) -> None:
        sample_rate = 11_025
        samples = []
        for index in range(sample_rate * 3):
            time = index / sample_rate
            samples.append(
                0.25
                * sum(
                    math.sin(2 * math.pi * frequency * time)
                    for frequency in (261.63, 329.63, 392.0)
                )
            )

        chords = estimate_chords(samples, [0, 0.5, 1, 1.5, 2, 2.5], sample_rate)

        self.assertTrue(chords)
        self.assertEqual(chords[0]["chord"], "C")

    def test_bpm_is_derived_from_model_beat_intervals(self) -> None:
        self.assertEqual(bpm_from_beats([0.25, 0.75, 1.25, 1.75]), 120.0)

    def test_bpm_is_not_distorted_by_the_trackers_frame_grid(self) -> None:
        # Beat This rounds beats to 20 ms, which used to turn 128 BPM into 130.4.
        beats = [round(index * 60 / 128 * 50) / 50 for index in range(400)]
        self.assertAlmostEqual(bpm_from_beats(beats), 128, delta=0.02)
        self.assertAlmostEqual(bpm_from_beats(beats[:100] + beats[103:]), 128, delta=0.02)

    def test_meter_is_derived_from_model_downbeats(self) -> None:
        self.assertEqual(meter_from_positions([1, 2, 3, 1, 2, 3, 1]), "3/4")
        self.assertEqual(meter_from_positions([1, 2, 3, 4, 1, 2, 3, 4, 1]), "4/4")
        self.assertEqual(meter_from_positions([1, 2]), "4/4")

    def test_project_analysis_is_saved_with_daw_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            source = project / "01_Source_Audio" / "song.wav"
            source.parent.mkdir(parents=True)
            source.touch()
            with (
                patch("cover.services.song_analysis.decode_audio", return_value=[0.0] * 32),
                patch(
                    "cover.services.song_analysis.track_beats_with_model",
                    return_value=([0.2, 0.7], [0.2], [1, 2]),
                ),
                patch("cover.services.song_analysis.estimate_key", return_value=("C major", 0.7)),
            ):
                returned = analyze_project(project)

            metadata = project / "04_DAW_Project" / "song.analysis.json"
            self.assertEqual(returned["bpm"], 120.0)
            self.assertEqual(returned["beat_times"], [0.2, 0.7])
            self.assertEqual(json.loads(metadata.read_text()), returned)
            self.assertEqual(load_analysis(project), returned)


if __name__ == "__main__":
    unittest.main()
