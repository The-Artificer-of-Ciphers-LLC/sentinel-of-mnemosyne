"""Deterministic pitch tuner, MIDI/note/cents calculator, and tuning presets (AUDIO-03..04)."""
from __future__ import annotations

import base64
import binascii
import io
import math
import os
import re
import statistics
import struct
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

DEFAULT_A4_HZ: float = 440.0
MAX_AUDIO_BYTES: int = 10 * 1024 * 1024
MAX_AUDIO_SECONDS: float = 120.0
YIN_MIN_FREQ_HZ: float = 40.0
YIN_MAX_FREQ_HZ: float = 2000.0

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


@dataclass(frozen=True)
class AudioPitchAnalysis:
    """Pitch analysis result from a WAV recording."""

    detected: bool
    frequency_hz: float | None
    confidence: float
    midi_note: int | None
    midi_exact: float | None
    note_name: str | None
    octave: int | None
    full_name: str | None
    cents_offset: float | None
    reference_hz: float | None
    in_tune: bool | None
    nearest_string: dict[str, Any] | None
    sample_rate: int
    duration_seconds: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "frequency_hz": self.frequency_hz,
            "confidence": self.confidence,
            "midi_note": self.midi_note,
            "midi_exact": self.midi_exact,
            "note_name": self.note_name,
            "octave": self.octave,
            "full_name": self.full_name,
            "cents_offset": self.cents_offset,
            "reference_hz": self.reference_hz,
            "in_tune": self.in_tune,
            "nearest_string": self.nearest_string,
            "sample_rate": self.sample_rate,
            "duration_seconds": self.duration_seconds,
        }


def _default_audio_roots() -> tuple[str, ...]:
    configured = os.environ.get("MUSIC_ALLOWED_MEDIA_ROOTS", "")
    if configured.strip():
        return tuple(p.strip() for p in configured.split(os.pathsep) if p.strip())
    return ("/vault", "/tmp", tempfile.gettempdir())


def _resolve_contained_audio_path(
    raw_str: str,
    roots: tuple[str | Path, ...],
) -> Path:
    resolved_str = os.path.realpath(raw_str)
    for candidate_root in roots:
        base = os.path.realpath(str(candidate_root))
        if resolved_str == base:
            return Path(base)
        if resolved_str.startswith(base + os.sep):
            return Path(resolved_str)
    raise ValueError(f"Audio path {resolved_str} is outside allowed directories")


