"""Comprehensive tests for DAW plugin extraction, DAW routes, and gamification routes."""
from __future__ import annotations

import base64
import gzip
import json
from datetime import date as dt_date
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.daw.parser import (
    DawParserError,
    attach_daw_to_note,
    detect_daw_type,
    parse_ableton_als_xml,
    parse_daw_bytes,
    parse_daw_project,
    parse_json_project,
    parse_reaper_rpp_text,
)
from app.gamification.badges import (
    PracticeGoal,
    build_gamification_report,
    compute_practice_stats,
    evaluate_goal,
)
from app.gamification.goals_store import load_goals, render_goal_note, save_goal
from app.history import ParsedPieceEntry, PracticeSession
from app.routes.daw import router as daw_router
from app.routes.gamification import router as gamification_router
from app.seed import HUB_NOTES
from sentinel_shared.graph_check import build_graph_report, extract_wikilinks


class FakeObsidianVault:
    """In-memory Obsidian vault stub implementing ObsidianClientCore methods."""

    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(HUB_NOTES)
        if initial:
            self.notes.update(initial)

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content

    async def list_directory(self, prefix: str) -> list[str]:
        norm = prefix.rstrip("/") + "/"
        return sorted(p for p in self.notes if p.startswith(norm))


def _make_test_client(vault: FakeObsidianVault) -> TestClient:
    app = FastAPI()
    app.state.obsidian_client = vault
    app.include_router(daw_router)
    app.include_router(gamification_router)
    return TestClient(app)


# ---------------------------------------------------------------------------
# DAW-01: Plugin extraction (Ableton, JSON, REAPER) & detect/parse_bytes
# ---------------------------------------------------------------------------

ALS_WITH_PLUGINS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Ableton MajorVersion="5" MinorVersion="11.0">
  <LiveSet>
    <MasterTrack>
      <DeviceChain>
        <Mixer>
          <Tempo><Manual Value="122.0" /></Tempo>
          <RemoteableTimeSignature>
            <Numerator Value="4" />
            <Denominator Value="4" />
          </RemoteableTimeSignature>
        </Mixer>
        <DeviceChain>
          <Devices>
            <GlueCompressor />
          </Devices>
        </DeviceChain>
      </DeviceChain>
    </MasterTrack>
    <Tracks>
      <MidiTrack Id="1">
        <Name><UserName Value="Lead Synth" /></Name>
        <DeviceChain>
          <DeviceChain>
            <Devices>
              <PluginDevice>
                <PluginDesc>
                  <Vst3PluginInfo><Name Value="Serum" /></Vst3PluginInfo>
                </PluginDesc>
              </PluginDevice>
              <Eq8><UserName Value="Synth EQ" /></Eq8>
            </Devices>
          </DeviceChain>
        </DeviceChain>
      </MidiTrack>
      <AudioTrack Id="2">
        <Name><UserName Value="Vocals" /></Name>
        <DeviceChain>
          <DeviceChain>
            <Devices>
              <PluginDevice>
                <PluginDesc>
                  <VstPluginInfo><PlugName Value="FabFilter Pro-C 2" /></VstPluginInfo>
                </PluginDesc>
              </PluginDevice>
              <PluginDevice>
                <PluginDesc>
                  <AuPluginInfo><Name Value="ValhallaVintageVerb" /></AuPluginInfo>
                </PluginDesc>
              </PluginDevice>
            </Devices>
          </DeviceChain>
        </DeviceChain>
      </AudioTrack>
    </Tracks>
  </LiveSet>
</Ableton>
"""

SAMPLE_RPP_TEXT = """<REAPER_PROJECT 0.1 "7.12/macOS-arm64" 1733600000
  TEMPO 136.5 7 8
  SAMPLERATE 48000 0 0
  <TRACK {11111111-1111-1111-1111-111111111111}
    NAME "Drums"
    <FXCHAIN
      <VST "VST3: Superior Drummer 3 (Toontrack)" sd3.vst3 0 "" 1234
      >
      <JS "JS: Volume Adjustment" ""
      >
    >
  >
  <TRACK {22222222-2222-2222-2222-222222222222}
    NAME "Bass"
    <FXCHAIN
      <AU "AU: Ampeg SVT-VR (Plugin Alliance)" ""
      >
      <CLAP "CLAP: Surge XT" ""
      >
    >
  >
