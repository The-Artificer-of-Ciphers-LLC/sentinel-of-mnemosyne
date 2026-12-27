"""Deterministic tests for AUDIO-01..04 and /audio/* routes."""
from __future__ import annotations

import base64
import io
import math
import struct
import wave
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.audio.dsp import analyze_recording_wav, attach_dsp_analysis_to_note
from app.audio.metronome import (
    MAX_CLICK_BARS,
    TimeSignature,
    synthesize_click_track_wav,
)
from app.audio.transcription import (
    attach_transcription_to_note,
    transcribe_wav,
)
from app.audio.tuner import (
    MAX_AUDIO_BYTES,
    MAX_AUDIO_SECONDS,
    analyze_audio_pitch,
    decode_wav_mono,
    detect_pitch_yin,
    validate_audio_path,
)
from app.models import IdeaCaptureRequest
from app.notes import render_idea_note
from app.routes.audio import router as audio_router


class _InMemoryVaultClient:
    def __init__(self, initial_notes: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(initial_notes or {})

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content


def _make_sine_wav(
    freqs_hz: list[float] | float,
    duration_s: float = 0.5,
    *,
    sample_rate: int = 44100,
    amplitude: float = 0.5,
    channels: int = 1,
) -> bytes:
    """Generate an in-memory 16-bit PCM WAV containing one or more summed sine waves."""
    freq_list = [freqs_hz] if isinstance(freqs_hz, (int, float)) else freqs_hz
    nframes = max(1, int(round(duration_s * sample_rate)))
    scale = amplitude / max(1, len(freq_list))
    pcm: list[int] = []
    for i in range(nframes):
        t = i / sample_rate
        val = sum(scale * math.sin(2.0 * math.pi * f * t) for f in freq_list)
        sample_int = max(-32767, min(32767, int(round(val * 32767.0))))
        for _ in range(channels):
            pcm.append(sample_int)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return buf.getvalue()


def _concat_wav_segments(
    segments: list[tuple[list[float], float]],
    *,
    sample_rate: int = 22050,
    amplitude: float = 0.6,
) -> bytes:
    """Concatenate multiple polyphonic/monophonic sine segments into one mono WAV."""
    pcm: list[int] = []
    for freqs, dur_s in segments:
        nframes = max(1, int(round(dur_s * sample_rate)))
        scale = amplitude / max(1, len(freqs))
        for i in range(nframes):
            t = i / sample_rate
            val = sum(scale * math.sin(2.0 * math.pi * f * t) for f in freqs) if freqs else 0.0
            pcm.append(max(-32767, min(32767, int(round(val * 32767.0)))))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return buf.getvalue()


def _parse_frontmatter(markdown: str) -> dict:
    assert markdown.startswith("---\n")
    end = markdown.index("\n---\n", 4)
    return yaml.safe_load(markdown[4:end])


def _parse_trailing_schema(markdown: str) -> dict:
    stripped = markdown.rstrip()
    assert stripped.endswith("```")
    fence_start = stripped.rindex("```_schema")
    inner = stripped[fence_start + len("```_schema") : -3]
    return yaml.safe_load(inner)


def _build_test_app(vault_client: _InMemoryVaultClient | None = None) -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(audio_router)
    if vault_client is not None:
        test_app.state.obsidian_client = vault_client
    return test_app


# ---------------------------------------------------------------------------
# AUDIO-01: Metronome Click Track WAV Synthesis
# ---------------------------------------------------------------------------


def test_synthesize_click_track_wav_valid_and_frequencies() -> None:
    wav_bytes = synthesize_click_track_wav(
        bpm=120.0,
        bars=1,
        time_signature=TimeSignature(4, 4),
        subdivisions=2,
        sample_rate=22050,
    )
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 22050
        # 1 bar at 120 BPM in 4/4 = 2.0 seconds
        assert wf.getnframes() == 44100

    samples, sr = decode_wav_mono(wav_bytes)
    # Event 0 at t=0.0s is downbeat (1200 Hz); event 1 at t=0.25s is subdivision (660 Hz);
    # event 2 at t=0.5s is beat (880 Hz).
    downbeat_pitch = detect_pitch_yin(samples[0:550], sr, min_freq=400.0, max_freq=1600.0)
    sub_start = int(0.25 * sr)
    sub_pitch = detect_pitch_yin(samples[sub_start : sub_start + 550], sr, min_freq=400.0, max_freq=1600.0)
    beat_start = int(0.50 * sr)
    beat_pitch = detect_pitch_yin(samples[beat_start : beat_start + 550], sr, min_freq=400.0, max_freq=1600.0)

    assert downbeat_pitch is not None and abs(downbeat_pitch[0] - 1200.0) < 20.0
    assert sub_pitch is not None and abs(sub_pitch[0] - 660.0) < 20.0
    assert beat_pitch is not None and abs(beat_pitch[0] - 880.0) < 20.0


def test_synthesize_click_track_bar_bounds_and_count_in() -> None:
    wav_bytes = synthesize_click_track_wav(bpm=120.0, bars=1, count_in_bars=1)
    samples, sr = decode_wav_mono(wav_bytes)
    assert len(samples) / sr == pytest.approx(4.0, abs=0.01)

    with pytest.raises(ValueError, match="<= 64"):
        synthesize_click_track_wav(bpm=120.0, bars=MAX_CLICK_BARS + 1)
    with pytest.raises(ValueError, match="<= 64"):
        synthesize_click_track_wav(bpm=120.0, bars=60, count_in_bars=5)


# ---------------------------------------------------------------------------
# AUDIO-02: WAV Decoding & YIN Pitch Detection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("target_hz", "expected_note"),
    [
        (440.0, "A4"),
        (82.41, "E2"),
        (261.63, "C4"),
    ],
)
def test_yin_pitch_accuracy_within_5_cents(target_hz: float, expected_note: str) -> None:
    wav_bytes = _make_sine_wav(target_hz, duration_s=0.35, sample_rate=44100)
    analysis = analyze_audio_pitch(wav_bytes, tolerance_cents=5.0)
    assert analysis.detected is True
    assert analysis.full_name == expected_note
    assert analysis.frequency_hz is not None
    cents_error = abs(1200.0 * math.log2(analysis.frequency_hz / target_hz))
    assert cents_error <= 5.0
    assert analysis.in_tune is True


