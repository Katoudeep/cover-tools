import json
import random
import subprocess
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest import mock

from cover.services import lyric_timing, lyrics_search
from cover.services.gui import build_command
from cover.services.lyrics import clean_lyrics, format_lrc, load_lyrics, parse_lrc, save_lyrics


class LyricsTextTests(unittest.TestCase):
    def test_downloaded_lrc_details_are_understood(self) -> None:
        lines = parse_lrc("[ar:Someone]\n[offset:500]\n[00:10.00][01:00.50] Hello <00:10.20>you\n[00:20]There\n[00:30.00]\n")
        self.assertEqual(lines, [
            {"time": 9.5, "text": "Hello you"}, {"time": 19.5, "text": "There"},
            {"time": 29.5, "text": ""}, {"time": 60.0, "text": "Hello you"},
        ])

    def test_times_are_rounded_into_the_next_minute(self) -> None:
        self.assertEqual(format_lrc([{"time": 59.996, "text": "x"}]), "[01:00.00]x\n")

    def test_pasted_page_text_is_removed_but_words_stay(self) -> None:
        clean = clean_lyrics(
            "12 Contributors\n[Verse 1: Someone]\nThe bridge is burning\nChorus:\nOh yeah (x2)\n(ooh)\n"
            "You might also like\nPre-Chorus 2\nBreak my heart\nサビ\nIntro to love\n3Embed"
        )
        self.assertEqual(clean["text"].split("\n")[:-1], [
            "The bridge is burning", "Oh yeah", "Oh yeah", "(ooh)", "Break my heart", "Intro to love",
        ])
        self.assertEqual(clean["removed"], 7)
        timed = "[00:01.00]Chorus\n"
        self.assertEqual(clean_lyrics(timed), {"text": timed, "removed": 0})


class LyricsSearchTests(unittest.TestCase):
    RECORDS = [
        {"trackName": "Words", "plainLyrics": "a", "duration": 200},
        {"trackName": "Long", "syncedLyrics": "[00:01.00]a", "duration": 260},
        {"trackName": "Same", "syncedLyrics": "[00:01.00]a", "duration": 201.5},
        {"trackName": "Nothing", "instrumental": True, "duration": 200}, None,
    ]

    def test_timed_lyrics_of_the_same_length_come_first(self) -> None:
        asked = []

        def request(title, artist):
            asked.append((title, artist))
            return json.dumps(self.RECORDS)

        found = lyrics_search.search_lyrics("  My   song ", "", 200.0, request)
        self.assertEqual(asked, [("My song", "")])
        self.assertEqual([item["title"] for item in found], ["Same", "Long", "Words"])
        self.assertTrue(found[0]["same_length"])
        self.assertEqual(found[1]["difference"], 60.0)

    def test_problems_are_explained(self) -> None:
        for title in ("", " ", None, "x" * 201):
            with self.subTest(title=title), self.assertRaises(ValueError):
                lyrics_search.search_lyrics(title, "", None, lambda *_: "[]")
        for code, stdout in ((0, "busy\n429"), (0, "x\n500"), (6, "")):
            answer = subprocess.CompletedProcess([], code, stdout, "")
            with mock.patch.object(lyrics_search.subprocess, "run", return_value=answer), self.assertRaises(lyrics_search.LyricsSearchError):
                lyrics_search.search_lyrics("song", "")


def sung(rng: random.Random, starts: list[float], seconds: float) -> list[float]:
    """The level of a voice that sings for a few seconds from every start."""
    levels = [rng.uniform(0, 0.1) for _ in range(round(seconds / lyric_timing.STEP))]
    for start in starts:
        for index in range(round(start / lyric_timing.STEP), round((start + rng.uniform(1.8, 2.8)) / lyric_timing.STEP)):
            levels[index] = min(1.0, max(0.0, rng.gauss(0.75, 0.1)))
    return levels


