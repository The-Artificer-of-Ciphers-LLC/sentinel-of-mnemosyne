"""Comprehensive unit tests for audio, DAW parser, and gamification modules."""
from __future__ import annotations

import gzip
import json
from datetime import date as dt_date
from pathlib import Path

import pytest

from app.audio.metronome import (
    MAX_BPM,
    MIN_BPM,
    TimeSignature,
    estimate_tap_tempo,
    generate_beat_grid,
    generate_count_in,
    generate_grid_with_count_in,
    generate_subdivision_timestamps,
)
from app.audio.tuner import (
    analyze_frequency,
    find_nearest_string,
    frequency_to_midi,
    get_tuning_preset,
    midi_to_frequency,
    midi_to_note_name,
    note_name_to_midi,
)
from app.daw.parser import (
    DawParserError,
    parse_ableton_als_bytes,
    parse_ableton_als_xml,
    parse_daw_project,
    parse_json_project,
    validate_project_path,
)
from app.gamification.badges import (
    PracticeGoal,
    build_gamification_report,
    compute_practice_stats,
    evaluate_badges,
    evaluate_goal,
)
from app.history import PracticeSession


# ---------------------------------------------------------------------------
# AUDIO-01..02: Metronome
# ---------------------------------------------------------------------------


def test_beat_grid_4_4_quarter_notes() -> None:
    events = generate_beat_grid(bpm=120.0, bars=2, time_signature=TimeSignature(4, 4))
    assert len(events) == 8
    assert events[0].timestamp_ms == 0.0
    assert events[0].accent == "downbeat"
    assert events[1].timestamp_ms == 500.0
    assert events[1].accent == "beat"
    assert events[4].bar == 2
    assert events[4].beat == 1
    assert events[4].accent == "downbeat"
    assert events[4].timestamp_ms == 2000.0
    assert events[7].timestamp_s == 3.5


def test_beat_grid_6_8_and_subdivisions() -> None:
    events = generate_beat_grid(
        bpm=120.0,
        bars=1,
        time_signature=TimeSignature(6, 8),
        subdivisions=2,
        start_offset_ms=100.0,
    )
    # 6 eighth-note beats * 2 subdivisions = 12 events
    # At 120 quarter-note BPM, 1 eighth note = 250 ms, so 16th-note step = 125 ms.
    assert len(events) == 12
    assert events[0].timestamp_ms == 100.0
    assert events[1].accent == "subdivision"
    assert events[1].timestamp_ms == 225.0
    assert events[2].beat == 2
    assert events[2].accent == "beat"
    assert events[2].timestamp_ms == 350.0


def test_subdivision_timestamps_and_count_in() -> None:
    stamps = generate_subdivision_timestamps(bpm=60.0, beats=2, subdivisions=4)
    assert stamps == [0.0, 250.0, 500.0, 750.0, 1000.0, 1250.0, 1500.0, 1750.0]

    count_in = generate_count_in(bpm=120.0, count_in_bars=1)
    assert len(count_in) == 4
    assert all(ev.is_count_in for ev in count_in)

    combined = generate_grid_with_count_in(bpm=120.0, bars=1, count_in_bars=1)
    assert len(combined) == 8
    assert [ev.is_count_in for ev in combined] == [True] * 4 + [False] * 4
    assert combined[3].timestamp_ms == 1500.0
    assert combined[4].timestamp_ms == 2000.0
    assert [ev.index for ev in combined] == list(range(8))


def test_metronome_validation_errors() -> None:
    with pytest.raises(ValueError):
        TimeSignature(0, 4)
    with pytest.raises(ValueError):
        TimeSignature(4, 3)
    with pytest.raises(ValueError):
        generate_beat_grid(bpm=MIN_BPM - 1, bars=1)
    with pytest.raises(ValueError):
        generate_beat_grid(bpm=MAX_BPM + 1, bars=1)
    with pytest.raises(ValueError):
        generate_beat_grid(bpm=120.0, bars=0)
    with pytest.raises(ValueError):
        generate_beat_grid(bpm=120.0, bars=1, start_offset_ms=-5.0)


def test_tap_tempo_estimator_and_gap_reset() -> None:
    # Steady 120 BPM (500ms intervals)
    res = estimate_tap_tempo([0.0, 500.0, 1000.0, 1500.0])
    assert res.bpm == 120.0
    assert res.average_interval_ms == 500.0
    assert res.tap_count == 4
    assert res.confidence == 1.0

    # Gap > max_gap_ms discards old taps and uses recent 100 BPM (600ms) sequence
    res_gap = estimate_tap_tempo([0.0, 500.0, 5000.0, 5600.0, 6200.0], max_gap_ms=3000.0)
    assert res_gap.bpm == 100.0
    assert res_gap.tap_count == 3

    with pytest.raises(ValueError):
        estimate_tap_tempo([100.0])
    with pytest.raises(ValueError):
        estimate_tap_tempo([500.0, 500.0])
    with pytest.raises(ValueError):
        estimate_tap_tempo([0.0, 4000.0], max_gap_ms=3000.0)


