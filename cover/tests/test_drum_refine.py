import math
import random
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest.mock import patch

from cover.services.drum_accuracy import make_test_song, score_hits, write_test_wav
from cover.services.drum_midi import DrumHit, read_midi, write_midi
from cover.services.drum_refine import (
    SAMPLE_RATE,
    DrumAudioError,
    level_for_model,
    load_mono,
    refine_hits,
)
from cover.services.drum_tempo import fit_tempo, tempo_from_onsets


class DrumMidiTests(unittest.TestCase):
    def test_round_trip_keeps_time_note_and_velocity(self) -> None:
        hits = [DrumHit(0.013, 36, 90), DrumHit(0.013, 42, 40), DrumHit(299.987, 38, 127)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.mid"
            write_midi(path, hits, 137.31)
            found, bpm = read_midi(path)

        self.assertAlmostEqual(bpm, 137.31, places=2)
        for expected, actual in zip(hits, found, strict=True):
            self.assertEqual((expected.note, expected.velocity), (actual.note, actual.velocity))
            self.assertAlmostEqual(expected.time, actual.time, delta=0.001)

    def test_reads_running_status_and_tempo_changes(self) -> None:
        track = (
            b"\x00\xff\x51\x03\x07\xa1\x20"  # 120 BPM
            b"\x00\x99\x24\x64\x60\x24\x00"  # note, then note-off by running status
            b"\x00\xff\x51\x03\x0f\x42\x40"  # 60 BPM from beat 1
            b"\x60\x99\x26\x50\x00\xff\x2f\x00"
        )
        data = b"MThd\x00\x00\x00\x06\x00\x00\x00\x01\x00\x60MTrk" + len(track).to_bytes(4, "big") + track
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.mid"
            path.write_bytes(data)
            hits, _ = read_midi(path)
            path.write_bytes(data[:-6])
            with self.assertRaises(ValueError):
                read_midi(path)

        self.assertEqual(hits, [DrumHit(0.0, 36, 100), DrumHit(1.5, 38, 80)])


class DrumTempoTests(unittest.TestCase):
    def test_reports_varying_tempo(self) -> None:
        steady = fit_tempo([index * 0.5 for index in range(100)])
        beats, time = [], 0.0
        for index in range(100):
            beats.append(time)
            time += 0.5 + 0.03 * math.sin(index / 12)
        varying = fit_tempo(beats)

        self.assertEqual((steady.bpm, steady.steady), (120.0, True))
        self.assertFalse(varying.steady)

    def test_estimates_tempo_from_kick_and_snare(self) -> None:
        for bpm in (96, 128):
            rng = random.Random(bpm)
            times = [
                0.4 + (bar * 4 + step) * 60 / bpm + rng.gauss(0, 0.004)
                for bar in range(24) for step in (0, 1, 2, 2.5, 3)
            ]
            with self.subTest(bpm=bpm):
                self.assertAlmostEqual(tempo_from_onsets(times).bpm, bpm, delta=0.05)

    def test_refuses_too_few_or_random_hits(self) -> None:
        rng = random.Random(3)
        self.assertIsNone(tempo_from_onsets([0.0, 1.0]))
        self.assertIsNone(tempo_from_onsets(sorted(rng.uniform(0, 60) for _ in range(120))))


class DrumRefineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.samples, cls.truth = make_test_song(bars=8)
        # What the model would report: early, on a 10 ms grid, five notes, one velocity.
        base = {46: 42, 51: 49, 45: 47, 50: 47, 36: 35}
        cls.reported = [
            DrumHit(round(hit.time * 100 - 0.5) / 100, base.get(hit.note, hit.note))
            for hit in cls.truth
        ]
        cls.refined = refine_hits(cls.samples, cls.reported)

    def test_improves_timing_without_losing_hits(self) -> None:
        before = score_hits(self.truth, self.reported)["total"]
        after = score_hits(self.truth, self.refined)["total"]

        self.assertEqual((after.missed, after.extra), (0, 0))
        self.assertGreater(before.error_ms, 4)
        self.assertLess(after.error_ms, 2.5)

    def test_recovers_articulations(self) -> None:
        scores = score_hits(self.truth, self.refined)
        for name in ("hihat", "cymbals", "toms"):
            with self.subTest(name=name):
                self.assertGreater(scores[name].exact_note / scores[name].matched, 0.9)

    def test_ghost_notes_are_softer_than_backbeats(self) -> None:
        velocities = {}
        for expected in (hit for hit in self.truth if hit.note == 38):
            found = min(
                (hit for hit in self.refined if hit.note == 38),
                key=lambda hit: abs(hit.time - expected.time),
            )
            velocities.setdefault(expected.velocity < 60, []).append(found.velocity)

        self.assertLess(max(velocities[True]), min(velocities[False]))

    def test_levels_quiet_stems_and_sections(self) -> None:
        def tone(seconds: int, gain: float) -> list[float]:
            return [gain * math.sin(index / 20) for index in range(seconds * SAMPLE_RATE)]

        leveled = level_for_model(array("f", tone(8, 0.1) + tone(10, 0.02)))

        self.assertAlmostEqual(max(leveled[: 3 * SAMPLE_RATE]), 0.97, delta=0.02)
        self.assertGreater(max(leveled[-3 * SAMPLE_RATE :]), 0.7)
        with self.assertRaisesRegex(DrumAudioError, "silent"):
            level_for_model(array("f", [0.0] * SAMPLE_RATE))

    def test_reads_simple_wav_without_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.wav"
            write_test_wav(path, array("f", [0.0, 0.5, -0.5]), 1)
            with patch("cover.services.drum_refine.shutil.which", return_value=None):
                samples = load_mono(path)
                path.write_bytes(b"not audio")
                with self.assertRaises(DrumAudioError):
                    load_mono(path)

        self.assertEqual([round(value, 3) for value in samples], [0.0, 0.5, -0.5])


class DrumAccuracyTests(unittest.TestCase):
    def test_counts_extra_missed_and_wrong_notes(self) -> None:
        reference = [DrumHit(1, 36), DrumHit(2, 36), DrumHit(3, 51)]
        estimate = [DrumHit(1.01, 35), DrumHit(2.2, 36), DrumHit(3, 49)]
        scores = score_hits(reference, estimate)

        kick = scores["kick"]
        self.assertEqual((kick.matched, kick.extra, kick.missed), (1, 1, 1))
        self.assertAlmostEqual(kick.bias_ms, 10)
        self.assertEqual((scores["cymbals"].matched, scores["cymbals"].exact_note), (1, 0))
        self.assertAlmostEqual(scores["total"].f_measure, 2 / 3)


if __name__ == "__main__":
    unittest.main()
