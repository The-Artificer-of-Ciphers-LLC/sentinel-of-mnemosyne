"""Idea capture route (POST /idea/capture)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.models import IdeaCaptureRequest, IdeaCaptureResponse
from app.notes import render_idea_note, resolve_unique_path
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

router = APIRouter()


@router.post("/idea/capture", response_model=IdeaCaptureResponse)
async def capture_idea(
    payload: IdeaCaptureRequest,
    request: Request,
) -> IdeaCaptureResponse:
    """Create a structured idea note under ``music/ideas/``."""
    client = get_obsidian_client(request)
    base_slug = slugify(payload.title)
    path, unique_slug = await resolve_unique_path(client, "music/ideas", base_slug)
    body, wikilinks = render_idea_note(payload, unique_slug)
    await write_vault_note(client, path, body)
    return IdeaCaptureResponse(
        path=path,
        slug=unique_slug,
        title=payload.title,
        wikilinks=wikilinks,
    )
