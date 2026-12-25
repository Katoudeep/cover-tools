# Local GUI

Start the private Cover Tools control panel with:

```bash
cover gui
```

It opens `http://127.0.0.1:8765` in the default browser. The server binds only to the local machine and stops when the terminal process is stopped with Control-C.

Options:

```bash
cover gui --port 9000
cover gui --no-browser
```

The GUI provides:

- Three areas at the top: **Songs**, **Improvise**, and **Write**. The song selector and
  the song pages (Overview, Prepare, Review, Live, Export) show only in Songs.
  Diagnostics opens with the icon at the top right
- A persistent current-project selector and at-a-glance readiness overview
- New project creation from a YouTube URL
- UVR stem preparation
- Drum-to-MIDI transcription from a project or existing stem. Leave BPM empty to
  use the analyzed tempo; the job log shows the tempo to set in Logic
- Project ZIP/archive creation
- Environment diagnostics
- Background execution with live command output
- Source-song playback directly from the project
- Synchronized stem playback with per-stem mute, solo, and volume controls
- Drum MIDI preview through a built-in local synthesized drum kit
- Clear background-job summaries with optional technical details
- Local ML beat/downbeat tracking, BPM and meter estimation, and musical-key estimation
- Study playback with synchronized speed, metronome, count-in, tap tempo, and A/B loops

For ML beat/downbeat tracking, install the isolated worker once:

```bash
uv tool install beat-this --python 3.12 --with soundfile
```

The `small0` model checkpoint downloads automatically the first time song
analysis runs. `cover doctor` reports whether the worker is available.

## Manage songs

**Manage songs** on Overview lists every song with the space it uses. Songs made
with an older version are marked in amber.

**Reload** keeps the song's name and folder. Choose one:

- **Update the analysis:** repeats volume, beat, key, chords, and the drum MIDI if
  there is one. Audio and stems stay, so there is no UVR work. This is the right
  choice for most songs made with an older version. Your beat and chord corrections
  stay. The old drum MIDI goes to the Trash.
- **Download again and replace the files:** downloads the audio, then replaces the
  stems, drum MIDI, analysis, corrections, settings, and export packages. Separate
  the stems again afterwards. The YouTube link comes from the project README, and
  can be changed.

Your own files stay unless you select **Also replace my own files**: short edit, DAW
projects, lyrics, video, final files, and anything else CoverForge did not make. An
export package with a Logic project inside also stays. Old files go to the Trash
only after the download has finished.

**Remove** takes away the whole song, including your own files, the second copy in
`SourceAudio/YouTube_Rips`, and the Logic shortcut. Choose the Trash, which frees the
space when you empty it, or permanent deletion. ZIP archives stay.

## Listening workspace

Choose a project in the top bar and open **Review**. The selected project is
remembered when the page is refreshed.

- **Downloaded song** plays the source file from `01_Source_Audio`.
- **Stem mixer** loads audio files from `03_Stems`. Play, pause, stop, and seek are shared across all stems; each stem can be muted, soloed, or adjusted independently.
- **MIDI drum preview** follows the same playhead and renders `.mid` drum-channel notes using built-in kick, snare, hi-hat, tom, and cymbal voices. Each instrument group can be enabled or disabled.

## Improvise

**Improvise** plays a generated band (drums, bass, and chords) in any key while
the guitar, bass, or piano shows what to play. It needs no song project and no
FFmpeg. Run `cover sounds` once, or click **Download sounds** on the page, to get
the recorded instruments (about 8 MB). Without them it plays simple generated
sounds. After that it needs no internet.

- **Key, Mode, Progression:** nine major and seven minor progressions, or **Your
  own**. Type chord numbers (`i VI III VII`) or names (`Am F C G`). Names are
  stored as numbers, so the progression moves when you change the key.
- **Several chords in a bar:** divide the bars with `|`, as in
  `ii7 V7 | Imaj7 | %`. `%` repeats the previous bar. In a minor key, `III`, `VI`,
  and `VII` already mean the flat ones.
