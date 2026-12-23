import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cover.services.gui import STATIC_FILES, STATIC_ROOT, GuiHandler
from cover.services.sounds import PACKS, SoundError, SoundPack, install_sounds, missing_sounds


@unittest.skipUnless(shutil.which("osascript"), "needs macOS to run JavaScript")
class ImproviseTheoryTests(unittest.TestCase):
    """Runs improvise_theory.js in macOS's own JavaScript engine."""

    def evaluate(self, expression: str):
        script = (STATIC_ROOT / "improvise_theory.js").read_text(encoding="utf-8") + f"""
        const T = ImproviseTheory;
        const chords = (tonic, mode, text, options) => {{
          const key = T.keyOf(T.KEYS[mode].indexOf(tonic), mode);
          const parsed = T.parseProgression(text, key);
          return parsed.error ? [] : T.timeline(parsed.bars, key, options);
        }};
        const names = (chord, notes) => notes.map(note => chord.names[note]).join(" ");
        JSON.stringify({expression});"""
        completed = subprocess.run(
            ["osascript", "-l", "JavaScript", "-"],
            input=script, capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def test_chords_are_spelled_for_the_key(self) -> None:
        self.assertEqual(
            self.evaluate('chords("A♭", "major", "I IV vi V7").map(c => c.name)'),
            ["A♭", "D♭", "Fm", "E♭7"],
        )
        self.assertEqual(
            self.evaluate('chords("E", "minor", "i VI VII V", {sevenths: true}).map(c => c.name)'),
            ["Em7", "Cmaj7", "D7", "B7"],
        )

    def test_scale_follows_the_chord(self) -> None:
        self.assertEqual(
            self.evaluate('chords("A", "minor", "i7 V7 IV7").map(c => names(c, c.scale))'),
            ["A B C D E F G", "A B C D E F G♯", "A B C D E F♯ G"],
        )
        self.assertEqual(
            self.evaluate('chords("A", "major", "I7 IV7").map(c => names(c, c.scale))'),
            ["A B C♯ D E F♯ G", "D E F♯ G A B C"],
        )

    def test_guide_tones_move_to_the_closest_note(self) -> None:
        moves = self.evaluate(
            '(() => { const [a, b] = chords("C", "major", "ii7 V7");'
            ' return T.guideMoves(a, b).map(([x, y]) => [a.names[x], b.names[y]]); })()'
        )
        self.assertCountEqual(moves, [["F", "F"], ["C", "B"]])

    def test_chord_names_become_numbers_and_move_with_the_key(self) -> None:
        text = self.evaluate(
            'T.progressionText(T.parseProgression("Am7 Dm7 | E7 | %", T.keyOf(9, "minor")).bars)'
        )
        self.assertEqual(text, "i7 iv7 | V7 | V7")
        self.assertEqual(
            self.evaluate(f'chords("E", "minor", {json.dumps(text)}).map(c => [c.name, c.beat, c.beats])'),
            [["Em7", 0, 2], ["Am7", 2, 2], ["B7", 4, 4], ["B7", 8, 4]],
        )

    def test_unreadable_progressions_are_reported(self) -> None:
        for text in ("", "I foo", "% I", "I I I I I |"):
            with self.subTest(text=text):
                self.assertTrue(
                    self.evaluate(f'Boolean(T.parseProgression({json.dumps(text)}, T.keyOf(0, "major")).error)')
                )

    def test_every_key_progression_and_style_plays_valid_notes(self) -> None:
        result = self.evaluate("""(() => {
          let played = 0; const wrong = [];
          for (const mode of ["major", "minor"]) for (let tonic = 0; tonic < 12; tonic++)
          for (const [name, text] of T.PROGRESSIONS[mode]) for (const sevenths of [false, true]) {
            const key = T.keyOf(tonic, mode);
            const form = T.timeline(T.parseProgression(text, key).bars, key, {sevenths});
            for (const style of Object.keys(T.STYLES)) {
              const band = T.arrange(form, style, {round: 1}); played++;
              const ok = band.events.every(e => Number.isInteger(e.note) && e.beat >= 0
                && e.beat < band.beats && e.beats > 0
                && (e.part !== "bass" || (e.note >= 26 && e.note <= 56))
                && (e.part !== "chords" || (e.note >= 50 && e.note <= 78)));
              const roots = form.every(c => band.events.some(e => e.part === "bass"
                && Math.abs(e.beat - c.beat) < 1e-6 && e.note % 12 === c.root));
              if (!ok || !roots) wrong.push([mode, tonic, name, style]);
            }
          }
          return {played, wrong};
        })()""")
        self.assertGreater(result["played"], 1000)
        self.assertEqual(result["wrong"], [])

    def test_bass_leads_into_the_next_key(self) -> None:
        last = self.evaluate("""(() => {
          const form = chords("A", "minor", "i VI III VII"), next = chords("D", "minor", "i");
          const last = after => T.arrange(form, "jazz", {after}).events.filter(e => e.part === "bass").at(-1).note;
          return [last(form[0]), last(next[0])];
        })()""")
        for note, root in zip(last, (9, 2), strict=True):
            self.assertIn((note - root) % 12, (1, 2, 10, 11))

    def test_key_changes(self) -> None:
        self.assertEqual(
            self.evaluate('["off", "fourths", "half"].map(c => T.nextKey(9, c))'), [9, 2, 10]
        )
        self.assertTrue(self.evaluate(
            '[0, .3, .6, .999].every(r => { const k = T.nextKey(4, "random", () => r);'
            ' return k !== 4 && k >= 0 && k < 12; })'
        ))

    def test_song_chords_become_bars_and_repeated_parts(self) -> None:
        names = ["Em", "C", "G", "D"] * 2 + ["Am", "C", "B", "B"] + ["Em", "C", "G", "D"]
        analysis = {
            "beat_times": [index * 0.5 for index in range(65)],
            "beat_positions": [index % 4 + 1 for index in range(65)],
            "chords": [
                {"chord": name, "start": index * 2, "end": index * 2 + 2}
                for index, name in enumerate(names)
            ],
        }
        # A change in the middle of a bar gives that bar two chords.
        analysis["chords"][8]["end"] = 17
        analysis["chords"][9]["start"] = 17
        bars, loops = self.evaluate(
            f"(() => {{ const bars = T.songBars({json.dumps(analysis)});"
            " return [T.barsText(bars), T.songLoops(bars)]; })()"
        )
        self.assertTrue(bars.startswith("Em | C | G | D | Em"))
        self.assertIn("Am C | C | B | B", bars)
        self.assertEqual(loops[0], {"from": 0, "bars": 4, "count": 3})
        self.assertEqual(self.evaluate("T.songBars({})"), [])


class SoundInstallTests(unittest.TestCase):
    SOURCE = '"C2": "data:audio/mp3;base64,QUJD",\n"Db2": "data:audio/mp3;base64,REVG"'

    def install(self, root: Path, digest: str) -> list[str]:
        pack = SoundPack("https://example.test/drums.js", digest, (36,))
        with mock.patch.dict(PACKS, {"drums": pack}, clear=True):
            names = install_sounds(root=root, fetch=lambda url, path: path.write_text(self.SOURCE))
            self.assertEqual(missing_sounds(root), [])
            return names

    def test_only_needed_notes_are_kept_and_not_downloaded_twice(self) -> None:
        digest = hashlib.sha256(self.SOURCE.encode()).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(self.install(root, digest), ["drums"])
            self.assertEqual(self.install(root, digest), [])
            self.assertEqual(json.loads((root / "drums.json").read_text())["notes"], {"36": "QUJD"})

    def test_an_unexpected_download_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(SoundError):
                self.install(root, "0" * 64)
            self.assertEqual(list(root.iterdir()), [])


class ImproviseServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), GuiHandler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_page_and_its_files_are_served(self) -> None:
        with urllib.request.urlopen(self.url + "/") as response:
            page = response.read().decode("utf-8")
        for name in ("improvise.css", "improvise_theory.js", "improvise.js"):
            self.assertIn(f"/static/{name}", page)
        for name in STATIC_FILES:
            if not (STATIC_ROOT / name).is_file():
                continue  # sounds are downloaded separately
            with urllib.request.urlopen(f"{self.url}/static/{name}") as response:
                self.assertEqual(response.read(), (STATIC_ROOT / name).read_bytes())

    def test_other_files_are_not_served(self) -> None:
        for name in ("../services/gui.py", "%2e%2e/services/gui.py", "sounds/CREDITS.md", ""):
            with self.subTest(name=name), self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(f"{self.url}/static/{name}")
            self.assertEqual(raised.exception.code, 404)
            raised.exception.close()

    def test_sound_packs_cover_the_range_the_band_uses(self) -> None:
        for name, low, high in (("bass", 28, 55), ("guitar", 52, 78), ("piano", 52, 78)):
            self.assertLessEqual(PACKS[name].notes[0], low + 1)
            self.assertGreaterEqual(PACKS[name].notes[-1], high - 1)


if __name__ == "__main__":
    unittest.main()
