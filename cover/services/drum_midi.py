"""Minimal reading and writing of drum MIDI files, without extra dependencies."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path


TICKS_PER_BEAT = 960
DEFAULT_BPM = 120.0


@dataclass(frozen=True)
class DrumHit:
    time: float
    note: int
    velocity: int = 100


def _read_varlen(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    while True:
        byte = data[position]
        position += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position


def _write_varlen(value: int) -> bytes:
    encoded = [value & 0x7F]
    value >>= 7
    while value:
        encoded.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(encoded))


def read_midi(path: Path) -> tuple[list[DrumHit], float]:
    """Return note-ons in seconds and the first tempo. Raise ValueError if unreadable."""
    data = path.read_bytes()
    try:
        return _parse_midi(data)
    except (IndexError, struct.error) as exc:
        raise ValueError(f"Damaged MIDI file: {path}") from exc


def _parse_midi(data: bytes) -> tuple[list[DrumHit], float]:
    if data[:4] != b"MThd":
        raise ValueError("Not a MIDI file.")
    header_length, _, track_count, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000 or division == 0:
        raise ValueError("SMPTE-timed MIDI files are not supported.")
    position = 8 + header_length
    notes: list[tuple[int, int, int]] = []
    tempos: list[tuple[int, int]] = []
    for _ in range(track_count):
        tag, length = struct.unpack(">4sI", data[position : position + 8])
        position += 8
        end = position + length
        if end > len(data):
            raise ValueError("Truncated MIDI file.")
        if tag != b"MTrk":
            position = end
            continue
        tick = status = 0
        while position < end:
            delta, position = _read_varlen(data, position)
            tick += delta
            if data[position] & 0x80:
                status = data[position]
                position += 1
            if status == 0xFF:
                kind = data[position]
                size, position = _read_varlen(data, position + 1)
                if kind == 0x51 and size == 3:
                    tempos.append((tick, int.from_bytes(data[position : position + 3], "big")))
                position += size
            elif status in (0xF0, 0xF7):
                size, position = _read_varlen(data, position)
                position += size
            elif status & 0xF0 in (0xC0, 0xD0):
                position += 1
            elif status & 0x80:
                note, velocity = data[position], data[position + 1]
                position += 2
                if status & 0xF0 == 0x90 and velocity:
                    notes.append((tick, note, velocity))
            else:
                raise ValueError("Invalid MIDI event.")
        position = end

    tempos.sort()
    notes.sort()
    hits = []
    index = 0
    seconds, last_tick, tempo = 0.0, 0, 500_000
    for tick, note, velocity in notes:
        while index < len(tempos) and tempos[index][0] <= tick:
            change, new_tempo = tempos[index]
            seconds += (change - last_tick) * tempo / division / 1e6
            last_tick, tempo = change, new_tempo
            index += 1
        hits.append(DrumHit(seconds + (tick - last_tick) * tempo / division / 1e6, note, velocity))
    first_tempo = tempos[0][1] if tempos and tempos[0][0] == 0 else 500_000
    return hits, 60e6 / first_tempo


def write_midi(path: Path, hits: list[DrumHit], bpm: float, note_seconds: float = 0.1) -> None:
    """Write drum hits so they keep their absolute time at the given tempo."""
    # The file stores whole microseconds per beat; use that exact value for the
    # ticks too, otherwise the rounding would accumulate into drift.
    tempo = min(0xFFFFFF, max(1, round(60e6 / bpm)))
    ticks_per_second = TICKS_PER_BEAT * 1e6 / tempo
    events: list[tuple[int, int, bytes]] = []
    by_note: dict[int, list[DrumHit]] = {}
    for hit in sorted(hits, key=lambda item: item.time):
        by_note.setdefault(hit.note, []).append(hit)
    for note, note_hits in by_note.items():
        starts = [max(0, round(hit.time * ticks_per_second)) for hit in note_hits]
        for index, (hit, start) in enumerate(zip(note_hits, starts)):
            end = start + max(1, round(note_seconds * ticks_per_second))
            if index + 1 < len(starts):
                if starts[index + 1] <= start:
                    continue
                end = min(end, starts[index + 1])
            velocity = max(1, min(127, hit.velocity))
            events.append((start, 1, bytes((0x99, note, velocity))))
            events.append((end, 0, bytes((0x89, note, 0))))
    events.sort()

    name = b"CoverForge Drums"
    track = bytearray(b"\x00\xff\x03" + _write_varlen(len(name)) + name)
    track += b"\x00\xff\x51\x03" + tempo.to_bytes(3, "big")
    previous = 0
    for tick, _, message in events:
        track += _write_varlen(tick - previous) + message
        previous = tick
    track += b"\x00\xff\x2f\x00"
    path.write_bytes(
        b"MThd" + struct.pack(">IHHH", 6, 0, 1, TICKS_PER_BEAT)
        + b"MTrk" + struct.pack(">I", len(track)) + bytes(track)
    )