- **From my songs:** choose an analyzed song. Its key and tempo are set, and you
  pick a repeated part or a range of bars. Change the key to practice it elsewhere.
  Chords you fixed in the chord editor are included. **Edit chords** changes only
  this exercise; use **Fix chords** in Review to correct the song itself.
- **Change key:** move up a fourth, up a half step, or to any key, every one, two,
  or four rounds. The coming key appears under **Next**. Stop returns to your key.
- **Style:** Rock, Driving rock, Blues shuffle, Slow blues 12/8, Funk, Soul,
  Ballad, Bossa nova, or Jazz swing, all counted in four.
  Choosing a style also sets a typical tempo.
- **Add 7ths** turns plain chords into the seventh chords that fit the key.
- **Show** decides what the instrument displays:
  - *Scale and chord*: every note that fits, with the current chord in amber.
  - *Chord tones*: only the notes of the current chord.
  - *Guide tones*: the third and seventh in amber, and dashed markers where they
    move in the next chord. A white ring means the note stays the same.
- **Show intervals** labels notes by their place in the chord (R, 3, 5, ♭7)
  instead of by name.
- **Scale:** *Follow the chords* changes notes when the harmony does. E7 in A
  minor turns G into G♯, and each chord of a blues gets its own scale. The other
  choices keep one fixed scale.
- **Mixer:** mute the part you are playing yourself. The click starts muted; the
  count-in is always heard.
- **Space** starts and stops the band.
- Click a bar to preview its chord, or to jump there while playing.

Settings are remembered in the browser. Leaving the page stops the band.

## Write

**Write** helps with new music. It needs no song project, no FFmpeg, and no internet.
It uses the same recorded instruments as Improvise.

- **Start:** choose the key, then click a suggestion, **+ First chord**, or
  **Add a progression…**. A new idea is saved by itself after its first chord.
- **Change a chord:** click it, then choose a suggestion, change its root, type, bass
  note, or length, or type a name such as `F#m7b5`, `C/E`, or `E7#9`.
- **Suggestions** depend on the chords before and after:
  - *In the key*: chords made from the notes of the key. A minor key also offers the
    major dominant.
  - *Leads to…*: secondary dominants, diminished, augmented, and altered chords that
    pull into the next chord.
  - *Different bass note*: slash chords that make the bass walk or stay.
  - *More color*: chords borrowed from other keys, and richer versions.
- **Chord library:** 43 types in five groups, and the chosen chord over each of the
  11 other bass notes. Click one to hear it. Search for `minor`, `sus`, or `altered`.
- **Guitar** shows one playable shape; the arrows show others. **All notes** shows the
  whole neck. **Bass** shows every note of the chord, with a ring around the bass note.
  **Piano** shows both hands, and *Smoothest* keeps the right hand close to the chord
  before.
- **Tunings** are the same as in Improvise, including your own. Shapes follow them.
- **Move chords:** when it is on, a new key moves every chord with it. Turn it off when
  you only chose the wrong key. A new mode never changes the chords.
- **Sections:** verse, chorus, and so on. Play one section or the whole idea.
- **Band:** *Held chords, no drums* for writing, or any Improvise style.
- **Undo** (Command-Z) goes back up to 100 steps while the idea is open.
- **Create Logic file** writes a MIDI file with separate chord, bass, and drum tracks,
  the tempo, the key, and the chord names as markers. Muted parts are included. You can
  save the Logic project in the same folder; a new MIDI file does not replace it.
- **Remove** moves the whole idea folder to the Trash, including a Logic project in it.

Everything is in 4/4. When the last chord ends inside a bar, it is held to fill it.
If the same idea is changed in two windows, the second version is saved as a copy.

## Check the beat

New downloads are analyzed automatically. **Prepare > Check the beat** shows the
result and says when it needs your attention. Check it before separating stems;
stems are not needed. **Fix beat** in Review opens the same editor.

