"""Deterministic pitch tuner, MIDI/note/cents calculator, and tuning presets (AUDIO-03..04)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

DEFAULT_A4_HZ: float = 440.0

NOTE_NAMES_SHARP: tuple[str, ...] = (
    "C",
    "C#",
    "D",
    "D#",
    "E",
    "F",
    "F#",
    "G",
    "G#",
    "A",
    "A#",
    "B",
)
NOTE_NAMES_FLAT: tuple[str, ...] = (
    "C",
    "Db",
    "D",
    "Eb",
    "E",
    "F",
    "Gb",
    "G",
    "Ab",
    "A",
    "Bb",
    "B",
)

_NOTE_TO_SEMITONE: dict[str, int] = {
    "C": 0,
    "C#": 1,
    "DB": 1,
    "D": 2,
    "D#": 3,
    "EB": 3,
    "E": 4,
    "FB": 4,
    "E#": 5,
    "F": 5,
    "F#": 6,
    "GB": 6,
    "G": 7,
    "G#": 8,
    "AB": 8,
    "A": 9,
    "A#": 10,
    "BB": 10,
    "B": 11,
    "CB": 11,
    "B#": 0,
}

_NOTE_RE = re.compile(r"^([A-Ga-g])([#bB]?)(-?\d+)$")

STANDARD_TUNINGS: dict[str, tuple[str, tuple[str, ...]]] = {
    "guitar_standard": ("electric_guitar", ("E2", "A2", "D3", "G3", "B3", "E4")),
    "guitar_drop_d": ("electric_guitar", ("D2", "A2", "D3", "G3", "B3", "E4")),
    "guitar_half_step_down": (
        "electric_guitar",
        ("Eb2", "Ab2", "Db3", "Gb3", "Bb3", "Eb4"),
    ),
    "bass_4_standard": ("electric_bass", ("E1", "A1", "D2", "G2")),
    "bass_5_standard": ("electric_bass", ("B0", "E1", "A1", "D2", "G2")),
    "ukulele_standard": ("ukulele", ("G4", "C4", "E4", "A4")),
    "violin_standard": ("violin", ("G3", "D4", "A4", "E5")),
}


@dataclass(frozen=True)
class TuningReading:
    """Deterministic pitch analysis result for a frequency in Hz."""

    frequency_hz: float
    midi_note: int
    midi_exact: float
    note_name: str
    octave: int
    full_name: str
    cents_offset: float
    reference_hz: float
    in_tune: bool


@dataclass(frozen=True)
class TuningPreset:
    """Standard instrument tuning reference."""

    name: str
    instrument: str
    strings: tuple[str, ...]
    frequencies_hz: tuple[float, ...]


def _validate_positive_hz(value: float, name: str) -> None:
    if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite number > 0")


def midi_to_frequency(midi_note: float, *, a4_hz: float = DEFAULT_A4_HZ) -> float:
    """Convert a MIDI note number (integer or fractional) to frequency in Hz."""
    _validate_positive_hz(a4_hz, "a4_hz")
    if isinstance(midi_note, bool) or not math.isfinite(midi_note):
        raise ValueError("midi_note must be a finite number")
    return a4_hz * (2.0 ** ((midi_note - 69.0) / 12.0))


def frequency_to_midi(frequency_hz: float, *, a4_hz: float = DEFAULT_A4_HZ) -> float:
    """Convert a frequency in Hz to a continuous MIDI note number."""
    _validate_positive_hz(frequency_hz, "frequency_hz")
    _validate_positive_hz(a4_hz, "a4_hz")
    return 69.0 + 12.0 * math.log2(frequency_hz / a4_hz)


def midi_to_note_name(
    midi_note: int,
    *,
    prefer_flats: bool = False,
) -> tuple[str, int, str]:
    """Return ``(note_name, octave, full_name)`` for an integer MIDI note."""
    if isinstance(midi_note, bool) or not isinstance(midi_note, int):
        raise ValueError("midi_note must be an integer")
    names = NOTE_NAMES_FLAT if prefer_flats else NOTE_NAMES_SHARP
    note_name = names[midi_note % 12]
    octave = (midi_note // 12) - 1
    return note_name, octave, f"{note_name}{octave}"


def note_name_to_midi(note: str) -> int:
    """Parse a scientific pitch name like ``'A4'`` or ``'Eb3'`` to a MIDI note."""
    match = _NOTE_RE.match(note.strip())
    if not match:
        raise ValueError(f"Invalid note name: {note!r}")
    letter, accidental, octave_str = match.groups()
    key = letter.upper() + accidental.upper()
    if key not in _NOTE_TO_SEMITONE:
        raise ValueError(f"Unsupported note name: {note!r}")
    semitone = _NOTE_TO_SEMITONE[key]
    octave = int(octave_str)
    # Handle enharmonic octave wrap for Cb and B#.
    if key == "CB":
        octave -= 1
    elif key == "B#":
        octave += 1
    return (octave + 1) * 12 + semitone


def analyze_frequency(
    frequency_hz: float,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
    prefer_flats: bool = False,
    tolerance_cents: float = 5.0,
) -> TuningReading:
    """Analyze a measured frequency into nearest note, MIDI, and cents offset."""
    if isinstance(tolerance_cents, bool) or not math.isfinite(tolerance_cents) or tolerance_cents < 0:
        raise ValueError("tolerance_cents must be a finite number >= 0")

    midi_exact = frequency_to_midi(frequency_hz, a4_hz=a4_hz)
    nearest_midi = int(round(midi_exact))
    cents_offset = round((midi_exact - nearest_midi) * 100.0, 2)
    note_name, octave, full_name = midi_to_note_name(
        nearest_midi, prefer_flats=prefer_flats
    )
    reference_hz = round(midi_to_frequency(nearest_midi, a4_hz=a4_hz), 4)

    return TuningReading(
        frequency_hz=round(frequency_hz, 4),
        midi_note=nearest_midi,
        midi_exact=round(midi_exact, 4),
        note_name=note_name,
        octave=octave,
        full_name=full_name,
        cents_offset=cents_offset,
        reference_hz=reference_hz,
        in_tune=abs(cents_offset) <= tolerance_cents,
    )


def get_tuning_preset(
    name: str,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
) -> TuningPreset:
    """Return a standard tuning preset with reference frequencies in Hz."""
    _validate_positive_hz(a4_hz, "a4_hz")
    if name not in STANDARD_TUNINGS:
        raise ValueError(f"Unknown tuning preset: {name!r}")
    instrument, strings = STANDARD_TUNINGS[name]
    freqs = tuple(
        round(midi_to_frequency(note_name_to_midi(s), a4_hz=a4_hz), 4)
        for s in strings
    )
    return TuningPreset(
        name=name,
        instrument=instrument,
        strings=strings,
        frequencies_hz=freqs,
    )


def find_nearest_string(
    frequency_hz: float,
    preset_name: str = "guitar_standard",
    *,
    a4_hz: float = DEFAULT_A4_HZ,
    tolerance_cents: float = 5.0,
) -> dict[str, Any]:
    """Find the closest target string in a tuning preset for ``frequency_hz``."""
    _validate_positive_hz(frequency_hz, "frequency_hz")
    preset = get_tuning_preset(preset_name, a4_hz=a4_hz)

    best_idx = 0
    best_cents = float("inf")
    for idx, target_hz in enumerate(preset.frequencies_hz):
        cents = 1200.0 * math.log2(frequency_hz / target_hz)
        if abs(cents) < abs(best_cents):
            best_cents = cents
            best_idx = idx

    rounded_cents = round(best_cents, 2)
    return {
        "preset": preset.name,
        "string_number": best_idx + 1,
        "target_note": preset.strings[best_idx],
        "target_hz": preset.frequencies_hz[best_idx],
        "measured_hz": round(frequency_hz, 4),
        "cents_offset": rounded_cents,
        "in_tune": abs(rounded_cents) <= tolerance_cents,
    }
