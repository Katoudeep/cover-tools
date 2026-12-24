import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from typer.testing import CliRunner

from cover.cli import app
from cover.commands import new, songs
from cover.services import gui, song_files
from cover.services.downloader import download_youtube_wav
from cover.services.song_files import (
    describe_song,
    own_work,
    remove_song,
    replace_source,
    set_song_url,
    song_folder,
    song_url,
)

URL = "https://youtu.be/example"


class SongFilesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.workspace = {
            "root": self.root, "active": self.root / "Active", "source_audio": self.root / "SourceAudio" / "YouTube_Rips",
            "ready_to_archive": self.root / "ReadyToArchive",
        }
        self.song = self.make_song("song")
        self.trashed: list[Path] = []

    def make_song(self, name: str) -> Path:
        song = self.root / "Active" / name
        for path, text in {
            f"Active/{name}/01_Source_Audio/{name}_SOURCE.wav": "old source",
            f"Active/{name}/03_Stems/1_(Bass).wav": "stem",
            f"Active/{name}/03_Stems/MIDI/drums.mid": "midi",
            f"Active/{name}/04_DAW_Project/song.analysis.json": "{}",
            f"Active/{name}/04_DAW_Project/beat.correction.json": "{}",
            f"Active/{name}/04_DAW_Project/Analysis/source.analysis.json": "{}",
            f"Active/{name}/06_Exports/Recording/logic/manifest.json": "{}",
            f"Active/{name}/coverforge.session.json": "{}",
            f"Active/{name}/README_PROJECT.md": f"# {name}\n\n- Source: YouTube\n- URL: {URL}\n\n## Notes\n\n- capo 2\n",
            f"SourceAudio/YouTube_Rips/{name}_SOURCE.wav": "old source",
        }.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
        shortcut = self.root / "ReadyForLogic" / name
        shortcut.parent.mkdir(exist_ok=True)
        shortcut.symlink_to(song / "06_Exports" / "Recording" / "logic")
        return song

    def add_own_work(self) -> None:
        for path in ("04_DAW_Project/Mine.logicx/data", "05_Performance/lyrics.lrc", "02_Short_Edit/x_SHORT_MASTER_v1.wav"):
            (self.song / path).parent.mkdir(parents=True, exist_ok=True)
            (self.song / path).write_text("mine")

    def files(self, folder: Path | None = None) -> dict[str, str]:
        folder = folder or self.root
        return {
            str(path.relative_to(folder)): "link" if path.is_symlink() else path.read_text()
            for path in folder.rglob("*") if path.is_symlink() or path.is_file()
        }

    def download(self) -> Path:
        path = self.root / "SourceAudio" / "fresh.wav"
        path.write_text("new source")
        return path


