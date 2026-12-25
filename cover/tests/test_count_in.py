import json
import math
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from cover.services import gui
from cover.services.audio_pipeline import _write_click_track
from cover.services.beat_grid import load_correction
from cover.services.count_in import (
    apply_count_ins,
    count_in_path,
    load_count_ins,
    save_count_ins,
    silent_ranges,
    validate_count_ins,
)
from cover.services.gui import STATIC_ROOT, project_beat, project_media
from cover.services.song_analysis import analysis_path, load_analysis


# A free intro with uneven beats, then 120 BPM from 10 seconds on.
FREE_INTRO = [0.4, 1.7, 2.6, 4.1, 5.0, 6.6, 7.9, 9.1]
BEATS = FREE_INTRO + [10 + index * 0.5 for index in range(40)]
ANALYSIS = {"bpm": 120.0, "meter": "4/4", "beat_times": BEATS, "beat_positions": [i % 4 + 1 for i in range(48)],
            "downbeat_offset": 0.4}


def times(count_ins):
    return [hit["time"] for item in count_ins["items"] for hit in item["hits"]]


class CountInTests(unittest.TestCase):
    def test_hits_use_the_tempo_after_the_intro(self) -> None:
        found = apply_count_ins(ANALYSIS, {"items": [{"time": 10.0, "pattern": "1111"}]})["count_ins"]
        self.assertEqual(times(found), [8.0, 8.5, 9.0, 9.5])
        self.assertEqual([hit["left"] for hit in found["items"][0]["hits"]], [4, 3, 2, 1])
        self.assertTrue(found["quiet_intro"])

    def test_pattern_chooses_the_beats(self) -> None:
        found = apply_count_ins(ANALYSIS, {"items": [{"time": 10.0, "pattern": "10101111"}]})["count_ins"]
        self.assertEqual(times(found), [6.0, 7.0, 8.0, 8.5, 9.0, 9.5])

    def test_count_in_follows_a_small_move_of_the_beat_only(self) -> None:
        count_ins = {"items": [{"time": 10.0, "pattern": "11"}]}
        near = {**ANALYSIS, "beat_times": [beat + 0.04 for beat in BEATS]}
        self.assertEqual(apply_count_ins(near, count_ins)["count_ins"]["items"][0]["time"], 10.04)
        far = {**ANALYSIS, "beat_times": [beat + 0.25 for beat in BEATS]}
        self.assertEqual(apply_count_ins(far, count_ins)["count_ins"]["items"][0]["time"], 10.0)

    def test_hits_before_the_song_are_left_out(self) -> None:
        early = {**ANALYSIS, "beat_times": [1 + index * 0.5 for index in range(20)]}
        self.assertEqual(times(apply_count_ins(early, {"items": [{"time": 1.0, "pattern": "1111"}]})["count_ins"]), [0.0, 0.5])

    def test_rejects_unusable_count_ins(self) -> None:
        for item in ({"time": 10, "pattern": "0000"}, {"time": 10, "pattern": "12"}, {"time": 0, "pattern": "1"},
                     {"time": math.nan, "pattern": "1"}, {"time": 10, "pattern": "1" * 25}, {"pattern": "1"}, 4):
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate_count_ins({"items": [item]})
        with self.assertRaises(ValueError):
            validate_count_ins({"items": [{"time": n + 1, "pattern": "1"} for n in range(21)]})

    def test_page_and_live_click_are_silent_at_the_same_times(self) -> None:
        for quiet in (True, False):
            count_ins = apply_count_ins(ANALYSIS, {
                "quiet_intro": quiet, "items": [{"time": 10.0, "pattern": "1111"}, {"time": 20.0, "pattern": "11"}]
            })["count_ins"]
            moments = [index * 0.25 + 0.01 for index in range(100)]
            source = (STATIC_ROOT / "beats.js").read_text(encoding="utf-8").split("// The number to show")[0]
            script = f"{source}\nJSON.stringify({json.dumps(moments)}.map(time=>clickSilent({json.dumps(count_ins)},time)))"
            result = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True, text=True, check=True)
            expected = [any(a <= time < b for a, b in silent_ranges(count_ins)) for time in moments]
            self.assertEqual(json.loads(result.stdout), expected)
            self.assertEqual(expected[0], quiet)

    def test_saved_count_ins_reach_the_analysis_and_the_page(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory).resolve()
            project = active / "song"
            analysis_path(project).parent.mkdir(parents=True)
            analysis_path(project).write_text(json.dumps(ANALYSIS), encoding="utf-8")
            with mock.patch.object(gui, "get_workspace_paths", return_value={"active": active}):
                before = project_media("song")["revision"]
                wanted = {"quiet_intro": False, "items": [{"time": 10.0, "pattern": "1111"}]}
                project_beat("song", None, False, wanted)
                self.assertFalse(count_in_path(project).exists())
                project_beat("song", None, True, wanted)
                self.assertNotEqual(project_media("song")["revision"], before)
                self.assertEqual(load_analysis(project)["count_ins"]["items"][0]["time"], 10.0)
                # A request that says nothing about count-ins keeps them.
                correction = {"mode": "follow", "meter": "4/4", "first_beat": 10.0}
                self.assertIn("count_ins", project_beat("song", correction, True))
                self.assertIsNotNone(load_correction(project))
                self.assertEqual(load_count_ins(project), wanted)
                save_count_ins(project, {"items": []})
                self.assertFalse(count_in_path(project).exists())
                self.assertNotIn("count_ins", load_analysis(project))

    def test_live_click_plays_the_hi_hat_instead_of_the_click(self) -> None:
        count_ins = apply_count_ins(ANALYSIS, {"items": [{"time": 10.0, "pattern": "1011"}]})["count_ins"]
        rate, pre_roll = 8_000, 4.0
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "click.wav"
            _, samples = _write_click_track(
                path, track_duration=14.0, sample_rate=rate, bpm=120.0, beats_per_bar=4, count_in_bars=2,
                song_start=pre_roll, count_ins=count_ins,
            )
            with wave.open(str(path), "rb") as source:
                self.assertEqual(source.getnframes(), samples)
                data = source.readframes(samples)
        loud = [any(data[index * 6 : index * 6 + 6]) for index in range(samples)]
        starts = [n / rate for n in range(samples) if loud[n] and not any(loud[max(0, n - 40) : n])]
        # Two bars before the song, nothing in the free intro, three hits, then the click again.
        expected = [n * 0.5 for n in range(8)] + [12.0, 13.0, 13.5] + [14 + n * 0.5 for n in range(8)]
        self.assertEqual(len(starts), len(expected))
        for start, wanted in zip(starts, expected):
            self.assertAlmostEqual(start, wanted, delta=0.002)


if __name__ == "__main__":
    unittest.main()
