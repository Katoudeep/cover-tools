# Drum-to-MIDI transcription

`cover drums` optionally converts an existing drum stem to a five-class General MIDI file. It does not change or repeat the existing UVR workflow.

## Model environment

The verified worker is ADTOF-PyTorch commit `85c192e78f716ea0b111cc8a5ee4a8f6a3a4f8a9` in an isolated Python 3.12 environment. It can be installed with:

```bash
uv tool install --python 3.12 \
  'git+https://github.com/xavriley/ADTOF-pytorch.git@85c192e78f716ea0b111cc8a5ee4a8f6a3a4f8a9'
```

Cover Tools detects uv's default `~/.local/bin/adtof` location even when it is not on `PATH`. For a different location, point Cover Tools at the worker using one of:

```toml
[tools]
adtof = "/absolute/path/to/adtof-worker/bin/adtof"
```

```bash
export COVER_ADTOF_COMMAND=/absolute/path/to/adtof-worker/bin/adtof
```

or pass `--adtof-command` for a single run. The main Cover Tools environment intentionally does not depend on PyTorch.

## Project workflow

After UVR has written a drum stem below `03_Stems`:

```bash
cover drums --name my-song
```

If more than one filename contains `drum`, select the input explicitly:

```bash
cover drums --name my-song --input /path/to/Drums.wav
```

To transcribe a stem outside a Cover Tools project:

```bash
cover drums --input /path/to/Drums.wav --output /path/to/drums.mid
```

Use `--dry-run` to inspect the worker command (a real run passes ADTOF temporary copies of these paths) and `--force` to replace prior output.

Project output is written to:

```text
03_Stems/MIDI/
├── drums.mid
└── drums.analysis.json
```

## Tempo

The MIDI file stores one constant tempo. Notes are never quantized and keep their absolute time. The tempo comes from the first of these that is available:

1. `--bpm` (the BPM field in the GUI).
2. The beats in `04_DAW_Project/song.analysis.json`, when Beat This produced them.
3. An estimate from the transcribed kick and snare. It can be half or double the real value, so check it.
4. 120 BPM, with a warning.

The command prints the tempo it used. **Set the Logic project to that tempo before importing the MIDI file**, and place the region at the same position as the drum stem. Logic places MIDI notes by beat, not by second, so a different project tempo makes the drums drift from the audio. If the command reports that the song's tempo varies, use Smart Tempo.

Projects analyzed before this version may show a BPM that is up to 2% wrong. Run the musical analysis again before copying that BPM anywhere, or leave the BPM field empty.

## How the audio is used

ADTOF alone returns five drum groups on a 10 ms grid with a fixed velocity. By default, Cover Tools also:

- raises quiet stems and quiet sections to the level the model expects, in a temporary copy;
- moves each hit to the attack in the audio;
- sets velocity from the loudness of each hit;
- separates open and closed hi-hats, ride and crash, and up to three toms.

`--no-refine` turns these off. The stem itself is never changed. If the audio cannot be decoded, the command says so and writes the plain result.

## Missed or extra hits

The five `--thresholds` are kick, snare, toms, hi-hat, cymbals; the defaults are `.22,.24,.32,.22,.30`. Lower one value to catch more hits of that drum, or raise it to remove extra ones. For missing ghost notes, try `.22,.12,.32,.22,.30`.

## Measure accuracy

```bash
# Score a generated file against a version you corrected by hand
cover drums-check --name my-song --reference /path/to/corrected.mid

# Transcribe generated drums with known hits, with and without refinement
cover drums-check --self-test
cover drums-check --self-test --quiet-db 20
```

The report lists precision (100% means no extra hits), recall (100% means no missed hits), timing, and how often the exact note is right. Both MIDI files must start at the same point. The self-test drums are synthetic, and ADTOF confuses their cymbals with hi-hats, so use it to compare versions, not to predict results on real songs.

## Mapping and limitations

| ADTOF class | GM note |
| --- | ---: |
| Kick | 36 |
| Snare | 38 |
| Toms | 47 (45 low and 50 high when separable) |
| Hi-hat | 42 (46 when open) |
| Cymbals | 49 (51 for ride) |

The model does not separate toms, open and closed hi-hats, or crash and ride. Cover Tools estimates these from the audio, and falls back to the first note in the table when it cannot tell. It does not add hits the model missed or remove hits it invented. Keep the original drum stem for comparison.
