"""Deterministic audio DSP metrics, onset BPM estimation, and note attachment (AUDIO-03)."""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any, Sequence

from app.audio.metronome import MAX_BPM, MIN_BPM
from app.audio.tuner import (
    DEFAULT_A4_HZ,
    analyze_frequency,
    decode_wav_with_info,
    detect_pitch_yin,
)
from app.notes import mutate_note_document

_DBFS_FLOOR: float = -120.0
_CLIP_THRESHOLD: float = 0.999


@dataclass(frozen=True)
class AudioDspAnalysis:
    """Deterministic DSP analysis of a PCM WAV recording."""

    duration_seconds: float
    sample_rate: int
    channels: int
    frame_count: int
    rms_dbfs: float
    peak_dbfs: float
    dynamic_range_db: float
    clipping_detected: bool
    clipped_samples: int
    dominant_frequency_hz: float | None
    dominant_note: str | None
    pitch_stability: float
    voiced_frame_ratio: float
    estimated_bpm: float | None
    bpm_confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "duration_seconds": self.duration_seconds,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "frame_count": self.frame_count,
            "rms_dbfs": self.rms_dbfs,
            "peak_dbfs": self.peak_dbfs,
            "dynamic_range_db": self.dynamic_range_db,
            "clipping_detected": self.clipping_detected,
            "clipped_samples": self.clipped_samples,
            "dominant_frequency_hz": self.dominant_frequency_hz,
            "dominant_note": self.dominant_note,
            "pitch_stability": self.pitch_stability,
            "voiced_frame_ratio": self.voiced_frame_ratio,
            "estimated_bpm": self.estimated_bpm,
            "bpm_confidence": self.bpm_confidence,
        }


def _linear_to_dbfs(amplitude: float) -> float:
    if amplitude <= 0.0:
        return _DBFS_FLOOR
    return max(_DBFS_FLOOR, round(20.0 * math.log10(amplitude), 2))


