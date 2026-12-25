import json
import shutil
import subprocess
import unittest

from cover.services.gui import STATIC_ROOT
from cover.services.ideas import CHORD


@unittest.skipUnless(shutil.which("osascript"), "needs macOS to run JavaScript")
class ChordLibraryTests(unittest.TestCase):
    """Runs the chord rules in macOS's own JavaScript engine."""

    def evaluate(self, expression: str):
        script = "".join((STATIC_ROOT / name).read_text(encoding="utf-8") + "\n" for name in ("improvise_theory.js", "chord_library.js"))
        script += f"""
        const T = ImproviseTheory, L = ChordLibrary, E = L.pitches([4, 9, 2, 7, 11, 4]);
        const major = tonic => T.keyOf(T.KEYS.major.indexOf(tonic), "major"), minor = tonic => T.keyOf(T.KEYS.minor.indexOf(tonic), "minor");
        const best = (name, tuning = E) => L.shapeText(L.guitarShapes(L.parse(name), tuning)[0].frets);
        const spell = name => L.tones(L.parse(name)).map(L.noteName).join(" ");
        const ideas = (key, previous, next) => L.suggest({{key, previous: previous && L.parse(previous), next: next && L.parse(next)}});
        const group = (groups, title) => (groups.find(item => item.title.startsWith(title)) || {{items: []}}).items.map(item => item.name);
        JSON.stringify({expression});"""
        completed = subprocess.run(["osascript", "-l", "JavaScript", "-"], input=script, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def test_names_are_read_in_the_usual_ways(self) -> None:
        written = ["am7", "Bbmaj9", "F#m7b5", "C/E", "G7alt", "Cø", "E7(b9)", "AmMaj7", "C6/9", "C6/9/E", "D/D", "Gsus", "Caug"]
        self.assertEqual(
            self.evaluate(f"{json.dumps(written)}.map(name => L.name(L.parse(name)))"),
            ["Am7", "B♭maj9", "F♯m7♭5", "C/E", "G7♯5♯9", "Cm7♭5", "E7♭9", "Am(maj7)", "C6/9", "C6/9/E", "D", "Gsus4", "C+"],
        )
        self.assertEqual(self.evaluate('["", "H", "C/", "Cxyz", "C/H", null].map(L.parse)'), [None] * 6)

    def test_every_type_can_be_named_saved_and_played(self) -> None:
        result = self.evaluate("""L.TYPES.flatMap(type => L.notesOf(major("C")).map(root => {
            const chord = {root, suffix: type.suffix, bass: null}, name = L.name(chord), shapes = L.guitarShapes(chord, E), hands = L.pianoHands(chord);
            const wanted = new Set(L.tones(chord).map(tone => tone.pc));
            const heard = shapes.map(shape => shape.frets.map((fret, i) => fret === null ? null : (E[i] + fret) % 12).filter(pc => pc !== null));
            return {name, same: L.name(L.parse(name)) === name, shapes: shapes.length,
              clean: heard.every(notes => notes[0] === root.pc && notes.every(pc => wanted.has(pc))),
              reach: shapes.every(shape => shape.fingers <= 4 && shape.highest - shape.lowest <= 3),
              piano: [...hands.left, ...hands.right].every(note => note >= 48 && note <= 84 && wanted.has(note % 12))};
        }))""")
        self.assertGreater(len(result), 480)
        for item in result:
            with self.subTest(chord=item["name"]):
                self.assertTrue(item["same"] and item["shapes"] and item["clean"] and item["reach"] and item["piano"], item)
                self.assertTrue(CHORD.fullmatch(item["name"] + "/B♭"))

    def test_first_shapes_are_the_ones_guitarists_know(self) -> None:
        known = {"C": "x32010", "G": "320003", "D": "xx0232", "A": "x02220", "E": "022100", "F": "133211", "Am": "x02210",
                 "Em": "022000", "Dm": "xx0231", "B7": "x21202", "G7": "320001", "C/E": "032010", "D/F♯": "200232", "G/B": "x20003"}
        self.assertEqual(self.evaluate(f"{json.dumps(list(known))}.map(name => best(name))"), list(known.values()))
        self.assertEqual(self.evaluate('best("D5", L.pitches([2, 9, 2, 7, 11, 4]))')[:3], "000")

    def test_altered_and_slash_chords_have_the_right_notes(self) -> None:
        self.assertEqual(self.evaluate('["E7♯9", "G7♭9", "C+", "D9", "F♯m7♭5"].map(spell)'),
                         ["E G♯ B D G", "G B D F A♭", "C E G♯", "D F♯ A C E", "F♯ A C E"])
        # A bass note outside the chord is only ever the lowest note.
        notes = self.evaluate('L.guitarShapes(L.parse("F/G"), E).map(shape => shape.frets.map((fret, i) => fret === null ? null : (E[i] + fret) % 12).filter(pc => pc !== null))')
        self.assertTrue(all(item[0] == 7 and item.count(7) == 1 for item in notes))

    def test_chords_move_with_the_key(self) -> None:
        self.assertEqual(
            self.evaluate('["C/E", "A7♯9", "D♭7", "C♯°7", "Fm"].map(name => L.name(L.transpose(L.parse(name), major("C"), major("E♭"))))'),
            ["E♭/G", "C7♯9", "E7", "E°7", "A♭m"],
        )

    def test_suggestions_know_where_the_chord_goes(self) -> None:
        leads = self.evaluate('group(ideas(major("C"), "C", "Dm"), "Leads to")')
        self.assertEqual(leads[:4], ["A7", "C♯°7", "E♭7", "A7♭9"])
        walks = self.evaluate('group(ideas(major("C"), "C", "Am"), "Different bass")')
        self.assertIn("G/B", walks)
        self.assertIn("E7", self.evaluate('group(ideas(minor("A"), "Am", null), "In the key")'))
        self.assertIn("Fm", self.evaluate('group(ideas(major("C"), "C", null), "More color")'))

    def test_the_band_reads_long_chords_and_bass_notes(self) -> None:
        song = self.evaluate("""(() => {
            const items = [["C", 8], ["G/B", 2], ["Am", 4]].map(([name, beats]) => ({chord: L.parse(name), beats}));
            const line = L.timeline(items, major("C"), i => L.pianoHands(items[i].chord).right), music = T.arrange(line.segments, "rock");
            return {parts: line.segments.map(s => [s.name, s.beat, s.beats]), beats: line.beats,
              bass: [...new Set(music.events.filter(e => e.part === "bass" && e.beat >= 8 && e.beat < 9.4).map(e => e.note % 12))],
              ok: music.events.every(e => Number.isFinite(e.note) && Number.isFinite(e.beat) && e.beats > 0)};
        })()""")
        self.assertEqual(song["parts"], [["C", 0, 4], ["C", 4, 4], ["G/B", 8, 2], ["Am", 10, 2], ["Am", 12, 4]])
        self.assertEqual((song["beats"], song["bass"], song["ok"]), (16, [11], True))

    def test_every_style_plays_every_type(self) -> None:
        self.assertEqual(self.evaluate("""Object.keys(T.STYLES).flatMap(style => L.TYPES.filter(type => {
            const items = [{chord: {root: T.parseNote("C"), suffix: type.suffix, bass: null}, beats: 4}, {chord: L.parse("F/G"), beats: 4}];
            const line = L.timeline(items, major("C"), i => L.pianoHands(items[i].chord).right);
            return !T.arrange(line.segments, style, {round: 1}).events.every(e => Number.isFinite(e.note) && e.note > 20 && e.note < 100);
        }).map(type => style + " " + type.suffix))"""), [])
