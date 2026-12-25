import json
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cover.services import ideas
from cover.services.gui import GuiHandler


def sample(**changes):
    return {
        "key": {"tonic": "A", "mode": "minor"}, "tempo": 96, "style": "rock", "sound": "auto",
        "tuning": {"guitar": "drop_d", "bass": "standard"}, "custom_tuning": {"guitar": "", "bass": ""},
        "sections": [{"name": "Verse", "chords": [{"chord": "Am7/G", "beats": 4, "turn": 1}, {"chord": "E7♯9", "beats": 2}]}],
        "notes": "", **changes,
    }


MUSIC = {
    "tracks": [
        {"name": "Piano", "channel": 0, "program": 0, "notes": [[0, 2, 60, 90], [1, 2, 60, 80], [0, 4, 64, 90]]},
        {"name": "Drums", "channel": 9, "program": 0, "notes": [[0, 0.1, 36, 100]]},
    ],
    "markers": [[0, "Verse: Am7/G"], [4, "E7♯9"]],
}


def read_midi(data: bytes) -> list[list[tuple[int, bytes]]]:
    """Every track as (tick, message), so the tests do not depend on how the file was written."""
    tracks, offset = [], 14
    while offset < len(data):
        end = offset + 8 + struct.unpack(">I", data[offset + 4:offset + 8])[0]
        position, tick, events = offset + 8, 0, []

        def number() -> int:
            nonlocal position
            value = 0
            while True:
                byte = data[position]
                position += 1
                value = value << 7 | byte & 127
                if byte < 128:
                    return value

        while position < end:
            tick += number()
            start = position
            status = data[position]
            position += 1
            if status == 0xFF:
                position += 1
                size = number()
                position += size
            else:
                position += 1 if status >> 4 == 0xC else 2
            events.append((tick, data[start:position]))
        assert position == end
        tracks.append(events)
        offset = end
    return tracks


class IdeaTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "Ideas"

    def test_an_idea_is_saved_and_read_back(self) -> None:
        created = ideas.create_idea(self.root, "  Late   train ", sample())
        self.assertEqual(created["name"], "Late train")
        loaded = ideas.load_idea(self.root, "Late train")
        self.assertEqual(loaded["idea"]["sections"], sample()["sections"])
        self.assertEqual(loaded["revision"], created["revision"])
        self.assertEqual([item["name"] for item in ideas.list_ideas(self.root)], ["Late train"])

    def test_a_used_name_gets_a_number(self) -> None:
        names = [ideas.create_idea(self.root, name, sample())["name"] for name in ("Late train", "late train", "Late train")]
        self.assertEqual(names, ["Late train", "late train 2", "Late train 3"])

    def test_another_window_is_not_overwritten(self) -> None:
        first = ideas.create_idea(self.root, "Late train", sample())
        ideas.save_idea(self.root, "Late train", sample(tempo=100), first["revision"])
        with self.assertRaises(ideas.IdeaConflict):
            ideas.save_idea(self.root, "Late train", sample(tempo=120), first["revision"])
        self.assertEqual(ideas.load_idea(self.root, "Late train")["idea"]["tempo"], 100)
        with self.assertRaises(ideas.IdeaConflict):
            ideas.save_idea(self.root, "Gone", sample(), first["revision"])

    def test_rename_keeps_everything_in_the_folder(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        ideas.make_logic_file(self.root, "Late train", MUSIC)
        (self.root / "Late train" / "My song.logicx").mkdir()
        ideas.create_idea(self.root, "Other", sample())
        with self.assertRaises(ValueError):
            ideas.rename_idea(self.root, "Late train", "Other")
        self.assertEqual(ideas.rename_idea(self.root, "Late train", "Early train")["name"], "Early train")
        self.assertEqual(
            sorted(path.name for path in (self.root / "Early train").iterdir()),
            ["Early train.mid", "My song.logicx", "chords.txt", "idea.json"],
        )

    def test_remove_uses_the_trash(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        with mock.patch.object(ideas, "move_to_trash") as trash:
            ideas.remove_idea(self.root, "Late train")
        trash.assert_called_once_with(self.root / "Late train")

    def test_names_cannot_leave_the_folder(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        for name in ("", "..", "../Late train", "a/b", "a\\b", ".hidden", "a:b", "x" * 81, None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ideas.create_idea(self.root, name, sample())
            with self.subTest(name=name), self.assertRaises(ValueError):
                ideas.load_idea(self.root, name)
        (self.root / "link").symlink_to(self.root / "Late train")
        with self.assertRaises(ValueError):
            ideas.remove_idea(self.root, "link")

    def test_bad_ideas_are_refused(self) -> None:
        chord = {"chord": "Am", "beats": 4}
        for changes in (
            {"tempo": 0}, {"tempo": "96"}, {"key": {"tonic": "H", "mode": "major"}}, {"sections": []},
            {"sections": [{"name": "A", "chords": [{**chord, "beats": 5}]}]},
            {"sections": [{"name": "A", "chords": [{**chord, "chord": "<b>"}]}]},
            {"sections": [{"name": "A", "chords": [chord] * 65}]}, {"style": "../x"}, {"notes": 3},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ideas.create_idea(self.root, "Bad", sample(**changes))
        self.assertFalse((self.root / "Bad").exists())

    def test_midi_has_tempo_key_markers_and_tracks(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        path = ideas.make_logic_file(self.root, "Late train", MUSIC)
        data = path.read_bytes()
        self.assertEqual(struct.unpack(">HHH", data[8:14]), (1, 3, 960))
        head, piano, drums = read_midi(data)
        messages = dict((message[:2], message) for _, message in head)
        self.assertEqual(int.from_bytes(messages[b"\xff\x51"][3:], "big"), 625_000)
        self.assertEqual(messages[b"\xff\x59"][3:], b"\x00\x01")
        self.assertIn((3840, b"\xff\x06\x04E7#9"), head)
        notes = [(tick, message[0] >> 4, message[1]) for tick, message in piano if message[0] >> 4 in (8, 9)]
        # The repeated C ends where the next one starts, so no note is left hanging.
        self.assertEqual(notes, [(0, 9, 60), (0, 9, 64), (960, 8, 60), (960, 9, 60), (2880, 8, 60), (3840, 8, 64)])
        self.assertEqual([message[0] for _, message in drums if message[0] < 0xF0], [0x99, 0x89])

    def test_bad_music_is_refused(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        for music in (None, {}, {"tracks": [{"name": "x", "channel": 0, "notes": [[0, 1, 200, 90]]}]},
                      {"tracks": [{"name": "x", "channel": 0, "notes": [[0, 1]]}]}, {"tracks": [None]}):
            with self.subTest(music=music), self.assertRaises(ValueError):
                ideas.make_logic_file(self.root, "Late train", music)

    def test_chart_shows_held_chords(self) -> None:
        idea = ideas.validate_idea(sample(sections=[{"name": "Verse", "chords": [
            {"chord": "C", "beats": 8}, {"chord": "F", "beats": 2}, {"chord": "G", "beats": 4}]}]))
        self.assertIn("| C | % | F G | % |", ideas.chord_chart("Song", idea))

    def test_logic_falls_back_to_its_name(self) -> None:
        ideas.create_idea(self.root, "Late train", sample())
        with self.assertRaises(ValueError):
            ideas.open_logic_file(self.root, "Late train", "logic")
        path = ideas.make_logic_file(self.root, "Late train", MUSIC)
        with mock.patch.object(ideas.subprocess, "run", side_effect=[mock.Mock(returncode=1), mock.Mock(returncode=0)]) as run:
            ideas.open_logic_file(self.root, "Late train", "logic")
        self.assertEqual(run.call_args.args[0], ["open", "-a", "Logic Pro", str(path)])
        with mock.patch.object(ideas.subprocess, "run", return_value=mock.Mock(returncode=1)), self.assertRaises(RuntimeError):
            ideas.open_logic_file(self.root, "Late train", "logic")


class IdeaServerTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        patch = mock.patch("cover.services.gui.get_workspace_paths", return_value={"root": self.root, "active": self.root / "Active"})
        patch.start()
        self.addCleanup(patch.stop)
        server = ThreadingHTTPServer(("127.0.0.1", 0), GuiHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def post(self, body, headers=None):
        request = urllib.request.Request(self.url + "/api/ideas", json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_ideas_need_no_setting_and_report_conflicts(self) -> None:
        with urllib.request.urlopen(self.url + "/api/ideas") as response:
            self.assertEqual(json.load(response)["ideas"], [])
        code, created = self.post({"action": "create", "name": "Late train", "idea": sample()})
        self.assertEqual(code, 200)
        self.assertTrue((self.root / "Ideas" / "Late train" / "idea.json").is_file())
        save = {"action": "save", "name": "Late train", "idea": sample(tempo=99), "revision": created["revision"]}
        self.assertEqual(self.post(save)[0], 200)
        self.assertEqual(self.post(save)[0], 409)
        with urllib.request.urlopen(self.url + "/api/idea?name=Late%20train") as response:
            self.assertEqual(json.load(response)["idea"]["tempo"], 99)

    def test_other_websites_and_unknown_actions_are_refused(self) -> None:
        body = {"action": "create", "name": "x", "idea": sample()}
        self.assertEqual(self.post(body, {"Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.post({"action": "erase", "name": "x"})[0], 400)
        self.assertFalse((self.root / "Ideas").exists())