class LineUpTests(unittest.TestCase):
    def starts(self, rng: random.Random) -> list[float]:
        time, starts = 12.0, []
        for section in range(5):
            for _ in range(rng.randint(4, 7)):
                starts.append(time + rng.uniform(-0.1, 0.2))
                time += 4.1
            time += rng.choice([0, 4.1, 8.2])
        return starts

    def test_a_longer_or_shorter_intro_is_found(self) -> None:
        for seed, moved in enumerate((0.0, 7.3, -6.0, 31.0)):
            with self.subTest(moved=moved):
                rng = random.Random(seed)
                starts = self.starts(rng)
                levels = sung(rng, [start + moved for start in starts], starts[-1] + moved + 15)
                self.assertAlmostEqual(lyric_timing.find_shift(starts, levels), moved, delta=0.3)

    def test_no_shift_is_claimed_without_evidence(self) -> None:
        rng = random.Random(5)
        starts = self.starts(rng)
        self.assertIsNone(lyric_timing.find_shift(starts, [0.9] * 3000))
        self.assertIsNone(lyric_timing.find_shift(starts, [0.0] * 3000))
        self.assertIsNone(lyric_timing.find_shift(starts, sung(rng, sorted(rng.uniform(5, 150) for _ in range(30)), 170)))
        self.assertIsNone(lyric_timing.find_shift(starts[:3], sung(rng, starts, 170)))

    def test_audio_files_are_used(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / "03_Stems").mkdir()
            rng = random.Random(1)
            starts = self.starts(rng)
            text = format_lrc([{"time": start, "text": "la"} for start in starts])
            self.assertEqual(lyric_timing.line_up(project, text)["reason"], "no-vocals")
            samples = array("h")
            for level in sung(rng, [start + 5 for start in starts], starts[-1] + 15):
                samples.extend(int(level * 9000 * (1 if i % 2 else -1)) for i in range(400))
            with wave.open(str(project / "03_Stems" / "x_(Vocals).wav"), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(8000)
                output.writeframes(samples.tobytes())
            with mock.patch.object(lyric_timing.shutil, "which", return_value=None):
                result = lyric_timing.line_up(project, text)
            self.assertTrue(result["checked"])
            self.assertAlmostEqual(result["shift"], 5, delta=0.3)
            self.assertAlmostEqual(parse_lrc(result["raw_lrc"])[0]["time"], starts[0] + 5, delta=0.35)


class TimeLyricsTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        (self.project / "03_Stems").mkdir()
        (self.project / "03_Stems" / "song_(Vocals).wav").write_bytes(b"audio")
        self.calls: list[list[str]] = []

    def program(self, answers, code=0, before=lambda: None):
        """Stands in for lyric-align. Every answer is a list of start times; None is a line it did not find."""
        answers = iter(answers)

        def run(arguments):
            self.calls.append(arguments)
            before()
            if code:
                return subprocess.CompletedProcess([], code, "", "log\nerror: no segments")
            words = next(Path(item) for item in arguments if item.endswith("lyrics.txt")).read_text(encoding="utf-8").splitlines()
            starts = next(answers)
            Path(arguments[arguments.index("-o") + 1]).write_text(json.dumps([
                {"line": word, "start": start, "end": start, "score": 0.9, "matched": start is not None}
                for word, start in zip(words, starts, strict=True)
            ]), encoding="utf-8")
            if "--dump-segments" in arguments:
                Path(arguments[arguments.index("--dump-segments") + 1]).write_text("[]", encoding="utf-8")
            return subprocess.CompletedProcess([], 0, "", "")
        return run

    def test_missing_and_impossible_times_are_filled_and_marked(self) -> None:
        save_lyrics(self.project, "[Verse]\none\n(two)\n# three\n♪\nfive\nsix", {"practice_offset_seconds": 2, "font_scale": 1.5})
        result = lyric_timing.time_lyrics(self.project, "en", run=self.program([[4.0, None, 8.0, 99.0, 12.0]]))
        saved = load_lyrics(self.project)
        self.assertEqual([line["text"] for line in saved["lines"]], ["one", "(two)", "# three", "♪", "five", "six"])
        self.assertEqual([line["time"] for line in saved["lines"]], [4.0, 6.0, 8.0, 9.33, 10.67, 12.0])
        self.assertEqual(saved["settings"], {"practice_offset_seconds": 0, "font_scale": 1.5, "unsure": [6.0, 9.33, 10.67]})
        self.assertEqual(result, {"lines": 6, "unsure": 3})

    def test_long_notes_are_heard_the_second_time_and_remembered(self) -> None:
        save_lyrics(self.project, "one\ntwo\nthree")
        lyric_timing.time_lyrics(self.project, "en", run=self.program([[1.0, None, None], [1.0, 2.0, 3.0]]))
        self.assertIn("--no-vad", self.calls[1])
        self.assertEqual([line["time"] for line in load_lyrics(self.project)["lines"]], [1.0, 2.0, 3.0])
        lyric_timing.time_lyrics(self.project, "en", run=self.program([[1.0, 2.0, 4.0]]))
        self.assertIn("--segments", self.calls[2])
        lyric_timing.time_lyrics(self.project, "es", run=self.program([[1.0, 2.0, 4.0]]))
        self.assertNotIn("--segments", self.calls[3])

    def test_failures_leave_the_lyrics_alone(self) -> None:
        with self.assertRaisesRegex(lyric_timing.LyricTimingError, "Paste the words"):
            lyric_timing.time_lyrics(self.project, "en", run=self.program([]))
        save_lyrics(self.project, "one\ntwo")
        with self.assertRaisesRegex(lyric_timing.LyricTimingError, "^no segments$"):
            lyric_timing.time_lyrics(self.project, "en", run=self.program([], code=1))
        with self.assertRaisesRegex(lyric_timing.LyricTimingError, "not recognized"):
            lyric_timing.time_lyrics(self.project, "en", run=self.program([[None, None]] * 2))
        self.assertEqual(load_lyrics(self.project)["raw_lrc"], "one\ntwo\n")
        (self.project / ".coverforge-cache" / lyric_timing.CACHE_FILE).unlink()
        with self.assertRaisesRegex(lyric_timing.LyricTimingError, "changed in the meantime"):
            lyric_timing.time_lyrics(self.project, "en", run=self.program(
                [[1.0, 2.0]], before=lambda: save_lyrics(self.project, "new words")))
        self.assertEqual(load_lyrics(self.project)["raw_lrc"], "new words\n")

    def test_the_lead_voice_is_chosen(self) -> None:
        stems = self.project / "03_Stems"
        for name in ("a_(Backing Vocals).wav", "a_(No Vocals).wav", "a_(Instrumental Vocals).wav", "z_(Lead Vocals).wav"):
            (stems / name).touch()
        self.assertEqual(lyric_timing.find_vocal_stem(self.project).name, "z_(Lead Vocals).wav")

    def test_gaps_at_the_ends_stay_in_the_song(self) -> None:
        self.assertEqual(lyric_timing.fill_gaps([None, None, 3.0, None]), [1.0, 2.0, 3.0, 6.0])
        self.assertEqual(lyric_timing.fill_gaps([None, 30.0]), [27.0, 30.0])

    def test_the_page_can_only_start_known_options(self) -> None:
        with mock.patch("cover.services.gui.get_workspace_paths", return_value={"active": self.project.parent}):
            name = self.project.name
            command, _ = build_command("lyrics", {"name": name, "language": "es", "model": "small"})
            self.assertEqual(command[3:], ["lyrics", "--name", name, "--language", "es", "--model", "small"])
            for wrong in ({"language": "--help"}, {"language": "en", "model": "/x"}, {"language": "en", "name": "../x"}):
                with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                    build_command("lyrics", {"name": name, **wrong})