def test_decode_stereo_wav_and_silence_detection() -> None:
    stereo_wav = _make_sine_wav(440.0, duration_s=0.25, sample_rate=22050, channels=2)
    mono, sr = decode_wav_mono(stereo_wav)
    assert sr == 22050
    res = detect_pitch_yin(mono, sr)
    assert res is not None
    assert abs(res[0] - 440.0) < 1.5

    silent_wav = _make_sine_wav(440.0, duration_s=0.25, sample_rate=22050, amplitude=0.0)
    silent_analysis = analyze_audio_pitch(silent_wav)
    assert silent_analysis.detected is False
    assert silent_analysis.frequency_hz is None


# ---------------------------------------------------------------------------
# AUDIO-03: DSP Analysis & Note Attachment
# ---------------------------------------------------------------------------


def test_dsp_analysis_metrics_clipping_and_bpm() -> None:
    # 1. Clean 440 Hz sine at 0.5 amplitude (~ -9 dBFS RMS, ~ -6 dBFS peak, ~3 dB crest)
    clean_wav = _make_sine_wav(440.0, duration_s=0.5, sample_rate=22050, amplitude=0.5)
    dsp_clean = analyze_recording_wav(clean_wav)
    assert dsp_clean.sample_rate == 22050
    assert dsp_clean.channels == 1
    assert dsp_clean.clipping_detected is False
    assert dsp_clean.clipped_samples == 0
    assert dsp_clean.peak_dbfs == pytest.approx(-6.02, abs=0.2)
    assert dsp_clean.dynamic_range_db == pytest.approx(3.01, abs=0.3)
    assert dsp_clean.dominant_note == "A4"
    assert dsp_clean.pitch_stability >= 0.95

    # 2. Clipped sine wave
    clipped_wav = _make_sine_wav(440.0, duration_s=0.2, sample_rate=22050, amplitude=1.2)
    dsp_clipped = analyze_recording_wav(clipped_wav)
    assert dsp_clipped.clipping_detected is True
    assert dsp_clipped.clipped_samples > 0

    # 3. Click track at 120 BPM
    click_wav = synthesize_click_track_wav(bpm=120.0, bars=3, sample_rate=22050)
    dsp_click = analyze_recording_wav(click_wav)
    assert dsp_click.estimated_bpm is not None
    assert abs(dsp_click.estimated_bpm - 120.0) <= 2.5


