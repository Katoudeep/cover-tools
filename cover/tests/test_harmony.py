import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cover.services import gui, song_analysis
from cover.services.chord_correction import apply_correction, load_correction, validate_correction
from cover.services.gui import STATIC_ROOT, project_chords
from cover.services.harmony import NOTE_NAMES, SAMPLE_RATE, analyze_harmony, analyze_spectrum
from cover.services.song_analysis import analysis_path, analyze_project, load_analysis

BEAT = 0.5


def play(notes, cents=0, bass=None, only_bass=False):
    """One list of MIDI notes per beat, with the overtones of a real string."""
    samples = []
    for index, chord in enumerate(notes):
        low = [bass[index]] if bass else []
        tones = [(note, 0.1) for note in ([] if only_bass else chord)] + [(note, 0.2) for note in low]
        count = int(BEAT * SAMPLE_RATE)
        block = [0.0] * count
        for note, level in tones:
            frequency = 440 * 2 ** ((note - 69 + cents / 100) / 12)
            for overtone, share in ((1, 1.0), (2, 0.5), (3, 0.3)):
                step = 2 * math.pi * frequency * overtone / SAMPLE_RATE
                for position in range(count):
                    block[position] += level * share * math.sin(step * position)
        samples.extend(block)
    return samples


def triad(root, minor=False):
    return [48 + root, 48 + root + (3 if minor else 4), 55 + root]


def listen(samples, positions=True, bass=None):
    beats = [index * BEAT for index in range(round(len(samples) / SAMPLE_RATE / BEAT))]
    return analyze_harmony(
        analyze_spectrum(samples), beats, len(samples) / SAMPLE_RATE,
        [index % 4 + 1 for index in range(len(beats))] if positions else None,
        analyze_spectrum(bass) if bass else None,
    )


POP = [triad(0)] * 4 + [triad(7)] * 4 + [triad(9, True)] * 4 + [triad(5)] * 4