def _estimate_bpm_onset_autocorr(
    samples: Sequence[float],
    sample_rate: int,
    *,
    min_bpm: float = max(40.0, MIN_BPM),
    max_bpm: float = min(240.0, MAX_BPM),
) -> tuple[float | None, float]:
    """Estimate tempo in BPM using log-energy onset flux and autocorrelation."""
    hop_samples = max(1, int(round(0.010 * sample_rate)))  # ~10 ms hop
    frame_samples = hop_samples * 2
    n = len(samples)
    if n < frame_samples * 4:
        return None, 0.0

    energies: list[float] = []
    for start in range(0, n - frame_samples + 1, hop_samples):
        frame = samples[start : start + frame_samples]
        mean_sq = sum(x * x for x in frame) / frame_samples
        energies.append(math.log1p(1000.0 * mean_sq))

    if len(energies) < 8:
        return None, 0.0

    flux = [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    ac0 = sum(f * f for f in flux)
    if ac0 <= 1e-12:
        return None, 0.0

    hop_seconds = hop_samples / sample_rate
    min_lag = max(1, int(round(60.0 / (max_bpm * hop_seconds))))
    max_lag = min(len(flux) // 2, int(round(60.0 / (min_bpm * hop_seconds))))
    if max_lag <= min_lag:
        return None, 0.0

    best_lag = min_lag
    best_ac = -1.0
    m = len(flux)
    for lag in range(min_lag, max_lag + 1):
        # Normalized autocorrelation at lag
        ac = sum(flux[i] * flux[i + lag] for i in range(m - lag))
        norm = ac / ac0
        if norm > best_ac:
            best_ac = norm
            best_lag = lag

    if best_ac < 0.05:
        return None, round(max(0.0, best_ac), 4)

    bpm = round(60.0 / (best_lag * hop_seconds), 1)
    confidence = round(max(0.0, min(1.0, best_ac)), 4)
    return bpm, confidence


def analyze_recording_wav(
    wav_bytes: bytes,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
    prefer_flats: bool = False,
) -> AudioDspAnalysis:
    """Run deterministic DSP analysis on PCM WAV bytes."""
    samples, sample_rate, channels = decode_wav_with_info(wav_bytes)
    frame_count = len(samples)
    duration = round(frame_count / sample_rate, 4)

    sum_sq = 0.0
    peak = 0.0
    clipped = 0
    for x in samples:
        ax = abs(x)
        sum_sq += x * x
        if ax > peak:
            peak = ax
        if ax >= _CLIP_THRESHOLD:
            clipped += 1

    rms = math.sqrt(sum_sq / frame_count)
    rms_dbfs = _linear_to_dbfs(rms)
    peak_dbfs = _linear_to_dbfs(peak)
    dynamic_range_db = round(max(0.0, peak_dbfs - rms_dbfs), 2)

    # Windowed YIN pitch tracking (up to ~16 evenly spaced windows for speed)
    win_len = min(frame_count, max(int(0.10 * sample_rate), 2048))
    step = max(win_len // 2, (frame_count - win_len) // 15) if frame_count > win_len else win_len
    total_windows = 0
    pitches: list[float] = []
    if frame_count <= win_len:
        total_windows = 1
        res = detect_pitch_yin(samples, sample_rate)
        if res is not None:
            pitches.append(res[0])
    else:
        for start in range(0, frame_count - win_len + 1, max(1, step)):
            total_windows += 1
            res = detect_pitch_yin(samples[start : start + win_len], sample_rate)
            if res is not None:
                pitches.append(res[0])

    voiced_ratio = round(len(pitches) / total_windows, 4) if total_windows > 0 else 0.0
    if pitches:
        dominant_freq = round(statistics.median(pitches), 4)
        reading = analyze_frequency(
            dominant_freq,
            a4_hz=a4_hz,
            prefer_flats=prefer_flats,
        )
        dominant_note = reading.full_name
        if len(pitches) == 1:
            pitch_stability = 1.0
        else:
            cents_devs = [
                abs(1200.0 * math.log2(f / dominant_freq))
                for f in pitches
                if f > 0 and dominant_freq > 0
            ]
            mean_dev = sum(cents_devs) / len(cents_devs) if cents_devs else 0.0
            pitch_stability = round(max(0.0, min(1.0, 1.0 - (mean_dev / 50.0))), 4)
    else:
        dominant_freq = None
        dominant_note = None
        pitch_stability = 0.0

    estimated_bpm, bpm_confidence = _estimate_bpm_onset_autocorr(samples, sample_rate)

    return AudioDspAnalysis(
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        frame_count=frame_count,
        rms_dbfs=rms_dbfs,
        peak_dbfs=peak_dbfs,
        dynamic_range_db=dynamic_range_db,
        clipping_detected=clipped > 0,
        clipped_samples=clipped,
        dominant_frequency_hz=dominant_freq,
        dominant_note=dominant_note,
        pitch_stability=pitch_stability,
        voiced_frame_ratio=voiced_ratio,
        estimated_bpm=estimated_bpm,
        bpm_confidence=bpm_confidence,
    )


def attach_dsp_analysis_to_note(
    note_markdown: str,
    analysis: AudioDspAnalysis,
    *,
    audio_ref: str | None = None,
) -> str:
    """Attach DSP analysis metrics to a markdown note's frontmatter, body, and ``_schema``."""
    payload = analysis.to_dict()
    if audio_ref is not None:
        payload["audio_ref"] = audio_ref

    lines = [
        f"- **Duration:** {analysis.duration_seconds}s ({analysis.sample_rate} Hz, {analysis.channels} ch)",
        f"- **RMS Level:** {analysis.rms_dbfs} dBFS",
        f"- **Peak Level:** {analysis.peak_dbfs} dBFS",
        f"- **Dynamic Range:** {analysis.dynamic_range_db} dB",
        f"- **Clipping Detected:** {'Yes' if analysis.clipping_detected else 'No'} ({analysis.clipped_samples} samples)",
    ]
    if analysis.dominant_note is not None and analysis.dominant_frequency_hz is not None:
        lines.append(
            f"- **Dominant Pitch:** {analysis.dominant_note} ({analysis.dominant_frequency_hz} Hz, stability {analysis.pitch_stability})"
        )
    if analysis.estimated_bpm is not None:
        lines.append(
            f"- **Estimated Tempo:** {analysis.estimated_bpm} BPM (confidence {analysis.bpm_confidence})"
        )
    if audio_ref is not None:
        lines.append(f"- **Audio Reference:** {audio_ref}")

    return mutate_note_document(
        note_markdown,
        frontmatter_updates={"audio_analysis": payload},
        schema_updates={"audio_analysis": payload},
        section_heading="## Audio DSP Analysis",
        section_content="\n".join(lines),
        section_mode="replace",
    )
