import tempfile
import unittest
from pathlib import Path

from cover.services.lyrics import load_lyrics, parse_lrc, save_lyrics


class LyricsTests(unittest.TestCase):
    def test_parses_timed_and_plain_lines(self) -> None:
        lines = parse_lrc("[00:01.50]First line\nUntimed note\n[01:02.005]Third\n")

        self.assertEqual(lines[0], {"time": 1.5, "text": "First line"})
        self.assertEqual(lines[1], {"time": None, "text": "Untimed note"})
        self.assertEqual(lines[2]["time"], 62.005)

    def test_project_lyrics_round_trip_is_local_and_atomic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "song"
            project.mkdir()
            saved = save_lyrics(project, "[00:02.25]Hello\n", {"font_scale": 1.2})
            loaded = load_lyrics(project)

            self.assertEqual(saved["lines"], loaded["lines"])
            self.assertEqual(loaded["settings"]["font_scale"], 1.2)
            self.assertTrue((project / "05_Performance" / "lyrics.lrc").is_file())
            self.assertFalse(list(project.rglob("*.partial")))

    def test_rejects_non_text_lyrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            with self.assertRaisesRegex(ValueError, "must be text"):
                save_lyrics(project, ["not", "text"])


if __name__ == "__main__":
    unittest.main()
