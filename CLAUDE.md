# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

CoverForge (package `cover-tools`, CLI `cover`) is a local-first, macOS-only toolkit for producing song covers: download a reference song, separate stems in UVR, transcribe drums to MIDI, analyze and practice, export Logic-ready packages, then archive. It is unrelated to the `miningai-*` packages that may sit in the parent directory; their conventions (Ruff, poe, Pydantic, pytest) do not apply here.

## Commands

```bash
uv venv && uv pip install -e .        # Must be editable: config.toml is located relative to the source tree
.venv/bin/cover doctor                # Check external tools and configured paths
.venv/bin/cover gui --no-browser      # Local GUI on http://127.0.0.1:8765 (--port to change)

# Tests are stdlib unittest
.venv/bin/python -m unittest discover -s cover/tests -t .
.venv/bin/python -m unittest cover.tests.test_gui
.venv/bin/python -m unittest cover.tests.test_gui.GuiCommandTests.test_rejects_non_youtube_url
```

`pyproject.toml` has no `[build-system]`, so `uv sync` / `uv run cover` do not install the `cover` entry point; use `uv pip install -e .`. No linter or formatter is configured.

`ffmpeg` and `ffprobe` must be on `PATH`. Without them, `test_analysis_cache_uses_fingerprint_and_settings` errors with `FileNotFoundError`.

## Architecture

**Layers.** `cover/cli.py` registers Typer commands from `cover/commands/`, which are thin wrappers that turn service exceptions into exit codes. The logic lives in `cover/services/`. One exception to the direction: `services/audio_pipeline.py` imports `find_source_audio` from `commands/uvr.py`. `commands/archive.py` and `commands/backup.py` are empty placeholders.

**The project folder is the database.** There is no other state store, apart from the ideas of the Write page. Each song is a directory under the `active` workspace path, and features communicate through files in it:

| Path in the song folder | Contents |
| --- | --- |
| `01_Source_Audio` | `<name>_SOURCE.wav`, copied from the global rips folder |
| `02_Short_Edit` | `*SHORT_MASTER*.wav`, preferred over the source as UVR input |
| `03_Stems` | UVR output, exported by hand from the UVR app; `MIDI/` holds drum transcription |
| `04_DAW_Project/song.analysis.json` | Musical analysis: BPM, beats, key, chords (`song_analysis.py`) |
| `04_DAW_Project/Analysis/` | Technical analysis: loudness, peaks, silence (`audio_pipeline.py`) |
| `05_Performance` | `lyrics.lrc` and `performance.json` |
| `06_Exports/{Recording,Live}` | Export packages, each with a `manifest.json` |
| `coverforge.session.json`, `.coverforge-cache/` | GUI mixer/study state; pitch-shifted stem copies |

Stem roles are inferred from filename substrings (`drum`, `vocal`, `guitar`/`gtr`, `other`), so naming affects analysis and exports.

**Two different "analyze" features.** `cover analyze` and the GUI's `analyze-audio` job run the technical measurement. The GUI's `POST /api/analyze` runs the musical analysis, which has no CLI command.

**GUI.** `services/gui.py` is a stdlib `ThreadingHTTPServer` bound to 127.0.0.1. Most of the frontend (HTML, CSS, JS) is one string, `INDEX_HTML` in `services/gui_page.py`. The `INDEX_HTML` in `gui.py` is an unused older version; do not edit it. Work runs in one of two ways:
- `POST /api/jobs` starts a background job. `build_command` validates parameters and builds an argument list that `JobManager` runs as `python -m cover <command>`. A new CLI option therefore needs a matching change in `build_command` to reach the GUI. Jobs have no stdin, so commands must not prompt.
- Other endpoints (session, lyrics, pitch preview, musical analysis) call services directly in the request thread.

**Improvise page.** Newer parts of the frontend are files in `cover/static/`. `improvise_theory.js` holds the music rules (spelling, chords, scales, band patterns) with no page or audio code; `improvise.js` holds playback and controls; `band_sounds.js` holds the instruments and the one audio context, shared with Write; `sounds/*.json` holds MP3 notes as base64. These files are not in Git: `cover sounds` (`cover/services/sounds.py`) downloads pinned, checksum-verified versions, and the page falls back to generated sounds without them. Do not commit them (credits in `sounds/CREDITS.md`). The server only serves names listed in `STATIC_FILES` in `gui.py`. It shares `drawInstrument`, `tuningOptions`, `noteIndex`, and the `IMPROV_*` tables with Review, so check both pages when changing those. `cover/tests/test_improvise.py` runs the theory file through macOS `osascript`.

