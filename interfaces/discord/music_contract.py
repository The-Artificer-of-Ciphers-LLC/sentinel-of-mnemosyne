"""Route-shaped contract for Discord ``:music`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route names, HTTP methods, and payload dictionaries
sent to the Music module so route contract changes do not spread across
command handlers.
"""
from __future__ import annotations

from dataclasses import dataclass


def _route(path: str) -> str:
    return f"modules/music/{path.lstrip('/')}"


@dataclass(frozen=True)
class MusicModuleCall:
    """A Sentinel module call for one Music route."""

    route: str
    payload: dict[str, object]
    method: str = "POST"


def healthz_call() -> MusicModuleCall:
    """Build the GET healthz call for the music module."""
    return MusicModuleCall(
        route=_route("healthz"),
        payload={},
        method="GET",
    )


def practice_log_call(
    *,
    instrument: str,
    duration_minutes: int,
    pieces: list[dict[str, object]] | None = None,
    focus_area: str | None = None,
    mood: str | None = None,
    energy: int | None = None,
    pre_goal: str | None = None,
    post_reflection: str | None = None,
    audio_ref: str | None = None,
    notes: str | None = None,
    date: str | None = None,
    routine_slug: str | None = None,
    daw_project: str | None = None,
    daw_type: str | None = None,
) -> MusicModuleCall:
    """Build the POST practice/log call."""
    payload: dict[str, object] = {
        "instrument": instrument,
        "duration_minutes": duration_minutes,
        "pieces": list(pieces) if pieces is not None else [],
    }
    if date is not None:
        payload["date"] = date
    if focus_area is not None:
        payload["focus_area"] = focus_area
    if mood is not None:
        payload["mood"] = mood
    if energy is not None:
        payload["energy"] = energy
    if pre_goal is not None:
        payload["pre_goal"] = pre_goal
    if post_reflection is not None:
        payload["post_reflection"] = post_reflection
    if audio_ref is not None:
        payload["audio_ref"] = audio_ref
    if notes is not None:
        payload["notes"] = notes
    if routine_slug is not None:
        payload["routine_slug"] = routine_slug
    if daw_project is not None:
        payload["daw_project"] = daw_project
    if daw_type is not None:
        payload["daw_type"] = daw_type
    return MusicModuleCall(route=_route("practice/log"), payload=payload)


def lesson_log_call(
    *,
    topics: list[str],
    instructor: str = "Self",
    instrument: str | None = None,
    assignments: list[str] | None = None,
    pieces: list[str] | None = None,
    notes: str | None = None,
    date: str | None = None,
) -> MusicModuleCall:
    """Build the POST lesson/log call."""
    payload: dict[str, object] = {
        "topics": list(topics),
        "instructor": instructor,
    }
    if date is not None:
        payload["date"] = date
    if instrument is not None:
        payload["instrument"] = instrument
    if assignments is not None:
        payload["assignments"] = list(assignments)
    if pieces is not None:
        payload["pieces"] = list(pieces)
    if notes is not None:
        payload["notes"] = notes
    return MusicModuleCall(route=_route("lesson/log"), payload=payload)


def idea_capture_call(
    *,
    title: str,
    key: str | None = None,
    bpm: int | None = None,
    time_signature: str = "4/4",
    chords: list[str] | None = None,
    melody: str | None = None,
    instrument: str | None = None,
    linked_pieces: list[str] | None = None,
    linked_sessions: list[str] | None = None,
    notes: str | None = None,
    daw_project: str | None = None,
    daw_type: str | None = None,
) -> MusicModuleCall:
    """Build the POST idea/capture call."""
    payload: dict[str, object] = {
        "title": title,
        "time_signature": time_signature,
    }
    if key is not None:
        payload["key"] = key
    if bpm is not None:
        payload["bpm"] = bpm
    if chords is not None:
        payload["chords"] = list(chords)
    if melody is not None:
        payload["melody"] = melody
    if instrument is not None:
        payload["instrument"] = instrument
    if linked_pieces is not None:
        payload["linked_pieces"] = list(linked_pieces)
    if linked_sessions is not None:
        payload["linked_sessions"] = list(linked_sessions)
    if notes is not None:
        payload["notes"] = notes
    if daw_project is not None:
        payload["daw_project"] = daw_project
    if daw_type is not None:
        payload["daw_type"] = daw_type
    return MusicModuleCall(route=_route("idea/capture"), payload=payload)


def history_piece_call(*, piece: str) -> MusicModuleCall:
    """Build the POST history/piece call."""
    return MusicModuleCall(
        route=_route("history/piece"),
        payload={"piece": piece},
    )


