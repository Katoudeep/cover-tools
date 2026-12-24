import json
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cover.services import audio_pipeline, gui
from cover.services.audio_pipeline import live_song_start
from cover.services.beat_grid import (
    apply_correction,
    build_grid,
    load_correction,
    save_correction,
    validate_correction,
)
from cover.services.drums import choose_tempo
from cover.services.gui import STATIC_ROOT, project_beat
from cover.services.song_analysis import analysis_path, load_analysis


def tracked(bpm, first, pickup, meter=4, seconds=180, seed=1, flaws=True):
    """Beats as Beat This reports them: rounded to 20 ms, with some mistakes."""
    chance = random.Random(seed)
    truth = [(first + index * 60 / bpm, (index - pickup) % meter + 1)
             for index in range(int((seconds - first) * bpm / 60))]
    beats, downbeats = [], []
    for time, position in truth:
        if flaws and chance.random() < 0.03:
            continue
        time = round(time * 50) / 50
        beats.append(time)
        if (position == 1 and chance.random() < 0.85) or (flaws and position != 1 and chance.random() < 0.04):
            downbeats.append(time)
        if flaws and chance.random() < 0.02:
            beats.append(time + 0.5 * 60 / bpm)
    return truth, beats, downbeats


class BeatGridTests(unittest.TestCase):
    def test_flawed_detection_becomes_an_exact_grid(self) -> None:
        for bpm, first, pickup, meter in ((121.5, 0.7, 2, 4), (76, 1.9, 1, 4), (98.3, 0.1, 2, 3)):
            with self.subTest(bpm=bpm):
                truth, beats, downbeats = tracked(bpm, first, pickup, meter)
                grid = build_grid(beats, downbeats)
                self.assertTrue(grid.steady)
                self.assertAlmostEqual(grid.bpm, bpm, delta=0.05)
                self.assertEqual(grid.beats_per_bar, meter)
                for (time, position), beat, found in zip(truth, grid.beats, grid.positions):
                    self.assertAlmostEqual(beat, time, delta=0.015)
                    self.assertEqual(found, position)

    def test_song_that_starts_inside_a_bar_keeps_its_pickup(self) -> None:
        _, beats, downbeats = tracked(120, 0.3, 3, flaws=False)
        self.assertEqual(build_grid(beats, downbeats).positions[:5], [2, 3, 4, 1, 2])

    def test_a_real_extra_beat_moves_the_following_bars(self) -> None:
        beats = [index * 0.5 for index in range(98)]
        ones = [index for index in range(98) if index % 4 == 0 and index < 50 or index >= 50 and index % 4 == 2]
        grid = build_grid(beats, [beats[index] for index in ones])
        self.assertEqual([i for i, position in enumerate(grid.positions) if position == 1], ones)

    def test_chord_changes_find_beat_one_without_downbeats(self) -> None:
        beats = [0.2 + index * 0.5 for index in range(80)]
        grid = build_grid(beats, [], chord_changes=beats[2::4], accents=[1.0, 0.0] * 40)
        self.assertEqual(grid.positions[:4], [3, 4, 1, 2])