Press **Play**: the high click should fall on beat 1. Then, if needed:

- **This is beat 1** (key `1`): renumbers the beat nearest to the playhead.
- **Move beat 1 here:** moves the whole grid to the playhead. **− 10 ms** and
  **+ 10 ms** fine-tune it.
- **÷ 2 / × 2:** for a tempo detected twice as fast or slow.
- **Tap along** (key `T`): play and tap every beat, starting on beat 1.
- **Match a beat here:** if the click drifts later in the song, stop exactly on a
  beat there and press this. The tempo is adjusted between that point and beat 1.
- **One steady tempo** suits most productions. **Follow the recording** uses the
  detected beats, for performances that speed up or slow down.

Space plays, and the arrow keys jump between beats. **Save beat** updates the
metronome, bar counter, Improvise, drum MIDI tempo, and Live click. Drum MIDI and
Live packages that already exist must be created again. **Use detected beat**
undoes the correction.

### Hi-hat count-ins

For an intro that does not follow the song's tempo, or a break where the band
stops, the hi-hat can count you in.

1. Go to the beat where you come in and press **Count into this beat** (key `C`).
   The arrow keys jump from beat to beat. If no beat falls there, correct the beat
   first.
2. The numbered buttons are the beats before it. Turn single beats on or off, or
   choose 2 bars. The time button plays from just before the count-in.
3. **No click before the first one** keeps the metronome quiet during the intro.
4. Add more count-ins where you need them, up to 20, then press **Save beat**.

The hits use the tempo after the count-in, not that of the intro, and the normal
click pauses while they play.

- **Review** plays them with the metronome on or off, at the **Click level**, and
  shows how many beats are left. **Hi-hat count-ins** turns them off.
- **Live** shows the same number on the lyrics display while it receives Logic
  timecode. The sound is in `02_click.wav` of the Live package, so create the
  package again after changing a count-in. The Live page says when it is out of date.


## Fix chords and key

**Fix chords** in Review, or **Edit chords** on Overview, opens the chord editor.
Every bar of the song is shown. Amber chords are the ones the detection was unsure
about, so check those first. Green chords were set by you.

1. Select a bar. Shift-click extends the selection; **Select by** switches to half
   bars or single beats.
2. Press **Play**, with **Loop selection** if needed. **Hear chord** (key `H`)
   plays the written chord so that you can compare.
3. Click a chord of the key, or type another one. Accepted: `Em`, `E5`, `E7`,
   `Emaj7`, `Em7`, `Esus2`, `Esus4`, `E6`, `Em6`, `Edim`, `Eaug`.

- **Change every … in the song** replaces the same chord everywhere.
- **Copy** and **Paste** repeat a corrected verse or chorus.
- **Key** sets the key for Review and Improvise.
- **Use detected here** and **Use all detected** undo your corrections.

Arrow keys move between bars, Space plays, and Cmd/Ctrl+Z undoes. Corrections stay
when you analyze the song again. Fix the beat first: chords are placed on beats.

## Song analysis and Study mode

Select a project and use **Analyze song** on Overview. CoverForge prefers the
full mix, falls back to the drum stem when the mix is unclear, and runs the local Beat This `small0` transformer to produce
individual beat and downbeat timestamps. It falls back to a
simpler built-in tracker when the model is unavailable. Musical key is estimated
from the whole song and its chords. If the recording is not tuned to A = 440 Hz,
Overview shows by how much. Results are written to
`04_DAW_Project/song.analysis.json`.

Review includes a Study section:

- Slow every stem together from 50% to 125% speed.
- Shift every audio stem from -12 to +12 semitones without changing playback
  duration. CoverForge prepares and reuses local FFmpeg-rendered study copies;
  the original stems and drum MIDI are unchanged.
- Keep **Preserve pitch** enabled for clean slow practice, or disable it for the
  tape-style effect where speed adds an additional pitch change.