# ---------------------------------------------------------------------------
# AUDIO-03..04: Tuner
# ---------------------------------------------------------------------------


def test_tuner_midi_and_frequency_conversions() -> None:
    assert midi_to_frequency(69) == pytest.approx(440.0)
    assert midi_to_frequency(60) == pytest.approx(261.6256, rel=1e-4)
    assert frequency_to_midi(440.0) == pytest.approx(69.0)
    assert frequency_to_midi(880.0) == pytest.approx(81.0)

    assert midi_to_note_name(69) == ("A", 4, "A4")
    assert midi_to_note_name(61, prefer_flats=True) == ("Db", 4, "Db4")
    assert note_name_to_midi("A4") == 69
    assert note_name_to_midi("eb3") == 51
    assert note_name_to_midi("C4") == 60

    with pytest.raises(ValueError):
        frequency_to_midi(0.0)
    with pytest.raises(ValueError):
        note_name_to_midi("H4")


def test_analyze_frequency_and_cents_offset() -> None:
    exact_a4 = analyze_frequency(440.0)
    assert exact_a4.full_name == "A4"
    assert exact_a4.midi_note == 69
    assert exact_a4.cents_offset == 0.0
    assert exact_a4.in_tune is True

    # +10 cents sharp of A4: 440 * 2^(10/1200) ~= 442.549 Hz
    sharp_hz = 440.0 * (2.0 ** (10.0 / 1200.0))
    sharp = analyze_frequency(sharp_hz, tolerance_cents=5.0)
    assert sharp.full_name == "A4"
    assert sharp.cents_offset == pytest.approx(10.0, abs=0.05)
    assert sharp.in_tune is False

    # Custom A4=432 Hz reference
    a432 = analyze_frequency(432.0, a4_hz=432.0)
    assert a432.full_name == "A4"
    assert a432.cents_offset == 0.0


def test_tuning_presets_and_nearest_string() -> None:
    guitar = get_tuning_preset("guitar_standard")
    assert guitar.strings == ("E2", "A2", "D3", "G3", "B3", "E4")
    assert guitar.frequencies_hz[0] == pytest.approx(82.4069, abs=1e-3)
    assert guitar.frequencies_hz[5] == pytest.approx(329.6276, abs=1e-3)

    nearest = find_nearest_string(110.5, "guitar_standard")
    assert nearest["string_number"] == 2
    assert nearest["target_note"] == "A2"
    assert nearest["cents_offset"] > 0

    with pytest.raises(ValueError):
        get_tuning_preset("nonexistent_tuning")


# ---------------------------------------------------------------------------
# DAW-01..02: DAW Project Parser
# ---------------------------------------------------------------------------


SAMPLE_ALS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Ableton MajorVersion="5" MinorVersion="11.0">
  <LiveSet>
    <MasterTrack>
      <DeviceChain>
        <Mixer>
          <Tempo>
            <Manual Value="128.5" />
          </Tempo>
          <RemoteableTimeSignature>
            <Numerator Value="3" />
            <Denominator Value="4" />
          </RemoteableTimeSignature>
        </Mixer>
      </DeviceChain>
    </MasterTrack>
    <Tracks>
      <AudioTrack Id="1">
        <Name>
          <EffectiveName Value="1-Audio" />
          <UserName Value="Guitar Lead" />
        </Name>
      </AudioTrack>
      <MidiTrack Id="2">
        <Name>
          <EffectiveName Value="2-MIDI" />
          <UserName Value="" />
        </Name>
      </MidiTrack>
      <ReturnTrack Id="3">
        <Name>
          <EffectiveName Value="A-Reverb" />
        </Name>
      </ReturnTrack>
    </Tracks>
  </LiveSet>