def test_attach_dsp_analysis_to_note_preserves_wikilinks() -> None:
    req = IdeaCaptureRequest(
        title="DSP Test Idea",
        key="A minor",
        chords=["Am", "F", "C", "G"],
        linked_pieces=["blackbird"],
    )
    original_md, orig_links = render_idea_note(req, "dsp-test-idea")
    wav_bytes = _make_sine_wav(440.0, duration_s=0.3, sample_rate=22050)
    dsp = analyze_recording_wav(wav_bytes)

    updated = attach_dsp_analysis_to_note(original_md, dsp, audio_ref="recordings/test.wav")
    assert "## Audio DSP Analysis" in updated
    assert "[[ideas-index]]" in updated
    assert "[[blackbird]]" in updated

    fm = _parse_frontmatter(updated)
    assert fm["audio_analysis"]["dominant_note"] == "A4"
    assert fm["audio_analysis"]["audio_ref"] == "recordings/test.wav"

    schema = _parse_trailing_schema(updated)
    assert schema["wikilinks"] == orig_links
    assert schema["audio_analysis"]["dominant_note"] == "A4"

    # Idempotent update replaces section rather than duplicating it
    updated_twice = attach_dsp_analysis_to_note(updated, dsp)
    assert updated_twice.count("## Audio DSP Analysis") == 1


# ---------------------------------------------------------------------------
# AUDIO-04: Transcription (Chromagram, Chords, Key, Melody, ABC)
# ---------------------------------------------------------------------------


def test_transcribe_wav_chords_key_and_melody_abc() -> None:
    # C major triad (C4, E4, G4) -> A minor triad (A3, C4, E4)
    chord_wav = _concat_wav_segments(
        [
            ([261.63, 329.63, 392.00], 0.75),  # C major
            ([220.00, 261.63, 329.63], 0.75),  # A minor
        ],
        sample_rate=22050,
    )
    res = transcribe_wav(chord_wav)
    assert len(res.chromagram) == 12
    assert any(c.label == "C" for c in res.chords)
    assert any(c.label == "Am" for c in res.chords)
    assert res.estimated_key in ("C major", "A minor")

    # Monophonic melody: C4 -> E4 -> G4 -> C5
    melody_wav = _concat_wav_segments(
        [
            ([261.63], 0.25),
            ([329.63], 0.25),
            ([392.00], 0.25),
            ([523.25], 0.25),
        ],
        sample_rate=22050,
    )
    mel_res = transcribe_wav(melody_wav)
    note_names = [n.note_name for n in mel_res.melody_notes]
    assert "C4" in note_names
    assert "E4" in note_names
    assert "G4" in note_names
    assert "C5" in note_names
    assert "X:1" in mel_res.abc_notation
    assert "K:" in mel_res.abc_notation


def test_attach_transcription_to_note_preserves_wikilinks() -> None:
    req = IdeaCaptureRequest(
        title="Transcription Target",
        linked_pieces=["autumn-leaves"],
    )
    original_md, orig_links = render_idea_note(req, "transcription-target")
    wav_bytes = _make_sine_wav(261.63, duration_s=0.35, sample_rate=22050)
    res = transcribe_wav(wav_bytes)

    updated = attach_transcription_to_note(original_md, res)
    assert "## Transcription" in updated
    assert "```abc" in updated
    assert "[[ideas-index]]" in updated
    assert "[[autumn-leaves]]" in updated

    fm = _parse_frontmatter(updated)
    assert fm["transcription"]["estimated_key"] == res.estimated_key
    schema = _parse_trailing_schema(updated)
    assert schema["wikilinks"] == orig_links
    assert schema["transcription"]["abc_notation"] == res.abc_notation


# ---------------------------------------------------------------------------
# Oversized / Invalid / Path-Traversal Input Guards
# ---------------------------------------------------------------------------


def test_oversized_and_path_traversal_guards(tmp_path: Path) -> None:
    # 1. Oversized bytes (> MAX_AUDIO_BYTES)
    too_big = b"RIFF" + b"\x00" * MAX_AUDIO_BYTES
    with pytest.raises(ValueError, match="max size"):
        decode_wav_mono(too_big)

    # 2. Oversized duration (> MAX_AUDIO_SECONDS)
    # Craft a valid WAV header claiming 121 seconds at 8000 Hz (968,000 frames)
    sr = 8000
    nframes = int((MAX_AUDIO_SECONDS + 1.0) * sr)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * nframes)
    with pytest.raises(ValueError, match="duration"):
        decode_wav_mono(buf.getvalue())

    # 3. Path traversal & extension checks
    with pytest.raises(ValueError, match="traversal"):
        validate_audio_path("../secret.wav")

    bad_ext = tmp_path / "song.mp3"
    bad_ext.write_bytes(b"123")
    with pytest.raises(ValueError, match="extension"):
        validate_audio_path(bad_ext, base_dir=tmp_path)

    outside = tmp_path.parent / "outside.wav"
    with pytest.raises(ValueError):
        validate_audio_path(outside, base_dir=tmp_path)


