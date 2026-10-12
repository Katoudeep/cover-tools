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

Use `--dry-run` to inspect the worker command and `--force` to replace prior output. `--bpm` records a user-confirmed BPM in metadata; it does not quantize notes or construct a tempo map.

Project output is written to:

```text
03_Stems/MIDI/
├── drums.mid
└── drums.analysis.json
```

## Mapping and limitations

| ADTOF class | GM note |
| --- | ---: |
| Kick | 36 |
| Snare | 38 |
| Toms | 47 |
| Hi-hat | 42 |
| Cymbals | 49 |

The base model merges all toms, open/closed hi-hat, and crash/ride cymbals. Its current exporter writes velocity 100. Preserve the original drum stem for comparison, and use Logic Pro Smart Tempo or Beat Mapping when the source tempo varies.
