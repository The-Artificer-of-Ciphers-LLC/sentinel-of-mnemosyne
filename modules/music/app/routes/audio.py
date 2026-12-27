"""Audio tool routes: metronome, tuner, DSP analysis, and transcription."""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.audio.dsp import analyze_recording_wav, attach_dsp_analysis_to_note
from app.audio.metronome import (
    MAX_BPM,
    MAX_CLICK_BARS,
    MIN_BPM,
    TimeSignature,
    estimate_tap_tempo,
    generate_beat_grid,
    generate_grid_with_count_in,
    synthesize_click_track_wav,
)
from app.audio.transcription import (
    attach_transcription_to_note,
    transcribe_wav,
)
from app.audio.tuner import (
    DEFAULT_A4_HZ,
    MAX_AUDIO_BYTES,
    STANDARD_TUNINGS,
    analyze_audio_pitch,
    analyze_frequency,
    decode_base64_wav,
    find_nearest_string,
    get_tuning_preset,
    validate_audio_path,
)
from app.models import IdeaCaptureRequest
from app.notes import render_idea_note, resolve_unique_path
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

router = APIRouter()


def _validate_vault_note_path(note_path: str) -> str:
    """Reject empty, absolute, or path-traversing vault note paths."""
    stripped = note_path.strip()
    if not stripped or "\x00" in stripped:
        raise HTTPException(status_code=422, detail="Invalid note_path")
    p = Path(stripped)
    if p.is_absolute() or ".." in p.parts:
        raise HTTPException(
            status_code=422,
            detail=f"Path traversal not allowed in note_path: {note_path!r}",
        )
    if not stripped.endswith(".md"):
        raise HTTPException(
            status_code=422,
            detail="note_path must end with '.md'",
        )
    return stripped


def _load_wav_bytes(
    audio_base64: Optional[str],
    wav_path: Optional[str],
) -> bytes:
    """Load and validate WAV bytes from either base64 or a safe file path."""
    if audio_base64 is not None:
        try:
            return decode_base64_wav(audio_base64, max_bytes=MAX_AUDIO_BYTES)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if wav_path is not None:
        try:
            resolved = validate_audio_path(wav_path, max_bytes=MAX_AUDIO_BYTES)
            return resolved.read_bytes()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(
        status_code=422,
        detail="Either audio_base64 or wav_path must be provided",
    )


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class MetronomeGridRequest(BaseModel):
    bpm: float = Field(..., ge=MIN_BPM, le=MAX_BPM)
    bars: int = Field(default=4, ge=1, le=MAX_CLICK_BARS)
    numerator: int = Field(default=4, ge=1)
    denominator: int = Field(default=4)
    subdivisions: int = Field(default=1, ge=1, le=16)
    count_in_bars: int = Field(default=0, ge=0, le=MAX_CLICK_BARS)
    start_offset_ms: float = Field(default=0.0, ge=0.0)
    include_wav: bool = False
    sample_rate: int = Field(default=22050, ge=8000, le=96000)


class MetronomeGridResponse(BaseModel):
    bpm: float
    time_signature: str
    bars: int
    subdivisions: int
    count_in_bars: int
    events: list[dict[str, Any]]
    wav_base64: Optional[str] = None


class TapTempoRequest(BaseModel):
    timestamps_ms: list[float] = Field(..., min_length=2)
    max_gap_ms: float = Field(default=3000.0, gt=0)


class TapTempoResponse(BaseModel):
    bpm: float
    average_interval_ms: float
    tap_count: int
    intervals_ms: tuple[float, ...]
    confidence: float


class TunerAnalyzeRequest(BaseModel):
    frequency_hz: Optional[float] = Field(default=None, gt=0)
    audio_base64: Optional[str] = None
    wav_path: Optional[str] = None
    a4_hz: float = Field(default=DEFAULT_A4_HZ, gt=0)
    prefer_flats: bool = False
    tolerance_cents: float = Field(default=5.0, ge=0)
    preset_name: Optional[str] = None


class TunerAnalyzeResponse(BaseModel):
    detected: bool
    frequency_hz: Optional[float] = None
    confidence: float = 1.0
    midi_note: Optional[int] = None
    midi_exact: Optional[float] = None
    note_name: Optional[str] = None
    octave: Optional[int] = None
    full_name: Optional[str] = None
    cents_offset: Optional[float] = None
    reference_hz: Optional[float] = None
    in_tune: Optional[bool] = None
    nearest_string: Optional[dict[str, Any]] = None


class TunerPresetsResponse(BaseModel):
    a4_hz: float
    presets: list[dict[str, Any]]


class AudioAnalyzeRequest(BaseModel):
    audio_base64: Optional[str] = None
    wav_path: Optional[str] = None
    a4_hz: float = Field(default=DEFAULT_A4_HZ, gt=0)
    prefer_flats: bool = False
    note_path: Optional[str] = None


