"""Practice log route (POST /practice/log)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.config import settings
from app.integrations.listenbrainz import enrich_note_with_listens
from app.models import PracticeLogRequest, PracticeLogResponse
from app.notes import _normalize_wikilink_target, render_practice_note, resolve_unique_path
from app.routine_builder import record_routine_session_log
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

logger = logging.getLogger(__name__)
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

    if settings.music_listenbrainz_enabled:
        poller = getattr(request.app.state, "listenbrainz_poller", None)
        recent_listens = getattr(poller, "recent_listens", None) if poller is not None else None
        if recent_listens:
            try:
                body = enrich_note_with_listens(body, recent_listens)
            except Exception as exc:
                logger.warning("Best-effort ListenBrainz enrichment failed for %s: %s", path, exc)

    await write_vault_note(client, path, body)

    if payload.routine_slug:
        routine_slug = _normalize_wikilink_target(payload.routine_slug)
        if routine_slug:
            routine_path = f"music/routines/{routine_slug}.md"
            try:
                routine_content = await client.get_note(routine_path)
                if routine_content is not None:
                    updated_routine = record_routine_session_log(
                        routine_content,
                        session_date=date_str,
                        session_path=path,
                    )
                    await client.put_note(routine_path, updated_routine)
            except Exception as exc:
                logger.warning(
                    "Best-effort routine session log update failed for %s: %s",
                    routine_path,
                    exc,
                )

    return PracticeLogResponse(
        path=path,
        date=date_str,
        instrument=payload.instrument,
        duration_minutes=payload.duration_minutes,
        piece_slugs=piece_slugs,
        routine_slug=payload.routine_slug,
    )