def history_window_call(
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    days: int = 7,
) -> MusicModuleCall:
    """Build the POST history/window call."""
    payload: dict[str, object] = {"days": days}
    if start_date is not None:
        payload["start_date"] = start_date
    if end_date is not None:
        payload["end_date"] = end_date
    return MusicModuleCall(
        route=_route("history/window"),
        payload=payload,
    )


def history_summary_call() -> MusicModuleCall:
    """Build the GET history/summary call."""
    return MusicModuleCall(
        route=_route("history/summary"),
        payload={},
        method="GET",
    )


def routine_build_call(
    *,
    instrument: str,
    duration_minutes: int = 30,
    skill_level: str = "intermediate",
    focus_areas: list[str] | None = None,
    piece_slugs: list[str] | None = None,
    production_track: str | None = None,
    save: bool = True,
) -> MusicModuleCall:
    """Build the POST routine/build call."""
    payload: dict[str, object] = {
        "instrument": instrument,
        "duration_minutes": duration_minutes,
        "skill_level": skill_level,
        "focus_areas": list(focus_areas) if focus_areas is not None else [],
        "piece_slugs": list(piece_slugs) if piece_slugs is not None else [],
        "production_track": production_track,
        "save": save,
    }
    return MusicModuleCall(route=_route("routine/build"), payload=payload)


def routine_list_call() -> MusicModuleCall:
    """Build the GET routine/list call."""
    return MusicModuleCall(
        route=_route("routine/list"),
        payload={},
        method="GET",
    )


def routine_feedback_call(
    *,
    routine_slug: str,
    notes: str,
    rating: int | None = None,
    completed: bool = True,
) -> MusicModuleCall:
    """Build the POST routine/feedback call."""
    payload: dict[str, object] = {
        "routine_slug": routine_slug,
        "notes": notes,
        "completed": completed,
    }
    if rating is not None:
        payload["rating"] = rating
    return MusicModuleCall(route=_route("routine/feedback"), payload=payload)


def routine_plan_call(
    *,
    instrument: str,
    weeks: int = 4,
    sessions_per_week: int = 4,
    session_duration_minutes: int = 45,
    skill_level: str = "intermediate",
    goal: str | None = None,
    save: bool = True,
) -> MusicModuleCall:
    """Build the POST routine/plan call."""
    payload: dict[str, object] = {
        "instrument": instrument,
        "weeks": weeks,
        "sessions_per_week": sessions_per_week,
        "session_duration_minutes": session_duration_minutes,
        "skill_level": skill_level,
        "save": save,
    }
    if goal is not None:
        payload["goal"] = goal
    return MusicModuleCall(route=_route("routine/plan"), payload=payload)


def listenbrainz_discovery_call(
    *,
    count: int = 25,
    username: str | None = None,
    min_ts: int | None = None,
) -> MusicModuleCall:
    """Build the POST discovery/listenbrainz call."""
    payload: dict[str, object] = {"count": count}
    if username is not None:
        payload["username"] = username
    if min_ts is not None:
        payload["min_ts"] = min_ts
    return MusicModuleCall(route=_route("discovery/listenbrainz"), payload=payload)


def listenbrainz_enrich_call(
    *,
    note_path: str,
    count: int = 10,
    username: str | None = None,
) -> MusicModuleCall:
    """Build the POST discovery/listenbrainz/enrich call."""
    payload: dict[str, object] = {
        "note_path": note_path,
        "count": count,
    }
    if username is not None:
        payload["username"] = username
    return MusicModuleCall(route=_route("discovery/listenbrainz/enrich"), payload=payload)


def discogs_discovery_call(
    *,
    query: str | None = None,
    release_id: int | None = None,
    limit: int = 25,
    username: str | None = None,
) -> MusicModuleCall:
    """Build the POST discovery/discogs call."""
    payload: dict[str, object] = {"limit": limit}
    if query is not None:
        payload["query"] = query
    if release_id is not None:
        payload["release_id"] = release_id
    if username is not None:
        payload["username"] = username
    return MusicModuleCall(route=_route("discovery/discogs"), payload=payload)


def discogs_wantlist_call(
    *,
    release_id: int,
    notes: str | None = None,
    rating: int | None = None,
    username: str | None = None,
    note_path: str | None = None,
) -> MusicModuleCall:
    """Build the POST discovery/discogs/wantlist call."""
    payload: dict[str, object] = {"release_id": release_id}
    if notes is not None:
        payload["notes"] = notes
    if rating is not None:
        payload["rating"] = rating
    if username is not None:
        payload["username"] = username
    if note_path is not None:
        payload["note_path"] = note_path
    return MusicModuleCall(route=_route("discovery/discogs/wantlist"), payload=payload)


