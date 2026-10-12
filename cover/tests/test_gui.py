import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cover.services.gui import build_command, project_media, resolve_project_media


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
            self.assertEqual(resolved, stem.resolve())

    def test_project_media_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            active = Path(directory)
            (active / "song").mkdir()
            outside = active / "outside.wav"
            outside.touch()
            with patch("cover.services.gui.get_workspace_paths", return_value={"active": active}):
                with self.assertRaisesRegex(ValueError, "not found"):
                    resolve_project_media("song", "../outside.wav")


if __name__ == "__main__":
    unittest.main()
