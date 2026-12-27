"""Contract-parity tests for Discord ``:music`` command contracts.

Verifies:
1. Every contract builder in ``music_contract.py`` returns the exact expected
   ``MusicModuleCall(route, payload, method)`` for both minimal and full inputs.
2. Payload keys and required fields match the real Pydantic request models in
   ``modules/music/app/models.py`` and ``modules/music/app/routes/*.py`` via AST
   inspection (no third-party ``modules/music`` dependencies required).
3. ``music_dispatch.py`` retains zero inline ``modules/music/`` route strings.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

import music_contract
from music_contract import MusicModuleCall

DISCORD_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = DISCORD_DIR.parent.parent
MUSIC_APP_DIR = REPO_ROOT / "modules" / "music" / "app"
MUSIC_ROUTES_DIR = MUSIC_APP_DIR / "routes"


def _extract_pydantic_fields(source_file: Path, model_name: str) -> dict[str, bool]:
    """Return ``{field_name: is_required}`` for a BaseModel class in a Python file."""
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == model_name:
            fields: dict[str, bool] = {}
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    has_default = stmt.value is not None
                    if (
                        isinstance(stmt.value, ast.Call)
                        and isinstance(stmt.value.func, ast.Name)
                        and stmt.value.func.id == "Field"
                    ):
                        # Field(..., ...) is required when first positional arg is Ellipsis
                        # and no `default=` keyword is supplied.
                        has_default_kw = any(kw.arg == "default" for kw in stmt.value.keywords)
                        first_is_ellipsis = (
                            bool(stmt.value.args)
                            and isinstance(stmt.value.args[0], ast.Constant)
                            and stmt.value.args[0].value is Ellipsis
                        )
                        if first_is_ellipsis and not has_default_kw:
                            has_default = False
                    fields[stmt.target.id] = not has_default
            return fields
    raise AssertionError(f"Model {model_name} not found in {source_file}")


# ---------------------------------------------------------------------------
# 1. Exact MusicModuleCall(route, payload, method) parity tests
# ---------------------------------------------------------------------------


def test_core_and_routine_contracts():
    assert music_contract.healthz_call() == MusicModuleCall(
        route="modules/music/healthz",
        payload={},
        method="GET",
    )
    assert music_contract.routine_plan_call(instrument="guitar") == MusicModuleCall(
        route="modules/music/routine/plan",
        payload={
            "instrument": "guitar",
            "weeks": 4,
            "sessions_per_week": 4,
            "session_duration_minutes": 45,
            "skill_level": "intermediate",
            "save": True,
        },
        method="POST",
    )
    assert music_contract.routine_plan_call(
        instrument="piano",
        weeks=6,
        sessions_per_week=5,
        session_duration_minutes=60,
        skill_level="advanced",
        goal="recital prep",
        save=False,
    ) == MusicModuleCall(
        route="modules/music/routine/plan",
        payload={
            "instrument": "piano",
            "weeks": 6,
            "sessions_per_week": 5,
            "session_duration_minutes": 60,
            "skill_level": "advanced",
            "goal": "recital prep",
            "save": False,
        },
        method="POST",
    )


def test_discovery_contracts():
    assert music_contract.listenbrainz_discovery_call() == MusicModuleCall(
        route="modules/music/discovery/listenbrainz",
        payload={"count": 25},
        method="POST",
    )
    assert music_contract.listenbrainz_enrich_call(
        note_path="music/ideas/riff.md",
        count=5,
    ) == MusicModuleCall(
        route="modules/music/discovery/listenbrainz/enrich",
        payload={"note_path": "music/ideas/riff.md", "count": 5},
        method="POST",
    )
    assert music_contract.discogs_discovery_call(
        query="miles davis",
        limit=10,
    ) == MusicModuleCall(
        route="modules/music/discovery/discogs",
        payload={"limit": 10, "query": "miles davis"},
        method="POST",
    )
    assert music_contract.discogs_wantlist_call(
        release_id=12345,
        notes="first press",
        note_path="music/ideas/riff.md",
    ) == MusicModuleCall(
        route="modules/music/discovery/discogs/wantlist",
        payload={
            "release_id": 12345,
            "notes": "first press",
            "note_path": "music/ideas/riff.md",
        },
        method="POST",
    )
    assert music_contract.paired_recommendations_call(
        count=8,
        limit=6,
    ) == MusicModuleCall(
        route="modules/music/discovery/recommendations",
        payload={"count": 8, "limit": 6},
        method="POST",
    )


def test_audio_and_daw_contracts():
    assert music_contract.metronome_grid_call(bpm=120.0) == MusicModuleCall(
        route="modules/music/audio/metronome/grid",
        payload={
            "bpm": 120.0,
            "bars": 4,
            "numerator": 4,
            "denominator": 4,
            "subdivisions": 1,
            "count_in_bars": 0,
            "start_offset_ms": 0.0,
            "include_wav": False,
            "sample_rate": 22050,
        },
        method="POST",
    )
    assert music_contract.metronome_tap_call(timestamps_ms=[0.0, 500.0, 1000.0]) == MusicModuleCall(
        route="modules/music/audio/metronome/tap",
        payload={"timestamps_ms": [0.0, 500.0, 1000.0], "max_gap_ms": 3000.0},
        method="POST",
    )
    assert music_contract.tuner_analyze_call(frequency_hz=440.0, preset_name="guitar_standard") == MusicModuleCall(
        route="modules/music/audio/tuner/analyze",
        payload={
            "a4_hz": 440.0,
            "prefer_flats": False,
            "tolerance_cents": 5.0,
            "frequency_hz": 440.0,
            "preset_name": "guitar_standard",
        },
        method="POST",
    )
    assert music_contract.tuner_presets_call() == MusicModuleCall(
        route="modules/music/audio/tuner/presets",
        payload={},
        method="GET",
    )
    assert music_contract.audio_analyze_call(wav_path="take.wav", note_path="music/ideas/riff.md") == MusicModuleCall(
        route="modules/music/audio/analyze",
        payload={
            "a4_hz": 440.0,
            "prefer_flats": False,
            "wav_path": "take.wav",
            "note_path": "music/ideas/riff.md",
        },
        method="POST",
    )
    assert music_contract.audio_transcribe_call(
        wav_path="take.wav",
        save_as_idea=True,
        idea_title="New Hook",
        instrument="piano",
    ) == MusicModuleCall(
        route="modules/music/audio/transcribe",
        payload={
            "a4_hz": 440.0,
            "prefer_flats": False,
            "save_as_idea": True,
            "wav_path": "take.wav",
            "idea_title": "New Hook",
            "instrument": "piano",
        },
        method="POST",
    )
    assert music_contract.daw_parse_call(
        file_path="projects/song.als",
        create_note_type="idea",
        instrument="synth",
    ) == MusicModuleCall(
        route="modules/music/daw/parse",
        payload={
            "duration_minutes": 30,
            "file_path": "projects/song.als",
            "create_note_type": "idea",
            "instrument": "synth",
        },
        method="POST",
    )
    assert music_contract.daw_link_call(
        note_path="music/ideas/riff.md",
        project_path="projects/song.als",
        daw_type="ableton",
    ) == MusicModuleCall(
        route="modules/music/daw/link",
        payload={
            "note_path": "music/ideas/riff.md",
            "project_path": "projects/song.als",
            "daw_type": "ableton",
        },
        method="POST",
    )


def test_gamification_contracts():
    assert music_contract.gamification_report_call() == MusicModuleCall(
        route="modules/music/gamification/report",
        payload={},
        method="GET",
    )
    assert music_contract.gamification_badges_call() == MusicModuleCall(
        route="modules/music/gamification/badges",
        payload={},
        method="GET",
    )
    assert music_contract.gamification_goals_list_call() == MusicModuleCall(
        route="modules/music/gamification/goals",
        payload={},
        method="GET",
    )
    assert music_contract.gamification_goal_create_call(
        title="100 Hours",
        metric="total_hours",
        target_value=100.0,
        deadline="2027-01-01",
    ) == MusicModuleCall(
        route="modules/music/gamification/goals",
        payload={
            "title": "100 Hours",
            "metric": "total_hours",
            "target_value": 100.0,
            "status": "active",
            "deadline": "2027-01-01",
        },
        method="POST",
    )
    assert music_contract.gamification_goal_update_call(
        goal_id="100-hours",
        status="completed",
    ) == MusicModuleCall(
        route="modules/music/gamification/goals/update",
        payload={"goal_id": "100-hours", "status": "completed"},
        method="POST",
    )


# ---------------------------------------------------------------------------
# 2. Schema parity against modules/music/app/ Pydantic models
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model_file", "model_name", "call"),
    [
        (
            MUSIC_APP_DIR / "models.py",
            "PracticeLogRequest",
            music_contract.practice_log_call(
                instrument="guitar",
                duration_minutes=30,
                pieces=[{"name": "Etude", "bpm": 100}],
                focus_area="scales",
                mood="good",
                energy=4,
                pre_goal="clean",
                post_reflection="better",
                audio_ref="a.wav",
                notes="n",
                date="2026-12-08",
            ),
        ),
        (
            MUSIC_APP_DIR / "models.py",
            "LessonLogRequest",
            music_contract.lesson_log_call(
                topics=["scales"],
                instructor="Bob",
                instrument="guitar",
                assignments=["a"],
                pieces=["p"],
                notes="n",
                date="2026-12-08",
            ),
        ),
        (
            MUSIC_APP_DIR / "models.py",
            "IdeaCaptureRequest",
            music_contract.idea_capture_call(
                title="Riff",
                key="Am",
                bpm=120,
                time_signature="4/4",
                chords=["Am", "G"],
                melody="A B C",
                instrument="guitar",
                linked_pieces=["p"],
                linked_sessions=["s"],
                notes="n",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "history.py",
            "PieceHistoryRequest",
            music_contract.history_piece_call(piece="etude"),
        ),
        (
            MUSIC_ROUTES_DIR / "history.py",
            "WindowHistoryRequest",
            music_contract.history_window_call(start_date="2026-12-01", end_date="2026-12-08", days=7),
        ),
        (
            MUSIC_ROUTES_DIR / "routine.py",
            "RoutineBuildHttpRequest",
            music_contract.routine_build_call(
                instrument="guitar",
                duration_minutes=30,
                skill_level="intermediate",
                focus_areas=["technique"],
                piece_slugs=["etude"],
                production_track="mixing",
                save=True,
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "routine.py",
            "RoutinePlanHttpRequest",
            music_contract.routine_plan_call(
                instrument="guitar",
                weeks=4,
                sessions_per_week=4,
                session_duration_minutes=45,
                skill_level="intermediate",
                goal="recital",
                save=True,
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "routine.py",
            "RoutineFeedbackRequest",
            music_contract.routine_feedback_call(
                routine_slug="2026-12-08-guitar",
                notes="solid",
                rating=5,
                completed=True,
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "discovery.py",
            "ListenBrainzDiscoveryRequest",
            music_contract.listenbrainz_discovery_call(count=10, username="u", min_ts=100),
        ),
        (
            MUSIC_ROUTES_DIR / "discovery.py",
            "ListenBrainzEnrichRequest",
            music_contract.listenbrainz_enrich_call(note_path="music/ideas/r.md", count=5, username="u"),
        ),
        (
            MUSIC_ROUTES_DIR / "discovery.py",
            "DiscogsDiscoveryRequest",
            music_contract.discogs_discovery_call(query="jazz", release_id=123, limit=10, username="u"),
        ),
        (
            MUSIC_ROUTES_DIR / "discovery.py",
            "DiscogsWantlistRequest",
            music_contract.discogs_wantlist_call(
                release_id=123,
                notes="mint",
                rating=5,
                username="u",
                note_path="music/ideas/r.md",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "discovery.py",
            "PairedRecommendationsRequest",
            music_contract.paired_recommendations_call(
                count=10,
                limit=10,
                listenbrainz_username="u1",
                discogs_username="u2",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "audio.py",
            "MetronomeGridRequest",
            music_contract.metronome_grid_call(bpm=120.0),
        ),
        (
            MUSIC_ROUTES_DIR / "audio.py",
            "TapTempoRequest",
            music_contract.metronome_tap_call(timestamps_ms=[0.0, 500.0]),
        ),
        (
            MUSIC_ROUTES_DIR / "audio.py",
            "TunerAnalyzeRequest",
            music_contract.tuner_analyze_call(frequency_hz=440.0, preset_name="guitar_standard"),
        ),
        (
            MUSIC_ROUTES_DIR / "audio.py",
            "AudioAnalyzeRequest",
            music_contract.audio_analyze_call(wav_path="take.wav", note_path="music/ideas/r.md"),
        ),
        (
            MUSIC_ROUTES_DIR / "audio.py",
            "AudioTranscribeRequest",
            music_contract.audio_transcribe_call(
                wav_path="take.wav",
                save_as_idea=True,
                idea_title="Hook",
                instrument="piano",
                note_path="music/ideas/r.md",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "daw.py",
            "DawParseRequest",
            music_contract.daw_parse_call(
                file_path="song.als",
                daw_type="ableton",
                create_note_type="idea",
                instrument="synth",
                duration_minutes=45,
                date="2026-12-08",
                title="Song",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "daw.py",
            "DawLinkRequest",
            music_contract.daw_link_call(
                note_path="music/ideas/r.md",
                project_path="song.als",
                daw_type="ableton",
                title="Song",
                bpm=120.0,
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "gamification.py",
            "GoalCreateRequest",
            music_contract.gamification_goal_create_call(
                title="100h",
                metric="total_hours",
                target_value=100.0,
                goal_id="100h",
                piece_slug="etude",
                instrument="guitar",
                deadline="2027-01-01",
                status="active",
            ),
        ),
        (
            MUSIC_ROUTES_DIR / "gamification.py",
            "GoalUpdateRequest",
            music_contract.gamification_goal_update_call(
                goal_id="100h",
                title="120h",
                target_value=120.0,
                status="active",
                deadline="2027-02-01",
                piece_slug="etude",
                instrument="guitar",
            ),
        ),
    ],
)
def test_payload_matches_pydantic_route_model(
    model_file: Path, model_name: str, call: MusicModuleCall
):
    model_fields = _extract_pydantic_fields(model_file, model_name)
    payload_keys = set(call.payload.keys())
    valid_keys = set(model_fields.keys())
    required_keys = {k for k, is_req in model_fields.items() if is_req}

    assert payload_keys <= valid_keys, (
        f"{model_name}: unexpected payload keys {payload_keys - valid_keys}"
    )
    assert required_keys <= payload_keys, (
        f"{model_name}: missing required keys {required_keys - payload_keys}"
    )


# ---------------------------------------------------------------------------
# 3. Dispatch layer contains no inline module route strings
# ---------------------------------------------------------------------------


def test_music_dispatch_has_no_inline_route_strings():
    source = (DISCORD_DIR / "music_dispatch.py").read_text(encoding="utf-8")
    assert "modules/music/" not in source