def paired_recommendations_call(
    *,
    count: int = 10,
    limit: int = 10,
    listenbrainz_username: str | None = None,
    discogs_username: str | None = None,
) -> MusicModuleCall:
    """Build the POST discovery/recommendations call."""
    payload: dict[str, object] = {"count": count, "limit": limit}
    if listenbrainz_username is not None:
        payload["listenbrainz_username"] = listenbrainz_username
    if discogs_username is not None:
        payload["discogs_username"] = discogs_username
    return MusicModuleCall(route=_route("discovery/recommendations"), payload=payload)


def metronome_grid_call(
    *,
    bpm: float,
    bars: int = 4,
    numerator: int = 4,
    denominator: int = 4,
    subdivisions: int = 1,
    count_in_bars: int = 0,
    start_offset_ms: float = 0.0,
    include_wav: bool = False,
    sample_rate: int = 22050,
) -> MusicModuleCall:
    """Build the POST audio/metronome/grid call."""
    return MusicModuleCall(
        route=_route("audio/metronome/grid"),
        payload={
            "bpm": bpm,
            "bars": bars,
            "numerator": numerator,
            "denominator": denominator,
            "subdivisions": subdivisions,
            "count_in_bars": count_in_bars,
            "start_offset_ms": start_offset_ms,
            "include_wav": include_wav,
            "sample_rate": sample_rate,
        },
    )


def metronome_tap_call(
    *,
    timestamps_ms: list[float],
    max_gap_ms: float = 3000.0,
) -> MusicModuleCall:
    """Build the POST audio/metronome/tap call."""
    return MusicModuleCall(
        route=_route("audio/metronome/tap"),
        payload={
            "timestamps_ms": list(timestamps_ms),
            "max_gap_ms": max_gap_ms,
        },
    )


def tuner_analyze_call(
    *,
    frequency_hz: float | None = None,
    audio_base64: str | None = None,
    wav_path: str | None = None,
    a4_hz: float = 440.0,
    prefer_flats: bool = False,
    tolerance_cents: float = 5.0,
    preset_name: str | None = None,
) -> MusicModuleCall:
    """Build the POST audio/tuner/analyze call."""
    payload: dict[str, object] = {
        "a4_hz": a4_hz,
        "prefer_flats": prefer_flats,
        "tolerance_cents": tolerance_cents,
    }
    if frequency_hz is not None:
        payload["frequency_hz"] = frequency_hz
    if audio_base64 is not None:
        payload["audio_base64"] = audio_base64
    if wav_path is not None:
        payload["wav_path"] = wav_path
    if preset_name is not None:
        payload["preset_name"] = preset_name
    return MusicModuleCall(route=_route("audio/tuner/analyze"), payload=payload)


def tuner_presets_call(*, a4_hz: float | None = None) -> MusicModuleCall:
    """Build the GET audio/tuner/presets call."""
    payload: dict[str, object] = {}
    if a4_hz is not None:
        payload["a4_hz"] = a4_hz
    return MusicModuleCall(
        route=_route("audio/tuner/presets"),
        payload=payload,
        method="GET",
    )


def audio_analyze_call(
    *,
    audio_base64: str | None = None,
    wav_path: str | None = None,
    a4_hz: float = 440.0,
    prefer_flats: bool = False,
    note_path: str | None = None,
) -> MusicModuleCall:
    """Build the POST audio/analyze call."""
    payload: dict[str, object] = {
        "a4_hz": a4_hz,
        "prefer_flats": prefer_flats,
    }
    if audio_base64 is not None:
        payload["audio_base64"] = audio_base64
    if wav_path is not None:
        payload["wav_path"] = wav_path
    if note_path is not None:
        payload["note_path"] = note_path
    return MusicModuleCall(route=_route("audio/analyze"), payload=payload)


def audio_transcribe_call(
    *,
    audio_base64: str | None = None,
    wav_path: str | None = None,
    a4_hz: float = 440.0,
    prefer_flats: bool = False,
    save_as_idea: bool = False,
    idea_title: str | None = None,
    instrument: str | None = None,
    note_path: str | None = None,
) -> MusicModuleCall:
    """Build the POST audio/transcribe call."""
    payload: dict[str, object] = {
        "a4_hz": a4_hz,
        "prefer_flats": prefer_flats,
        "save_as_idea": save_as_idea,
    }
    if audio_base64 is not None:
        payload["audio_base64"] = audio_base64
    if wav_path is not None:
        payload["wav_path"] = wav_path
    if idea_title is not None:
        payload["idea_title"] = idea_title
    if instrument is not None:
        payload["instrument"] = instrument
    if note_path is not None:
        payload["note_path"] = note_path
    return MusicModuleCall(route=_route("audio/transcribe"), payload=payload)