</Ableton>
"""


def test_parse_ableton_als_xml_and_gzip(tmp_path: Path) -> None:
    als_path = tmp_path / "my_track.als"
    als_path.write_bytes(gzip.compress(SAMPLE_ALS_XML.encode("utf-8")))

    meta = parse_daw_project(als_path, base_dir=tmp_path)
    assert meta.daw_type == "ableton"
    assert meta.title == "my_track"
    assert meta.bpm == 128.5
    assert meta.time_signature == "3/4"
    assert meta.time_signature_numerator == 3
    assert meta.time_signature_denominator == 4
    assert meta.track_count == 3
    assert meta.tracks[0].name == "Guitar Lead"
    assert meta.tracks[0].track_type == "audio"
    assert meta.tracks[1].name == "2-MIDI"
    assert meta.tracks[1].track_type == "midi"
    assert meta.tracks[2].name == "A-Reverb"
    assert meta.tracks[2].track_type == "return"


def test_parse_logic_and_generic_json_project(tmp_path: Path) -> None:
    logic_payload = {
        "daw": "logic_pro",
        "title": "Midnight Sketch",
        "Tempo": 92,
        "TimeSignatureNumerator": 6,
        "TimeSignatureDenominator": 8,
        "SongKey": "D minor",
        "SampleRate": 48000,
        "Tracks": [
            {"name": "Bass DI", "type": "audio"},
            {"name": "Rhodes", "type": "midi"},
        ],
    }
    json_path = tmp_path / "midnight.json"
    json_path.write_text(json.dumps(logic_payload), encoding="utf-8")

    meta = parse_daw_project(json_path, base_dir=tmp_path)
    assert meta.daw_type == "logic"
    assert meta.title == "Midnight Sketch"
    assert meta.bpm == 92.0
    assert meta.time_signature == "6/8"
    assert meta.key == "D minor"
    assert meta.sample_rate == 48000
    assert meta.track_count == 2
    assert meta.tracks[1].name == "Rhodes"


def test_daw_parser_security_and_size_guards(tmp_path: Path) -> None:
    als_path = tmp_path / "ok.als"
    als_path.write_bytes(gzip.compress(SAMPLE_ALS_XML.encode("utf-8")))

    # Path traversal blocked
    with pytest.raises(DawParserError, match="traversal"):
        validate_project_path(tmp_path / ".." / "ok.als", base_dir=tmp_path)

    # Escape base_dir blocked
    sub = tmp_path / "sub"
    sub.mkdir()
    with pytest.raises(DawParserError, match="escapes"):
        validate_project_path(als_path, base_dir=sub)

    # Disallowed extension blocked
    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hi", encoding="utf-8")
    with pytest.raises(DawParserError, match="Unsupported"):
        validate_project_path(bad_ext, base_dir=tmp_path)

    # Compressed file size guard
    with pytest.raises(DawParserError, match="exceeds max size"):
        validate_project_path(als_path, base_dir=tmp_path, max_file_bytes=10)

    # Decompression bomb guard
    with pytest.raises(DawParserError, match="Decompressed .als XML exceeds"):
        parse_ableton_als_bytes(als_path.read_bytes(), max_xml_bytes=50)

    # XML DOCTYPE / XXE guard
    xxe_xml = '<?xml version="1.0"?><!DOCTYPE foo><Ableton><LiveSet/></Ableton>'
    with pytest.raises(DawParserError, match="DOCTYPE"):
        parse_ableton_als_xml(xxe_xml)

    # Malformed JSON
    with pytest.raises(DawParserError):
        parse_json_project("{not valid json")


# ---------------------------------------------------------------------------
# GAME-01..02: Gamification Badges & Goals
# ---------------------------------------------------------------------------


def _make_session(day: dt_date, instrument: str, minutes: int, idx: int = 1) -> PracticeSession:
    return PracticeSession(
        path=f"music/practice-log/{day.isoformat()}-{idx}.md",
        date=day,
        date_str=day.isoformat(),
        instrument=instrument,
        duration_minutes=minutes,
        pieces=(),
    )


def test_gamification_badges_and_goals() -> None:
    today = dt_date(2026, 12, 8)
    sessions = [
        _make_session(dt_date(2026, 12, 6), "electric_guitar", 30),
        _make_session(dt_date(2026, 12, 7), "electric_bass", 30),
        _make_session(dt_date(2026, 12, 8), "synthesizer", 60),
    ]

    stats = compute_practice_stats(sessions, today=today)
    assert stats.current_streak_days == 3
    assert stats.longest_streak_days == 3
    assert stats.total_minutes == 120
    assert stats.total_hours == 2.0
    assert stats.total_sessions == 3
    assert stats.instrument_count == 3

    goals = [
        PracticeGoal(goal_id="g1", title="Practice 4 hours", metric="total_hours", target_value=4.0),
        PracticeGoal(goal_id="g2", title="3-day streak", metric="streak_days", target_value=3),
    ]
    report = build_gamification_report(sessions, goals=goals, today=today)

    earned_ids = {b.badge.id for b in report.earned_badges}
    assert {"streak_3", "hours_1", "diversity_2", "sessions_1"}.issubset(earned_ids)
    assert "streak_7" not in earned_ids
    assert "hours_10" not in earned_ids

    g1, g2 = report.goals
    assert g1.percent_complete == 50.0
    assert g1.completed is False
    assert g1.remaining == 2.0
    assert g2.percent_complete == 100.0
    assert g2.completed is True
    assert g2.remaining == 0.0


def test_gamification_empty_and_invalid_inputs() -> None:
    stats = compute_practice_stats([], today=dt_date(2026, 12, 8))
    assert stats.total_sessions == 0
    assert stats.total_hours == 0.0
    assert stats.current_streak_days == 0

    evals = evaluate_badges(stats)
    assert all(not e.earned for e in evals)

    with pytest.raises(ValueError):
        PracticeGoal(goal_id="bad", title="Zero", metric="total_hours", target_value=0)

    bad_metric_goal = PracticeGoal(goal_id="g", title="Unknown", metric="unknown_metric", target_value=5)
    with pytest.raises(ValueError):
        evaluate_goal(bad_metric_goal, stats)