class HarmonyTests(unittest.TestCase):
    def names(self, harmony):
        return [chord["chord"] for chord in harmony.chords]

    def test_chords_key_and_change_times(self) -> None:
        harmony = listen(play(POP + POP[:4]))
        self.assertEqual(self.names(harmony), ["C", "G", "Am", "F", "C"])
        self.assertEqual(harmony.key, "C major")
        self.assertEqual([chord["start"] for chord in harmony.chords], [0, 2, 4, 6, 8])
        self.assertEqual(harmony.tuning_cents, 0)

    def test_recording_off_pitch_is_measured_and_corrected(self) -> None:
        for cents in (-40, 30):
            with self.subTest(cents=cents):
                harmony = listen(play(POP, cents))
                self.assertAlmostEqual(harmony.tuning_cents, cents, delta=3)
                self.assertEqual(self.names(harmony), ["C", "G", "Am", "F"])

    def test_key_uses_the_whole_song(self) -> None:
        opening = [triad(9)] * 4 + [triad(2)] * 4 + [triad(4)] * 4
        self.assertEqual(listen(play(opening + POP * 4 + POP[:4])).key, "C major")

    def test_a_melody_note_does_not_become_a_chord(self) -> None:
        notes = [chord + [73 if index == 5 else 72] for index, chord in enumerate([triad(9, True)] * 8)]
        self.assertEqual(self.names(listen(play(notes))), ["Am"])

    def test_bass_stem_decides_an_unclear_chord(self) -> None:
        # C and E alone fit both C and Am; the bass says which.
        notes, low = [[60, 64]] * 8, [33] * 8
        harmony = listen(play(notes), bass=play(notes, bass=low, only_bass=True))
        self.assertEqual(self.names(harmony), ["Am"])

    def test_silence_and_missing_beats_are_safe(self) -> None:
        self.assertEqual(listen([0.0] * SAMPLE_RATE * 3).key, "Unknown")
        self.assertEqual(analyze_harmony(analyze_spectrum(play(POP)), [], 8.0).chords, [])

    def test_project_uses_the_stems_and_the_corrected_beat(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            for name in ("01_Source_Audio/song.wav", "03_Stems/song_(Other).wav", "03_Stems/song_(Bass).wav"):
                (project / name).parent.mkdir(exist_ok=True)
                (project / name).touch()
            (project / "04_DAW_Project").mkdir()
            (project / "04_DAW_Project" / "beat.correction.json").write_text(json.dumps(
                {"mode": "steady", "bpm": 60, "meter": "4/4", "first_beat": 0, "duration": 8}))
            opened = []

            def decode(path, _):
                opened.append(path.stem)
                return play(POP)

            beats = [index * BEAT for index in range(16)]
            with mock.patch.object(song_analysis, "decode_audio", side_effect=decode), \
                 mock.patch.object(song_analysis, "track_beats_with_model", return_value=(beats, beats[::4], [])):
                result = analyze_project(project)
            self.assertEqual(sorted(opened), ["song", "song_(Bass)", "song_(Other)"])
            self.assertEqual([chord["chord"] for chord in result["chords"]], ["C", "G", "Am", "F"])
            self.assertEqual(result["bpm"], 60)
            self.assertEqual(json.loads(analysis_path(project).read_text())["bpm"], 120)


class ChordCorrectionTests(unittest.TestCase):
    ANALYSIS = {
        "key": "E minor", "beat_times": [0, 1, 2, 3, 4, 5, 6, 7],
        "chords": [{"start": 0, "end": 4, "chord": "Em", "confidence": 0.9},
                   {"start": 4, "end": 8, "chord": "C", "confidence": 0.4}],
    }

    def test_edits_replace_only_their_part(self) -> None:
        result = apply_correction(self.ANALYSIS, {
            "key": "G major", "edits": [{"start": 2, "end": 5, "chord": "D7"}, {"start": 7, "end": 8, "chord": "G"}]})
        self.assertEqual(
            [(chord["start"], chord["end"], chord["chord"]) for chord in result["chords"]],
            [(0, 2, "Em"), (2, 5, "D7"), (5, 7, "C"), (7, 8, "G")])
        self.assertEqual((result["key"], result["detected_key"]), ("G major", "E minor"))
        self.assertEqual(result["detected_chords"], self.ANALYSIS["chords"])
        self.assertNotIn("detected_chords", self.ANALYSIS)

    def test_chords_follow_a_small_move_of_the_beat(self) -> None:
        analysis = {**self.ANALYSIS, "beat_corrected": True, "beat_times": [beat + 0.05 for beat in range(8)]}
        self.assertEqual([chord["start"] for chord in apply_correction(analysis, None)["chords"]], [0.05, 4.05])

    def test_unusable_corrections_are_refused(self) -> None:
        for payload in (
            None, {"edits": "x"}, {"key": "H minor", "edits": []},
            {"edits": [{"start": 0, "end": 1, "chord": "<b>"}]},
            {"edits": [{"start": 0, "end": 1, "chord": None}]},
            {"edits": [{"start": 2, "end": 1, "chord": "C"}]},
            {"edits": [{"start": 0, "end": float("nan"), "chord": "C"}]},
            {"edits": [{"start": 0, "end": 2, "chord": "C"}, {"start": 1, "end": 3, "chord": "D"}]},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate_correction(payload)

    def test_saved_chords_survive_and_can_be_removed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            analysis_path(project).parent.mkdir()
            analysis_path(project).write_text(json.dumps(self.ANALYSIS))
            with mock.patch.object(gui, "_project_folder", return_value=project):
                project_chords("song", {"key": None, "edits": [{"start": 0, "end": 4, "chord": "E5"}]})
                self.assertEqual(load_analysis(project)["chords"][0]["chord"], "E5")
                self.assertEqual(json.loads(analysis_path(project).read_text()), self.ANALYSIS)
                project_chords("song", {"key": None, "edits": []})
            self.assertIsNone(load_correction(project))


@unittest.skipUnless(shutil.which("osascript"), "needs macOS to run JavaScript")
class ChordEditorMathTests(unittest.TestCase):
    def evaluate(self, expression, file="chords.js", before="const ChordEditor="):
        source = (STATIC_ROOT / file).read_text(encoding="utf-8").split(before)[0]
        completed = subprocess.run(["osascript", "-l", "JavaScript", "-"], capture_output=True, text=True,
                                   check=False, input=f"{source}\nJSON.stringify({expression})")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def test_typed_chords_get_one_spelling(self) -> None:
        typed = ["em", "F#m7", "bbmaj7", "C-", "Gsus", "E5", "Bdim", "H", "C/E", "Cfoo"]
        self.assertEqual(self.evaluate(f"{json.dumps(typed)}.map(chordName)"),
                         ["Em", "F♯m7", "B♭maj7", "Cm", "Gsus4", "E5", "B°", None, None, None])

    def test_beats_become_bars_and_edits(self) -> None:
        self.assertEqual(self.evaluate("chordBars([3,4,1,2,3,4,1])"), [[0, 1], [2, 3, 4, 5], [6]])
        self.assertEqual(
            self.evaluate("chordEdits(['C','C',null,'C','D'],[0,1,2,3,4],5)"),
            [{"start": 0, "end": 2, "chord": "C"}, {"start": 3, "end": 4, "chord": "C"},
             {"start": 4, "end": 5, "chord": "D"}])
        chords = "[{start:0,end:2,chord:'C'},{start:2,end:3,chord:'D'}]"
        self.assertEqual(self.evaluate(f"chordsPerBeat({chords},[0,1,2,3],4).map(c=>c&&c.chord)"),
                         ["C", "C", "D", None])

    def test_improvise_gives_power_chords_the_third_of_the_key(self) -> None:
        analysis = json.dumps({
            "key": "E minor", "beat_times": list(range(17)), "beat_positions": [i % 4 + 1 for i in range(17)],
            "chords": [{"start": i * 4, "end": i * 4 + 4, "chord": name} for i, name in enumerate(["E5", "C5", "G5", "D7"])]})
        self.assertEqual(
            self.evaluate(f"ImproviseTheory.songBars({analysis}).map(bar=>bar.chords.join())",
                          "improvise_theory.js", "\0"), ["Em", "C", "G", "D7"])


class NamesTests(unittest.TestCase):
    def test_every_detected_name_can_be_saved(self) -> None:
        for name in NOTE_NAMES:
            for suffix in ("", "m"):
                validate_correction({"key": f"{name} minor", "edits": [{"start": 0, "end": 1, "chord": name + suffix}]})


if __name__ == "__main__":
    unittest.main()
