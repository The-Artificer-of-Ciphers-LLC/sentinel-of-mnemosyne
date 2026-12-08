"""Unit and route tests for the music practice history & streak engine (HIST-01..04)."""
from __future__ import annotations

from datetime import date as dt_date, datetime, timedelta, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

from app.history import (
    compute_piece_history,
    compute_streaks,
    compute_summary_history,
    compute_window_history,
    load_practice_sessions,
    parse_practice_note,
)
from app.main import REGISTRATION_PAYLOAD, app
from app.models import PieceEntry, PracticeLogRequest
from app.notes import render_practice_note


class FakeVault:
    """In-memory fake ObsidianClientCore for history tests."""

    def __init__(self, notes: dict[str, str] | None = None) -> None:
        self.notes: dict[str, str] = dict(notes or {})

    async def list_directory(self, prefix: str) -> list[str]:
        normalized = prefix.rstrip("/") + "/"
        return sorted(path for path in self.notes if path.startswith(normalized))

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)


def _make_rendered_note(
    *,
    date: str,
    instrument: str = "Piano",
    duration_minutes: int = 30,
    pieces: list[tuple[str, int | None, int | None]] | None = None,
    focus_area: str | None = None,
) -> str:
    req = PracticeLogRequest(
        date=date,
        instrument=instrument,
        duration_minutes=duration_minutes,
        pieces=[
            PieceEntry(name=name, bpm=bpm, target_bpm=target_bpm)
            for name, bpm, target_bpm in (pieces or [])
        ],
        focus_area=focus_area,
    )
    body, _ = render_practice_note(req, date)
    return body


def test_parse_practice_note_roundtrip_and_unquoted_yaml_date() -> None:
    rendered = _make_rendered_note(
        date="2026-12-01",
        instrument="Piano",
        duration_minutes=45,
        pieces=[("Clair de Lune", 72, 84)],
        focus_area="Dynamics",
    )
    session = parse_practice_note("music/practice-log/2026-12-01-piano.md", rendered)
    assert session is not None
    assert session.date == dt_date(2026, 12, 1)
    assert session.instrument == "Piano"
    assert session.duration_minutes == 45
    assert session.focus_area == "Dynamics"
    assert len(session.pieces) == 1
    assert session.pieces[0].slug == "clair-de-lune"
    assert session.pieces[0].bpm == 72
    assert session.pieces[0].target_bpm == 84

    # Unquoted YAML date (parsed as datetime.date by yaml.safe_load)
    unquoted = (
        "---\n"
        "type: practice-log\n"
        "date: 2026-12-02\n"
        "instrument: Guitar\n"
        "duration_minutes: 25\n"
        "pieces: []\n"
        "---\n\n# Note\n"
    )
    session2 = parse_practice_note("music/practice-log/2026-12-02-guitar.md", unquoted)
    assert session2 is not None
    assert session2.date == dt_date(2026, 12, 2)
    assert session2.date_str == "2026-12-02"


def test_parse_practice_note_ignores_invalid_or_other_types() -> None:
    assert parse_practice_note("a.md", "No frontmatter here") is None
    assert parse_practice_note("a.md", "---\ntype: lesson\ndate: 2026-12-01\n---\n") is None
    assert parse_practice_note("a.md", "---\ntype: practice-log\ndate: bad\nduration_minutes: 10\n---\n") is None
    assert parse_practice_note("a.md", "---\ntype: practice-log\ndate: 2026-12-01\nduration_minutes: -5\n---\n") is None
    assert parse_practice_note("a.md", "---\n: invalid: [yaml\n---\n") is None


def test_compute_streaks_logic() -> None:
    today = dt_date(2026, 12, 8)
    assert compute_streaks(set(), today=today) == (0, 0)

    # Streak active today: Dec 6, 7, 8 -> current=3, longest=4 (Nov 1..4)
    dates = {
        dt_date(2026, 11, 1),
        dt_date(2026, 11, 2),
        dt_date(2026, 11, 3),
        dt_date(2026, 11, 4),
        dt_date(2026, 12, 6),
        dt_date(2026, 12, 7),
        dt_date(2026, 12, 8),
    }
    assert compute_streaks(dates, today=today) == (3, 4)

    # Streak active yesterday (today not yet logged): Dec 6, 7 -> current=2, longest=2
    yesterday_dates = {dt_date(2026, 12, 6), dt_date(2026, 12, 7)}
    assert compute_streaks(yesterday_dates, today=today) == (2, 2)

    # Broken streak (last practiced 2 days ago) -> current=0, longest=2
    broken_dates = {dt_date(2026, 12, 5), dt_date(2026, 12, 6)}
    assert compute_streaks(broken_dates, today=today) == (0, 2)