def daw_parse_call(
    *,
    file_path: str | None = None,
    content_base64: str | None = None,
    filename: str | None = None,
    daw_type: str | None = None,
    create_note_type: str | None = None,
    instrument: str | None = None,
    duration_minutes: int = 30,
    date: str | None = None,
    title: str | None = None,
) -> MusicModuleCall:
    """Build the POST daw/parse call."""
    payload: dict[str, object] = {"duration_minutes": duration_minutes}
    if file_path is not None:
        payload["file_path"] = file_path
    if content_base64 is not None:
        payload["content_base64"] = content_base64
    if filename is not None:
        payload["filename"] = filename
    if daw_type is not None:
        payload["daw_type"] = daw_type
    if create_note_type is not None:
        payload["create_note_type"] = create_note_type
    if instrument is not None:
        payload["instrument"] = instrument
    if date is not None:
        payload["date"] = date
    if title is not None:
        payload["title"] = title
    return MusicModuleCall(route=_route("daw/parse"), payload=payload)


def daw_link_call(
    *,
    note_path: str,
    project_path: str | None = None,
    file_path: str | None = None,
    daw_type: str | None = None,
    title: str | None = None,
    bpm: float | None = None,
    content_base64: str | None = None,
    filename: str | None = None,
) -> MusicModuleCall:
    """Build the POST daw/link call."""
    payload: dict[str, object] = {"note_path": note_path}
    if project_path is not None:
        payload["project_path"] = project_path
    if file_path is not None:
        payload["file_path"] = file_path
    if daw_type is not None:
        payload["daw_type"] = daw_type
    if title is not None:
        payload["title"] = title
    if bpm is not None:
        payload["bpm"] = bpm
    if content_base64 is not None:
        payload["content_base64"] = content_base64
    if filename is not None:
        payload["filename"] = filename
    return MusicModuleCall(route=_route("daw/link"), payload=payload)


def gamification_report_call() -> MusicModuleCall:
    """Build the GET gamification/report call."""
    return MusicModuleCall(
        route=_route("gamification/report"),
        payload={},
        method="GET",
    )


def gamification_badges_call() -> MusicModuleCall:
    """Build the GET gamification/badges call."""
    return MusicModuleCall(
        route=_route("gamification/badges"),
        payload={},
        method="GET",
    )


def gamification_goals_list_call() -> MusicModuleCall:
    """Build the GET gamification/goals call."""
    return MusicModuleCall(
        route=_route("gamification/goals"),
        payload={},
        method="GET",
    )


def gamification_goal_create_call(
    *,
    title: str,
    metric: str,
    target_value: float,
    goal_id: str | None = None,
    piece_slug: str | None = None,
    instrument: str | None = None,
    deadline: str | None = None,
    status: str = "active",
) -> MusicModuleCall:
    """Build the POST gamification/goals call."""
    payload: dict[str, object] = {
        "title": title,
        "metric": metric,
        "target_value": target_value,
        "status": status,
    }
    if goal_id is not None:
        payload["goal_id"] = goal_id
    if piece_slug is not None:
        payload["piece_slug"] = piece_slug
    if instrument is not None:
        payload["instrument"] = instrument
    if deadline is not None:
        payload["deadline"] = deadline
    return MusicModuleCall(route=_route("gamification/goals"), payload=payload)


def gamification_goal_update_call(
    *,
    goal_id: str,
    title: str | None = None,
    target_value: float | None = None,
    status: str | None = None,
    deadline: str | None = None,
    piece_slug: str | None = None,
    instrument: str | None = None,
) -> MusicModuleCall:
    """Build the POST gamification/goals/update call."""
    payload: dict[str, object] = {"goal_id": goal_id}
    if title is not None:
        payload["title"] = title
    if target_value is not None:
        payload["target_value"] = target_value
    if status is not None:
        payload["status"] = status
    if deadline is not None:
        payload["deadline"] = deadline
    if piece_slug is not None:
        payload["piece_slug"] = piece_slug
    if instrument is not None:
        payload["instrument"] = instrument
    return MusicModuleCall(route=_route("gamification/goals/update"), payload=payload)