>
"""


def test_ableton_plugin_extraction() -> None:
    meta = parse_ableton_als_xml(ALS_WITH_PLUGINS_XML, title="Club Sketch")
    assert meta.daw_type == "ableton"
    assert meta.bpm == 122.0
    assert meta.track_count == 2
    assert meta.plugin_count == 5

    by_name = {p.name: p for p in meta.plugins}
    assert by_name["GlueCompressor"].plugin_type == "ableton_device"
    assert by_name["GlueCompressor"].track_name == "Master"
    assert by_name["Serum"].plugin_type == "vst3"
    assert by_name["Serum"].track_name == "Lead Synth"
    assert by_name["Synth EQ"].plugin_type == "ableton_device"
    assert by_name["Synth EQ"].track_name == "Lead Synth"
    assert by_name["FabFilter Pro-C 2"].plugin_type == "vst"
    assert by_name["FabFilter Pro-C 2"].track_name == "Vocals"
    assert by_name["ValhallaVintageVerb"].plugin_type == "au"
    assert by_name["ValhallaVintageVerb"].track_name == "Vocals"


def test_json_plugin_extraction() -> None:
    payload = {
        "daw": "logic_pro",
        "title": "Ambient Demo",
        "bpm": 88,
        "plugins": [{"name": "Ozone 11", "type": "au"}],
        "tracks": [
            {
                "name": "Pad",
                "type": "midi",
                "plugins": [{"name": "Alchemy", "type": "au"}],
                "devices": ["Channel EQ"],
            }
        ],
    }
    meta = parse_json_project(payload)
    assert meta.daw_type == "logic"
    assert meta.plugin_count == 3
    assert [(p.name, p.plugin_type, p.track_name) for p in meta.plugins] == [
        ("Ozone 11", "au", None),
        ("Alchemy", "au", "Pad"),
        ("Channel EQ", "device", "Pad"),
    ]


def test_reaper_rpp_parsing_and_file_dispatch(tmp_path: Path) -> None:
    meta = parse_reaper_rpp_text(SAMPLE_RPP_TEXT, title="Odd Meter Rock")
    assert meta.daw_type == "reaper"
    assert meta.bpm == 136.5
    assert meta.time_signature == "7/8"
    assert meta.sample_rate == 48000
    assert meta.track_count == 2
    assert [t.name for t in meta.tracks] == ["Drums", "Bass"]
    assert meta.plugin_count == 4
    assert [(p.name, p.plugin_type, p.track_name) for p in meta.plugins] == [
        ("Superior Drummer 3 (Toontrack)", "vst3", "Drums"),
        ("Volume Adjustment", "js", "Drums"),
        ("Ampeg SVT-VR (Plugin Alliance)", "au", "Bass"),
        ("Surge XT", "clap", "Bass"),
    ]

    rpp_file = tmp_path / "odd_meter.rpp"
    rpp_file.write_text(SAMPLE_RPP_TEXT, encoding="utf-8")
    file_meta = parse_daw_project(rpp_file, base_dir=tmp_path)
    assert file_meta.daw_type == "reaper"
    assert file_meta.plugin_count == 4

    with pytest.raises(DawParserError, match="REAPER_PROJECT"):
        parse_reaper_rpp_text("not a reaper file")


def test_detect_daw_type_and_parse_daw_bytes() -> None:
    assert detect_daw_type("track.als") == "ableton"
    assert detect_daw_type("song.rpp") == "reaper"
    assert detect_daw_type("sketch.logicx") == "logic"
    assert detect_daw_type("beat.flp") == "fl_studio"
    assert detect_daw_type("unknown.xyz", explicit_daw="Logic Pro") == "logic"

    als_bytes = gzip.compress(ALS_WITH_PLUGINS_XML.encode("utf-8"))
    meta = parse_daw_bytes(als_bytes, filename="club.als")
    assert meta.daw_type == "ableton"
    assert meta.title == "club"
    assert meta.plugin_count == 5


def test_attach_daw_to_note_preserves_wikilinks_and_schema() -> None:
    original = """---
type: idea
title: Midnight Riff
slug: midnight-riff
---

# Midnight Riff

## Notes
Inspired by [[other-idea]].

## Links
- [[ideas-index]]

