"""Deterministic metronome beat-grid, subdivisions, tap-tempo, and count-in (AUDIO-01..02)."""
from __future__ import annotations

import io
import math
import struct
import wave
from dataclasses import dataclass
from typing import Sequence

MIN_BPM: float = 20.0
MAX_BPM: float = 300.0
MAX_CLICK_BARS: int = 64
VALID_DENOMINATORS: tuple[int, ...] = (1, 2, 4, 8, 16, 32)


@dataclass(frozen=True)
class TimeSignature:
    """Musical time signature with validation."""

    numerator: int = 4
    denominator: int = 4

    def __post_init__(self) -> None:
        if isinstance(self.numerator, bool) or self.numerator < 1:
            raise ValueError("TimeSignature numerator must be an integer >= 1")
        if isinstance(self.denominator, bool) or self.denominator not in VALID_DENOMINATORS:
            raise ValueError(
                f"TimeSignature denominator must be one of {VALID_DENOMINATORS}"
            )

    def beat_duration_ms(self, bpm: float) -> float:
        """Return duration of one beat in milliseconds given quarter-note BPM."""
        _validate_bpm(bpm)
        return (60_000.0 / bpm) * (4.0 / self.denominator)


@dataclass(frozen=True)
class BeatEvent:
    """Single deterministic metronome event."""

    index: int
    bar: int
    beat: int
    subdivision: int
    timestamp_ms: float
    timestamp_s: float
    accent: str
    is_count_in: bool = False


@dataclass(frozen=True)
class TapTempoResult:
    """Result of deterministic tap-tempo BPM estimation."""

    bpm: float
    average_interval_ms: float
    tap_count: int
    intervals_ms: tuple[float, ...]
    confidence: float


def _validate_bpm(bpm: float) -> None:
    if isinstance(bpm, bool) or not math.isfinite(bpm):
        raise ValueError("bpm must be a finite number")
    if bpm < MIN_BPM or bpm > MAX_BPM:
        raise ValueError(f"bpm must be between {MIN_BPM} and {MAX_BPM}")


