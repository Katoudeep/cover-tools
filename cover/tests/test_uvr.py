import tempfile
import unittest
from pathlib import Path

from cover.commands.uvr import find_uvr_input


class UvrInputTests(unittest.TestCase):
    def test_prefers_short_master(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            short_dir = project / "02_Short_Edit"
            source_dir = project / "01_Source_Audio"
            short_dir.mkdir()
            source_dir.mkdir()
            source = source_dir / "song_SOURCE.wav"
            short = short_dir / "song_SHORT_MASTER_v1.wav"
            source.touch()
            short.touch()

            selected, kind = find_uvr_input(project)

            self.assertEqual(selected, short)
            self.assertEqual(kind, "short master")

    def test_falls_back_to_downloaded_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / "02_Short_Edit").mkdir()
            source_dir = project / "01_Source_Audio"
            source_dir.mkdir()
            source = source_dir / "song_SOURCE.wav"
            source.touch()

            selected, kind = find_uvr_input(project)

            self.assertEqual(selected, source)
            self.assertEqual(kind, "source audio")


if __name__ == "__main__":
    unittest.main()