**Write page.** `chord_library.js` (rules only: chord types, slash chords, guitar shapes, piano positions, suggestions) and `write.js` (page, playback, saving). The band is Improvise's `arrange`; a segment may bring its own `bass` and `voicing`. Chords are saved by name, so every `suffix` in `TYPES` must survive `parse(name(chord))` and match `CHORD` in `ideas.py`. `ideas.py` keeps each idea in its own folder below `Ideas/`, outside the songs, and refuses a save whose `revision` is out of date. Those folders may hold the user's Logic projects: never delete or replace anything there except `idea.json`, `<name>.mid`, and `chords.txt`. `cover/tests/test_chord_library.py` runs the rules through `osascript`.

**Lyrics.** `lyrics.js` drives the Live page. `lyrics_search.py` asks LRCLIB only after the user searches, with only the title and artist. `lyric_timing.py` moves found times to fit the Vocals stem (`line_up`, which must return no shift when unsure) and times plain words with `lyric-align` (`cover lyrics`). Guessed times are listed in `settings.unsure` of `performance.json` by their time in seconds, so a line is no longer unsure once its time changes. New times must reset `practice_offset_seconds`. `clean_lyrics` in `lyrics.py` is the only place that removes labels and web page text.

**Navigation.** `showView(id)` switches pages. `SONG_VIEWS` lists the pages of the Songs area; the song bar shows only there. `--bar` in the CSS is the height of the header and changes with it.

Project names and media paths from requests must go through `_project_folder` / `resolve_project_media`, which block path traversal.

**Export pipeline** (`audio_pipeline.py`, measurements in `audio_probe.py`). Invariants:
- Source audio and stems are never modified, trimmed, normalized, or limited. Volume matching (`loudness.py`) is one fixed gain per song: applied by the page during playback, and in exports only with `--match-volume`. All stems of a song must share the same gain. Silence is only reported. Shorter stems are padded to a common end so everything shares one timeline.
- In the Live profile, the click never goes into the PA backing file, and count-in silence is added to every asset.
- Results are reused when input SHA-256, settings, and version match. Bump `PIPELINE_VERSION` or `ANALYZER_VERSION` when changing output, or stale results will be served.
- `ReadyForLogic/<song>` is a symlink to the latest Recording package; a real file or folder at that path is never replaced.

**Beat.** `beat_grid.py` turns raw detections into the grid and applies `beat.correction.json`. Read beats only through `load_analysis`, which includes the user's correction; `song.analysis.json` holds the uncorrected detection. `downbeat_offset` is the first beat 1, which is often not the first beat. `cover/static/beats.js` holds the editor and `BeatClick`, which queues clicks on the audio clock; do not time clicks with `setTimeout`.

**Hi-hat count-ins.** `count_in.py` stores the user's count-ins in `count-ins.json` and adds the time of every hit to `load_analysis` as `count_ins`; the page and the Live click only play those times. `clickSilent` in `beats.js` and `silent_ranges` in `count_in.py` must agree on where the normal click is silent (`test_count_in.py` compares them).

**Harmony.** `harmony.py` finds tuning, key, and chords. `chord_correction.py` applies `chords.correction.json` in `load_analysis`, after the beat correction; edits are time ranges laid over the detected chords. Chord names can end in any suffix of `chord_correction.SUFFIXES`; keep that list, `chordName` in `chords.js`, and `CHORD_TONES` in `gui_page.py` the same.

**Replacing and removing songs.** `song_files.py` decides what CoverForge can make again (`MADE_AGAIN`) and what is the user's own work. When a feature writes a new file into a project, add it to `MADE_AGAIN`, or a reload will keep it as the user's. Files are first moved aside together, so a failure can put them back.

**ML workers stay out of this environment.** ADTOF (drums), Beat This (beats), and lyric-align (lyrics, optional) are installed separately with `uv tool install` on Python 3.12 and called as subprocesses, so do not add PyTorch as a dependency. ADTOF is required for `cover drums`; musical analysis falls back to a built-in onset tracker without Beat This. See `cover/DRUM_TRANSCRIPTION.md` and `cover/GUI.md` for setup and feature details.

**Configuration** comes from the tracked `config.toml` (workspace, archive drive, and tool paths). `.env` is not read by the code. `audio_pipeline.py`, `audio_probe.py`, `song_analysis.py`, and the GUI pitch preview call `ffmpeg`/`ffprobe` by name and ignore `[tools].ffmpeg`.

## Gotchas

- `cover finish --delete-active` permanently deletes the song folder right after zipping, without verifying the zip.
- `.env`, some `__pycache__` files, and `cover_tools.egg-info/` are tracked despite `.gitignore`, so running or installing the project can dirty the tree. Leave those changes out of commits.