def validate_audio_path(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    max_bytes: int = MAX_AUDIO_BYTES,
) -> Path:
    """Validate that an audio file path is safe, bounded, and a readable .wav file."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be > 0")
    raw_str = str(path)
    if not raw_str or "\x00" in raw_str:
        raise ValueError("Invalid null byte in audio path")
    if ".." in Path(raw_str).parts:
        raise ValueError(f"Path traversal not allowed: {path!r}")

    roots = (base_dir,) if base_dir is not None else _default_audio_roots()
    resolved = _resolve_contained_audio_path(raw_str, roots)
    if resolved.suffix.lower() != ".wav":
        raise ValueError(f"Unsupported audio extension {resolved.suffix!r}; expected '.wav'")
    if not resolved.exists() or not resolved.is_file():
        raise ValueError(f"Audio file does not exist: {resolved}")

    size = resolved.stat().st_size
    if size == 0:
        raise ValueError("Audio file is empty")
    if size > max_bytes:
        raise ValueError(f"Audio file exceeds max size ({size} > {max_bytes} bytes)")
    return resolved


def decode_base64_wav(
    audio_base64: str,
    *,
    max_bytes: int = MAX_AUDIO_BYTES,
) -> bytes:
    """Decode base64-encoded WAV payload while enforcing ``max_bytes``."""
    stripped = audio_base64.strip()
    if not stripped:
        raise ValueError("audio_base64 must not be empty")
    if stripped.startswith("data:") and "," in stripped:
        stripped = stripped.split(",", 1)[1]
    # Fast pre-check before allocating full decoded buffer
    approx_bytes = (len(stripped) * 3) // 4
    if approx_bytes > max_bytes + 4:
        raise ValueError(
            f"Encoded audio payload exceeds max size ({approx_bytes} > {max_bytes} bytes)"
        )
    try:
        raw = base64.b64decode(stripped, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 audio payload: {exc}") from exc
    if not raw:
        raise ValueError("Decoded audio payload is empty")
    if len(raw) > max_bytes:
        raise ValueError(
            f"Decoded audio payload exceeds max size ({len(raw)} > {max_bytes} bytes)"
        )
    return raw


def decode_wav_with_info(
    wav_bytes: bytes,
    *,
    max_bytes: int = MAX_AUDIO_BYTES,
    max_seconds: float = MAX_AUDIO_SECONDS,
) -> tuple[list[float], int, int]:
    """Decode PCM WAV bytes into ``(mono_samples, sample_rate, channels)``."""
    if not isinstance(wav_bytes, (bytes, bytearray)):
        raise ValueError("wav_bytes must be bytes")
    if len(wav_bytes) == 0:
        raise ValueError("WAV payload is empty")
    if len(wav_bytes) > max_bytes:
        raise ValueError(
            f"WAV payload exceeds max size ({len(wav_bytes)} > {max_bytes} bytes)"
        )

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            nchannels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            comptype = wf.getcomptype()
            raw_frames = wf.readframes(nframes)
    except (wave.Error, EOFError, struct.error) as exc:
        raise ValueError(f"Invalid WAV file: {exc}") from exc

    if comptype != "NONE":
        raise ValueError(f"Unsupported compressed WAV format: {comptype}")
    if nchannels < 1:
        raise ValueError(f"Invalid channel count: {nchannels}")
    if framerate <= 0:
        raise ValueError(f"Invalid sample rate: {framerate}")
    if sampwidth not in (1, 2, 3, 4):
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")
    if nframes <= 0:
        raise ValueError("WAV file contains no audio frames")

    duration = nframes / framerate
    if duration > max_seconds:
        raise ValueError(
            f"Audio duration ({duration:.2f}s) exceeds max allowed ({max_seconds:.2f}s)"
        )

    total_samples = nframes * nchannels
    expected_bytes = total_samples * sampwidth
    if len(raw_frames) < expected_bytes:
        raise ValueError("Truncated WAV audio frames")

    if sampwidth == 1:
        floats = [(b - 128) / 128.0 for b in raw_frames[:expected_bytes]]
    elif sampwidth == 2:
        ints = struct.unpack(f"<{total_samples}h", raw_frames[:expected_bytes])
        floats = [s / 32768.0 for s in ints]
    elif sampwidth == 3:
        raw_slice = raw_frames[:expected_bytes]
        floats = []
        for idx in range(0, expected_bytes, 3):
            val = int.from_bytes(raw_slice[idx : idx + 3], "little", signed=True)
            floats.append(val / 8388608.0)
    else:  # sampwidth == 4
        ints = struct.unpack(f"<{total_samples}i", raw_frames[:expected_bytes])
        floats = [s / 2147483648.0 for s in ints]

    if nchannels == 1:
        return floats, framerate, 1

    mono = [
        sum(floats[i : i + nchannels]) / nchannels
        for i in range(0, len(floats), nchannels)
    ]
    return mono, framerate, nchannels


def decode_wav_mono(
    wav_bytes: bytes,
    *,
    max_bytes: int = MAX_AUDIO_BYTES,
    max_seconds: float = MAX_AUDIO_SECONDS,
) -> tuple[list[float], int]:
    """Decode PCM WAV bytes into normalized mono float samples in [-1.0, 1.0]."""
    mono, sample_rate, _ = decode_wav_with_info(
        wav_bytes,
        max_bytes=max_bytes,
        max_seconds=max_seconds,
    )
    return mono, sample_rate


def detect_pitch_yin(
    samples: Sequence[float],
    sample_rate: int,
    *,
    min_freq: float = YIN_MIN_FREQ_HZ,
    max_freq: float = YIN_MAX_FREQ_HZ,
    threshold: float = 0.15,
    silence_rms: float = 1e-4,
) -> tuple[float, float] | None:
    """Detect fundamental pitch using the YIN algorithm (CMNDF + parabolic interpolation).

    Returns ``(frequency_hz, confidence)`` or ``None`` if unvoiced/silent.
    """
    if sample_rate <= 0:
        raise ValueError("sample_rate must be > 0")
    if min_freq <= 0 or max_freq <= min_freq:
        raise ValueError("Invalid min_freq / max_freq bounds")

    n = len(samples)
    min_tau = max(2, int(math.floor(sample_rate / max_freq)))
    max_tau = int(math.ceil(sample_rate / min_freq))
    if n < max_tau + 4:
        return None

    # Integration window W: at least one full period of min_freq, capped for speed.
    window_size = min(n - max_tau - 1, max(max_tau, min(2048, n // 2)))
    if window_size < min_tau + 2:
        return None

    base = list(samples[:window_size])
    rms = math.sqrt(sum(x * x for x in base) / window_size)
    if rms < silence_rms:
        return None

    sample_list = samples if isinstance(samples, list) else list(samples)

    # Difference function d(tau) and CMNDF d'(tau)
    cmndf = [1.0] * (max_tau + 1)
    running_sum = 0.0
    for tau in range(1, max_tau + 1):
        shifted = sample_list[tau : tau + window_size]
        diff = sum((a - b) * (a - b) for a, b in zip(base, shifted))
        running_sum += diff
        cmndf[tau] = (diff * tau / running_sum) if running_sum > 1e-18 else 1.0

    # Absolute threshold search for first local minimum below threshold
    tau_best: int | None = None
    tau = min_tau
    while tau <= max_tau:
        if cmndf[tau] < threshold:
            while tau + 1 <= max_tau and cmndf[tau + 1] < cmndf[tau]:
                tau += 1
            tau_best = tau
            break
        tau += 1

    # Fallback to global minimum in [min_tau, max_tau] if moderately periodic
    if tau_best is None:
        best_val = 1.0
        best_idx = min_tau
        for idx in range(min_tau, max_tau + 1):
            if cmndf[idx] < best_val:
                best_val = cmndf[idx]
                best_idx = idx
        if best_val > 0.45:
            return None
        tau_best = best_idx

    # Parabolic interpolation around tau_best
    tau_refined = float(tau_best)
    if 1 <= tau_best < max_tau:
        s0 = cmndf[tau_best - 1]
        s1 = cmndf[tau_best]
        s2 = cmndf[tau_best + 1]
        denom = 2.0 * (s0 - 2.0 * s1 + s2)
        if abs(denom) > 1e-12:
            delta = (s0 - s2) / denom
            if abs(delta) < 1.0:
                tau_refined = tau_best + delta

    if tau_refined <= 0:
        return None

    freq_hz = sample_rate / tau_refined
    if freq_hz < min_freq * 0.95 or freq_hz > max_freq * 1.05:
        return None

    confidence = round(max(0.0, min(1.0, 1.0 - cmndf[tau_best])), 4)
    return round(freq_hz, 4), confidence


def analyze_audio_pitch(
    wav_bytes: bytes,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
    prefer_flats: bool = False,
    tolerance_cents: float = 5.0,
    preset_name: str | None = None,
) -> AudioPitchAnalysis:
    """Decode WAV bytes, detect dominant pitch with YIN, and return tuning analysis."""
    _validate_positive_hz(a4_hz, "a4_hz")
    samples, sample_rate = decode_wav_mono(wav_bytes)
    duration = round(len(samples) / sample_rate, 4)

    # Evaluate across up to 5 evenly spaced windows and take median pitch of voiced frames.
    win_len = min(len(samples), max(int(0.12 * sample_rate), 2048))
    detections: list[tuple[float, float]] = []
    if len(samples) <= win_len:
        res = detect_pitch_yin(samples, sample_rate)
        if res is not None:
            detections.append(res)
    else:
        step = max(1, (len(samples) - win_len) // 4)
        for start in range(0, len(samples) - win_len + 1, step):
            res = detect_pitch_yin(samples[start : start + win_len], sample_rate)
            if res is not None:
                detections.append(res)
            if len(detections) >= 5:
                break

    if not detections:
        return AudioPitchAnalysis(
            detected=False,
            frequency_hz=None,
            confidence=0.0,
            midi_note=None,
            midi_exact=None,
            note_name=None,
            octave=None,
            full_name=None,
            cents_offset=None,
            reference_hz=None,
            in_tune=None,
            nearest_string=None,
            sample_rate=sample_rate,
            duration_seconds=duration,
        )

    median_freq = statistics.median(f for f, _ in detections)
    avg_conf = round(sum(c for _, c in detections) / len(detections), 4)
    reading = analyze_frequency(
        median_freq,
        a4_hz=a4_hz,
        prefer_flats=prefer_flats,
        tolerance_cents=tolerance_cents,
    )
    nearest = (
        find_nearest_string(
            reading.frequency_hz,
            preset_name=preset_name,
            a4_hz=a4_hz,
            tolerance_cents=tolerance_cents,
        )
        if preset_name is not None
        else None
    )

    return AudioPitchAnalysis(
        detected=True,
        frequency_hz=reading.frequency_hz,
        confidence=avg_conf,
        midi_note=reading.midi_note,
        midi_exact=reading.midi_exact,
        note_name=reading.note_name,
        octave=reading.octave,
        full_name=reading.full_name,
        cents_offset=reading.cents_offset,
        reference_hz=reading.reference_hz,
        in_tune=reading.in_tune,
        nearest_string=nearest,
        sample_rate=sample_rate,
        duration_seconds=duration,
    )
