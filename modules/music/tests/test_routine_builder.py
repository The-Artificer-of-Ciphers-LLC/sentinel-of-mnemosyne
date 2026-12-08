"""Tests for Phase 52 Routine Builder (RTN-01..07) engine and HTTP routes."""
from __future__ import annotations

import json
from datetime import date as dt_date, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import yaml

from app.main import app
from app.models import PieceEntry, PracticeLogRequest
from app.notes import render_practice_note
from app.pedagogy import validate_routine_guardrails
from app.routine_builder import (
    build_deterministic_routine,
    build_history_summary,
    generate_routine,
    render_routine_note,
)
from app.routine_models import (
    DEFAULT_SAFETY_DISCLAIMER,
    GeneratedRoutine,
    InstrumentType,
    ProductionTrack,
    RoutineBlock,
    RoutineRequest,
    SkillCategory,
    SkillLevel,
)


class FakeVault:
    """In-memory fake ObsidianClientCore for routine builder tests."""

    def __init__(self, notes: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(notes or {})

    async def list_directory(self, prefix: str) -> list[str]:
        normalized = prefix.rstrip("/") + "/"
        return sorted(path for path in self.notes if path.startswith(normalized))

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content


def _make_practice_note(
    *,
    date_str: str,
    instrument: str = "Electric Guitar",
    duration_minutes: int = 30,
    pieces: list[tuple[str, int | None, int | None]] | None = None,
    focus_area: str | None = "technique",
) -> str:
    req = PracticeLogRequest(
        date=date_str,
        instrument=instrument,
        duration_minutes=duration_minutes,
        pieces=[
            PieceEntry(name=name, bpm=bpm, target_bpm=target_bpm)
            for name, bpm, target_bpm in (pieces or [])
        ],
        focus_area=focus_area,
    )
    body, _ = render_practice_note(req, date_str)
    return body


@pytest.mark.parametrize("instrument", list(InstrumentType))
def test_deterministic_routine_all_instruments_valid_and_safe(
    instrument: InstrumentType,
) -> None:
    req = RoutineRequest(
        instrument=instrument,
        duration_minutes=45,
        skill_level=SkillLevel.INTERMEDIATE,
        production_track=ProductionTrack.MIXING if instrument == InstrumentType.PRODUCTION else None,
    )
    routine = build_deterministic_routine(req)
    assert routine.duration_minutes == 45
    assert sum(b.duration_minutes for b in routine.blocks) == 45
    assert routine.disclaimer == DEFAULT_SAFETY_DISCLAIMER
    validation = validate_routine_guardrails(routine)
    assert validation.valid, validation.errors


async def test_history_summary_adapts_under_practiced_and_due_pieces() -> None:
    old_date = (dt_date.today() - timedelta(days=5)).isoformat()
    vault = FakeVault(
        {
            f"music/practice-log/{old_date}-electric-guitar.md": _make_practice_note(
                date_str=old_date,
                instrument="Electric Guitar",
                duration_minutes=40,
                pieces=[("Autumn Leaves", 84, 112)],
                focus_area="technique",
            )
        }
    )
    summary, tempos = await build_history_summary(vault, InstrumentType.ELECTRIC_GUITAR)
    assert summary.total_sessions == 1
    assert "autumn-leaves" in summary.due_pieces
    assert SkillCategory.EAR_TRAINING in summary.under_practiced_categories
    assert tempos["autumn-leaves"] == (84, 112)

    routine, saved_path = await generate_routine(
        RoutineRequest(
            instrument=InstrumentType.ELECTRIC_GUITAR,
            duration_minutes=45,
            target_pieces=["autumn-leaves"],
        ),
        vault,
        save=True,
        use_llm=False,
    )
    assert routine.adapted_from_history is True
    assert saved_path == f"music/routines/{routine.slug}.md"
    assert saved_path in vault.notes
    note_text = vault.notes[saved_path]
    assert "[[index]]" in note_text
    assert "```_schema" in note_text
    assert DEFAULT_SAFETY_DISCLAIMER in note_text


async def test_llm_enrichment_used_when_valid_and_falls_back_on_pitfall8() -> None:
    vault = FakeVault()
    req = RoutineRequest(instrument=InstrumentType.PIANO, duration_minutes=30)

    # 1. Valid LLM response
    valid_enriched = GeneratedRoutine(
        title="Custom Piano Clarity Session",
        slug="custom-piano-clarity-session",
        instrument=InstrumentType.PIANO,
        duration_minutes=30,
        skill_level=SkillLevel.INTERMEDIATE,
        blocks=[
            RoutineBlock(
                title="Gentle Scale Activation",
                category=SkillCategory.WARMUP,
                duration_minutes=5,
                description="Slow C major 1-octave parallel scales.",
                listen_for="Even tone across all five notes.",
            ),
            RoutineBlock(
                title="Voicing Balance Drill",
                category=SkillCategory.REPERTOIRE,
                duration_minutes=20,
                description="Play melody + shell voicings at 72 BPM.",
                listen_for="Melody projects clearly above left-hand chords.",
            ),
            RoutineBlock(
                title="Session Log",
                category=SkillCategory.COOLDOWN,
                duration_minutes=5,
                description="Note clean tempo achieved.",
            ),
        ],
    )
    mock_core = AsyncMock()
    mock_core.complete = AsyncMock(
        return_value={"content": valid_enriched.model_dump_json(), "model": "test-model"}
    )

    routine, _ = await generate_routine(
        req, vault, save=False, use_llm=True, core_client=mock_core
    )
    assert routine.title == "Custom Piano Clarity Session"

    # 2. Pitfall 8 prohibited content triggers deterministic fallback
    unsafe_payload = valid_enriched.model_dump(mode="json")
    unsafe_payload["blocks"][0]["description"] = "Relax your wrist and do gentle wrist stretching."
    mock_core.complete = AsyncMock(
        return_value={"content": json.dumps(unsafe_payload), "model": "test-model"}
    )

    fallback_routine, _ = await generate_routine(
        req, vault, save=False, use_llm=True, core_client=mock_core
    )
    assert fallback_routine.title == "Piano / Keys Practice Routine (30m)"
    assert validate_routine_guardrails(fallback_routine).valid

    # 3. Network error falls back cleanly
    mock_core.complete = AsyncMock(side_effect=httpx.ConnectError("core offline"))
    offline_routine, _ = await generate_routine(
        req, vault, save=False, use_llm=True, core_client=mock_core
    )
    assert offline_routine.duration_minutes == 30
    assert validate_routine_guardrails(offline_routine).valid


async def test_http_routine_build_list_and_feedback_roundtrip() -> None:
    vault = FakeVault()
    app.state.obsidian_client = vault

    with patch(
        "app.routine_builder.SentinelCoreClient.complete",
        new=AsyncMock(side_effect=httpx.ConnectError("offline")),
    ):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Build & save=True
            build_resp = await client.post(
                "/routine/build",
                json={
                    "instrument": "guitar",
                    "duration_minutes": 40,
                    "skill_level": "intermediate",
                    "focus_areas": ["technique", "ear_training"],
                    "piece_slugs": ["little-wing"],
                    "save": True,
                },
            )
            assert build_resp.status_code == 200
            build_data = build_resp.json()
            assert build_data["saved_path"] == "music/routines/electric-guitar-40m.md"
            assert build_data["routine"]["duration_minutes"] == 40
            assert sum(b["duration_minutes"] for b in build_data["routine"]["blocks"]) == 40

            # 2. Collision-safe second save
            build_resp_2 = await client.post(
                "/routine/build",
                json={
                    "instrument": "electric-guitar",
                    "duration_minutes": 40,
                    "save": True,
                },
            )
            assert build_resp_2.status_code == 200
            assert build_resp_2.json()["saved_path"] == "music/routines/electric-guitar-40m-2.md"

            # 3. save=False does not persist
            nosave_resp = await client.post(
                "/routine/build",
                json={
                    "instrument": "synth",
                    "duration_minutes": 30,
                    "save": False,
                },
            )
            assert nosave_resp.status_code == 200
            assert nosave_resp.json()["saved_path"] is None

            # 4. List routines
            list_resp = await client.get("/routine/list")
            assert list_resp.status_code == 200
            routines = list_resp.json()["routines"]
            assert len(routines) == 2
            slugs = {r["slug"] for r in routines}
            assert slugs == {"electric-guitar-40m", "electric-guitar-40m-2"}

            # 5. Feedback on existing routine
            fb_resp = await client.post(
                "/routine/feedback",
                json={
                    "routine_slug": "electric-guitar-40m",
                    "rating": 5,
                    "notes": "Tempo ladder felt dialed in.",
                    "completed": True,
                },
            )
            assert fb_resp.status_code == 200
            assert fb_resp.json() == {
                "routine_slug": "electric-guitar-40m",
                "path": "music/routines/electric-guitar-40m.md",
                "recorded": True,
            }
            updated_note = vault.notes["music/routines/electric-guitar-40m.md"]
            assert "## Feedback" in updated_note
            assert "Tempo ladder felt dialed in." in updated_note
            assert "```_schema" in updated_note

            # Frontmatter reflects rating & completed
            fm_text = updated_note.split("---", 2)[1]
            fm = yaml.safe_load(fm_text)
            assert fm["rating"] == 5
            assert fm["completed"] is True
            assert len(fm["feedback"]) == 1

            # 6. Feedback on missing routine -> 404
            missing_resp = await client.post(
                "/routine/feedback",
                json={
                    "routine_slug": "does-not-exist",
                    "rating": 3,
                    "notes": "Missing",
                    "completed": False,
                },
            )
            assert missing_resp.status_code == 404