```_schema
title: Midnight Riff
wikilinks:
  - ideas-index
  - other-idea
```
"""
    meta = parse_reaper_rpp_text(SAMPLE_RPP_TEXT, title="Midnight Riff")
    updated = attach_daw_to_note(original, meta, project_ref="/studio/midnight.rpp")

    assert "daw_type: reaper" in updated
    assert "daw_project: /studio/midnight.rpp" in updated
    assert "daw_bpm: 136.5" in updated
    assert "daw_tracks: 2" in updated
    assert "## DAW Project" in updated
    assert "[[ideas-index]]" in updated
    assert "[[other-idea]]" in updated

    stripped = updated.rstrip()
    assert stripped.endswith("```")
    schema_raw = stripped[stripped.rindex("```_schema") + len("```_schema") : -3]
    schema = yaml.safe_load(schema_raw)
    assert schema["wikilinks"] == ["ideas-index", "other-idea"]
    assert schema["daw_context"]["daw_type"] == "reaper"
    assert schema["daw_context"]["plugin_count"] == 4
    assert schema["daw_context"]["project_ref"] == "/studio/midnight.rpp"


# ---------------------------------------------------------------------------
# DAW-02: Routes (POST /daw/parse, POST /daw/link)
# ---------------------------------------------------------------------------


def test_daw_parse_route_creates_idea_and_practice_notes(tmp_path: Path) -> None:
    vault = FakeObsidianVault()
    client = _make_test_client(vault)

    als_b64 = base64.b64encode(gzip.compress(ALS_WITH_PLUGINS_XML.encode("utf-8"))).decode("ascii")
    resp_idea = client.post(
        "/daw/parse",
        json={
            "content_base64": als_b64,
            "filename": "synthwave_sketch.als",
            "create_note_type": "idea",
            "instrument": "Synthesizer",
        },
    )
    assert resp_idea.status_code == 200
    data_idea = resp_idea.json()
    assert data_idea["note_type"] == "idea"
    assert data_idea["note_path"] == "music/ideas/synthwave-sketch.md"
    assert data_idea["metadata"]["plugin_count"] == 5

    rpp_file = tmp_path / "prog_jam.rpp"
    rpp_file.write_text(SAMPLE_RPP_TEXT, encoding="utf-8")
    resp_practice = client.post(
        "/daw/parse",
        json={
            "file_path": str(rpp_file),
            "create_note_type": "practice",
            "instrument": "Electric Guitar",
            "duration_minutes": 45,
            "date": "2026-12-08",
        },
    )
    assert resp_practice.status_code == 200
    data_prac = resp_practice.json()
    assert data_prac["note_type"] == "practice"
    assert data_prac["note_path"] == "music/practice-log/2026-12-08-electric-guitar.md"

    report = build_graph_report(vault.notes)
    assert report.orphans == []


def test_daw_link_route_path_reference_and_errors() -> None:
    initial_note = """---
type: idea
title: Existing Idea
slug: existing-idea
---

# Existing Idea

## Links
- [[ideas-index]]