class AudioAnalyzeResponse(BaseModel):
    duration_seconds: float
    sample_rate: int
    channels: int
    frame_count: int
    rms_dbfs: float
    peak_dbfs: float
    dynamic_range_db: float
    clipping_detected: bool
    clipped_samples: int
    dominant_frequency_hz: Optional[float] = None
    dominant_note: Optional[str] = None
    pitch_stability: float
    voiced_frame_ratio: float
    estimated_bpm: Optional[float] = None
    bpm_confidence: float
    note_path: Optional[str] = None


class AudioTranscribeRequest(BaseModel):
    audio_base64: Optional[str] = None
    wav_path: Optional[str] = None
    a4_hz: float = Field(default=DEFAULT_A4_HZ, gt=0)
    prefer_flats: bool = False
    save_as_idea: bool = False
    idea_title: Optional[str] = None
    instrument: Optional[str] = None
    note_path: Optional[str] = None


class AudioTranscribeResponse(BaseModel):
    duration_seconds: float
    sample_rate: int
    estimated_key: str
    key_confidence: float
    chromagram: list[float]
    chords: list[dict[str, Any]]
    chord_grid: list[str]
    melody_notes: list[dict[str, Any]]
    abc_notation: str
    idea_path: Optional[str] = None
    note_path: Optional[str] = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/audio/metronome/grid", response_model=MetronomeGridResponse)
async def metronome_grid(payload: MetronomeGridRequest) -> MetronomeGridResponse:
    """Generate a deterministic beat grid and optional 16-bit mono PCM WAV click track."""
    try:
        ts = TimeSignature(numerator=payload.numerator, denominator=payload.denominator)
        if payload.count_in_bars > 0:
            events = generate_grid_with_count_in(
                bpm=payload.bpm,
                bars=payload.bars,
                count_in_bars=payload.count_in_bars,
                time_signature=ts,
                subdivisions=payload.subdivisions,
                start_offset_ms=payload.start_offset_ms,
            )
        else:
            events = generate_beat_grid(
                bpm=payload.bpm,
                bars=payload.bars,
                time_signature=ts,
                subdivisions=payload.subdivisions,
                start_offset_ms=payload.start_offset_ms,
            )
        wav_b64: Optional[str] = None
        if payload.include_wav:
            wav_bytes = synthesize_click_track_wav(
                bpm=payload.bpm,
                bars=payload.bars,
                time_signature=ts,
                subdivisions=payload.subdivisions,
                count_in_bars=payload.count_in_bars,
                sample_rate=payload.sample_rate,
            )
            wav_b64 = base64.b64encode(wav_bytes).decode("ascii")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return MetronomeGridResponse(
        bpm=payload.bpm,
        time_signature=f"{ts.numerator}/{ts.denominator}",
        bars=payload.bars,
        subdivisions=payload.subdivisions,
        count_in_bars=payload.count_in_bars,
        events=[
            {
                "index": ev.index,
                "bar": ev.bar,
                "beat": ev.beat,
                "subdivision": ev.subdivision,
                "timestamp_ms": ev.timestamp_ms,
                "timestamp_s": ev.timestamp_s,
                "accent": ev.accent,
                "is_count_in": ev.is_count_in,
            }
            for ev in events
        ],
        wav_base64=wav_b64,
    )