# ---------------------------------------------------------------------------
# FastAPI Routes (/audio/*)
# ---------------------------------------------------------------------------


async def test_audio_routes_end_to_end() -> None:
    vault = _InMemoryVaultClient()
    req = IdeaCaptureRequest(title="Existing Note", linked_pieces=["test-piece"])
    existing_md, _ = render_idea_note(req, "existing-note")
    vault.notes["music/ideas/existing-note.md"] = existing_md

    test_app = _build_test_app(vault)
    a4_wav = _make_sine_wav(440.0, duration_s=0.35, sample_rate=22050)
    a4_b64 = base64.b64encode(a4_wav).decode("ascii")

    async with AsyncClient(
        transport=ASGITransport(app=test_app),
        base_url="http://test",
    ) as client:
        # 1. Metronome grid + WAV
        r_grid = await client.post(
            "/audio/metronome/grid",
            json={"bpm": 120, "bars": 2, "include_wav": True},
        )
        assert r_grid.status_code == 200
        grid_data = r_grid.json()
        assert len(grid_data["events"]) == 8
        assert grid_data["wav_base64"] is not None
        decoded_click = base64.b64decode(grid_data["wav_base64"])
        assert decoded_click[:4] == b"RIFF"

        # 2. Metronome tap
        r_tap = await client.post(
            "/audio/metronome/tap",
            json={"timestamps_ms": [0.0, 500.0, 1000.0, 1500.0]},
        )
        assert r_tap.status_code == 200
        assert r_tap.json()["bpm"] == 120.0

        # 3. Tuner presets
        r_presets = await client.get("/audio/tuner/presets")
        assert r_presets.status_code == 200
        names = [p["name"] for p in r_presets.json()["presets"]]
        assert "guitar_standard" in names

        # 4. Tuner analyze (frequency + WAV)
        r_tuner_hz = await client.post(
            "/audio/tuner/analyze",
            json={"frequency_hz": 440.0, "preset_name": "guitar_standard"},
        )
        assert r_tuner_hz.status_code == 200
        assert r_tuner_hz.json()["full_name"] == "A4"

        r_tuner_wav = await client.post(
            "/audio/tuner/analyze",
            json={"audio_base64": a4_b64},
        )
        assert r_tuner_wav.status_code == 200
        assert r_tuner_wav.json()["full_name"] == "A4"
        assert abs(r_tuner_wav.json()["cents_offset"]) <= 5.0

        # 5. DSP analyze + attach to existing note
        r_analyze = await client.post(
            "/audio/analyze",
            json={
                "audio_base64": a4_b64,
                "note_path": "music/ideas/existing-note.md",
            },
        )
        assert r_analyze.status_code == 200
        assert r_analyze.json()["dominant_note"] == "A4"
        assert "## Audio DSP Analysis" in vault.notes["music/ideas/existing-note.md"]
        assert "[[test-piece]]" in vault.notes["music/ideas/existing-note.md"]

        # 6. Transcribe + save_as_idea=True
        r_transcribe = await client.post(
            "/audio/transcribe",
            json={
                "audio_base64": a4_b64,
                "save_as_idea": True,
                "idea_title": "Sunset Riff",
                "instrument": "Guitar",
            },
        )
        assert r_transcribe.status_code == 200
        t_data = r_transcribe.json()
        assert t_data["idea_path"] == "music/ideas/sunset-riff.md"
        assert "music/ideas/sunset-riff.md" in vault.notes
        saved_idea = vault.notes["music/ideas/sunset-riff.md"]
        assert "## Chord Grid" in saved_idea
        assert "## Transcription" in saved_idea
        assert "[[ideas-index]]" in saved_idea

        # 7. Reject path traversal & invalid base64
        r_trav = await client.post(
            "/audio/analyze",
            json={"audio_base64": a4_b64, "note_path": "../secret.md"},
        )
        assert r_trav.status_code == 422

        r_bad_b64 = await client.post(
            "/audio/tuner/analyze",
            json={"audio_base64": "not-valid-base64!!!"},
        )
        assert r_bad_b64.status_code == 422