def _validate_positive_int(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1")


def _build_grid_events(
    *,
    bpm: float,
    bars: int,
    time_signature: TimeSignature,
    subdivisions: int,
    start_offset_ms: float,
    is_count_in: bool,
    start_index: int = 0,
) -> list[BeatEvent]:
    beat_ms = time_signature.beat_duration_ms(bpm)
    step_ms = beat_ms / subdivisions
    events: list[BeatEvent] = []

    step_counter = 0
    for bar in range(1, bars + 1):
        for beat in range(1, time_signature.numerator + 1):
            for sub in range(1, subdivisions + 1):
                ts_ms = round(start_offset_ms + step_counter * step_ms, 3)
                ts_s = round(ts_ms / 1000.0, 6)
                if beat == 1 and sub == 1:
                    accent = "downbeat"
                elif sub == 1:
                    accent = "beat"
                else:
                    accent = "subdivision"

                events.append(
                    BeatEvent(
                        index=start_index + step_counter,
                        bar=bar,
                        beat=beat,
                        subdivision=sub,
                        timestamp_ms=ts_ms,
                        timestamp_s=ts_s,
                        accent=accent,
                        is_count_in=is_count_in,
                    )
                )
                step_counter += 1

    return events


def generate_beat_grid(
    bpm: float,
    bars: int,
    time_signature: TimeSignature = TimeSignature(4, 4),
    subdivisions: int = 1,
    *,
    start_offset_ms: float = 0.0,
) -> list[BeatEvent]:
    """Generate a deterministic beat grid for ``bars`` bars."""
    _validate_bpm(bpm)
    _validate_positive_int(bars, "bars")
    _validate_positive_int(subdivisions, "subdivisions")
    if isinstance(start_offset_ms, bool) or not math.isfinite(start_offset_ms) or start_offset_ms < 0:
        raise ValueError("start_offset_ms must be a finite number >= 0")

    return _build_grid_events(
        bpm=bpm,
        bars=bars,
        time_signature=time_signature,
        subdivisions=subdivisions,
        start_offset_ms=start_offset_ms,
        is_count_in=False,
    )


def generate_subdivision_timestamps(
    bpm: float,
    beats: int,
    subdivisions: int = 1,
    *,
    start_offset_ms: float = 0.0,
    denominator: int = 4,
) -> list[float]:
    """Return deterministic millisecond timestamps for ``beats * subdivisions`` ticks."""
    _validate_bpm(bpm)
    _validate_positive_int(beats, "beats")
    _validate_positive_int(subdivisions, "subdivisions")
    if isinstance(start_offset_ms, bool) or not math.isfinite(start_offset_ms) or start_offset_ms < 0:
        raise ValueError("start_offset_ms must be a finite number >= 0")

    ts = TimeSignature(numerator=1, denominator=denominator)
    step_ms = ts.beat_duration_ms(bpm) / subdivisions
    total_steps = beats * subdivisions
    return [round(start_offset_ms + i * step_ms, 3) for i in range(total_steps)]


def generate_count_in(
    bpm: float,
    count_in_bars: int = 1,
    time_signature: TimeSignature = TimeSignature(4, 4),
    subdivisions: int = 1,
    *,
    start_offset_ms: float = 0.0,
) -> list[BeatEvent]:
    """Generate deterministic count-in beat events."""
    _validate_bpm(bpm)
    _validate_positive_int(count_in_bars, "count_in_bars")
    _validate_positive_int(subdivisions, "subdivisions")
    if isinstance(start_offset_ms, bool) or not math.isfinite(start_offset_ms) or start_offset_ms < 0:
        raise ValueError("start_offset_ms must be a finite number >= 0")

    return _build_grid_events(
        bpm=bpm,
        bars=count_in_bars,
        time_signature=time_signature,
        subdivisions=subdivisions,
        start_offset_ms=start_offset_ms,
        is_count_in=True,
    )


def generate_grid_with_count_in(
    bpm: float,
    bars: int,
    count_in_bars: int = 1,
    time_signature: TimeSignature = TimeSignature(4, 4),
    subdivisions: int = 1,
    *,
    start_offset_ms: float = 0.0,
) -> list[BeatEvent]:
    """Generate count-in events followed seamlessly by the main beat grid."""
    count_in = generate_count_in(
        bpm=bpm,
        count_in_bars=count_in_bars,
        time_signature=time_signature,
        subdivisions=subdivisions,
        start_offset_ms=start_offset_ms,
    )
    count_in_duration_ms = (
        count_in_bars * time_signature.numerator * time_signature.beat_duration_ms(bpm)
    )
    main_grid = _build_grid_events(
        bpm=bpm,
        bars=bars,
        time_signature=time_signature,
        subdivisions=subdivisions,
        start_offset_ms=start_offset_ms + count_in_duration_ms,
        is_count_in=False,
        start_index=len(count_in),
    )
    return count_in + main_grid


def estimate_tap_tempo(
    timestamps_ms: Sequence[float],
    *,
    min_bpm: float = MIN_BPM,
    max_bpm: float = MAX_BPM,
    max_gap_ms: float = 3000.0,
    round_decimals: int = 2,
) -> TapTempoResult:
    """Estimate BPM deterministically from a sequence of tap timestamps in ms.

    If a gap exceeding ``max_gap_ms`` occurs between consecutive taps, earlier
    taps are discarded and estimation uses the most recent contiguous sequence.
    """
    if len(timestamps_ms) < 2:
        raise ValueError("At least 2 tap timestamps are required")
    if max_gap_ms <= 0 or not math.isfinite(max_gap_ms):
        raise ValueError("max_gap_ms must be a finite number > 0")
    if min_bpm <= 0 or max_bpm < min_bpm:
        raise ValueError("Invalid min_bpm / max_bpm bounds")

    for ts in timestamps_ms:
        if isinstance(ts, bool) or not math.isfinite(ts):
            raise ValueError("All timestamps must be finite numbers")

    for prev, curr in zip(timestamps_ms, timestamps_ms[1:]):
        if curr <= prev:
            raise ValueError("Tap timestamps must be strictly increasing")

    # Keep only the most recent contiguous run within max_gap_ms.
    start_idx = 0
    for idx in range(len(timestamps_ms) - 1, 0, -1):
        if (timestamps_ms[idx] - timestamps_ms[idx - 1]) > max_gap_ms:
            start_idx = idx
            break

    active_taps = timestamps_ms[start_idx:]
    if len(active_taps) < 2:
        raise ValueError("No contiguous tap intervals within max_gap_ms")

    intervals = tuple(
        round(curr - prev, 3) for prev, curr in zip(active_taps, active_taps[1:])
    )
    avg_interval = sum(intervals) / len(intervals)
    raw_bpm = 60_000.0 / avg_interval
    clamped_bpm = max(min_bpm, min(max_bpm, raw_bpm))

    variance = sum((iv - avg_interval) ** 2 for iv in intervals) / len(intervals)
    stddev = math.sqrt(variance)
    cv = stddev / avg_interval if avg_interval > 0 else 1.0
    confidence = round(max(0.0, min(1.0, 1.0 - cv)), 4)

    return TapTempoResult(
        bpm=round(clamped_bpm, round_decimals),
        average_interval_ms=round(avg_interval, 3),
        tap_count=len(active_taps),
        intervals_ms=intervals,
        confidence=confidence,
    )


_CLICK_FREQS_HZ: dict[str, float] = {
    "downbeat": 1200.0,
    "beat": 880.0,
    "subdivision": 660.0,
}

_CLICK_GAINS: dict[str, float] = {
    "downbeat": 1.0,
    "beat": 0.75,
    "subdivision": 0.5,
}


def synthesize_click_track_wav(
    bpm: float,
    bars: int = 4,
    time_signature: TimeSignature = TimeSignature(4, 4),
    subdivisions: int = 1,
    *,
    count_in_bars: int = 0,
    sample_rate: int = 22050,
    click_duration_ms: float = 25.0,
    amplitude: float = 0.7,
) -> bytes:
    """Synthesize a deterministic 16-bit mono PCM WAV click track.

    Click bursts use 1200 Hz (downbeat), 880 Hz (beat), and 660 Hz (subdivision).
    Total bars (``bars + count_in_bars``) are bounded to ``<= MAX_CLICK_BARS`` (64).
    """
    _validate_bpm(bpm)
    _validate_positive_int(bars, "bars")
    _validate_positive_int(subdivisions, "subdivisions")
    if isinstance(count_in_bars, bool) or not isinstance(count_in_bars, int) or count_in_bars < 0:
        raise ValueError("count_in_bars must be an integer >= 0")
    if bars + count_in_bars > MAX_CLICK_BARS:
        raise ValueError(
            f"Total bars ({bars + count_in_bars}) must be <= {MAX_CLICK_BARS}"
        )
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, int) or not (8000 <= sample_rate <= 96000):
        raise ValueError("sample_rate must be an integer between 8000 and 96000")
    if (
        isinstance(click_duration_ms, bool)
        or not math.isfinite(click_duration_ms)
        or not (5.0 <= click_duration_ms <= 200.0)
    ):
        raise ValueError("click_duration_ms must be between 5.0 and 200.0")
    if (
        isinstance(amplitude, bool)
        or not math.isfinite(amplitude)
        or not (0.0 < amplitude <= 1.0)
    ):
        raise ValueError("amplitude must be in (0.0, 1.0]")

    if count_in_bars > 0:
        events = generate_grid_with_count_in(
            bpm=bpm,
            bars=bars,
            count_in_bars=count_in_bars,
            time_signature=time_signature,
            subdivisions=subdivisions,
        )
    else:
        events = generate_beat_grid(
            bpm=bpm,
            bars=bars,
            time_signature=time_signature,
            subdivisions=subdivisions,
        )

    total_bars = bars + count_in_bars
    total_seconds = (
        total_bars * time_signature.numerator * time_signature.beat_duration_ms(bpm)
    ) / 1000.0
    total_samples = max(1, int(round(total_seconds * sample_rate)))
    buffer = [0.0] * total_samples

    click_samples = max(1, int(round((click_duration_ms / 1000.0) * sample_rate)))
    attack_samples = max(1, min(click_samples // 5, int(0.002 * sample_rate)))

    # Precompute click burst per accent type so each event only copies into buffer.
    bursts: dict[str, list[float]] = {}
    for accent, freq in _CLICK_FREQS_HZ.items():
        gain = amplitude * _CLICK_GAINS[accent]
        omega = 2.0 * math.pi * freq / sample_rate
        burst = [0.0] * click_samples
        for i in range(click_samples):
            attack = min(1.0, (i + 1) / attack_samples)
            decay = math.exp(-5.0 * i / click_samples)
            burst[i] = gain * attack * decay * math.sin(omega * i)
        bursts[accent] = burst

    for ev in events:
        start_idx = int(round(ev.timestamp_s * sample_rate))
        if start_idx >= total_samples:
            continue
        burst = bursts[ev.accent]
        end_idx = min(total_samples, start_idx + len(burst))
        for offset in range(end_idx - start_idx):
            buffer[start_idx + offset] += burst[offset]

    pcm_ints = [
        max(-32767, min(32767, int(round(sample * 32767.0))))
        for sample in buffer
    ]
    pcm_bytes = struct.pack(f"<{len(pcm_ints)}h", *pcm_ints)

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return out.getvalue()