async def test_load_and_compute_piece_window_summary() -> None:
    vault = FakeVault(
        {
            "music/practice-log/2026-12-06-piano.md": _make_rendered_note(
                date="2026-12-06",
                instrument="Piano",
                duration_minutes=30,
                pieces=[("Clair de Lune", 68, 80)],
                focus_area="Dynamics",
            ),
            "music/practice-log/2026-12-07-piano.md": _make_rendered_note(
                date="2026-12-07",
                instrument="Piano",
                duration_minutes=45,
                pieces=[("Clair de Lune", 74, 80), ("Scales", None, None)],
                focus_area="Tempo",
            ),
            "music/practice-log/2026-12-07-guitar.md": _make_rendered_note(
                date="2026-12-07",
                instrument="Guitar",
                duration_minutes=20,
                pieces=[("Blackbird", 90, 96)],
                focus_area="Dynamics",
            ),
            "music/practice-log/practice-log-index.md": "# Index\n",
        }
    )

    sessions = await load_practice_sessions(vault)
    assert len(sessions) == 3

    piece = compute_piece_history(sessions, "Clair de Lune")
    assert piece == {
        "piece_slug": "clair-de-lune",
        "total_minutes": 75,
        "session_count": 2,
        "last_practiced": "2026-12-07",
        "bpm_progression": [
            {"date": "2026-12-06", "bpm": 68, "target_bpm": 80},
            {"date": "2026-12-07", "bpm": 74, "target_bpm": 80},
        ],
    }

    missing_piece = compute_piece_history(sessions, "Moonlight Sonata")
    assert missing_piece == {
        "piece_slug": "moonlight-sonata",
        "total_minutes": 0,
        "session_count": 0,
        "last_practiced": None,
        "bpm_progression": [],
    }

    window = compute_window_history(
        sessions,
        start_date=dt_date(2026, 12, 7),
        end_date=dt_date(2026, 12, 7),
    )
    assert window["total_minutes"] == 65
    assert window["session_count"] == 2
    assert window["minutes_by_instrument"] == {"Piano": 45, "Guitar": 20}
    assert window["minutes_by_piece"] == {
        "clair-de-lune": 45,
        "scales": 45,
        "blackbird": 20,
    }
    assert len(window["sessions"]) == 2

    summary = compute_summary_history(sessions, today=dt_date(2026, 12, 7))
    assert summary == {
        "current_streak_days": 2,
        "longest_streak_days": 2,
        "total_minutes": 95,
        "total_sessions": 3,
        "minutes_by_instrument": {"Piano": 75, "Guitar": 20},
        "minutes_by_focus": {"Dynamics": 50, "Tempo": 45},
    }


async def test_history_routes_http_contracts() -> None:
    today = datetime.now(timezone.utc).date()
    yesterday = (today - timedelta(days=1)).isoformat()
    today_str = today.isoformat()

    vault = FakeVault(
        {
            f"music/practice-log/{yesterday}-piano.md": _make_rendered_note(
                date=yesterday,
                instrument="Piano",
                duration_minutes=40,
                pieces=[("Arabesque No. 1", 80, 100)],
                focus_area="Arpeggios",
            ),
            f"music/practice-log/{today_str}-piano.md": _make_rendered_note(
                date=today_str,
                instrument="Piano",
                duration_minutes=50,
                pieces=[("Arabesque No. 1", 88, 100)],
                focus_area="Dynamics",
            ),
        }
    )

    app.state.obsidian_client = vault
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # POST /history/piece
            r_piece = await client.post("/history/piece", json={"piece": "Arabesque No. 1"})
            assert r_piece.status_code == 200
            assert r_piece.json() == {
                "piece_slug": "arabesque-no-1",
                "total_minutes": 90,
                "session_count": 2,
                "last_practiced": today_str,
                "bpm_progression": [
                    {"date": yesterday, "bpm": 80, "target_bpm": 100},
                    {"date": today_str, "bpm": 88, "target_bpm": 100},
                ],
            }

            # POST /history/window (default days=7)
            r_window = await client.post("/history/window", json={})
            assert r_window.status_code == 200
            w_data = r_window.json()
            assert w_data["end_date"] == today_str
            assert w_data["start_date"] == (today - timedelta(days=6)).isoformat()
            assert w_data["total_minutes"] == 90
            assert w_data["session_count"] == 2
            assert w_data["minutes_by_instrument"] == {"Piano": 90}
            assert w_data["minutes_by_piece"] == {"arabesque-no-1": 90}
            assert len(w_data["sessions"]) == 2

            # POST /history/window explicit range
            r_window_explicit = await client.post(
                "/history/window",
                json={"start_date": yesterday, "end_date": yesterday},
            )
            assert r_window_explicit.status_code == 200
            assert r_window_explicit.json()["total_minutes"] == 40
            assert r_window_explicit.json()["session_count"] == 1

            # GET /history/summary
            r_summary = await client.get("/history/summary")
            assert r_summary.status_code == 200
            assert r_summary.json() == {
                "current_streak_days": 2,
                "longest_streak_days": 2,
                "total_minutes": 90,
                "total_sessions": 2,
                "minutes_by_instrument": {"Piano": 90},
                "minutes_by_focus": {"Arpeggios": 40, "Dynamics": 50},
            }

            # Validation errors
            r_bad_piece = await client.post("/history/piece", json={"piece": "   "})
            assert r_bad_piece.status_code == 422

            r_bad_window = await client.post(
                "/history/window",
                json={"start_date": today_str, "end_date": yesterday},
            )
            assert r_bad_window.status_code == 422

            r_bad_days = await client.post("/history/window", json={"days": 0})
            assert r_bad_days.status_code == 422
    finally:
        delattr(app.state, "obsidian_client")


async def test_history_routes_return_503_when_obsidian_uninitialized() -> None:
    if hasattr(app.state, "obsidian_client"):
        delattr(app.state, "obsidian_client")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/history/summary")
        assert resp.status_code == 503


def test_registration_payload_includes_history_routes() -> None:
    paths = {r["path"] for r in REGISTRATION_PAYLOAD["routes"]}
    assert {"history/piece", "history/window", "history/summary"}.issubset(paths)
