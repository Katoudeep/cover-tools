import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cover.services.gui import (
    build_command,
    load_project_session,
    latest_recording_package,
    pitch_project_media,
    project_media,
    resolve_project_media,
    save_project_session,
)


class GuiCommandTests(unittest.TestCase):
    def test_new_project_command_is_argument_safe(self) -> None:
        command, label = build_command(
            "new",
            {"name": "song name", "url": "https://youtu.be/example"},
        )

        self.assertEqual(command[:3], [sys.executable, "-m", "cover"])
        self.assertEqual(command[-4:], ["--name", "song name", "--url", "https://youtu.be/example"])
        self.assertEqual(label, "Create song name")

    def test_rejects_non_youtube_url(self) -> None:
        with self.assertRaisesRegex(ValueError, "Only YouTube"):
            build_command("new", {"name": "song", "url": "https://example.com/video"})

    def test_drums_supports_project_options(self) -> None:
        command, _ = build_command(
            "drums",
            {
                "name": "song",
                "bpm": "121.5",
                "thresholds": ".1,.2,.3,.4,.5",
                "force": True,
            },
        )

        self.assertEqual(command[3:5], ["drums", "--name"])
        self.assertIn("--bpm", command)
        self.assertIn("--thresholds", command)
        self.assertIn("--force", command)

    def test_recording_profile_command_uses_safe_defaults(self) -> None:
        command, label = build_command(
            "prepare-recording",
            {"name": "song", "sample_rate": "48000", "instrumental": True},
        )

        self.assertEqual(command[3:5], ["prepare", "--name"])
        self.assertIn("recording", command)
        self.assertIn("48000", command)
        self.assertIn("--instrumental", command)
        self.assertEqual(label, "Recording package · song")

    def test_live_profile_command_keeps_click_settings_explicit(self) -> None:
        command, label = build_command(
            "prepare-live",
            {"name": "song", "sample_rate": "48000", "bpm": "128", "meter": "3/4",
             "count_in": "1", "vocals": False, "guitars": False},
        )

        self.assertIn("live", command)
        self.assertEqual(command[command.index("--bpm") + 1], "128")
        self.assertEqual(command[command.index("--meter") + 1], "3/4")
        self.assertIn("--no-vocals", command)
        self.assertIn("--no-guitars", command)
        self.assertEqual(label, "Live package · song")

    def test_finish_deletion_requires_explicit_true(self) -> None:
        safe, _ = build_command("finish", {"name": "song", "delete_active": "false"})
        destructive, _ = build_command("finish", {"name": "song", "delete_active": True})

        self.assertNotIn("--delete-active", safe)
        self.assertIn("--delete-active", destructive)

    def test_unknown_action_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown action"):
            build_command("shell", {"command": "anything"})

    def test_project_media_lists_source_stems_and_midi(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            project = active / "song"
            source = project / "01_Source_Audio" / "song_SOURCE.wav"
            stem = project / "03_Stems" / "Drums.wav"
            midi = project / "03_Stems" / "MIDI" / "drums.mid"
            for path in (source, stem, midi):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()

            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                media = project_media("song")
                resolved = resolve_project_media("song", "03_Stems/Drums.wav")

            self.assertEqual([item["name"] for item in media["source"]], ["song_SOURCE.wav"])
            self.assertEqual([item["name"] for item in media["stems"]], ["Drums.wav"])
            self.assertEqual([item["name"] for item in media["midi"]], ["drums.mid"])
            self.assertEqual(len(media["revision"]), 64)
            self.assertEqual(resolved, stem.resolve())

    def test_project_media_revision_changes_with_project_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            source = active / "song" / "01_Source_Audio" / "song.wav"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"first")
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                before = project_media("song")["revision"]
                source.write_bytes(b"a changed source file")
                after = project_media("song")["revision"]

            self.assertNotEqual(before, after)

    def test_project_media_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            (active / "song").mkdir()
            outside = active / "outside.wav"
            outside.touch()
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                with self.assertRaisesRegex(ValueError, "not found"):
                    resolve_project_media("song", "../outside.wav")

    def test_project_session_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            (active / "song").mkdir()
            settings = {"master_volume": 0.8, "study": {"meter": "3/4"}}
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                saved = save_project_session("song", settings)
                loaded = load_project_session("song")

            self.assertEqual(saved, settings)
            self.assertEqual(loaded, settings)
            self.assertTrue((active / "song" / "coverforge.session.json").is_file())

    def test_zero_pitch_uses_original_stems(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            stem = active / "song" / "03_Stems" / "Drums.wav"
            stem.parent.mkdir(parents=True)
            stem.touch()
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                result = pitch_project_media("song", 0)

            self.assertEqual(result["semitones"], 0)
            self.assertEqual(result["stems"][0]["path"], "03_Stems/Drums.wav")

    def test_pitch_rejects_more_than_one_octave(self) -> None:
        with self.assertRaisesRegex(ValueError, r"between -12 and \+12"):
            pitch_project_media("song", 13)

    def test_latest_recording_package_uses_newest_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            project = active / "song"
            older = project / "06_Exports" / "Recording" / "logic-44k1-24bit"
            newer = project / "06_Exports" / "Recording" / "logic-48k-24bit"
            older.mkdir(parents=True)
            newer.mkdir(parents=True)
            (older / "manifest.json").write_text("{}")
            (newer / "manifest.json").write_text("{}")
            os.utime(older / "manifest.json", ns=(1_000_000_000, 1_000_000_000))
            os.utime(newer / "manifest.json", ns=(2_000_000_000, 2_000_000_000))
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                package = latest_recording_package("song")

            self.assertEqual(package, newer.resolve())


if __name__ == "__main__":
    unittest.main()