```_schema
title: Existing Idea
wikilinks:
  - ideas-index
```
"""
    vault = FakeObsidianVault({"music/ideas/existing-idea.md": initial_note})
    client = _make_test_client(vault)

    # Path-only reference to a Logic Pro bundle that doesn't exist on disk
    resp = client.post(
        "/daw/link",
        json={
            "note_path": "music/ideas/existing-idea.md",
            "project_path": "/Users/artist/Music/Logic/Existing Idea.logicx",
            "bpm": 110.0,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["daw_type"] == "logic"
    assert body["linked"] is True
    assert "daw_type: logic" in vault.notes["music/ideas/existing-idea.md"]
    assert build_graph_report(vault.notes).orphans == []

    # 404 when note doesn't exist
    missing = client.post(
        "/daw/link",
        json={
            "note_path": "music/ideas/does-not-exist.md",
            "project_path": "/tmp/foo.als",
        },
    )
    assert missing.status_code == 404


# ---------------------------------------------------------------------------
# GAME-01 & GAME-02: Badges, Goals Store, and Routes
# ---------------------------------------------------------------------------


def _make_session(
    day: dt_date,
    instrument: str,
    minutes: int,
    pieces: tuple[str, ...] = (),
    idx: int = 1,
) -> PracticeSession:
    return PracticeSession(
        path=f"music/practice-log/{day.isoformat()}-{idx}.md",
        date=day,
        date_str=day.isoformat(),
        instrument=instrument,
        duration_minutes=minutes,
        pieces=tuple(ParsedPieceEntry(name=p, slug=p) for p in pieces),
    )


def test_piece_hours_and_routine_badges_and_goal_metrics() -> None:
    today = dt_date(2026, 12, 8)
    sessions = [
        _make_session(dt_date(2026, 12, 7), "piano", 300, pieces=("claire-de-lune",)),
        _make_session(dt_date(2026, 12, 8), "piano", 300, pieces=("claire-de-lune",)),
        _make_session(dt_date(2026, 12, 8), "guitar", 90, pieces=("blackbird",), idx=2),
    ]

    stats = compute_practice_stats(sessions, today=today, completed_routines_count=1)
    assert stats.minutes_by_piece["claire-de-lune"] == 600
    assert stats.max_piece_hours == 10.0
    assert stats.completed_routines_count == 1

    report = build_gamification_report(
        sessions,
        today=today,
        completed_routines_count=1,
    )
    earned_ids = {b.badge.id for b in report.earned_badges}
    assert "piece_hours_10" in earned_ids
    assert "routine_completed_1" in earned_ids
    assert "routine_completed_10" not in earned_ids

    g_piece = PracticeGoal(
        goal_id="claire-10h",
        title="Claire 10h",
        metric="piece_hours",
        target_value=10.0,
        piece_slug="claire-de-lune",
    )
    g_inst = PracticeGoal(
        goal_id="guitar-120m",
        title="Guitar 120m",
        metric="instrument_minutes",
        target_value=120.0,
        instrument="guitar",
    )
    g_routine = PracticeGoal(
        goal_id="routines-5",
        title="5 Routines",
        metric="completed_routines",
        target_value=5.0,
    )
    assert evaluate_goal(g_piece, stats).completed is True
    assert evaluate_goal(g_inst, stats).current_value == 90.0
    assert evaluate_goal(g_inst, stats).percent_complete == 75.0
    assert evaluate_goal(g_routine, stats).current_value == 1.0


@pytest.mark.asyncio
async def test_goals_store_persistence_and_zero_orphan() -> None:
    vault = FakeObsidianVault()
    goal = PracticeGoal(
        goal_id="bach-prelude-10h",
        title="Master Bach Prelude",
        metric="piece_hours",
        target_value=10.0,
        piece_slug="bach-prelude",
        instrument="piano",
        deadline="2027-01-15",
    )
    path = await save_goal(vault, goal)
    assert path == "music/goals/bach-prelude-10h.md"

    note_text = vault.notes[path]
    assert note_text.rstrip().endswith("```")
    assert "```_schema" in note_text
    assert "index" in extract_wikilinks(note_text)
    assert build_graph_report(vault.notes).orphans == []

    loaded = await load_goals(vault)
    assert loaded == [goal]

    rendered = render_goal_note(goal)
    assert "piece_slug: bach-prelude" in rendered


def test_gamification_routes_crud_and_report() -> None:
    practice_note = """---
type: practice-log
date: 2026-12-08
instrument: Piano
duration_minutes: 600
pieces:
  - name: Claire de Lune
    slug: claire-de-lune
---

# Practice Log

## Links
- [[practice-log-index]]
"""
    routine_note = """---
type: routine
slug: piano-warmup
title: Piano Warmup
completed: true
---

# Piano Warmup

## Links
- [[index]]
"""
    vault = FakeObsidianVault(
        {
            "music/practice-log/2026-12-08-piano.md": practice_note,
            "music/routines/piano-warmup.md": routine_note,
        }
    )
    client = _make_test_client(vault)

    # Create goal
    create_resp = client.post(
        "/gamification/goals",
        json={
            "title": "Claire 10 Hours",
            "metric": "piece_hours",
            "target_value": 10.0,
            "piece_slug": "Claire de Lune",
            "deadline": "2027-02-01",
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    assert created["path"] == "music/goals/claire-10-hours.md"
    assert created["goal"]["completed"] is True
    assert created["goal"]["current_value"] == 10.0
    assert build_graph_report(vault.notes).orphans == []

    # List goals
    list_resp = client.get("/gamification/goals")
    assert list_resp.status_code == 200
    assert len(list_resp.json()["goals"]) == 1

    # Update goal
    upd_resp = client.post(
        "/gamification/goals/update",
        json={
            "goal_id": "claire-10-hours",
            "target_value": 20.0,
            "status": "active",
        },
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["goal"]["target_value"] == 20.0
    assert upd_resp.json()["goal"]["percent_complete"] == 50.0

    # Badges & Report
    badges_resp = client.get("/gamification/badges")
    assert badges_resp.status_code == 200
    earned_ids = {b["id"] for b in badges_resp.json()["earned_badges"]}
    assert "piece_hours_10" in earned_ids
    assert "routine_completed_1" in earned_ids

    report_resp = client.get("/gamification/report")
    assert report_resp.status_code == 200
    rep = report_resp.json()
    assert rep["stats"]["max_piece_hours"] == 10.0
    assert rep["stats"]["completed_routines_count"] == 1
    assert len(rep["goals"]) == 1

    # 404 on unknown goal update
    missing_upd = client.post(
        "/gamification/goals/update",
        json={"goal_id": "nonexistent-goal", "status": "paused"},
    )
    assert missing_upd.status_code == 404