- Use **Follow track** to click on the ML beat map, including tempo drift and
  detected downbeat accents, or **Fixed tempo** for strict BPM practice.
- Choose the detected **Meter** (such as 4/4 or 3/4) or correct it manually.
  Meter controls bar accents and the number of clicks in each count-in bar.
- Set **Count-in** to one or two bars. The tracks and MIDI wait until the final
  click, and the count follows both the current BPM and Study speed.
- Mix the dedicated click-level fader against the stems. The master fader also
  controls the metronome, MIDI preview, and audio stems together.
- Keep **Match volume** on to hear every song equally loud. It turns louder songs
  down to -18 LUFS during playback and shows by how much. No file is changed and
  the balance between stems stays the same. A song that is already quieter plays
  as it is. The metronome is not affected, so set **Click level** again if needed.
- Edit the fixed tempo or use **Tap tempo** when needed.
- Set loop A and B at the current playhead to repeat a difficult section.

### Improvisation map

After song analysis, Review shows an **Improvisation map** based on the
estimated key. Choose guitar, bass, or piano and switch between major, natural
minor, pentatonic, blues, Dorian, and Mixolydian patterns. Guitar and bass can
show the complete 0–12 fret neck or a smaller practice area. Guitar tuning
presets include Standard, Drop D, E-flat and D Standard, DADGAD, Open G, and
Open D. Bass includes Standard, Drop D, E-flat Standard, D Standard, Drop C,
Drop B, and five-string tuning. Choose Custom to enter any tuning from the
lowest string to the highest. The key root is red and other scale tones are white.

The map remains visible during playback and follows the analyzed timeline with
a live bar-and-beat indicator. Analysis also estimates a beat-aligned chord
timeline from the **Other** and **Bass** stems when available, or from the source mix as a
fallback, so analyze again after separating stems. Review shows the current chord on the left of the lyrics and the next chord on the right while playing; current chord
tones turn amber and the chord root is ringed on the fretboard or keyboard.
Uncheck **Highlight live chord tones** to retain the chord display without
changing the key/scale map. This preference is saved separately per project.
Hover over the current chord to see its confidence estimate.

The root, pattern, instrument, tuning, and neck area are saved in the project
session. A new key replaces the saved root. Chord recognition targets major and minor triads. Seventh,
suspended, slash, and extended chords may therefore appear as their nearest
major or minor triad; correct them in the chord editor. Run **Analyze song** again for
projects analyzed by an older version.

### Keyboard shortcuts

These keys work while no text field or menu is focused, so a MIDI controller such
as the MPK mini (see the `mpk-workstation` project) can drive the player.

| Key | Action |
| --- | --- |
| K | Play or pause on Review; start or stop the band on Improvise and Write |
| S | Stop and return to the start |
| J / L | Back / forward 5 seconds |
| A / B / X | Set loop A / set loop B / clear the loop |
| M | Metronome on or off |
| , / . | Slower / faster by 5% |
| R / V | Go to Review / Live |

Study controls affect preview playback only. They never modify the source or
stem files.

Audio and MIDI are served only from the selected project through the local `127.0.0.1` server. The GUI does not upload these files.

Archive deletion remains disabled unless its checkbox is explicitly selected and the browser confirmation is accepted.

## Audio preparation

Prepare includes two non-destructive pipeline actions:

- **Analyze source** measures technical format, loudness, true peak, clipping
  risk, and leading/trailing silence. Detected silence is reported, never
  removed automatically.
- **Validate stems** checks sample rates, durations, clipping risk, and whether
  the files are suitable for a common synchronized export timeline.

Export includes a **Cover Recording package** profile. The recommended setting
creates 48 kHz, 24-bit PCM WAV stems for Logic Pro, plus a reference mix and an
optional instrumental mix. It preserves source dynamics, applies no
limiting, pads every track to a common end, and writes a
versioned manifest with fingerprints and alignment QA. Original files are never
overwritten. Finished packages are stored in `06_Exports/Recording` and can be
regenerated without downloading or separating the song again.

