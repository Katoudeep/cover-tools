import json
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from cover.services.audio_probe import analyze_audio_file
from cover.services.audio_pipeline import (
    _write_click_track,
    analyze_cached,
    update_ready_for_logic_shortcut,
)


class AudioPipelineTests(unittest.TestCase):
    def test_audio_analysis_collects_probe_loudness_and_silence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "source.wav"
            audio.write_bytes(b"audio fixture")

            def runner(command, **_kwargs):
                if command[0] == "ffprobe":
                    output = {
                        "streams": [{
                            "codec_name": "pcm_s24le", "sample_fmt": "s32",
                            "sample_rate": "48000", "channels": 2,
                            "channel_layout": "stereo", "bits_per_raw_sample": "24",
                            "duration": "10.0", "duration_ts": "480000", "time_base": "1/48000",
                        }],
                        "format": {"format_name": "wav", "duration": "10.0", "size": "1000"},
                    }
                    return subprocess.CompletedProcess(command, 0, json.dumps(output), "")
                if "loudnorm=I=" in " ".join(command):
                    loudness = {"input_i": "-15.2", "input_tp": "-0.8", "input_lra": "6.1", "input_thresh": "-25.0"}
                    return subprocess.CompletedProcess(command, 0, "", json.dumps(loudness))
                return subprocess.CompletedProcess(
                    command, 0, "",
                    "silence_start: 0\nsilence_end: 1.0 | silence_duration: 1.0\n"
                    "silence_start: 9.0\nsilence_end: 10.0 | silence_duration: 1.0\n",
                )

            result = analyze_audio_file(audio, runner=runner)

            self.assertEqual(result["technical"]["sample_rate"], 48000)
            self.assertEqual(result["technical"]["bits_per_sample"], 24)
            self.assertEqual(result["loudness"]["integrated_lufs"], -15.2)
            self.assertEqual(result["silence"]["leading_seconds"], 1.0)
            self.assertEqual(result["silence"]["trailing_seconds"], 1.0)
            self.assertEqual(result["silence"]["policy"], "report_only")

    def test_analysis_cache_uses_fingerprint_and_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio, destination = root / "song.wav", root / "analysis.json"
            audio.write_bytes(b"unchanged")
            cached = {
                "analyzer_version": "audio-probe-v1",
                "fingerprint": {"algorithm": "sha256", "value": "unused"},
                "settings_hash": "unused",
            }
            destination.write_text(json.dumps(cached))

            # An invalid cache must never be accepted merely because the path exists.
            with self.assertRaises(RuntimeError):
                analyze_cached(audio, destination)

    def test_ready_for_logic_shortcut_points_to_latest_package(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "Active" / "song"
            first = project / "06_Exports" / "Recording" / "logic-48k-24bit"
            second = project / "06_Exports" / "Recording" / "logic-96k-24bit"
            first.mkdir(parents=True)
            second.mkdir(parents=True)

            created = update_ready_for_logic_shortcut(project, first)
            updated = update_ready_for_logic_shortcut(project, second)
            shortcut = root / "ReadyForLogic" / "song"

            self.assertEqual(created["status"], "created")
            self.assertEqual(updated["status"], "created")
            self.assertTrue(shortcut.is_symlink())
            self.assertEqual(shortcut.resolve(), second.resolve())

    def test_click_track_includes_count_in_and_uses_24_bit_pcm(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            click = Path(directory) / "click.wav"
            pre_roll, samples = _write_click_track(
                click,
                track_duration=2.0,
                sample_rate=8_000,
                bpm=120.0,
                beats_per_bar=4,
                count_in_bars=1,
            )

            with wave.open(str(click), "rb") as source:
                self.assertEqual(source.getsampwidth(), 3)
                self.assertEqual(source.getnchannels(), 2)
                self.assertEqual(source.getnframes(), samples)
            self.assertEqual(pre_roll, 2.0)


if __name__ == "__main__":
    unittest.main()
