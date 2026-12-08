"""Practice log route (POST /practice/log)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.models import PracticeLogRequest, PracticeLogResponse
from app.notes import render_practice_note, resolve_unique_path
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

router = APIRouter()


@router.post("/practice/log", response_model=PracticeLogResponse)
async def log_practice(
    payload: PracticeLogRequest,
    request: Request,
) -> PracticeLogResponse:
    """Create a structured practice-log note under ``music/practice-log/``."""
    client = get_obsidian_client(request)
    date_str = payload.resolved_date()
    instrument_slug = slugify(payload.instrument)
    path, _ = await resolve_unique_path(
        client,
        "music/practice-log",
        f"{date_str}-{instrument_slug}",
    )
    body, piece_slugs = render_practice_note(payload, date_str)
    await write_vault_note(client, path, body)
    return PracticeLogResponse(
        path=path,
        date=date_str,
        instrument=payload.instrument,
        duration_minutes=payload.duration_minutes,
        piece_slugs=piece_slugs,
    )