@router.post("/audio/metronome/tap", response_model=TapTempoResponse)
async def metronome_tap(payload: TapTempoRequest) -> TapTempoResponse:
    """Estimate BPM deterministically from tap timestamps in milliseconds."""
    try:
        result = estimate_tap_tempo(
            payload.timestamps_ms,
            max_gap_ms=payload.max_gap_ms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return TapTempoResponse(
        bpm=result.bpm,
        average_interval_ms=result.average_interval_ms,
        tap_count=result.tap_count,
        intervals_ms=result.intervals_ms,
        confidence=result.confidence,
    )


@router.post("/audio/tuner/analyze", response_model=TunerAnalyzeResponse)
async def tuner_analyze(payload: TunerAnalyzeRequest) -> TunerAnalyzeResponse:
    """Analyze pitch from a raw frequency (Hz) or a WAV recording."""
    if payload.frequency_hz is not None:
        try:
            reading = analyze_frequency(
                payload.frequency_hz,
                a4_hz=payload.a4_hz,
                prefer_flats=payload.prefer_flats,
                tolerance_cents=payload.tolerance_cents,
            )
            nearest = (
                find_nearest_string(
                    reading.frequency_hz,
                    preset_name=payload.preset_name,
                    a4_hz=payload.a4_hz,
                    tolerance_cents=payload.tolerance_cents,
                )
                if payload.preset_name is not None
                else None
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return TunerAnalyzeResponse(
            detected=True,
            frequency_hz=reading.frequency_hz,
            confidence=1.0,
            midi_note=reading.midi_note,
            midi_exact=reading.midi_exact,
            note_name=reading.note_name,
            octave=reading.octave,
            full_name=reading.full_name,
            cents_offset=reading.cents_offset,
            reference_hz=reading.reference_hz,
            in_tune=reading.in_tune,
            nearest_string=nearest,
        )

    wav_bytes = _load_wav_bytes(payload.audio_base64, payload.wav_path)
    try:
        analysis = analyze_audio_pitch(
            wav_bytes,
            a4_hz=payload.a4_hz,
            prefer_flats=payload.prefer_flats,
            tolerance_cents=payload.tolerance_cents,
            preset_name=payload.preset_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return TunerAnalyzeResponse(
        detected=analysis.detected,
        frequency_hz=analysis.frequency_hz,
        confidence=analysis.confidence,
        midi_note=analysis.midi_note,
        midi_exact=analysis.midi_exact,
        note_name=analysis.note_name,
        octave=analysis.octave,
        full_name=analysis.full_name,
        cents_offset=analysis.cents_offset,
        reference_hz=analysis.reference_hz,
        in_tune=analysis.in_tune,
        nearest_string=analysis.nearest_string,
    )


@router.get("/audio/tuner/presets", response_model=TunerPresetsResponse)
async def tuner_presets(
    a4_hz: float = Query(default=DEFAULT_A4_HZ, gt=0),
) -> TunerPresetsResponse:
    """List all standard instrument tuning presets with target frequencies."""
    presets = []
    for name in STANDARD_TUNINGS:
        preset = get_tuning_preset(name, a4_hz=a4_hz)
        presets.append(
            {
                "name": preset.name,
                "instrument": preset.instrument,
                "strings": list(preset.strings),
                "frequencies_hz": list(preset.frequencies_hz),
            }
        )
    return TunerPresetsResponse(a4_hz=a4_hz, presets=presets)


@router.post("/audio/analyze", response_model=AudioAnalyzeResponse)
async def audio_analyze(
    payload: AudioAnalyzeRequest,
    request: Request,
) -> AudioAnalyzeResponse:
    """Run DSP analysis on a WAV recording and optionally attach it to a vault note."""
    safe_note_path = (
        _validate_vault_note_path(payload.note_path)
        if payload.note_path is not None
        else None
    )
    wav_bytes = _load_wav_bytes(payload.audio_base64, payload.wav_path)
    try:
        analysis = analyze_recording_wav(
            wav_bytes,
            a4_hz=payload.a4_hz,
            prefer_flats=payload.prefer_flats,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if safe_note_path is not None:
        client = get_obsidian_client(request)
        existing = await client.get_note(safe_note_path)
        if existing is None:
            raise HTTPException(
                status_code=404,
                detail=f"Vault note not found: {safe_note_path}",
            )
        updated = attach_dsp_analysis_to_note(
            existing,
            analysis,
            audio_ref=payload.wav_path,
        )
        await write_vault_note(client, safe_note_path, updated)

    return AudioAnalyzeResponse(
        **analysis.to_dict(),
        note_path=safe_note_path,
    )


@router.post("/audio/transcribe", response_model=AudioTranscribeResponse)
async def audio_transcribe(
    payload: AudioTranscribeRequest,
    request: Request,
) -> AudioTranscribeResponse:
    """Transcribe a WAV recording and optionally save as an idea note or attach to a note."""
    safe_note_path = (
        _validate_vault_note_path(payload.note_path)
        if payload.note_path is not None
        else None
    )
    wav_bytes = _load_wav_bytes(payload.audio_base64, payload.wav_path)
    try:
        result = transcribe_wav(
            wav_bytes,
            a4_hz=payload.a4_hz,
            prefer_flats=payload.prefer_flats,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    idea_path: Optional[str] = None
    attached_note_path: Optional[str] = None

    if payload.save_as_idea:
        client = get_obsidian_client(request)
        title = (payload.idea_title or "").strip() or f"Audio Idea ({result.estimated_key})"
        base_slug = slugify(title)
        idea_path, unique_slug = await resolve_unique_path(
            client, "music/ideas", base_slug
        )
        idea_req = IdeaCaptureRequest(
            title=title,
            key=result.estimated_key,
            chords=list(result.chord_grid),
            melody=result.abc_notation,
            instrument=payload.instrument,
        )
        markdown, _ = render_idea_note(idea_req, unique_slug)
        markdown = attach_transcription_to_note(
            markdown,
            result,
            audio_ref=payload.wav_path,
        )
        await write_vault_note(client, idea_path, markdown)
    elif safe_note_path is not None:
        client = get_obsidian_client(request)
        existing = await client.get_note(safe_note_path)
        if existing is None:
            raise HTTPException(
                status_code=404,
                detail=f"Vault note not found: {safe_note_path}",
            )
        updated = attach_transcription_to_note(
            existing,
            result,
            audio_ref=payload.wav_path,
        )
        await write_vault_note(client, safe_note_path, updated)
        attached_note_path = safe_note_path

    return AudioTranscribeResponse(
        **result.to_dict(),
        idea_path=idea_path,
        note_path=attached_note_path,
    )
