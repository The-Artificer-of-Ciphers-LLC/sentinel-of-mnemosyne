"""Unit tests for the Discord ``:music`` command surface and contract layer."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

import bot
import command_router
import music_contract
import music_dispatch


# ---------------------------------------------------------------------------
# Contract tests (music_contract.py)
# ---------------------------------------------------------------------------


def test_music_module_call_is_frozen():
    call = music_contract.healthz_call()
    with pytest.raises(FrozenInstanceError):
        call.route = "other"  # type: ignore[misc]


def test_healthz_call_contract():
    call = music_contract.healthz_call()
    assert call.route == "modules/music/healthz"
    assert call.method == "GET"
    assert call.payload == {}


def test_practice_log_call_contract_minimal_and_full():
    minimal = music_contract.practice_log_call(instrument="guitar", duration_minutes=30)
    assert minimal.route == "modules/music/practice/log"
    assert minimal.method == "POST"
    assert minimal.payload == {
        "instrument": "guitar",
        "duration_minutes": 30,
        "pieces": [],
    }

    full = music_contract.practice_log_call(
        instrument="piano",
        duration_minutes=45,
        pieces=[{"name": "Clair de Lune", "bpm": 90, "target_bpm": 110}],
        focus_area="dynamics",
        mood="focused",
        energy=4,
        pre_goal="even tone",
        post_reflection="left hand improved",
        audio_ref="take-1.m4a",
        notes="bar 16",
        date="2026-12-08",
    )
    assert full.route == "modules/music/practice/log"
    assert full.method == "POST"
    assert full.payload == {
        "instrument": "piano",
        "duration_minutes": 45,
        "pieces": [{"name": "Clair de Lune", "bpm": 90, "target_bpm": 110}],
        "date": "2026-12-08",
        "focus_area": "dynamics",
        "mood": "focused",
        "energy": 4,
        "pre_goal": "even tone",
        "post_reflection": "left hand improved",
        "audio_ref": "take-1.m4a",
        "notes": "bar 16",
    }


def test_lesson_log_call_contract():
    call = music_contract.lesson_log_call(
        topics=["scales", "arpeggios"],
        instructor="Alice",
        instrument="guitar",
        assignments=["metronome 80"],
        pieces=["Autumn Leaves"],
        notes="relax wrist",
        date="2026-12-08",
    )
    assert call.route == "modules/music/lesson/log"
    assert call.method == "POST"
    assert call.payload == {
        "topics": ["scales", "arpeggios"],
        "instructor": "Alice",
        "date": "2026-12-08",
        "instrument": "guitar",
        "assignments": ["metronome 80"],
        "pieces": ["Autumn Leaves"],
        "notes": "relax wrist",
    }


def test_idea_capture_call_contract():
    call = music_contract.idea_capture_call(
        title="Midnight Riff",
        key="Dm",
        bpm=120,
        time_signature="6/8",
        chords=["Dm7", "Gm7", "A7"],
        melody="ascending motif",
        instrument="guitar",
        linked_pieces=["Track 1"],
        linked_sessions=["2026-12-08-guitar"],
        notes="chorus hook",
    )
    assert call.route == "modules/music/idea/capture"
    assert call.method == "POST"
    assert call.payload == {
        "title": "Midnight Riff",
        "time_signature": "6/8",
        "key": "Dm",
        "bpm": 120,
        "chords": ["Dm7", "Gm7", "A7"],
        "melody": "ascending motif",
        "instrument": "guitar",
        "linked_pieces": ["Track 1"],
        "linked_sessions": ["2026-12-08-guitar"],
        "notes": "chorus hook",
    }


def test_history_piece_call_contract():
    call = music_contract.history_piece_call(piece="Clair de Lune")
    assert call.route == "modules/music/history/piece"
    assert call.method == "POST"
    assert call.payload == {"piece": "Clair de Lune"}


def test_history_window_call_contract():
    default_call = music_contract.history_window_call()
    assert default_call.route == "modules/music/history/window"
    assert default_call.method == "POST"
    assert default_call.payload == {"days": 7}

    days_call = music_contract.history_window_call(days=14)
    assert days_call.payload == {"days": 14}

    range_call = music_contract.history_window_call(
        start_date="2026-12-01",
        end_date="2026-12-08",
    )
    assert range_call.payload == {
        "days": 7,
        "start_date": "2026-12-01",
        "end_date": "2026-12-08",
    }


def test_history_summary_call_contract():
    call = music_contract.history_summary_call()
    assert call.route == "modules/music/history/summary"
    assert call.method == "GET"
    assert call.payload == {}


def test_routine_build_call_contract_minimal_and_full():
    minimal = music_contract.routine_build_call(instrument="guitar")
    assert minimal.route == "modules/music/routine/build"
    assert minimal.method == "POST"
    assert minimal.payload == {
        "instrument": "guitar",
        "duration_minutes": 30,
        "skill_level": "intermediate",
        "focus_areas": [],
        "piece_slugs": [],
        "production_track": None,
        "save": True,
    }

    full = music_contract.routine_build_call(
        instrument="piano",
        duration_minutes=45,
        skill_level="advanced",
        focus_areas=["voicings", "dynamics"],
        piece_slugs=["clair-de-lune"],
        production_track="winter-ep",
        save=False,
    )
    assert full.route == "modules/music/routine/build"
    assert full.method == "POST"
    assert full.payload == {
        "instrument": "piano",
        "duration_minutes": 45,
        "skill_level": "advanced",
        "focus_areas": ["voicings", "dynamics"],
        "piece_slugs": ["clair-de-lune"],
        "production_track": "winter-ep",
        "save": False,
    }


def test_routine_list_call_contract():
    call = music_contract.routine_list_call()
    assert call.route == "modules/music/routine/list"
    assert call.method == "GET"
    assert call.payload == {}


def test_routine_feedback_call_contract_minimal_and_full():
    minimal = music_contract.routine_feedback_call(
        routine_slug="2026-12-08-guitar",
        notes="Solid warmup",
    )
    assert minimal.route == "modules/music/routine/feedback"
    assert minimal.method == "POST"
    assert minimal.payload == {
        "routine_slug": "2026-12-08-guitar",
        "notes": "Solid warmup",
        "completed": True,
    }

    full = music_contract.routine_feedback_call(
        routine_slug="2026-12-08-guitar",
        notes="Ran out of time on last block",
        rating=4,
        completed=False,
    )
    assert full.route == "modules/music/routine/feedback"
    assert full.method == "POST"
    assert full.payload == {
        "routine_slug": "2026-12-08-guitar",
        "notes": "Ran out of time on last block",
        "completed": False,
        "rating": 4,
    }


# ---------------------------------------------------------------------------
# Helper fixtures
# ---------------------------------------------------------------------------


def _make_sentinel_client(post_return: dict | None = None):
    client = MagicMock()
    client.post_to_module = AsyncMock(return_value=post_return or {})
    return client


def _make_http_client(get_return: dict | None = None):
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json = MagicMock(return_value=get_return or {"status": "ok"})
    http_client = MagicMock(spec=httpx.AsyncClient)
    http_client.get = AsyncMock(return_value=resp)
    return http_client


# ---------------------------------------------------------------------------
# Help / Status / Unknown subcommand tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("args", ["", "   ", "help", "HELP"])
async def test_dispatch_music_help_returns_usage_without_http(args: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="secret",
    )
    assert res == music_dispatch.MUSIC_HELP
    sentinel_client.post_to_module.assert_not_called()
    http_client.get.assert_not_called()


async def test_dispatch_music_unknown_subcommand():
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="foobar",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="secret",
    )
    assert "Unknown music subcommand `foobar`" in res
    sentinel_client.post_to_module.assert_not_called()
    http_client.get.assert_not_called()


async def test_dispatch_music_status_calls_healthz():
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client({"status": "ok", "module": "music"})
    res = await music_dispatch.dispatch_music(
        args="status",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000/",
        api_key="my-key",
    )
    http_client.get.assert_awaited_once_with(
        "http://core:8000/modules/music/healthz",
        headers={"X-Sentinel-Key": "my-key"},
        timeout=15.0,
    )
    sentinel_client.post_to_module.assert_not_called()
    assert "ok" in res


# ---------------------------------------------------------------------------
# Practice dispatch & validation tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_practice_minimal():
    sentinel_client = _make_sentinel_client(
        {"path": "music/practice-log/2026-12-08-guitar.md", "instrument": "guitar", "duration_minutes": 30}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="practice guitar | 30",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/practice/log",
        {"instrument": "guitar", "duration_minutes": 30, "pieces": []},
        http_client,
    )
    assert "guitar" in res
    assert "30m" in res
    assert "music/practice-log/2026-12-08-guitar.md" in res


async def test_dispatch_music_practice_full_options():
    sentinel_client = _make_sentinel_client(
        {"path": "music/practice-log/2026-12-08-piano.md", "instrument": "piano", "duration_minutes": 45}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=(
            "practice piano | 45 | pieces=Clair de Lune@118/128,Gymnopedie@72,Other "
            "| focus=voicings | mood=calm | energy=4 | goal=smooth transitions "
            "| reflection=better dynamics | audio=rec-01.m4a | notes=slow bar 12 | date=2026-12-08"
        ),
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    route, payload, client_arg = sentinel_client.post_to_module.call_args.args
    assert route == "modules/music/practice/log"
    assert client_arg is http_client
    assert payload == {
        "instrument": "piano",
        "duration_minutes": 45,
        "pieces": [
            {"name": "Clair de Lune", "bpm": 118, "target_bpm": 128},
            {"name": "Gymnopedie", "bpm": 72},
            {"name": "Other"},
        ],
        "focus_area": "voicings",
        "mood": "calm",
        "energy": 4,
        "pre_goal": "smooth transitions",
        "post_reflection": "better dynamics",
        "audio_ref": "rec-01.m4a",
        "notes": "slow bar 12",
        "date": "2026-12-08",
    }
    assert "music/practice-log/2026-12-08-piano.md" in res


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("practice", "Usage:"),
        ("practice guitar", "Usage:"),
        ("practice guitar | abc", "positive integer"),
        ("practice guitar | 0", "greater than 0"),
        ("practice guitar | 30 | badopt", "expected `key=value`"),
        ("practice guitar | 30 | bogus=1", "Unknown practice option"),
        ("practice guitar | 30 | energy=6", "between 1 and 5"),
        ("practice guitar | 30 | date=12/08/2026", "YYYY-MM-DD"),
        ("practice guitar | 30 | pieces=Song@fast", "positive integer"),
    ],
)
async def test_dispatch_music_practice_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()


# ---------------------------------------------------------------------------
# Lesson dispatch & validation tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_lesson_full():
    sentinel_client = _make_sentinel_client(
        {"path": "music/lessons/2026-12-08.md", "date": "2026-12-08", "instructor": "Alice"}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=(
            "lesson scales, arpeggios | instructor=Alice | instrument=guitar "
            "| assignments=metronome 80, major 3rds | pieces=Autumn Leaves "
            "| notes=focus on wrist | date=2026-12-08"
        ),
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    route, payload, _ = sentinel_client.post_to_module.call_args.args
    assert route == "modules/music/lesson/log"
    assert payload == {
        "topics": ["scales", "arpeggios"],
        "instructor": "Alice",
        "instrument": "guitar",
        "assignments": ["metronome 80", "major 3rds"],
        "pieces": ["Autumn Leaves"],
        "notes": "focus on wrist",
        "date": "2026-12-08",
    }
    assert "music/lessons/2026-12-08.md" in res
    assert "Alice" in res


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("lesson", "Usage:"),
        ("lesson , ,", "Usage:"),
        ("lesson scales | bogus=x", "Unknown lesson option"),
        ("lesson scales | date=bad-date", "YYYY-MM-DD"),
    ],
)
async def test_dispatch_music_lesson_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()


# ---------------------------------------------------------------------------
# Idea dispatch & validation tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_idea_full():
    sentinel_client = _make_sentinel_client(
        {"path": "music/ideas/midnight-riff.md", "title": "Midnight Riff"}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=(
            "idea Midnight Riff | key=Dm | bpm=120 | time=6/8 | chords=Dm7,Gm7,A7 "
            "| melody=ascending | instrument=guitar | pieces=Track 1 "
            "| sessions=2026-12-08-guitar | notes=chorus hook"
        ),
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    route, payload, _ = sentinel_client.post_to_module.call_args.args
    assert route == "modules/music/idea/capture"
    assert payload == {
        "title": "Midnight Riff",
        "key": "Dm",
        "bpm": 120,
        "time_signature": "6/8",
        "chords": ["Dm7", "Gm7", "A7"],
        "melody": "ascending",
        "instrument": "guitar",
        "linked_pieces": ["Track 1"],
        "linked_sessions": ["2026-12-08-guitar"],
        "notes": "chorus hook",
    }
    assert "Midnight Riff" in res
    assert "music/ideas/midnight-riff.md" in res


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("idea", "Usage:"),
        ("idea Riff | bpm=fast", "positive integer"),
        ("idea Riff | unknown=1", "Unknown idea option"),
    ],
)
async def test_dispatch_music_idea_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()


# ---------------------------------------------------------------------------
# History / Stats / Streak dispatch & validation tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_history_default_window():
    sentinel_client = _make_sentinel_client(
        {
            "start_date": "2026-12-01",
            "end_date": "2026-12-08",
            "total_minutes": 75,
            "session_count": 2,
            "minutes_by_instrument": {"piano": 45, "guitar": 30},
            "minutes_by_piece": {"clair-de-lune": 45},
            "sessions": [
                {"date": "2026-12-08", "instrument": "piano", "duration_minutes": 45, "focus_area": "dynamics"},
                {"date": "2026-12-07", "instrument": "guitar", "duration_minutes": 30},
            ],
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="history",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/history/window",
        {"days": 7},
        http_client,
    )
    assert "2026-12-01 .. 2026-12-08" in res
    assert "**2**" in res
    assert "**75m**" in res
    assert "piano (45m)" in res
    assert "clair-de-lune (45m)" in res
    assert "[dynamics]" in res


async def test_dispatch_music_history_days_and_date_range():
    sentinel_client = _make_sentinel_client(
        {
            "start_date": "2026-11-24",
            "end_date": "2026-12-08",
            "total_minutes": 0,
            "session_count": 0,
            "minutes_by_instrument": {},
            "minutes_by_piece": {},
            "sessions": [],
        }
    )
    http_client = _make_http_client()
    res_days = await music_dispatch.dispatch_music(
        args="history days=14",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_with(
        "modules/music/history/window",
        {"days": 14},
        http_client,
    )
    assert "No practice sessions in this window." in res_days

    res_range = await music_dispatch.dispatch_music(
        args="history 2026-12-01..2026-12-08",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_with(
        "modules/music/history/window",
        {"days": 7, "start_date": "2026-12-01", "end_date": "2026-12-08"},
        http_client,
    )
    assert "2026-11-24 .. 2026-12-08" in res_range


async def test_dispatch_music_history_piece():
    sentinel_client = _make_sentinel_client(
        {
            "piece_slug": "clair-de-lune",
            "total_minutes": 120,
            "session_count": 3,
            "last_practiced": "2026-12-08",
            "bpm_progression": [
                {"date": "2026-12-05", "bpm": 80, "target_bpm": 110},
                {"date": "2026-12-07", "bpm": 92, "target_bpm": None},
                {"date": "2026-12-08", "bpm": None, "target_bpm": 110},
            ],
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="history Clair de Lune",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/history/piece",
        {"piece": "Clair de Lune"},
        http_client,
    )
    assert "Piece History: clair-de-lune" in res
    assert "**3**" in res
    assert "**120m**" in res
    assert "2026-12-08" in res
    assert "80 / 110 BPM" in res
    assert "92 BPM" in res
    assert "target 110 BPM" in res


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("history days=abc", "positive integer"),
        ("history days=0", "greater than 0"),
        ("history days=", "positive integer"),
        ("history 2026-13-01..2026-12-08", "YYYY-MM-DD"),
        ("history 2026-12-01..bad-date", "YYYY-MM-DD"),
        ("history 2026-12-10..2026-12-01", "must not be after"),
        ("history 2026-12-01..", "Usage:"),
    ],
)
async def test_dispatch_music_history_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()
    http_client.get.assert_not_called()


@pytest.mark.parametrize(
    "subcmd,expected_header",
    [
        ("stats", "Music Practice Stats"),
        ("streak", "Music Practice Streak"),
    ],
)
async def test_dispatch_music_stats_and_streak(subcmd: str, expected_header: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client(
        {
            "current_streak_days": 5,
            "longest_streak_days": 12,
            "total_minutes": 480,
            "total_sessions": 16,
            "minutes_by_instrument": {"piano": 300, "guitar": 180},
            "minutes_by_focus": {"dynamics": 200, "scales": 100},
        }
    )
    res = await music_dispatch.dispatch_music(
        args=subcmd,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000/",
        api_key="my-key",
    )
    http_client.get.assert_awaited_once_with(
        "http://core:8000/modules/music/history/summary",
        headers={"X-Sentinel-Key": "my-key"},
        timeout=15.0,
    )
    sentinel_client.post_to_module.assert_not_called()
    assert expected_header in res
    assert "**5d**" in res
    assert "**12d**" in res
    assert "**16**" in res
    assert "**480m**" in res
    assert "piano (300m)" in res
    assert "dynamics (200m)" in res


# ---------------------------------------------------------------------------
# Routine build / list / feedback dispatch & validation tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_routine_build_minimal():
    sentinel_client = _make_sentinel_client(
        {
            "routine": {
                "slug": "2026-12-08-guitar-30m",
                "title": "Guitar 30m Routine",
                "instrument": "guitar",
                "duration_minutes": 30,
                "skill_level": "intermediate",
                "blocks": [
                    {"name": "Warmup", "duration_minutes": 10, "description": "Chromatic spider"},
                    {"name": "Technique", "duration_minutes": 20, "description": "Major scales"},
                ],
            },
            "saved_path": "music/routines/2026-12-08-guitar-30m.md",
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="routine guitar",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/routine/build",
        {
            "instrument": "guitar",
            "duration_minutes": 30,
            "skill_level": "intermediate",
            "focus_areas": [],
            "piece_slugs": [],
            "production_track": None,
            "save": True,
        },
        http_client,
    )
    assert "Guitar 30m Routine" in res
    assert "**Warmup** (10m) — Chromatic spider" in res
    assert "`2026-12-08-guitar-30m`" in res
    assert "music/routines/2026-12-08-guitar-30m.md" in res


async def test_dispatch_music_routine_build_space_and_pipe_options():
    sentinel_client = _make_sentinel_client(
        {
            "routine": {
                "title": "Guitar 45m Advanced",
                "instrument": "guitar",
                "duration_minutes": 45,
                "skill_level": "advanced",
            },
            "saved_path": None,
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="routine guitar minutes=45 level=advanced focus=scales,arpeggios pieces=autumn-leaves track=ep-1 save=false",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    route, payload, _ = sentinel_client.post_to_module.call_args.args
    assert route == "modules/music/routine/build"
    assert payload == {
        "instrument": "guitar",
        "duration_minutes": 45,
        "skill_level": "advanced",
        "focus_areas": ["scales", "arpeggios"],
        "piece_slugs": ["autumn-leaves"],
        "production_track": "ep-1",
        "save": False,
    }
    assert "Guitar 45m Advanced" in res
    assert "Saved →" not in res

    sentinel_client.post_to_module.reset_mock()
    await music_dispatch.dispatch_music(
        args="routine piano | minutes=60 | level=beginner | focus=dynamics | save=true",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    _, pipe_payload, _ = sentinel_client.post_to_module.call_args.args
    assert pipe_payload == {
        "instrument": "piano",
        "duration_minutes": 60,
        "skill_level": "beginner",
        "focus_areas": ["dynamics"],
        "piece_slugs": [],
        "production_track": None,
        "save": True,
    }


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("routine", "Usage:"),
        ("routine minutes=30", "Usage:"),
        ("routine guitar minutes=0", "greater than 0"),
        ("routine guitar minutes=abc", "positive integer"),
        ("routine guitar level=", "Level must not be empty"),
        ("routine guitar bogus=1", "Unknown routine option"),
        ("routine guitar save=maybe", "must be `true` or `false`"),
        ("routine guitar minutes=30 badopt", "expected `key=value`"),
    ],
)
async def test_dispatch_music_routine_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()


async def test_dispatch_music_routines_list():
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client(
        {
            "routines": [
                {
                    "slug": "2026-12-08-guitar",
                    "title": "Guitar Daily",
                    "instrument": "guitar",
                    "duration_minutes": 30,
                    "skill_level": "intermediate",
                },
                {
                    "slug": "2026-12-07-piano",
                    "title": "Piano Voicings",
                    "instrument": "piano",
                    "duration_minutes": 45,
                    "skill_level": "advanced",
                },
            ]
        }
    )
    res = await music_dispatch.dispatch_music(
        args="routines",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000/",
        api_key="my-key",
    )
    http_client.get.assert_awaited_once_with(
        "http://core:8000/modules/music/routine/list",
        headers={"X-Sentinel-Key": "my-key"},
        timeout=15.0,
    )
    sentinel_client.post_to_module.assert_not_called()
    assert "Saved Practice Routines (2)" in res
    assert "`2026-12-08-guitar` — **Guitar Daily** (guitar, 30m, intermediate)" in res
    assert "`2026-12-07-piano` — **Piano Voicings** (piano, 45m, advanced)" in res


async def test_dispatch_music_routines_empty():
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client({"routines": []})
    res = await music_dispatch.dispatch_music(
        args="routines",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="my-key",
    )
    assert res == "No saved practice routines found."


async def test_dispatch_music_routine_feedback_minimal_and_full():
    sentinel_client = _make_sentinel_client(
        {
            "routine_slug": "2026-12-08-guitar",
            "path": "music/routines/2026-12-08-guitar.md",
            "recorded": True,
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="routine feedback 2026-12-08-guitar Great warmup, tempo felt steady",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/routine/feedback",
        {
            "routine_slug": "2026-12-08-guitar",
            "notes": "Great warmup, tempo felt steady",
            "completed": True,
        },
        http_client,
    )
    assert "`2026-12-08-guitar`" in res
    assert "music/routines/2026-12-08-guitar.md" in res

    sentinel_client.post_to_module.reset_mock()
    res_full = await music_dispatch.dispatch_music(
        args="routine feedback 2026-12-08-guitar Needed more time | rating=4 | completed=false",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    route, payload, _ = sentinel_client.post_to_module.call_args.args
    assert route == "modules/music/routine/feedback"
    assert payload == {
        "routine_slug": "2026-12-08-guitar",
        "notes": "Needed more time",
        "completed": False,
        "rating": 4,
    }
    assert "(rating: 4/5)" in res_full


@pytest.mark.parametrize(
    "args,expected_substr",
    [
        ("routine feedback", "Usage:"),
        ("routine feedback 2026-12-08-guitar", "Usage:"),
        ("routine feedback 2026-12-08-guitar good | rating=6", "between 1 and 5"),
        ("routine feedback 2026-12-08-guitar good | rating=abc", "between 1 and 5"),
        ("routine feedback 2026-12-08-guitar good | completed=maybe", "must be `true` or `false`"),
        ("routine feedback 2026-12-08-guitar good | bogus=1", "Unknown routine feedback option"),
    ],
)
async def test_dispatch_music_routine_feedback_validation_errors(args: str, expected_substr: str):
    sentinel_client = _make_sentinel_client()
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected_substr in res
    sentinel_client.post_to_module.assert_not_called()


# ---------------------------------------------------------------------------
# HTTP error handling tests
# ---------------------------------------------------------------------------


async def test_dispatch_music_http_status_error_json_detail():
    req = httpx.Request("POST", "http://core:8000/modules/music/practice/log")
    resp = httpx.Response(422, json={"detail": "duration_minutes must be > 0"}, request=req)
    sentinel_client = _make_sentinel_client()
    sentinel_client.post_to_module = AsyncMock(
        side_effect=httpx.HTTPStatusError("422", request=req, response=resp)
    )
    res = await music_dispatch.dispatch_music(
        args="practice guitar | 30",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=_make_http_client(),
        core_url="http://core:8000",
        api_key="k",
    )
    assert "HTTP 422" in res
    assert "duration_minutes must be > 0" in res


async def test_dispatch_music_connect_and_timeout_errors():
    sentinel_client = _make_sentinel_client()
    sentinel_client.post_to_module = AsyncMock(
        side_effect=httpx.ConnectError("refused")
    )
    res_conn = await music_dispatch.dispatch_music(
        args="practice guitar | 30",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=_make_http_client(),
        core_url="http://core:8000",
        api_key="k",
    )
    assert "Cannot reach the Music module" in res_conn

    sentinel_client.post_to_module = AsyncMock(
        side_effect=httpx.ReadTimeout("timeout")
    )
    res_timeout = await music_dispatch.dispatch_music(
        args="practice guitar | 30",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=_make_http_client(),
        core_url="http://core:8000",
        api_key="k",
    )
    assert "timed out" in res_timeout


# ---------------------------------------------------------------------------
# command_router & bot wiring tests
# ---------------------------------------------------------------------------


async def test_command_router_routes_music_subcommand():
    music_stub = AsyncMock(return_value="MUSIC-OK")
    res = await command_router.handle_subcommand(
        subcmd="music",
        args="practice guitar | 20",
        user_id="u1",
        attachments=None,
        channel="ch1",
        pf_dispatch=AsyncMock(),
        call_core=AsyncMock(),
        call_core_note=AsyncMock(),
        call_core_inbox_list=AsyncMock(),
        call_core_inbox_classify=AsyncMock(),
        call_core_inbox_discard=AsyncMock(),
        call_core_sweep_start=AsyncMock(),
        call_core_sweep_status=AsyncMock(),
        call_core_graph=AsyncMock(),
        call_core_stats=AsyncMock(),
        call_core_check=AsyncMock(),
        call_core_pipeline_start=AsyncMock(),
        call_core_pipeline_status=AsyncMock(),
        is_admin=lambda _u: False,
        note_closed_vocab=frozenset(),
        plugin_prompts={},
        subcommand_prompts={},
        subcommand_help="HELP",
        author_display_name="Trekkie",
        music_dispatch=music_stub,
    )
    music_stub.assert_awaited_once_with(
        "practice guitar | 20",
        "u1",
        channel="ch1",
        author_display_name="Trekkie",
    )
    assert res == "MUSIC-OK"


async def test_command_router_music_unconfigured():
    res = await command_router.handle_subcommand(
        subcmd="music",
        args="help",
        user_id="u1",
        attachments=None,
        channel=None,
        pf_dispatch=AsyncMock(),
        call_core=AsyncMock(),
        call_core_note=AsyncMock(),
        call_core_inbox_list=AsyncMock(),
        call_core_inbox_classify=AsyncMock(),
        call_core_inbox_discard=AsyncMock(),
        call_core_sweep_start=AsyncMock(),
        call_core_sweep_status=AsyncMock(),
        call_core_graph=AsyncMock(),
        call_core_stats=AsyncMock(),
        call_core_check=AsyncMock(),
        call_core_pipeline_start=AsyncMock(),
        call_core_pipeline_status=AsyncMock(),
        is_admin=lambda _u: False,
        note_closed_vocab=frozenset(),
        plugin_prompts={},
        subcommand_prompts={},
        subcommand_help="HELP",
    )
    assert "not configured" in res


async def test_bot_handle_sentask_subcommand_routes_music_help():
    with patch.object(
        bot._sentinel_client,
        "post_to_module",
        new=AsyncMock(side_effect=AssertionError("should not be called")),
    ):
        res = await bot.handle_sentask_subcommand("music", "help", "u1")
    assert res == music_dispatch.MUSIC_HELP


# ---------------------------------------------------------------------------
# v0.6.0 subcommands & alias coverage
# ---------------------------------------------------------------------------


async def test_dispatch_music_log_alias_and_daw_routine_options():
    sentinel_client = _make_sentinel_client(
        {"path": "music/practice-log/2026-12-27-guitar.md", "instrument": "guitar", "duration_minutes": 40}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="log guitar | 40 | routine=2026-12-27-guitar | daw=projects/riff.als | daw_type=ableton",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/practice/log",
        {
            "instrument": "guitar",
            "duration_minutes": 40,
            "pieces": [],
            "routine_slug": "2026-12-27-guitar",
            "daw_project": "projects/riff.als",
            "daw_type": "ableton",
        },
        http_client,
    )
    assert "Logged practice: **guitar** (40m)" in res


async def test_dispatch_music_idea_with_daw_options():
    sentinel_client = _make_sentinel_client(
        {"path": "music/ideas/synth-hook.md", "title": "Synth Hook"}
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="idea Synth Hook | bpm=124 | daw=projects/hook.als | daw_type=ableton",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/idea/capture",
        {
            "title": "Synth Hook",
            "time_signature": "4/4",
            "bpm": 124,
            "daw_project": "projects/hook.als",
            "daw_type": "ableton",
        },
        http_client,
    )
    assert "Captured idea **Synth Hook**" in res


async def test_dispatch_music_routine_plan():
    sentinel_client = _make_sentinel_client(
        {
            "plan": {
                "title": "Piano 4-Week Plan",
                "instrument": "piano",
                "weeks": 4,
                "sessions_per_week": 5,
                "session_duration_minutes": 45,
                "weekly_plans": [{"week_number": 1, "theme": "Scales & Arpeggios"}],
            },
            "saved_path": "music/routines/plan-piano.md",
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="routine plan piano weeks=4 sessions=5 minutes=45 level=advanced goal=recital save=true",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/routine/plan",
        {
            "instrument": "piano",
            "weeks": 4,
            "sessions_per_week": 5,
            "session_duration_minutes": 45,
            "skill_level": "advanced",
            "goal": "recital",
            "save": True,
        },
        http_client,
    )
    assert "Multi-Week Plan: Piano 4-Week Plan" in res
    assert "Week 1 — Scales & Arpeggios" in res


@pytest.mark.parametrize(
    "args,expected",
    [
        ("routine plan", "Usage:"),
        ("routine plan guitar weeks=1", "Weeks must be between 2 and 12"),
        ("routine plan guitar sessions=8", "Sessions per week must be between 1 and 7"),
        ("routine plan guitar bogus=1", "Unknown routine plan option"),
    ],
)
async def test_dispatch_music_routine_plan_validation(args: str, expected: str):
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=_make_sentinel_client(),
        http_client=_make_http_client(),
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected in res


async def test_dispatch_music_listens_and_enrich():
    sentinel_client = _make_sentinel_client(
        {
            "status": "ok",
            "listens": [{"artist_name": "Miles Davis", "track_name": "So What"}],
            "recommendations": [{"artist_name": "Bill Evans", "recording_name": "Waltz for Debby"}],
        }
    )
    http_client = _make_http_client()
    res = await music_dispatch.dispatch_music(
        args="listens count=5",
        user_id="u1",
        sentinel_client=sentinel_client,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_client.post_to_module.assert_awaited_once_with(
        "modules/music/discovery/listenbrainz",
        {"count": 5},
        http_client,
    )
    assert "**So What** — Miles Davis" in res
    assert "**Waltz for Debby** — Bill Evans" in res

    sentinel_enrich = _make_sentinel_client(
        {"status": "ok", "note_path": "music/ideas/riff.md", "listen_count": 3}
    )
    res_enrich = await music_dispatch.dispatch_music(
        args="enrich music/ideas/riff.md count=3",
        user_id="u1",
        sentinel_client=sentinel_enrich,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_enrich.post_to_module.assert_awaited_once_with(
        "modules/music/discovery/listenbrainz/enrich",
        {"note_path": "music/ideas/riff.md", "count": 3},
        http_client,
    )
    assert "Enriched `music/ideas/riff.md` with **3** ListenBrainz listen(s)" in res_enrich


async def test_dispatch_music_discogs_want_and_recs():
    http_client = _make_http_client()
    sentinel_dsc = _make_sentinel_client(
        {"status": "ok", "results": [{"id": 999, "title": "Kind of Blue", "year": 1959}]}
    )
    res_dsc = await music_dispatch.dispatch_music(
        args="discogs query=kind of blue | limit=5",
        user_id="u1",
        sentinel_client=sentinel_dsc,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_dsc.post_to_module.assert_awaited_once_with(
        "modules/music/discovery/discogs",
        {"limit": 5, "query": "kind of blue"},
        http_client,
    )
    assert "`999` — **Kind of Blue** (1959)" in res_dsc

    sentinel_want = _make_sentinel_client({"added": True, "note_path": "music/ideas/riff.md"})
    res_want = await music_dispatch.dispatch_music(
        args="want 999 | notes=original mono | idea=riff",
        user_id="u1",
        sentinel_client=sentinel_want,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_want.post_to_module.assert_awaited_once_with(
        "modules/music/discovery/discogs/wantlist",
        {"release_id": 999, "notes": "original mono", "note_path": "music/ideas/riff.md"},
        http_client,
    )
    assert "Added Discogs release `999` in wantlist and linked to `music/ideas/riff.md`" in res_want

    sentinel_recs = _make_sentinel_client(
        {"status": "ok", "recommendations": [{"artist": "Coltrane", "title": "Blue Train", "release_id": 42}]}
    )
    res_recs = await music_dispatch.dispatch_music(
        args="recs count=4 limit=6",
        user_id="u1",
        sentinel_client=sentinel_recs,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_recs.post_to_module.assert_awaited_once_with(
        "modules/music/discovery/recommendations",
        {"count": 4, "limit": 6},
        http_client,
    )
    assert "**Blue Train** — Coltrane (`42`)" in res_recs


def test_discovery_formatters_handle_live_paired_releases_similar_releases_and_mbid_recs():
    call = music_contract.paired_recommendations_call(count=5, limit=5)

    # 1. Real sentinel-music /discovery/recommendations payload (paired_releases + MBID-only recommendations)
    recs_out = music_dispatch._format_recs(
        {
            "status": "ok",
            "recommendations": [
                {"recording_mbid": "60bd9d53-01ff-4562-8058-eb44b3940317", "score": 0.692}
            ],
            "paired_releases": [
                {
                    "id": 9233400,
                    "title": "The Pretty Reckless - Who You Selling For",
                    "year": "2016",
                    "format": ["Vinyl", "LP"],
                    "paired_from": "The Pretty Reckless Who You Selling For",
                },
                {
                    "id": 5001,
                    "title": "Halestorm - The Strange Case Of...",
                    "year": "2012",
                    "format": ["Vinyl", "LP"],
                    "paired_from": "The Pretty Reckless Who You Selling For",
                    "matched_style": "Hard Rock",
                    "matched_genre": "Rock",
                },
            ],
        },
        call,
    )
    assert "`9233400` — **The Pretty Reckless - Who You Selling For** (2016, Vinyl)" in recs_out
    assert "`5001` — **Halestorm - The Strange Case Of...** (2012, Vinyl) *(Hard Rock · from: The Pretty Reckless Who You Selling For)*" in recs_out
    assert "? — ?" not in recs_out

    # 2. MBID-only recommendations fallback when paired_releases is empty
    mbid_recs_out = music_dispatch._format_recs(
        {
            "status": "ok",
            "recommendations": [
                {"recording_mbid": "60bd9d53-01ff-4562-8058-eb44b3940317", "score": 0.692}
            ],
            "paired_releases": [],
        },
        call,
    )
    assert "https://musicbrainz.org/recording/60bd9d53-01ff-4562-8058-eb44b3940317" in mbid_recs_out
    assert "score 0.69" in mbid_recs_out
    assert "? — ?" not in mbid_recs_out

    # 3. Real sentinel-music /discovery/discogs payload prefers similar_releases over wantlist
    discogs_out = music_dispatch._format_discogs(
        {
            "status": "ok",
            "wantlist": [{"id": 1575617, "title": "Here's To Future Days", "artists": ["Thompson Twins"], "year": 1985}],
            "similar_releases": [{"id": 2825456, "title": "Miles Davis - Kind Of Blue", "year": "2010"}],
        },
        call,
    )
    assert "`2825456` — **Miles Davis - Kind Of Blue** (2010)" in discogs_out
    assert "Thompson Twins" not in discogs_out

    # 4. Real sentinel-music /discovery/listenbrainz payload formats MBID recommendations without ? — ?
    listens_out = music_dispatch._format_listens(
        {
            "status": "ok",
            "listens": [{"artist_name": "Devo", "track_name": "The Satisfied Mind"}],
            "recommendations": [{"recording_mbid": "60bd9d53-01ff-4562-8058-eb44b3940317", "score": 0.692}],
        },
        call,
    )
    assert "**The Satisfied Mind** — Devo" in listens_out
    assert "https://musicbrainz.org/recording/60bd9d53-01ff-4562-8058-eb44b3940317" in listens_out
    assert "? — ?" not in listens_out


async def test_dispatch_music_metronome_tap_and_tuner():
    http_client = _make_http_client()
    sentinel_met = _make_sentinel_client(
        {"bpm": 120.0, "time_signature": "3/4", "bars": 8, "subdivisions": 2, "count_in_bars": 1, "events": [{}] * 48}
    )
    res_met = await music_dispatch.dispatch_music(
        args="metronome 120 time=3/4 bars=8 sub=2 countin=1",
        user_id="u1",
        sentinel_client=sentinel_met,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_met.post_to_module.assert_awaited_once_with(
        "modules/music/audio/metronome/grid",
        {
            "bpm": 120.0,
            "bars": 8,
            "numerator": 3,
            "denominator": 4,
            "subdivisions": 2,
            "count_in_bars": 1,
            "start_offset_ms": 0.0,
            "include_wav": False,
            "sample_rate": 22050,
        },
        http_client,
    )
    assert "**120.0 BPM** | `3/4` | **8** bars" in res_met

    sentinel_tap = _make_sentinel_client(
        {"bpm": 120.0, "average_interval_ms": 500.0, "tap_count": 3, "confidence": 0.99}
    )
    res_tap = await music_dispatch.dispatch_music(
        args="tap 0,500,1000",
        user_id="u1",
        sentinel_client=sentinel_tap,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_tap.post_to_module.assert_awaited_once_with(
        "modules/music/audio/metronome/tap",
        {"timestamps_ms": [0.0, 500.0, 1000.0], "max_gap_ms": 3000.0},
        http_client,
    )
    assert "**Tap Tempo**: **120.0 BPM**" in res_tap

    sentinel_tun = _make_sentinel_client(
        {
            "detected": True,
            "full_name": "A4",
            "frequency_hz": 440.0,
            "cents_offset": 0.0,
            "in_tune": True,
            "nearest_string": {"string": "A2", "cents_offset": 0.0},
        }
    )
    res_tun = await music_dispatch.dispatch_music(
        args="tuner 440 preset=guitar_standard",
        user_id="u1",
        sentinel_client=sentinel_tun,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_tun.post_to_module.assert_awaited_once_with(
        "modules/music/audio/tuner/analyze",
        {
            "a4_hz": 440.0,
            "prefer_flats": False,
            "tolerance_cents": 5.0,
            "frequency_hz": 440.0,
            "preset_name": "guitar_standard",
        },
        http_client,
    )
    assert "**Tuner**: **A4**" in res_tun

    http_presets = _make_http_client(
        {"a4_hz": 440.0, "presets": [{"name": "guitar_standard", "instrument": "guitar", "strings": ["E2", "A2"]}]}
    )
    res_presets = await music_dispatch.dispatch_music(
        args="tuner presets",
        user_id="u1",
        sentinel_client=_make_sentinel_client(),
        http_client=http_presets,
        core_url="http://core:8000",
        api_key="k",
    )
    assert "`guitar_standard`" in res_presets


async def test_dispatch_music_audio_analyze_and_transcribe():
    http_client = _make_http_client()
    sentinel_ana = _make_sentinel_client(
        {
            "duration_seconds": 4.5,
            "sample_rate": 44100,
            "rms_dbfs": -14.2,
            "peak_dbfs": -1.5,
            "dominant_note": "E3",
            "dominant_frequency_hz": 164.8,
            "estimated_bpm": 112.0,
            "clipping_detected": False,
            "note_path": "music/ideas/riff.md",
        }
    )
    res_ana = await music_dispatch.dispatch_music(
        args="audio analyze takes/riff.wav | note=music/ideas/riff.md",
        user_id="u1",
        sentinel_client=sentinel_ana,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_ana.post_to_module.assert_awaited_once_with(
        "modules/music/audio/analyze",
        {
            "a4_hz": 440.0,
            "prefer_flats": False,
            "wav_path": "takes/riff.wav",
            "note_path": "music/ideas/riff.md",
        },
        http_client,
    )
    assert "**Audio Analysis**" in res_ana
    assert "Attached → `music/ideas/riff.md`" in res_ana

    sentinel_tr = _make_sentinel_client(
        {
            "estimated_key": "Am",
            "key_confidence": 0.91,
            "chord_grid": ["Am", "F", "C", "G"],
            "abc_notation": "X:1\nK:Am\nA B c d|",
            "idea_path": "music/ideas/hook.md",
        }
    )
    res_tr = await music_dispatch.dispatch_music(
        args="audio transcribe UklGRg== | title=Hook | instrument=piano | save=true",
        user_id="u1",
        sentinel_client=sentinel_tr,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_tr.post_to_module.assert_awaited_once_with(
        "modules/music/audio/transcribe",
        {
            "a4_hz": 440.0,
            "prefer_flats": False,
            "save_as_idea": True,
            "audio_base64": "UklGRg==",
            "idea_title": "Hook",
            "instrument": "piano",
        },
        http_client,
    )
    assert "**Audio Transcription**: Key **Am**" in res_tr
    assert "Saved idea → `music/ideas/hook.md`" in res_tr


async def test_dispatch_music_daw_parse_and_link():
    http_client = _make_http_client()
    sentinel_parse = _make_sentinel_client(
        {
            "metadata": {"title": "Night Drive", "daw_type": "ableton", "bpm": 122.0, "key": "Cm", "track_count": 8, "plugin_count": 4},
            "note_path": "music/ideas/night-drive.md",
            "note_type": "idea",
        }
    )
    res_parse = await music_dispatch.dispatch_music(
        args="daw parse projects/night.als | create=idea | instrument=synth",
        user_id="u1",
        sentinel_client=sentinel_parse,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_parse.post_to_module.assert_awaited_once_with(
        "modules/music/daw/parse",
        {
            "duration_minutes": 30,
            "file_path": "projects/night.als",
            "create_note_type": "idea",
            "instrument": "synth",
        },
        http_client,
    )
    assert "**DAW Project: Night Drive** (ableton)" in res_parse

    sentinel_link = _make_sentinel_client(
        {"note_path": "music/ideas/night-drive.md", "daw_type": "ableton", "project": "projects/night.als"}
    )
    res_link = await music_dispatch.dispatch_music(
        args="daw link music/ideas/night-drive.md | projects/night.als | daw=ableton",
        user_id="u1",
        sentinel_client=sentinel_link,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_link.post_to_module.assert_awaited_once_with(
        "modules/music/daw/link",
        {
            "note_path": "music/ideas/night-drive.md",
            "project_path": "projects/night.als",
            "daw_type": "ableton",
        },
        http_client,
    )
    assert "Linked `projects/night.als` (ableton) → `music/ideas/night-drive.md`" in res_link


async def test_dispatch_music_badges_goals_and_goal_crud():
    http_badges = _make_http_client(
        {
            "earned_badges": [{"id": "first-session", "name": "First Note", "description": "Log 1 session"}],
            "in_progress_badges": [{"id": "streak-7", "name": "7-Day Streak", "progress_pct": 57.0}],
            "total_badges": 10,
        }
    )
    res_badges = await music_dispatch.dispatch_music(
        args="badges",
        user_id="u1",
        sentinel_client=_make_sentinel_client(),
        http_client=http_badges,
        core_url="http://core:8000",
        api_key="k",
    )
    assert "**Practice Badges (1/10 earned)**" in res_badges
    assert "**First Note**" in res_badges

    http_goals = _make_http_client(
        {
            "goals": [
                {
                    "goal_id": "100-hours",
                    "title": "100 Hours",
                    "current_value": 24.5,
                    "target_value": 100.0,
                    "metric": "total_hours",
                    "status": "active",
                }
            ]
        }
    )
    res_goals = await music_dispatch.dispatch_music(
        args="goals",
        user_id="u1",
        sentinel_client=_make_sentinel_client(),
        http_client=http_goals,
        core_url="http://core:8000",
        api_key="k",
    )
    assert "**Practice Goals (1)**" in res_goals
    assert "`100-hours`" in res_goals

    http_client = _make_http_client()
    sentinel_set = _make_sentinel_client(
        {"path": "music/goals/100-hours.md", "goal": {"goal_id": "100-hours", "title": "100 Hours", "status": "active"}}
    )
    res_set = await music_dispatch.dispatch_music(
        args="goal set 100 Hours | total_hours=100 | instrument=guitar | deadline=2027-01-01",
        user_id="u1",
        sentinel_client=sentinel_set,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_set.post_to_module.assert_awaited_once_with(
        "modules/music/gamification/goals",
        {
            "title": "100 Hours",
            "metric": "total_hours",
            "target_value": 100.0,
            "status": "active",
            "instrument": "guitar",
            "deadline": "2027-01-01",
        },
        http_client,
    )
    assert "Saved goal `100-hours`" in res_set

    sentinel_upd = _make_sentinel_client(
        {"path": "music/goals/100-hours.md", "goal": {"goal_id": "100-hours", "title": "100 Hours", "status": "completed"}}
    )
    res_upd = await music_dispatch.dispatch_music(
        args="goal update 100-hours | status=completed",
        user_id="u1",
        sentinel_client=sentinel_upd,
        http_client=http_client,
        core_url="http://core:8000",
        api_key="k",
    )
    sentinel_upd.post_to_module.assert_awaited_once_with(
        "modules/music/gamification/goals/update",
        {"goal_id": "100-hours", "status": "completed"},
        http_client,
    )
    assert "Updated goal `100-hours`" in res_upd


@pytest.mark.parametrize(
    "args,expected",
    [
        ("enrich", "Usage:"),
        ("want notanint", "Release ID must be a positive integer"),
        ("metronome 0", "BPM must be greater than 0"),
        ("metronome 120 time=bad", "Invalid time signature"),
        ("tap 100", "Provide at least 2 tap timestamps"),
        ("tuner abc", "Frequency (Hz) must be a positive number"),
        ("audio badaction", "Unknown audio action"),
        ("daw parse song.als | create=bad", "`create` must be `idea` or `practice`"),
        ("daw link onlyone", "Usage:"),
        ("goal set Title", "Usage:"),
        ("goal update id1 | status=bogus", "Invalid status"),
    ],
)
async def test_dispatch_music_new_subcommands_validation_errors(args: str, expected: str):
    res = await music_dispatch.dispatch_music(
        args=args,
        user_id="u1",
        sentinel_client=_make_sentinel_client(),
        http_client=_make_http_client(),
        core_url="http://core:8000",
        api_key="k",
    )
    assert expected in res