class RemoveTests(SongFilesTestCase):
    def test_only_this_song_is_removed(self) -> None:
        self.make_song("song two")
        zip_file = self.workspace["ready_to_archive"] / "song_20250101_1200.zip"
        zip_file.parent.mkdir()
        zip_file.write_text("zip")
        expected = {path: text for path, text in self.files().items() if "song two" in path or path.endswith(".zip")}
        self.assertEqual(describe_song(self.workspace, "song")["archives"], 1)
        self.assertGreater(remove_song(self.workspace, "song", permanent=True), 0)
        self.assertEqual(self.files(), expected)

    def test_trash_receives_everything_in_one_folder(self) -> None:
        remove_song(self.workspace, "song", False, self.trashed.append)
        self.assertEqual(len(self.trashed), 1)
        self.assertEqual(self.files(self.trashed[0])["Active/song/03_Stems/1_(Bass).wav"], "stem")
        self.assertFalse(self.song.exists())

    def test_nothing_is_lost_when_the_trash_refuses(self) -> None:
        before = self.files()
        with self.assertRaisesRegex(RuntimeError, "was not removed"):
            remove_song(self.workspace, "song", False, mock.Mock(side_effect=RuntimeError("No Trash.")))
        self.assertEqual(self.files(), before)

    def test_trash_works_without_the_macos_command(self) -> None:
        (self.root / ".Trash").mkdir()
        with mock.patch.object(song_files.subprocess, "run", return_value=mock.Mock(returncode=1)), \
             mock.patch.object(song_files.Path, "home", return_value=self.root):
            remove_song(self.workspace, "song", permanent=False)
        self.assertEqual(len(list((self.root / ".Trash").iterdir())), 1)
        self.assertFalse(self.song.exists())

    def test_names_cannot_reach_other_folders(self) -> None:
        (self.workspace["active"] / "link").symlink_to(self.root / "SourceAudio")
        for name in ("", ".", "..", "../SourceAudio", "song/03_Stems", "missing", "link", str(self.song)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                song_folder(self.workspace["active"], name)


class ReplaceTests(SongFilesTestCase):
    def test_own_work_stays_and_the_rest_is_replaced(self) -> None:
        self.add_own_work()
        self.assertEqual(own_work(self.song), ["short edit", "DAW project", "lyrics"])
        aside, _, _ = replace_source(self.workspace, "song", self.download(), everything=False)
        self.assertEqual(self.files(self.song), {
            "01_Source_Audio/song_SOURCE.wav": "new source", "04_DAW_Project/Mine.logicx/data": "mine",
            "05_Performance/lyrics.lrc": "mine", "02_Short_Edit/x_SHORT_MASTER_v1.wav": "mine",
            "README_PROJECT.md": f"# song\n\n- Source: YouTube\n- URL: {URL}\n\n## Notes\n\n- capo 2\n",
        })
        self.assertEqual((self.workspace["source_audio"] / "song_SOURCE.wav").read_text(), "new source")
        self.assertIn("Active/song/03_Stems/MIDI/drums.mid", self.files(aside.folder))
        self.assertFalse((self.root / "ReadyForLogic" / "song").is_symlink())

    def test_a_package_with_a_logic_project_stays_with_its_shortcut(self) -> None:
        project = self.song / "06_Exports" / "Recording" / "logic" / "Take.logicx"
        project.mkdir()
        self.assertEqual(own_work(self.song), ["own exports"])
        replace_source(self.workspace, "song", self.download(), everything=False)
        self.assertTrue(project.is_dir() and (project.parent / "manifest.json").is_file())
        self.assertTrue((self.root / "ReadyForLogic" / "song").exists())

    def test_everything_starts_from_an_empty_folder(self) -> None:
        self.add_own_work()
        replace_source(self.workspace, "song", self.download(), everything=True)
        self.assertEqual(self.files(self.song), {"01_Source_Audio/song_SOURCE.wav": "new source"})

    def test_a_failure_puts_all_files_back(self) -> None:
        before = self.files()
        for everything in (False, True):
            with self.subTest(everything=everything), self.assertRaises(OSError):
                replace_source(self.workspace, "song", self.root / "missing.wav", everything)
            self.assertEqual(self.files(), before)

    def test_link_is_read_and_changed_without_losing_notes(self) -> None:
        self.assertEqual(song_url(self.song), URL)
        self.assertTrue(set_song_url(self.song, "https://youtu.be/other"))
        self.assertEqual(song_url(self.song), "https://youtu.be/other")
        self.assertIn("capo 2", (self.song / "README_PROJECT.md").read_text())
        (self.song / "README_PROJECT.md").write_text("- URL: file:///etc/passwd\n")
        self.assertIsNone(song_url(self.song))


class CommandTests(SongFilesTestCase):
    def setUp(self) -> None:
        super().setUp()
        for target, value in (
            (songs, {"get_workspace_paths": lambda: self.workspace, "get_tools": dict, "listen_to_song": mock.Mock(return_value=True)}),
            (new, {"get_workspace_paths": lambda: {**self.workspace, "cd_audio": self.root, "temp_exports": self.root, "templates": self.root}}),
        ):
            patcher = mock.patch.multiple(target, **value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target in ("cover.services.song_files.move_to_trash", "cover.commands.songs.move_to_trash"):
            patcher = mock.patch(target, side_effect=self.trash)
            patcher.start()
            self.addCleanup(patcher.stop)

    def trash(self, path: Path) -> None:
        self.trashed.append(path)

    def run_cover(self, *arguments: str, **options):
        return CliRunner().invoke(app, list(arguments), **options)

    def fake_download(self, _tool, _url, folder, name):
        self.assertEqual((self.song / "03_Stems" / "1_(Bass).wav").read_text(), "stem", "old files must still be there")
        path = folder / f"{name}_SOURCE.wav"
        path.write_text("new source" * 200)
        return path

    def test_reload_downloads_first_and_then_replaces(self) -> None:
        with mock.patch.object(songs, "download_youtube_wav", side_effect=self.fake_download) as download:
            result = self.run_cover("reload", "-n", "song", "--yes")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(download.call_args.args[1], URL)
        self.assertFalse((self.song / "03_Stems" / "1_(Bass).wav").exists())
        self.assertTrue((self.song / "07_Final").is_dir())
        self.assertEqual(len(self.trashed), 1)
        self.assertEqual([path.name for path in self.workspace["source_audio"].iterdir()], ["song_SOURCE.wav"])

    def test_failed_download_changes_nothing(self) -> None:
        before = self.files()
        with mock.patch.object(songs, "download_youtube_wav", side_effect=RuntimeError("Video unavailable")):
            result = self.run_cover("reload", "-n", "song", "--yes")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("Video unavailable", result.output)
        self.assertEqual((self.files(), self.trashed), (before, []))

    def test_update_keeps_audio_and_stems(self) -> None:
        with mock.patch.object(songs.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            result = self.run_cover("reload", "-n", "song", "--keep-stems", "--yes")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(run.call_args.args[0][-4:], ["drums", "--name", "song", "--force"])
        self.assertTrue((self.song / "03_Stems" / "1_(Bass).wav").exists())
        self.assertEqual([path.name for path in self.trashed], ["song drums (replaced).mid"])

    def test_remove_asks_first(self) -> None:
        self.assertNotEqual(self.run_cover("remove", "-n", "song", input="n\n").exit_code, 0)
        self.assertTrue(self.song.exists())
        self.assertEqual(self.run_cover("remove", "-n", "song", "--permanent", "--yes").exit_code, 0)
        self.assertFalse(self.song.exists())

    def test_new_does_not_mix_into_an_existing_song(self) -> None:
        before = self.files()
        result = self.run_cover("new", "-n", "song", "-u", URL)
        self.assertEqual(result.exit_code, 1)
        self.assertIn("already exists", result.output)
        self.assertEqual(self.files(), before)

    def test_download_replaces_an_older_file_of_the_same_name(self) -> None:
        def yt_dlp(command, check):
            Path(command[command.index("-o") + 1].replace("%(ext)s", "wav")).write_text("new video")

        with mock.patch("cover.services.downloader.subprocess.run", side_effect=yt_dlp):
            path = download_youtube_wav("yt-dlp", URL, self.workspace["source_audio"], "song")
        self.assertEqual(path, self.workspace["source_audio"] / "song_SOURCE.wav")
        self.assertEqual(path.read_text(), "new video")


class GuiSongTests(SongFilesTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.object(gui, "get_workspace_paths", return_value=self.workspace)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_commands(self) -> None:
        command, _ = gui.build_command("reload", {"name": "song", "keep_stems": True})
        self.assertEqual(command[3:], ["reload", "--name", "song", "--yes", "--keep-stems"])
        command, _ = gui.build_command("reload", {"name": "song", "url": URL, "everything": True})
        self.assertEqual(command[3:], ["reload", "--name", "song", "--yes", "--url", URL, "--everything"])
        command, _ = gui.build_command("remove", {"name": "song", "permanent": "true"})
        self.assertNotIn("--permanent", command)
        for action, params in (("remove", {"name": ".."}), ("reload", {"name": "song"}), ("reload", {"name": "song", "url": "https://example.com"})):
            with self.subTest(params=params), self.assertRaises(ValueError):
                gui.build_command(action, params)

    def test_a_busy_song_cannot_be_removed(self) -> None:
        manager = gui.JobManager()
        with mock.patch.object(gui.threading, "Thread"):
            manager.start("drums", {"name": "song"})
            with self.assertRaisesRegex(ValueError, "Wait until"):
                manager.start("remove", {"name": "song"})
            manager.start("doctor", {})

    def test_other_websites_cannot_start_jobs(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), gui.GuiHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def post(headers):
            connection = HTTPConnection("127.0.0.1", port, timeout=5)
            connection.request("POST", "/api/jobs", '{"action":"none"}', headers)
            status = connection.getresponse().status
            connection.close()
            return status

        self.assertEqual(post({"Origin": "https://evil.example"}), 403)
        self.assertEqual(post({"Host": "evil.example"}), 403)
        self.assertEqual(post({"Origin": f"http://127.0.0.1:{port}"}), 400)
        self.assertEqual(post({}), 400)


if __name__ == "__main__":
    unittest.main()
