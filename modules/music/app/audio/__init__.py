"""Deterministic audio utilities: metronome and tuner (AUDIO-01..04)."""
from __future__ import annotations

from app.audio.metronome import (
    MAX_BPM,
    MIN_BPM,
    BeatEvent,
    TapTempoResult,
    TimeSignature,
    estimate_tap_tempo,
    generate_beat_grid,
    generate_count_in,
    generate_grid_with_count_in,
    generate_subdivision_timestamps,
)
from app.audio.tuner import (
    DEFAULT_A4_HZ,
    STANDARD_TUNINGS,
    TuningPreset,
    TuningReading,
    analyze_frequency,
    find_nearest_string,
    frequency_to_midi,
    get_tuning_preset,
    midi_to_frequency,
    midi_to_note_name,
    note_name_to_midi,
)

__all__ = [
    "BeatEvent",
    "DEFAULT_A4_HZ",
    "MAX_BPM",
    "MIN_BPM",
    "STANDARD_TUNINGS",
    "TapTempoResult",
    "TimeSignature",
    "TuningPreset",
    "TuningReading",
    "analyze_frequency",
    "estimate_tap_tempo",
    "find_nearest_string",
    "frequency_to_midi",
    "generate_beat_grid",
    "generate_count_in",
    "generate_grid_with_count_in",
    "generate_subdivision_timestamps",
    "get_tuning_preset",
    "midi_to_frequency",
    "midi_to_note_name",
    "note_name_to_midi",
]