class CorrectionTests(unittest.TestCase):
    DETECTED = {
        "bpm": 120.0, "meter": "4/4", "key": "E minor", "beat_steady": False, "beat_check": "Beat 1 was not clear.",
        "beat_times": [index * 0.5 for index in range(16)], "beat_positions": [1, 2, 3, 4] * 4,
    }

    def follow(self, **changes):
        correction = {"mode": "follow", "speed": 1, "shift": 0, "meter": "4/4", "first_beat": 1.0, **changes}
        return apply_correction(self.DETECTED, correction)

    def test_steady_tempo_covers_the_whole_song(self) -> None:
        result = apply_correction(self.DETECTED, {
            "mode": "steady", "bpm": 100, "meter": "3/4", "first_beat": 1.5, "duration": 10,
        })
        self.assertEqual(result["beat_times"][:4], [0.3, 0.9, 1.5, 2.1])
        self.assertEqual(result["beat_positions"][:4], [2, 3, 1, 2])
        self.assertGreater(result["beat_times"][-1], 9.4)
        self.assertEqual(result["downbeat_offset"], 1.5)
        self.assertIsNone(result["beat_check"])
        self.assertEqual(self.DETECTED["bpm"], 120.0)

    def test_following_can_renumber_shift_and_change_speed(self) -> None:
        self.assertEqual(self.follow()["beat_positions"][:4], [3, 4, 1, 2])
        self.assertEqual(self.follow(shift=0.02)["beat_times"][1], 0.52)
        half = self.follow(speed=0.5, first_beat=0.5)
        self.assertEqual((half["beat_times"][:2], half["bpm"], half["beat_positions"][0]), ([0.5, 1.5], 60.0, 1))
        self.assertEqual(self.follow(speed=2)["beat_times"][:3], [0.0, 0.25, 0.5])

    def test_unusable_corrections_are_refused(self) -> None:
        steady = {"mode": "steady", "bpm": 100, "meter": "4/4", "first_beat": 0, "duration": 10}
        for change in ({"bpm": 0}, {"bpm": float("nan")}, {"meter": "9/16"}, {"mode": "x"}, {"first_beat": -1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_correction({**steady, **change})

    def test_correction_is_kept_apart_from_the_analysis(self) -> None:
        correction = {"mode": "steady", "bpm": 90, "meter": "4/4", "first_beat": 0.4, "duration": 60}
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            analysis_path(project).parent.mkdir()
            analysis_path(project).write_text(json.dumps(self.DETECTED))
            with mock.patch.object(gui, "_project_folder", return_value=project):
                self.assertEqual(project_beat("song", correction, False)["bpm"], 90)
                self.assertIsNone(load_correction(project))
                project_beat("song", correction, True)
                self.assertEqual(load_analysis(project)["bpm"], 90)
                self.assertEqual(choose_tempo(None, project, []), (90.0, "corrected_beat", True))
                self.assertEqual(json.loads(analysis_path(project).read_text()), self.DETECTED)
                project_beat("song", None, True)
            self.assertEqual(load_analysis(project)["bpm"], 120.0)
            save_correction(project, None)


class LiveClickTests(unittest.TestCase):
    def test_beat_one_of_the_song_meets_beat_one_of_the_click(self) -> None:
        for first, bars in ((0.0, 2), (0.7, 2), (1.95, 1), (5.3, 1), (0.7, 0)):
            with self.subTest(first=first, bars=bars):
                start = live_song_start(first, 2.0, bars)
                self.assertGreaterEqual(start, 0)
                into_bar = (start + first) % 2.0
                self.assertAlmostEqual(min(into_bar, 2.0 - into_bar), 0)
        self.assertEqual(live_song_start(0.0, 2.0, 2), 4.0)
        self.assertAlmostEqual(live_song_start(0.7, 2.0, 2), 3.3)

    def test_export_places_the_audio_from_the_analysis(self) -> None:
        commands = []

        def run(command):
            commands.append(" ".join(command))
            Path(command[-1]).write_bytes(b"audio")

        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            validation = {"duration_seconds": 2.0, "warnings": [], "stems": [
                {"name": "Bass.wav", "path": str(project / "Bass.wav"), "fingerprint": {"value": "x"}}]}
            analysis = {"bpm": 120.0, "downbeat_offset": 0.7, "beat_steady": False}
            with mock.patch.object(audio_pipeline, "validate_project_stems", return_value=validation), \
                 mock.patch.object(audio_pipeline, "load_analysis", return_value=analysis), \
                 mock.patch.object(audio_pipeline, "probe_audio",
                                   return_value={"duration_seconds": 5.3, "sample_rate": 48_000}), \
                 mock.patch.object(audio_pipeline, "_run_ffmpeg", side_effect=run):
                manifest = audio_pipeline.export_live_profile(project, bpm=120)
        self.assertIn("adelay=3300:all=1", commands[0])
        self.assertEqual(manifest["timeline"]["song_start_seconds"], 3.3)
        self.assertTrue(any("tempo of this song moves" in text for text in manifest["qa"]["warnings"]))


@unittest.skipUnless(shutil.which("osascript"), "needs macOS to run JavaScript")
class ClickMathTests(unittest.TestCase):
    def evaluate(self, expression):
        source = (STATIC_ROOT / "beats.js").read_text(encoding="utf-8").split("const BeatEditor=")[0]
        completed = subprocess.run(["osascript", "-l", "JavaScript", "-"], capture_output=True, text=True,
                                   check=False, input=f"{source}\nJSON.stringify({expression})")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def test_even_grid_accents_beat_one_before_and_after_the_anchor(self) -> None:
        beats = self.evaluate("beatsBetween({bpm:120,first:.7,count:4},0,3).map(b=>[+b.time.toFixed(2),b.accent])")
        self.assertEqual(beats, [[0.2, False], [0.7, True], [1.2, False], [1.7, False], [2.2, False], [2.7, True]])

    def test_phase_tells_where_in_the_bar_the_song_starts(self) -> None:
        self.assertAlmostEqual(self.evaluate("beatPhase({bpm:120,first:.5,count:4},0).phase"), 3)
        grid = "{times:[.5,1,1.5],positions:[1,2,3],count:4}"
        self.assertAlmostEqual(self.evaluate(f"beatPhase({grid},0).phase"), 3)
        self.assertAlmostEqual(self.evaluate(f"beatPhase({grid},1.25).phase"), 1.5)


if __name__ == "__main__":
    unittest.main()
