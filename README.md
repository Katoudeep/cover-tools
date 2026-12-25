# CoverForge

A private, local-first workspace for downloading reference songs, separating
stems, generating drum MIDI, and studying cover arrangements. It includes both
the `cover` command-line tools and a browser-based production GUI.

Author: Jaime Castellanos

---

# Handover: Start Here

Read this section first if you are picking the project up on another computer
or are an AI assistant new to it. It describes the state on 2026-12-25.

More detail lives in:

- [CLAUDE.md](CLAUDE.md): short architecture notes and gotchas for AI assistants.
- [cover/GUI.md](cover/GUI.md): every GUI feature.
- [cover/DRUM_TRANSCRIPTION.md](cover/DRUM_TRANSCRIPTION.md): drum MIDI setup, options, and accuracy checks.

## Current state

The code is edited on a computer without FFmpeg, UVR, ADTOF, Beat This, or real
songs. On 2026-12-23 the owner confirmed that the redesign and drum version works
on the music computer. No accuracy score from a real song has been recorded yet.

| Work | Main files | Status |
| --- | --- | --- |
| GUI redesign | `cover/services/gui_page.py` | Confirmed by the owner on the music computer |
| Rehearsal dialog and Logic session card | `cover/services/gui_page.py` | Added on the music computer (`a6073bc`) |
| Improvise page | `cover/static/`, `cover/services/sounds.py`, `gui.py`, `gui_page.py` | New. Tested in a browser; needs `cover sounds` once per computer |
| Volume matching | `cover/services/loudness.py`, `audio_pipeline.py`, `gui.py`, `gui_page.py` | New. Its FFmpeg steps have not run yet; see [Check volume matching](#check-volume-matching) |
| Beat detection and beat editor | `cover/services/beat_grid.py`, `song_analysis.py`, `cover/static/beats.js` | New. Measured on generated songs only; see [Check the beat](#check-the-beat) |
| Key, tuning, chords, and chord editor | `cover/services/harmony.py`, `chord_correction.py`, `cover/static/chords.js` | New. Measured on generated songs only; see [Check chords and key](#check-chords-and-key) |
| Write page: chords, ideas, MIDI for Logic | `cover/static/write.js`, `chord_library.js`, `band_sounds.js`, `cover/services/ideas.py` | New. Tested in a browser; the MIDI file has not been opened in Logic yet, see [Write music](#write-music) |
| Find and time lyrics | `cover/services/lyrics_search.py`, `lyric_timing.py`, `lyrics.py`, `cover/static/lyrics.js` | New. Search and tapping tested in a browser; timing from real vocals has not run yet, see [Find and time lyrics](#find-and-time-lyrics) |
| Reload and remove songs | `cover/services/song_files.py`, `cover/commands/songs.py`, `cover/static/songs.js` | New. Real downloads and the macOS Trash were not tried; see [Reload or remove a song](#reload-or-remove-a-song) |
| Drum MIDI accuracy | `cover/services/drums.py`, `drum_midi.py`, `drum_tempo.py`, `drum_refine.py`, `drum_accuracy.py`, `song_analysis.py`, `cover/commands/drums.py` | Unit tested, and measured on generated songs |

To confirm that this copy is current, look for **Find lyrics** on the Live page of the GUI
after restarting it. If it is missing, follow
[Bring this version over](#bring-this-version-over-from-a-usb-drive). Then do
[Steps for the version of 2026-12-25](#steps-for-the-version-of-2026-12-25).

## Bring this version over from a USB drive

The editing computer can pull from GitHub but cannot push, so new work from it
arrives as a copied folder. **Do not delete or overwrite the existing `~/Developer/cover-tools`.** It
holds the `.venv` that the Dock launcher uses, and maybe local changes. Update
it from the copy instead:

1. Copy the `cover-tools` folder from the USB drive to
   `~/Downloads/cover-tools-new`.
2. Check the existing project for local work. If this lists changed source files
   or unpushed commits, show them to the owner before going on. Changes to
   `__pycache__` or `cover_tools.egg-info/` are harmless.

   ```bash
   cd ~/Developer/cover-tools
   git status
   git log --oneline origin/main..main
   ```

3. Bring in the new commits. This keeps `.venv` and all history:

   ```bash
   git pull --ff-only ~/Downloads/cover-tools-new main
   ```

   If Git refuses, do not force it. Local work overlaps with the new version, so
   compare the two and merge them with the owner's agreement.
4. Install the instrument sounds, which are not in Git. See
   [Install the Improvise sounds](#install-the-improvise-sounds).
5. Do the [steps for the new version](#steps-for-the-version-of-2026-12-25). When everything works and the owner
   agrees, run `git push` from this computer, then delete the copy in Downloads.

Song projects live in `~/Music/CoverProjects`, so this does not touch them.

## Steps for the version of 2026-12-25

New: a simpler header, the **Write** page, and three ways to get timed lyrics. Do these
steps in order on the music computer, after bringing the version over.

1. Update the environment and look at the tools:

   ```bash
   cd ~/Developer/cover-tools
   uv pip install -e .
   source .venv/bin/activate
   cover doctor
   ```

   If **Improvise sounds** has no check mark, run `python -m cover sounds`. The Write
   page uses the same sounds.
2. Run the tests: `python -m unittest discover -s cover/tests -t .` All 153 should pass.
3. Install the program that times lyrics from the vocals, after the owner agrees:

   ```bash
   uv tool install "lyric-align[asr]" --python 3.12
   ```

   Run `cover doctor` again. **lyric-align** should have a check mark. If the program is
   not found, open a new Terminal window or run `uv tool update-shell`.
4. Stop the running GUI and start it again. Reload the page in the browser. The top bar
   should show **Songs**, **Improvise**, and **Write**.
5. Lyrics, with a song that already has stems. Open **Live**:
   - **Find lyrics:** search, choose **Use**, and play the song in Review.
   - **Times from the vocals:** paste the words of a song and choose **Start**. The first
     run downloads the speech model, 1.5 GB for *Better* or 0.5 GB for *Smaller*. Ask the
     owner which one first. Note how long it takes and how many lines need a check.
   - **Tap the times:** correct one line and save.
6. Write page: make a short idea, choose **Create Logic file**, then **Open in Logic Pro**.
   The tempo, the tracks, and the chord markers should be right.
7. Finish the open checks in [Write music](#write-music) and
   [Find and time lyrics](#find-and-time-lyrics), and write the results there. Do not
   write lyrics into this repository.
8. Show the owner what worked and what did not. Commit fixes and push only when the owner
   asks.

## Working agreements

These are the owner's decisions. Follow them unless the owner changes them.

- Commit only when the owner asks. Do not add co-author or other attribution
  lines to commit messages.
- CoverForge runs on the owner's music computer. Any computer used only to edit
  the code gets no software installs.
- Do not claim better accuracy on real songs unless it was measured on them.
- Ask before adding a new model or a large dependency. Explain its benefit and
  its cost first.
- Keep existing CLI options, GUI controls, and output file names working.
- Never modify the downloaded source or the stems. Write new files instead.
- Keep everything local: no uploads, and no web fonts or scripts in the GUI. The
  lyrics search is the one exception the owner approved: it sends a title and artist.

## Set up on the music computer

This assumes macOS, Python 3.11 or newer, `uv`, Ultimate Vocal Remover, and
`yt-dlp`, `ffmpeg`, and `ffprobe` on `PATH`.

```bash
cd ~/Developer/cover-tools
uv venv                      # Only if .venv does not exist yet
uv pip install -e .          # Must be editable; config.toml is found next to the source
source .venv/bin/activate
cover doctor
```

`uv sync` and `uv run cover` do not install the `cover` command, because
`pyproject.toml` has no build system.

The machine-learning workers are separate installs. Do not add them or
PyTorch to `pyproject.toml`.

- **ADTOF** is required for drum MIDI. Use the pinned install command in
  [DRUM_TRANSCRIPTION.md](cover/DRUM_TRANSCRIPTION.md).
- **Beat This** is optional but recommended for tempo and beats. See
  [Optional ML beat tracking](#optional-ml-beat-tracking).
- **lyric-align** is optional. It sets the times of lyrics from the vocals. See
  [Find and time lyrics](#find-and-time-lyrics).

Restart the GUI after updating, because a running server keeps serving
the old page.

## Install the Improvise sounds

The recorded bass, guitar, piano, and drums are kept out of Git so the repository
stays small. Install them once on each computer, with the project's `.venv`
active:

```bash
python -m cover sounds
```

- It needs internet once and downloads about 8 MB. It keeps about 1.1 MB in
  `cover/static/sounds/` and installs no programs or Python packages.
- Every download is pinned to one version and its checksum is verified.
- `cover doctor` then shows **Improvise sounds** with a check mark. Restart the
  GUI or reload the page afterwards.
- Without them the page still plays, on simple generated sounds, and shows a
  **Download sounds** button that runs the same command.
- To repair damaged files, run `python -m cover sounds --force`.
- Do not commit the `.json` sound files. `.gitignore` already excludes them.

## Run the tests

```bash
python -m unittest discover -s cover/tests -t .
```

There are 153 tests. On the editing computer 152 passed, and
`test_analysis_cache_uses_fingerprint_and_settings` failed only because
`ffprobe` is missing there. With FFmpeg installed, all 153 should pass; treat any
failure as real. The tests do not run ADTOF, Beat This,
lyric-align, UVR, a browser, or an internet search.

## How the code fits together

- `cover/cli.py` registers the commands. `cover/commands/` holds thin wrappers,
  and `cover/services/` holds the logic.
- There is no database. Each song is a folder below `Active/`, and features
  share data through the files in it.
- Settings come from `config.toml`. The code does not read `.env`.
- The GUI server is `cover/services/gui.py`, built on Python's standard library.
  The whole page (HTML, CSS, and JavaScript) is one string in
  `cover/services/gui_page.py`. The `INDEX_HTML` inside `gui.py` is an unused
  old version; do not edit it.
- The Improvise page is separate: its code and styles are in
  `cover/static/`, and `cover/services/sounds.py` downloads its sounds. New files there must be added to `STATIC_FILES` in `gui.py`.
- GUI jobs run as `python -m cover <command>`. A new CLI option reaches the GUI
  only if `build_command` in `gui.py` also passes it. Jobs cannot answer prompts.

| Path in a song folder | Contents |
| --- | --- |
| `01_Source_Audio/` | `<name>_SOURCE.wav` |
| `02_Short_Edit/` | `*SHORT_MASTER*.wav`; UVR uses it instead of the source when present |
| `03_Stems/` | Stems exported by hand from UVR |
| `03_Stems/MIDI/` | `drums.mid` and `drums.analysis.json` |
| `04_DAW_Project/song.analysis.json` | Tempo, beats, meter, key, tuning, and chords, as detected |
| `04_DAW_Project/chords.correction.json` | Chords and key set by the user |
| `04_DAW_Project/Analysis/` | Loudness, peak, and silence measurements |
| `05_Performance/` | `lyrics.lrc` and `performance.json` |
| `06_Exports/Recording/`, `06_Exports/Live/` | Export packages, each with a `manifest.json` |
| `coverforge.session.json` | Saved mixer and Study settings |
| `.coverforge-cache/` | Pitch-shifted copies; safe to rebuild |

Stem roles come from the filename (`drum`, `vocal`, `guitar` or `gtr`, `other`),
so keep those words in the stem names.

Two features are called "analyze". `cover analyze` and **Analyze source** measure
loudness and format. **Analyze song** finds tempo, key, and chords, and exists
only in the GUI.

## GUI design decisions

The owner asked for a dark neutral look with more character. An earlier version
with a sidebar was replaced, as were a heavy condensed typeface and DIN.

- **Layout:** the top bar holds Songs, Improvise, Write, and Activity. A second row
  with the song picker and the song's pages shows only in Songs.
  Pages use the full width and are divided by thin lines, not rounded cards.
- **Review:** current chord on the left, lyrics in the middle, next chord on the
  right. Below are the fretboard or piano, the mixer strips, and the playback
  bar. It must fit a 1440×900 window without scrolling.
- **Typeface:** Avenir Next, with the standard system font for body text and for
  the notes on the fretboard and piano. Both come with macOS.
- **Colors:** red marks the main button, the current page, the playhead, and the
  key root. Amber marks solo, the live chord, loops, and warnings. Green means
  done. A pressed mute button is white.
- **Smaller windows:** the layout changes at 1240, 900, and 620 pixels wide and
  below 850 pixels high. Playback stays pinned to the bottom.

The colors, fonts, and spacing are variables at the top of the `<style>` block
in `gui_page.py`. The page is a raw Python string, so it cannot contain `"""`.

## Drum MIDI: what changed and why

The owner reported bad timing, missed hits, extra hits, and wrong drums. These
causes were confirmed in the code or by measurement:

| Cause | Fix |
| --- | --- |
| Every MIDI file was stamped 120 BPM, so drums drifted in Logic | The file stores the song's tempo, chosen by `choose_tempo` in `drums.py` |
| The analyzed BPM could be up to 2% wrong | `fit_tempo` in `drum_tempo.py` fits a line through all beats |
| Quiet stems and sections lost hits | A temporary, louder copy is sent to ADTOF |
| Hits landed 4–7 ms early, on a 10 ms grid | Each hit moves to its attack in the audio |
| Rides, open hats, and toms were merged, with one fixed velocity | `drum_refine.py` separates them and measures velocity from the audio |

How a run works: stem → level-matched temporary copy → ADTOF → timing,
velocity, and drum corrections → tempo → `drums.mid`. Notes are never quantized.
The corrections do not add hits ADTOF missed or remove hits it invented.

Accuracy was measured with ADTOF's real weights, run through a separate copy of
its model code, on 16 songs generated from Logic's drum samples. **These are not
results from real recordings**, and the rules were tuned while looking at them.
F combines missed and extra hits; 100% is perfect.

| Measurement | Before | After |
| --- | ---: | ---: |
| Acoustic kits, F with Logic at the song's tempo | 31% | 88% |
| Electronic kits, F with Logic at the song's tempo | 25% | 78% |
| Acoustic kits, F measured in seconds | 97% | 97% |
| Acoustic kits, 20 dB too quiet, F measured in seconds | 88% | 97% |
| Electronic kits, F measured in seconds | 78% | 78% |
| Average timing error, acoustic kits | 5.0 ms | 2.4 ms |
| Exact drum correct among matched hits, acoustic kits | 70% | 97% |

Most of the gain comes from the tempo fix. Detection at normal volume barely
changed. The scripts and samples behind this table are not in the repository;
use `cover drums-check` for repeatable checks.

## Improvise: design and next steps

The page generates its own backing tracks, so the instrument always knows the
exact chord. YouTube was rejected because its chords and timing are unknown and
its developer rules forbid apps to download or separate audio. AI music models
gave no way to set exact chords. How to use the page is in
[GUI.md](cover/GUI.md#improvise).

- Chords are stored as numbers relative to the key, never as fixed notes.
- *Follow the chords* swaps a scale note for the chord's version of the same
  letter. Seventh chords in a major blues use their own Mixolydian scale instead.
- Notes are queued on the audio clock about 0.2 seconds ahead, and further ahead
  when the tab is hidden. Do not time notes with `setTimeout`.
- Bass, guitar, piano, and drums are FluidR3 samples (CC BY 3.0, keep
  `cover/static/sounds/CREDITS.md`). `cover sounds` downloads them. Generated
  sounds take over for any file that is missing.
- Each style has two versions of its bar for every instrument, plus fills, in
  `STYLES` in `improvise_theory.js`. To add a style, add an entry there.
- Each round is a block with its own key, prepared before it starts, so the bass
  can lead into the new key and the page can show it early.
- Song chords come from `song.analysis.json`: at most two per bar.
  Detection gives only major and minor; the chord editor adds others.

Planned next, in this order:

1. Fading help: hide the notes, then the chord names.
2. Styles in 3/4 and 6/8. Everything is in 4/4 now.

Still to be judged by a player: the sound, the balance, and the feel of each style.
Song chords were tested on a demo analysis, not on a real song.

## Write music

The **Write** page is for new music: build a chord progression, see each chord on
guitar, bass, and piano, save it as an idea, and make a MIDI file for Logic Pro.
How to use it is in [GUI.md](cover/GUI.md#write).

- Each idea is a folder in `~/Music/CoverProjects/Ideas`, separate from songs, with
  `idea.json`, and after **Create Logic file** also `<name>.mid` and `chords.txt`.
  To use another place, add `ideas = "..."` under `[workspace]` in `config.toml`.
- `chord_library.js` holds 43 chord types, slash chords, the search for playable
  guitar shapes in any tuning, piano positions, and the suggestions. Everything
  follows from rules, with no internet or model.
- *Slash chords* put another note in the bass (`C/E`, `F/G`). *Altered chords*
  change the 5th or 9th of a dominant (`G7♭9`, `E7♯9`). The library has both.

Still to be checked on the music computer:

1. Choose **Create Logic file > Open in Logic Pro**. Logic should open a new project
   with the right tempo, one track for each instrument, and the chords as markers.
2. Judge the guitar shapes with a guitar in hand, and write down any that feel wrong.
3. Listen to the band under slash and altered chords.

## Find and time lyrics

The **Live** page has three ways to get lyrics that follow the song. How to use them
is in [GUI.md](cover/GUI.md#lyrics).

1. **Find lyrics** searches [LRCLIB](https://lrclib.net), a free and open database that
   apps may use without an account. Only the title and artist are sent, and only when
   you search. The times are then moved to fit your Vocals stem.
2. **Times from the vocals** needs `lyric-align`. Install it once, with the owner's
   agreement:

   ```bash
   uv tool install "lyric-align[asr]" --python 3.12
   ```

   It is free (MIT license) and runs on this computer. The first run downloads a
   speech model from Hugging Face: 1.5 GB for *Better*, 0.5 GB for *Smaller*.
   `cover doctor` then shows **lyric-align** with a check mark.
3. **Tap the times** needs nothing.

What was measured, on simulated songs only: when the recording had a different intro, the
move was right in 337 of 400 songs, wrong in none, and left alone in 63. With the lyrics
of another song, times were moved by mistake in 1 of 200.

Still to be checked on the music computer:

1. Run **Times from the vocals** on a real song. The code follows the options in the
   source of lyric-align 0.4.2, but the program itself has never run with CoverForge.
2. Compare *Better* and *Smaller*, and note how long they take.
3. Check repeated choruses. The authors of lyric-align say that a line can land on the
   wrong repeat. CoverForge marks lines that were not found or that go back in time, but
   it cannot notice every such mistake.
4. Find lyrics for a song whose video has a longer intro than the album.

## Check the beat

What was wrong before: the first detected beat was treated as beat 1, Review
restored an old BPM after a new analysis, clicks came from a page timer, and the
Live click assumed that the audio starts on beat 1.

- `beat_grid.py` repairs missed and extra beats, fits an even grid when the tempo
  is steady, and finds beat 1 from all downbeats and chord changes together.
- Beat This now listens to the full mix, and to the drum stem only when the mix is
  unclear. Without Beat This, a built-in tracker follows the whole song.
- Hi-hat count-ins, set in the same editor, are in `04_DAW_Project/count-ins.json`.
- Corrections are in `04_DAW_Project/beat.correction.json`. `load_analysis` applies
  them, so Review, Improvise, drum MIDI, and the Live click all use them. A new
  analysis does not remove them.

| Generated test | Before | Now |
| --- | --- | --- |
| Built-in tracker, beat 1 right (8 songs) | 2 | 7 |
| Simulated Beat This mistakes, all beats and bars repaired (16 songs) | not repaired | 16 |

No real song has been measured. On the music computer:

1. `cover doctor` must show **Beat This**. Without it, results are weaker.
2. Click **Analyze again** on a few songs, mainly ones that start inside a bar.
   Open **Prepare > Check the beat**, play, and listen for the high click on beat 1.
3. Note songs that needed a correction, and which kind (half or double tempo, wrong
   beat 1, drift). Use them to improve the detection.
4. Create a Live package for a song with a pickup and check the click against the
   backing in Logic. Live packages made earlier may have a misplaced click.

## Check chords and key

- `harmony.py` measures the tuning, then finds chords and key together from the
  whole song. Bars, the bass line, and the key help to choose each chord. It is
  standard-library Python and needs no model.
- Corrections are in `04_DAW_Project/chords.correction.json`, applied by
  `load_analysis` like the beat correction.

| 30 generated songs, not used while building it | Before | Now |
| --- | --- | --- |
| Beats with the right chord, full mix | 47% | 97% |
| Beats with the right chord, Other and Bass stems | 79% | 99% |
| Right key | 60% | 90% |

Those songs have clean, simple sounds, correct beats, and mostly chords of the key,
so real songs will score lower. No real song has been measured. A recording exactly
a quarter tone off can be named a half step away; the chords are then all shifted.

On the music computer:

1. Separate stems, then click **Analyze again** and compare the key and chords with a
   chart you trust. Start with the amber chords in **Fix chords**.
2. Note the song, its real key, and wrong chords. Main suspects: distorted guitars,
   songs that change key, and chords outside major and minor.

## Check volume matching

The editing computer has no FFmpeg, so measuring and exporting were only tested
with stand-ins. On the music computer:

1. Open a loud and a quiet song in Review. **Match volume** should show a
   different dB value for each after a few seconds, and they should sound equally
   loud. Turn it off to compare.
2. Create a Live package with **Match volume with my other songs** ticked, then
   measure `01_PA_backing.wav`. It should read about -18 LUFS with a true peak of
   -1 dBTP or lower, unless the log says that peaks held it back:

   ```bash
   ffmpeg -hide_banner -nostats -i /path/to/01_PA_backing.wav -af loudnorm=print_format=summary -f null -
   ```

## Check first on a real song

These checks have no recorded results yet.

1. Run the tests, then `cover drums-check --self-test`. The self-test needs
   ADTOF and uses simple synthetic drums, so use it to compare versions, not to
   judge quality. Cymbals score low in it.
2. Open an existing project and click **Analyze again**. A BPM saved by the old
   version may be wrong.
3. In Prepare, leave BPM empty, tick **Replace existing MIDI**, and generate.
   This overwrites `drums.mid`, so copy it first if it was edited by hand.
4. Read the tempo in the job log. If it is half or double the real tempo, enter
   the right BPM and generate again.
5. Set Logic to that tempo, then import the MIDI at the same position as the
   drum stem. Listen at the start and at the end of the song.
6. To see what the audio corrections do, write a second file and compare:

   ```bash
   cover drums --input /path/to/Drums.wav --output /path/to/plain.mid --no-refine --bpm 120
   ```

   Use the song's real BPM in place of 120.
7. Correct a section by hand and score the generated file. The reference must
   cover the same part of the song as the generated MIDI:

   ```bash
   cover drums-check --name my-song --reference /path/to/corrected.mid
   ```

8. In the GUI, check pitch shifting, UVR preparation, Logic timecode, both
   export packages, and full-screen lyrics. If you use Safari or Firefox, also
   check the faders.

## Known limits

- The tempo estimated from hits can be half or double. In the 16 test songs, one
  at 72 BPM was read as 144.
- `drums.mid` stores one constant tempo. If the song's tempo varies, the command
  warns, and the notes drift unless Logic uses Smart Tempo or the file's tempo.
- Without Beat This, tempo and beats come from only the first 120 seconds.
- ADTOF often hears electronic rides as hi-hats. Mid and high toms are sometimes
  swapped, and open hi-hats on electronic kits are often wrong.
- Chord detection knows only major and minor triads.
- `cover finish --delete-active` deletes the song folder right after zipping,
  without checking the ZIP.
- `cover archive` and `cover backup` do not exist yet; their files are empty.
- `[tools].ffmpeg` in `config.toml` is ignored by analysis, exports, drum MIDI,
  and pitch shifting, which call `ffmpeg` by name.
- Some generated files (`__pycache__`, `cover_tools.egg-info/`) and `.env` are
  tracked by Git, so running the project can show changes. Leave them out of
  commits.
- When you change what the exports or measurements produce, raise
  `PIPELINE_VERSION` (`audio_pipeline.py`) or `ANALYZER_VERSION`
  (`audio_probe.py`). Otherwise old cached results are reused.

## Next steps

1. Work through the checks above and note which song and which errors you hear:
   timing, missed hits, extra hits, or wrong drums.
2. For missed or extra hits, adjust the thresholds first (kick, snare, toms,
   hi-hat, cymbals). For missing ghost notes try `.22,.12,.32,.22,.30`.
3. If results are still poor, consider splitting the drum stem into kick, snare,
   toms, hi-hat, ride, and crash before transcription. One
   [study](https://arxiv.org/html/2509.24853v1) reports only a small gain for
   ADTOF (0.87 to 0.89, and 0.84 to 0.85), and
   [such models exist](https://mvsep.com/algorithms/29). It means another model
   download and slower runs, so the owner decides.
4. Other planned work is in the [TODO](#todo) list.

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
- An Improvise page with generated backing tracks in any key, automatic key
  changes, chords from analyzed songs, chord-aware scales, and guide tones.
- A Write page for new music: chord suggestions, a chord library with slash and
  altered chords, guitar, bass, and piano positions, saved ideas, and MIDI for Logic.
- Per-project mixer and Study settings that return when a project is reopened.
- Background job output, diagnostics, and safe project archiving.
- Non-destructive technical source analysis, stem timeline validation, and
  Logic-ready Recording and Live Performance packages.
- Lyrics search in LRCLIB, line times from the vocals or by tapping, local editing, fullscreen line preview, and a read-only Logic MTC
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
`06_Exports/Recording/logic-48k-24bit`. It does not compress or limit the stems,
and changes their level only with `--match-volume`. Shorter files are padded to the shared end, and every output is
checked against the expected sample count. `manifest.json` records source
fingerprints, settings, gain recommendations, output hashes, and QA results.

Songs from YouTube differ in loudness. `--match-volume` brings each song to -18
LUFS with one fixed gain, and never above a -1 dBTP true peak. In a Recording
package every stem gets the same gain, so their balance stays the same. In a Live
package the finished backing is measured. Nothing is compressed or limited, and
the originals are untouched. A matched package replaces the unmatched one.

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
files arrive during playback, the top bar reports that a refresh is pending and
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
the chord names remain visible, and the choice persists per project. The chord detection recognizes major and minor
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

- yt-dlp
- ffmpeg
- ADTOF (drum MIDI)
- Beat This (beat tracking)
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
05_Performance (added when lyrics are saved)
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

## Reload or remove a song

In the GUI, use **Manage songs** on Overview. In Terminal:

```bash
cover reload -n heykids --keep-stems   # repeat the analysis, keep audio and stems
cover reload -n heykids                # download again and replace the files
cover remove -n heykids                # move the song to the Trash
cover remove -n heykids --permanent    # free the space now; cannot be undone
```

`reload` also takes `--url` when the link is not in `README_PROJECT.md`, and
`--everything` to replace your own files as well. What is kept is described in
[cover/GUI.md](cover/GUI.md#manage-songs).

`cover new` refuses a name that already exists, so that two songs cannot mix.

First use on the music computer: try all three on a song you can lose, or on a copy
of its folder. Check that the replaced files appear in the Trash. If macOS refuses,
CoverForge says where the files are and deletes nothing.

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

## Generate drum MIDI

```bash
cover drums -n heykids
```

Writes `03_Stems/MIDI/drums.mid` and prints the tempo to set in Logic before
importing it. Add `--force` to replace an earlier file. See
[DRUM_TRANSCRIPTION.md](cover/DRUM_TRANSCRIPTION.md).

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

Add files by name. `git add .` also picks up tracked cache files.

```bash
git add README.md cover/services/drums.py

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
    - [x] detect HDD mounted

- [ ] cover new
    - Artist field
    - Song field
    - Auto folder naming
    - [x] Copy source into project
    - Create Logic template

- [ ] Logic integration

- [ ] UVR integration (opens UVR with the input path copied; separation and export are manual)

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
