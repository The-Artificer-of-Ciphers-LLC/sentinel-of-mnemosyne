"""Deterministic audio transcription: Goertzel chromagram, chord matching, K-S key, and YIN melody/ABC (AUDIO-04)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

from app.notes import mutate_note_document
from app.audio.tuner import (
    DEFAULT_A4_HZ,
    NOTE_NAMES_FLAT,
    NOTE_NAMES_SHARP,
    decode_wav_mono,
    detect_pitch_yin,
    frequency_to_midi,
    midi_to_frequency,
    midi_to_note_name,
)

# Krumhansl-Schmuckler tonal profiles (C-rooted, 12 pitch classes)
_KS_MAJOR_PROFILE: tuple[float, ...] = (
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88
)
_KS_MINOR_PROFILE: tuple[float, ...] = (
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17
)

# Chord templates: (quality_key, display_suffix, intervals_from_root)
_CHORD_TEMPLATES: tuple[tuple[str, str, tuple[int, ...]], ...] = (
    ("maj", "", (0, 4, 7)),
    ("min", "m", (0, 3, 7)),
    ("7", "7", (0, 4, 7, 10)),
    ("maj7", "maj7", (0, 4, 7, 11)),
    ("m7", "m7", (0, 3, 7, 10)),
    ("dim", "dim", (0, 3, 6)),
    ("sus2", "sus2", (0, 2, 7)),
    ("sus4", "sus4", (0, 5, 7)),
)


@dataclass(frozen=True)
class TranscribedNote:
    """Single quantized melody note detected from audio."""

    start_s: float
    duration_s: float
    midi_note: int
    note_name: str
    frequency_hz: float
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_s": self.start_s,
            "duration_s": self.duration_s,
            "midi_note": self.midi_note,
            "note_name": self.note_name,
            "frequency_hz": self.frequency_hz,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class TranscribedChord:
    """Detected chord segment from chromagram template matching."""

    start_s: float
    duration_s: float
    label: str
    root: str
    quality: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_s": self.start_s,
            "duration_s": self.duration_s,
            "label": self.label,
            "root": self.root,
            "quality": self.quality,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class TranscriptionResult:
    """Complete deterministic transcription result for a WAV recording."""

    duration_seconds: float
    sample_rate: int
    estimated_key: str
    key_confidence: float
    chromagram: tuple[float, ...]
    chords: tuple[TranscribedChord, ...]
    chord_grid: tuple[str, ...]
    melody_notes: tuple[TranscribedNote, ...]
    abc_notation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "duration_seconds": self.duration_seconds,
            "sample_rate": self.sample_rate,
            "estimated_key": self.estimated_key,
            "key_confidence": self.key_confidence,
            "chromagram": list(self.chromagram),
            "chords": [c.to_dict() for c in self.chords],
            "chord_grid": list(self.chord_grid),
            "melody_notes": [n.to_dict() for n in self.melody_notes],
            "abc_notation": self.abc_notation,
        }


def _goertzel_chromagram(
    samples: Sequence[float],
    sample_rate: int,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
) -> list[float]:
    """Compute a 12-bin L2-normalized chromagram across C2..B5 (MIDI 36..83) via Goertzel."""
    n = len(samples)
    if n == 0:
        return [0.0] * 12

    # Decimate to ~8-11 kHz for speed; B5 is ~988 Hz so Nyquist >= 4 kHz is plenty.
    decim = max(1, sample_rate // 8000)
    if decim > 1:
        block = samples[::decim]
        eff_sr = sample_rate / decim
    else:
        block = samples
        eff_sr = float(sample_rate)

    # Cap block length to 1600 samples for deterministic O(1)-bounded per-frame cost.
    if len(block) > 1600:
        block = block[:1600]

    # Apply Hann-like energy or direct Goertzel across MIDI 36 (C2) .. 83 (B5)
    chroma = [0.0] * 12
    for midi in range(36, 84):
        freq = midi_to_frequency(midi, a4_hz=a4_hz)
        if freq >= eff_sr * 0.45:
            continue
        omega = 2.0 * math.pi * freq / eff_sr
        coeff = 2.0 * math.cos(omega)
        q1 = 0.0
        q2 = 0.0
        for x in block:
            q0 = coeff * q1 - q2 + x
            q2 = q1
            q1 = q0
        power = max(0.0, q1 * q1 + q2 * q2 - coeff * q1 * q2)
        chroma[midi % 12] += math.sqrt(power)

    norm = math.sqrt(sum(v * v for v in chroma))
    if norm <= 1e-12:
        return [0.0] * 12
    return [v / norm for v in chroma]


def _match_chord(
    chroma: Sequence[float],
    *,
    prefer_flats: bool = False,
) -> tuple[str, str, str, float] | None:
    """Match a 12-bin normalized chromagram to the best chord template."""
    norm_c = math.sqrt(sum(v * v for v in chroma))
    if norm_c <= 1e-9:
        return None

    names = NOTE_NAMES_FLAT if prefer_flats else NOTE_NAMES_SHARP
    best_score = -1.0
    best_match: tuple[str, str, str, float] | None = None

    for root_pc in range(12):
        root_name = names[root_pc]
        for quality, suffix, intervals in _CHORD_TEMPLATES:
            dot = sum(chroma[(root_pc + iv) % 12] for iv in intervals)
            score = dot / (norm_c * math.sqrt(len(intervals)))
            if score > best_score:
                best_score = score
                best_match = (
                    f"{root_name}{suffix}",
                    root_name,
                    quality,
                    round(max(0.0, min(1.0, score)), 4),
                )

    if best_match is None or best_score < 0.5:
        return None
    return best_match


def _pearson_corr(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x <= 1e-12 or den_y <= 1e-12:
        return 0.0
    return num / (den_x * den_y)


def _estimate_key_krumhansl(
    chroma: Sequence[float],
    *,
    prefer_flats: bool = False,
) -> tuple[str, float]:
    """Estimate musical key using Krumhansl-Schmuckler tonal profiles."""
    if sum(chroma) <= 1e-9:
        return "C major", 0.0

    names = NOTE_NAMES_FLAT if prefer_flats else NOTE_NAMES_SHARP
    best_corr = -2.0
    best_key = "C major"

    for root_pc in range(12):
        rotated = [chroma[(root_pc + i) % 12] for i in range(12)]
        corr_maj = _pearson_corr(rotated, _KS_MAJOR_PROFILE)
        if corr_maj > best_corr:
            best_corr = corr_maj
            best_key = f"{names[root_pc]} major"

        corr_min = _pearson_corr(rotated, _KS_MINOR_PROFILE)
        if corr_min > best_corr:
            best_corr = corr_min
            best_key = f"{names[root_pc]} minor"

    confidence = round(max(0.0, min(1.0, (best_corr + 1.0) / 2.0)), 4)
    return best_key, confidence


def _midi_to_abc_token(midi_note: int, *, prefer_flats: bool = False) -> str:
    """Convert a MIDI note number to an ABC notation pitch token."""
    pc = midi_note % 12
    octave = (midi_note // 12) - 1
    sharp_tokens = ("C", "^C", "D", "^D", "E", "F", "^F", "G", "^G", "A", "^A", "B")
    flat_tokens = ("C", "_D", "D", "_E", "E", "F", "_G", "G", "_A", "A", "_B", "B")
    base = flat_tokens[pc] if prefer_flats else sharp_tokens[pc]

    if octave >= 5:
        accidental = base[:-1]
        letter = base[-1].lower()
        ticks = "'" * (octave - 5)
        return f"{accidental}{letter}{ticks}"
    if octave == 4:
        return base
    commas = "," * (4 - octave)
    return f"{base}{commas}"


def _format_abc_key(estimated_key: str) -> str:
    parts = estimated_key.split()
    if len(parts) == 2 and parts[1].lower() == "minor":
        return f"{parts[0]}m"
    return parts[0] if parts else "C"


def _render_abc_notation(
    notes: Sequence[TranscribedNote],
    estimated_key: str,
    *,
    prefer_flats: bool = False,
) -> str:
    abc_key = _format_abc_key(estimated_key)
    header = [
        "X:1",
        "T:Transcribed Melody",
        "M:4/4",
        "L:1/8",
        f"K:{abc_key}",
    ]
    if not notes:
        return "\n".join([*header, "z8 |"])

    tokens: list[str] = []
    for note in notes:
        tok = _midi_to_abc_token(note.midi_note, prefer_flats=prefer_flats)
        units = max(1, min(16, int(round(note.duration_s / 0.125))))
        tokens.append(f"{tok}{units if units > 1 else ''}")

    bars: list[str] = []
    for idx in range(0, len(tokens), 4):
        bars.append(" ".join(tokens[idx : idx + 4]))
    body = " | ".join(bars) + " |]"
    return "\n".join([*header, body])


def transcribe_wav(
    wav_bytes: bytes,
    *,
    a4_hz: float = DEFAULT_A4_HZ,
    prefer_flats: bool = False,
) -> TranscriptionResult:
    """Transcribe a WAV recording into chromagram, chords, key, melody notes, and ABC."""
    samples, sample_rate = decode_wav_mono(wav_bytes)
    total_frames = len(samples)
    duration = round(total_frames / sample_rate, 4)

    # 1. Frame-wise Goertzel chromagram & chord matching (0.25s frames)
    chord_win = max(1, int(round(0.25 * sample_rate)))
    global_chroma = [0.0] * 12
    voiced_chromas = 0
    raw_chords: list[tuple[float, float, str, str, str, float]] = []

    for start in range(0, total_frames, chord_win):
        frame = samples[start : min(total_frames, start + chord_win)]
        if len(frame) < max(32, sample_rate // 40):
            continue
        rms = math.sqrt(sum(x * x for x in frame) / len(frame))
        if rms < 1e-4:
            continue
        chroma = _goertzel_chromagram(frame, sample_rate, a4_hz=a4_hz)
        for i in range(12):
            global_chroma[i] += chroma[i]
        voiced_chromas += 1

        match = _match_chord(chroma, prefer_flats=prefer_flats)
        if match is not None:
            label, root, quality, conf = match
            t_start = round(start / sample_rate, 3)
            t_dur = round(len(frame) / sample_rate, 3)
            raw_chords.append((t_start, t_dur, label, root, quality, conf))

    # Merge consecutive identical chords
    chords: list[TranscribedChord] = []
    for t_start, t_dur, label, root, quality, conf in raw_chords:
        if chords and chords[-1].label == label:
            prev = chords[-1]
            merged_dur = round(prev.duration_s + t_dur, 3)
            merged_conf = round((prev.confidence + conf) / 2.0, 4)
            chords[-1] = TranscribedChord(
                start_s=prev.start_s,
                duration_s=merged_dur,
                label=label,
                root=root,
                quality=quality,
                confidence=merged_conf,
            )
        else:
            chords.append(
                TranscribedChord(
                    start_s=t_start,
                    duration_s=t_dur,
                    label=label,
                    root=root,
                    quality=quality,
                    confidence=conf,
                )
            )

    if voiced_chromas > 0:
        avg_chroma = [v / voiced_chromas for v in global_chroma]
        norm = math.sqrt(sum(v * v for v in avg_chroma))
        norm_chroma = tuple(round(v / norm, 4) if norm > 1e-12 else 0.0 for v in avg_chroma)
    else:
        norm_chroma = tuple([0.0] * 12)

    estimated_key, key_confidence = _estimate_key_krumhansl(
        norm_chroma, prefer_flats=prefer_flats
    )

    # 2. Windowed YIN melody sequence (~125ms hop)
    hop_len = max(1, int(round(0.125 * sample_rate)))
    yin_win = min(total_frames, max(hop_len, 2048))
    raw_notes: list[tuple[float, float, int, str, float, float]] = []

    if total_frames <= yin_win:
        res = detect_pitch_yin(samples, sample_rate)
        if res is not None:
            freq, conf = res
            midi = int(round(frequency_to_midi(freq, a4_hz=a4_hz)))
            _, _, full_name = midi_to_note_name(midi, prefer_flats=prefer_flats)
            raw_notes.append((0.0, duration, midi, full_name, freq, conf))
    else:
        for start in range(0, total_frames - yin_win + 1, hop_len):
            res = detect_pitch_yin(samples[start : start + yin_win], sample_rate)
            if res is None:
                continue
            freq, conf = res
            midi = int(round(frequency_to_midi(freq, a4_hz=a4_hz)))
            _, _, full_name = midi_to_note_name(midi, prefer_flats=prefer_flats)
            t_start = round(start / sample_rate, 3)
            t_dur = round(hop_len / sample_rate, 3)
            raw_notes.append((t_start, t_dur, midi, full_name, freq, conf))

    melody_notes: list[TranscribedNote] = []
    for t_start, t_dur, midi, full_name, freq, conf in raw_notes:
        if melody_notes and melody_notes[-1].midi_note == midi:
            prev = melody_notes[-1]
            melody_notes[-1] = TranscribedNote(
                start_s=prev.start_s,
                duration_s=round(prev.duration_s + t_dur, 3),
                midi_note=midi,
                note_name=full_name,
                frequency_hz=round((prev.frequency_hz + freq) / 2.0, 4),
                confidence=round((prev.confidence + conf) / 2.0, 4),
            )
        else:
            melody_notes.append(
                TranscribedNote(
                    start_s=t_start,
                    duration_s=t_dur,
                    midi_note=midi,
                    note_name=full_name,
                    frequency_hz=freq,
                    confidence=conf,
                )
            )

    abc_notation = _render_abc_notation(
        melody_notes, estimated_key, prefer_flats=prefer_flats
    )
    chord_grid = tuple(c.label for c in chords)

    return TranscriptionResult(
        duration_seconds=duration,
        sample_rate=sample_rate,
        estimated_key=estimated_key,
        key_confidence=key_confidence,
        chromagram=norm_chroma,
        chords=tuple(chords),
        chord_grid=chord_grid,
        melody_notes=tuple(melody_notes),
        abc_notation=abc_notation,
    )


def attach_transcription_to_note(
    note_markdown: str,
    result: TranscriptionResult,
    *,
    audio_ref: str | None = None,
) -> str:
    """Attach transcription data to a markdown note's frontmatter, body, and ``_schema``."""
    payload = result.to_dict()
    if audio_ref is not None:
        payload["audio_ref"] = audio_ref

    chord_str = " | ".join(result.chord_grid) if result.chord_grid else "None detected"
    lines = [
        f"- **Estimated Key:** {result.estimated_key} (confidence {result.key_confidence})",
        f"- **Chord Progression:** {chord_str}",
        f"- **Detected Notes:** {len(result.melody_notes)}",
    ]
    if audio_ref is not None:
        lines.append(f"- **Audio Reference:** {audio_ref}")
    lines.append("")
    lines.append("```abc")
    lines.append(result.abc_notation)
    lines.append("```")

    return mutate_note_document(
        note_markdown,
        frontmatter_updates={"transcription": payload},
        schema_updates={"transcription": payload},
        section_heading="## Transcription",
        section_content="\n".join(lines),
        section_mode="replace",
    )
