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

- A persistent current-project selector and at-a-glance readiness overview
- New project creation from a YouTube URL
- UVR stem preparation
- Drum-to-MIDI transcription from a project or existing stem
- Project ZIP/archive creation
- Environment diagnostics
- Background execution with live command output
- Source-song playback directly from the project
- Synchronized stem playback with per-stem mute, solo, and volume controls
- Drum MIDI preview through a built-in local synthesized drum kit
- Clear background-job summaries with optional technical details
- Local tempo and musical-key estimation
- Study playback with synchronized speed, metronome, tap tempo, and A/B loops

## Listening workspace

Choose a project in the header and open **Review**. The selected project is
remembered when the page is refreshed.

- **Downloaded song** plays the source file from `01_Source_Audio`.
- **Stem mixer** loads audio files from `03_Stems`. Play, pause, stop, and seek are shared across all stems; each stem can be muted, soloed, or adjusted independently.
- **MIDI drum preview** follows the same playhead and renders `.mid` drum-channel notes using built-in kick, snare, hi-hat, tom, and cymbal voices. Each instrument group can be enabled or disabled.

## Song analysis and Study mode

Select a project and use **Analyze song** on Overview to estimate its tempo and
musical key. Results are written to `04_DAW_Project/song.analysis.json`. Tempo
and key detection are estimates: use the editable tempo field or **Tap tempo**
when a song is interpreted at half or double time.

Review includes a Study section:

- Slow every stem together from 50% to 125% speed.
- Keep **Preserve pitch** enabled for clean slow practice, or disable it for the
  tape-style effect where slowing also lowers pitch.
- Turn on the synchronized metronome and edit or tap the tempo.
- Set loop A and B at the current playhead to repeat a difficult section.

Study controls affect preview playback only. They never modify the source or
stem files.

Audio and MIDI are served only from the selected project through the local `127.0.0.1` server. The GUI does not upload these files.

Archive deletion remains disabled unless its checkbox is explicitly selected and the browser confirmation is accepted.
