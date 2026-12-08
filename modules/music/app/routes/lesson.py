"""Lesson log route (POST /lesson/log)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.models import LessonLogRequest, LessonLogResponse
from app.notes import render_lesson_note, resolve_unique_path
from app.routes import get_obsidian_client, write_vault_note

router = APIRouter()


@router.post("/lesson/log", response_model=LessonLogResponse)
async def log_lesson(
    payload: LessonLogRequest,
    request: Request,
) -> LessonLogResponse:
    """Create a structured lesson note under ``music/lessons/``."""
    client = get_obsidian_client(request)
    date_str = payload.resolved_date()
    path, _ = await resolve_unique_path(client, "music/lessons", date_str)
    body, piece_slugs = render_lesson_note(payload, date_str)
    await write_vault_note(client, path, body)
    return LessonLogResponse(
        path=path,
        date=date_str,
        instructor=payload.instructor,
        topics=payload.topics,
        piece_slugs=piece_slugs,
    )
