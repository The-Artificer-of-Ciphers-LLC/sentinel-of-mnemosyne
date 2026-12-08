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