The Export status card includes **Open in Finder** and **Copy path**. Each
successful package also updates `~/Music/CoverProjects/ReadyForLogic/<song>` as
a lightweight shortcut to the latest package, making it easy to switch songs
from Logic or Finder without flattening or duplicating the project files.

The **Live Performance package** creates three sample-aligned 24-bit WAV files:

- `01_PA_backing.wav`, with the selected backing stems and no click.
- `02_click.wav`, with accented downbeats, the selected count-in, and your hi-hat
  count-ins.
- `03_monitor_reference.wav`, combining the backing and a quieter click for
  rehearsal or monitor-reference use.

**Match volume with my other songs**, in both packages, gives each song one fixed
gain so a set plays at an even level. It is off by default and never compresses or
limits.

Confirm the detected BPM and meter before exporting. The current live profile
uses a constant tempo; validated tempo maps, and variable-tempo
click generation belong to the musical-intelligence phase.

## Live lyrics and Logic synchronization diagnostic

### Lyrics

Choose one of three ways in **Live**:

- **Find lyrics** searches LRCLIB by title and artist. Timed results come first, with the
  closest length to your recording on top. After **Use**, all lines are moved together
  if your recording starts earlier or later, when the Vocals stem shows this clearly.
- **Times from the vocals** is for words that have no times. Paste them, choose the
  language, and start. It needs a Vocals stem and
  [lyric-align](../README.md#find-and-time-lyrics), and can take several minutes. After
  you correct the words, a second run on the same song is quick.
- **Tap the times** plays the song while you press Space when each line starts. Click a
  line to correct only that one: the song goes back a little, and you tap again.
  **−0.1 s** and **+0.1 s** move the line you tapped or clicked.

| Key in Tap the times | Does |
| --- | --- |
| Space | play; while playing, set the time of the marked line |
| Backspace | back one line |
| K | play or pause |

**To check** marks lines whose time is a guess, because the vocals gave no clear answer.
Tap them again, or choose **This time is right**. Also check repeated choruses.

Pasted text is cleaned: labels such as `[Chorus]` and text from the web page are removed,
and `(x2)` becomes two lines. Changes are saved when you leave the text box. **Undo** goes
back to earlier versions until you change the song or reload the page. New times set the
timing offset to 0.

The words and times are in `05_Performance/lyrics.lrc`, and the settings in
`05_Performance/performance.json`. The audio and Logic projects are not changed.

### Lyrics while you play

Review mode includes a compact **Practice lyrics** monitor using the same saved
LRC file. It follows the stem mixer's playhead, so pause, seek, loop, count-in,
and study-speed playback do not require Logic or MTC. The monitor can also be
opened fullscreen. Lyrics must have line timestamps to advance automatically.

Use **Lyrics timing offset** when the prepared or Logic timeline starts earlier
or later than the source used to timestamp the LRC. Positive values delay every
line; negative values show every line earlier. Live provides ±0.1 and ±1 second
controls, and Review provides quick **Earlier**/**Later** adjustments while
practicing. The offset is saved per project and applied at playback time, while
the original LRC timestamps remain unchanged.

The workspace also contains a read-only Logic MTC diagnostic. In macOS Audio
MIDI Setup, enable an IAC bus named `CoverForge Sync`, configure Logic Pro to
transmit MTC to it, then click **Connect MIDI** and select that input. The clock
reports the received frame rate and changes to **MTC stopped or lost** when
quarter-frame messages stop. If Logic uses a non-zero SMPTE project start, put
its playhead at the song start and choose **Use current as song start** before
saving. The lyric preview subtracts that saved offset from received timecode.
This browser diagnostic is a feasibility step, not yet the final native stage
sync service; test play, stop, and playhead relocation before relying on it
live.
