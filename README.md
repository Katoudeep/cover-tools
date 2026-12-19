# CoverForge

A private, local-first workspace for downloading reference songs, separating
stems, generating drum MIDI, and studying cover arrangements. It includes both
the `cover` command-line tools and a browser-based production GUI.

Author: Jaime Castellanos

---

# Local GUI

## Open From the Dock

Click **CoverForge** in the Dock or open `~/Applications/CoverForge.app` in
Finder. The launcher reuses CoverForge when it is already running, or starts
the local server and waits for it to respond. It opens the dashboard in Chrome
when available, with the default browser as a fallback.

The launcher is built by `scripts/install-launchers.sh` in the sibling
[MPK Workstation repository](https://github.com/Katoudeep/mpk-workstation).
It expects CoverForge at `~/Developer/cover-tools` and an installed
`.venv/bin/cover` there. If the launcher does not open a window, try the
[local dashboard](http://127.0.0.1:8765/) directly. If it does not load,
check `~/Library/Logs/CoverForge.log`.

## Start From Terminal

Start CoverForge from any terminal location:

```bash
/Users/jaime/Developer/cover-tools/.venv/bin/cover gui
```

Then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The server only binds
to the local computer; project audio is not uploaded by the GUI.

Use `--no-browser` when you do not want CoverForge to open a browser window:

```bash
/Users/jaime/Developer/cover-tools/.venv/bin/cover gui --no-browser
```

The GUI provides:

- YouTube project creation and local source-audio download.
- UVR stem preparation and drum-to-MIDI generation.
- Source, stem, and synthesized drum-MIDI preview.
- Per-stem volume, mute, and solo controls with a shared master fader.
- Local BPM, meter, beat/downbeat, and musical-key analysis.
- Smart or fixed metronome timing, one- or two-bar count-in, and tap tempo.
- Synchronized study speed, native ±12-semitone pitch shifting, pitch
  preservation, and A/B loops.
- Key-aware guitar, bass, and piano scale maps with a live bar/beat indicator
  for improvisation practice.
- Per-project mixer and Study settings that return when a project is reopened.
- Background job output, diagnostics, and safe project archiving.
- Non-destructive technical source analysis, stem timeline validation, and
  Logic-ready Recording and Live Performance packages.
- Local LRC lyrics editing, fullscreen line preview, and a read-only Logic MTC
  synchronization diagnostic through a macOS IAC MIDI bus.

## Audio preparation pipeline

CoverForge can prepare reusable recording assets without changing downloaded
audio or UVR stems. The initial profile uses FFmpeg/FFprobe already installed
with the application; no additional Python audio framework is required.

```bash
cover analyze -n tank
cover validate -n tank
cover prepare -n tank --profile recording
cover prepare -n tank --profile live --bpm 120 --meter 4/4 --count-in 2
```

`analyze` measures format, duration, sample rate, channels, bit depth, LUFS,
loudness range, true peak, clipping risk, and leading/trailing technical
silence. Silence is reported only and is not automatically removed. Results
are cached using the source SHA-256, settings, and analyzer version.

`validate` analyzes every separated stem, reports format and duration
differences, and preserves their common timeline. It never trims stems to their
first audible event.

The default Recording profile writes synchronized 48 kHz, 24-bit PCM WAV stems,
a reference mix, and an optional instrumental mix below
`06_Exports/Recording/logic-48k-24bit`. It does not normalize, compress, or
limit the stems. Shorter files are padded to the shared end, and every output is
checked against the expected sample count. `manifest.json` records source
fingerprints, settings, gain recommendations, output hashes, and QA results.

Alternative output rates are available with `--sample-rate 44100` or
`--sample-rate 96000`. Matching packages are reused unless their inputs or
settings change; pass `--force` to render again.

After a successful export, CoverForge creates or updates a convenience shortcut
at `~/Music/CoverProjects/ReadyForLogic/<song>`. The shortcut points to the
latest canonical package inside the song project; it does not duplicate the
large WAV files. Export also provides **Open in Finder** and **Copy path**
actions. CoverForge never replaces a real file or folder that already occupies
the intended shortcut path.

The Live Performance profile creates a synchronized 24-bit PA backing track,
private click track, and monitoring reference in `06_Exports/Live`. The PA file
never contains the click. Vocals and guitars are excluded by default for a
typical live-cover setup and can be enabled explicitly. Count-in silence is
inserted into every asset so the song begins at the same sample in Logic Pro.
The current profile uses a constant confirmed BPM and meter; tempo-map and cue
generation are reserved for the musical-intelligence phase.

## Refreshing project files

The circular refresh button beside **Current project** immediately rescans the
selected project's source audio, stems, MIDI, and analysis metadata. CoverForge
also checks automatically every four seconds, so files exported by UVR or a DAW
appear without reloading the entire page.

Automatic refresh never interrupts playback or an active count-in. When new
files arrive during playback, the header reports that a refresh is pending and
the mixer updates after playback stops. The project list itself refreshes every
ten seconds.

## Optional ML beat tracking

Install the isolated Beat This worker once for smart beat/downbeat tracking and
meter inference:

```bash
uv tool install beat-this --python 3.12 --with soundfile
```

The `small0` model downloads on the first analysis. Without it, CoverForge uses
its built-in onset-based fallback. Run `cover doctor` to check availability.

## Saved project session

CoverForge saves the listening workspace to `coverforge.session.json` in the
active project folder. Saved state includes master and stem levels, mute/solo
choices, MIDI instrument filters, BPM and meter overrides, study speed, pitch
preservation, metronome/count-in configuration, and A/B loop points. Changes
are debounced and written locally; source audio, stems, and MIDI are not altered.

## Native pitch shifting

The Review workspace can transpose all audio stems together from -12 to +12
semitones. Pitch and study speed are independent when **Preserve pitch** is
enabled. The first use of a pitch setting renders synchronized study copies with
FFmpeg into `.coverforge-cache` inside the project; later uses reuse that cache.
Changing pitch stops the current playback and keeps the playhead position so the
new copies can load safely. Drum MIDI and the original media files are unchanged.

## Improvisation practice

After analyzing a song, open Review to see scale patterns derived from the
estimated key. The map supports guitar and bass fretboards plus a piano layout,
with major, minor, pentatonic, blues, Dorian, and Mixolydian choices. Root notes
and scale tones are visually distinct, and the live bar/beat display follows the
ML beat map during playback. Guitar and bass support common alternate-tuning
presets and custom low-to-high string tunings. Bass presets include E-flat and
D Standard plus Drop D, Drop C, and Drop B. Instrument, tuning, and pattern
choices persist per project.

Analysis also creates a beat-aligned chord timeline, preferring the separated
**Other** stem over the full source mix. During playback, Review displays the
current and next chord and highlights current chord tones on the selected
fretboard or piano map. Live highlighting can be disabled independently while
the chord names remain visible, and the choice persists per project. The chord model currently recognizes major and minor
triads; extended, suspended, slash, and ambiguous chords may be simplified to
the nearest triad. Existing projects must be analyzed again to add chord data.

---

# Philosophy

This project is built around a very simple idea.

The MacBook SSD is my WORKSPACE.

The external HDD is my ARCHIVE.

Only one project should be active at a time.

Workflow:

YouTube / CD
        ↓
cover new
        ↓
Logic / Ableton
        ↓
UVR
        ↓
Recording
        ↓
Mix
        ↓
Video
        ↓
cover finish
        ↓
ReadyToArchive
        ↓
External HDD

---

# Project Structure

Workspace

~/Music/CoverProjects

```
Active/
SourceAudio/
    YouTube_Rips/
    CD_Rips/
Templates/
TempExports/
ReadyToArchive/
```

Archive

```
TOSHIBA EXT

Music_Cover_Projects

Songs/
05_Final_Exports/
07_Archive/
```

---

# Commands

## Verify environment

```bash
cover doctor
```

Checks:

- Python
- yt-dlp
- ffmpeg
- Workspace
- Archive

---

## Start a new project

Interactive

```bash
cover new
```

Direct

```bash
cover new \
-n heykids \
-u "https://www.youtube.com/watch?v=IHaUGQVrBa8"
```

Creates:

```
Active/heykids

01_Source_Audio
02_Short_Edit
03_Stems
04_DAW_Project
05_Video
06_Exports
07_Final
```

Downloads

```
SourceAudio/
YouTube_Rips/
heykids_SOURCE.wav
```

---

## Finish a project

Simulation

```bash
cover finish -n heykids
```

Creates

```
ReadyToArchive/

heykids_YYYYMMDD_HHMM.zip
```

Does NOT delete the project.

---

Delete active project after verification

```bash
cover finish \
-n heykids \
--delete-active
```

---

# Daily Workflow

Morning

```
cover doctor
```

↓

```
cover new
```

↓

Open Logic

↓

Import

SOURCE.wav

↓

Create SHORT MASTER

↓

UVR

↓

Record

↓

Mix

↓

Video

↓

Export

↓

cover finish

↓

Move ZIP to HDD

Done.

---

# yt-dlp

Download WAV

```bash
yt-dlp \
-f 251/140/bestaudio \
-x \
--audio-format wav \
-o "%(title)s.%(ext)s" \
URL
```

List formats

```bash
yt-dlp -F URL
```

Update

```bash
yt-dlp -U
```

---

# ffmpeg

Convert

```bash
ffmpeg \
-i input.wav \
output.mp3
```

Normalize

```bash
ffmpeg \
-i input.wav \
-filter:a loudnorm \
output.wav
```

---

# Git

Current status

```bash
git status
```

Commit

```bash
git add .

git commit -m "Describe changes"
```

Push

```bash
git push
```

---

# Python

Activate

```bash
source .venv/bin/activate
```

Install project

```bash
uv pip install -e .
```

---

# Useful folders

Workspace

```
~/Music/CoverProjects
```

Project

```
~/Music/CoverProjects/Active
```

Ready To Archive

```
~/Music/CoverProjects/ReadyToArchive
```

Project Source Audio

```
~/Music/CoverProjects/SourceAudio
```

---

# TODO

## v0.2

- [ ] cover finish
    - verify zip integrity
    - optional delete
    - move automatically to HDD when connected

- [ ] cover archive
    - detect HDD
    - move ZIP automatically
    - verify copy
    - delete local ZIP after verification

- [ ] cover doctor
    - show Python version
    - show yt-dlp version
    - show ffmpeg version
    - show free SSD space
    - detect HDD mounted

- [ ] cover new
    - Artist field
    - Song field
    - Auto folder naming
    - Copy source into project
    - Create Logic template

- [ ] Logic integration

- [ ] UVR integration

- [ ] DaVinci integration

- [ ] Automatic thumbnail folder

- [ ] Automatic YouTube upload package

---

# Long-term Vision

The goal is to automate the entire cover workflow.

Eventually a complete production should require only:

```
cover new

↓

Music Production

↓

cover finish

↓

cover archive
```

Everything else should be automated.
