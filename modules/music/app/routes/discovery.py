"""External music discovery routes (LBZ-01..03, DSC-01..03)."""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.integrations.discogs import (
    DiscogsClient,
    enrich_idea_with_discogs,
    find_paired_recommendations,
)
from app.integrations.listenbrainz import (
    ListenBrainzClient,
    enrich_note_with_listens,
)
from app.routes import get_obsidian_client, write_vault_note

router = APIRouter()


class ListenBrainzDiscoveryRequest(BaseModel):
    count: int = Field(default=25, ge=1, le=100)
    username: Optional[str] = None
    min_ts: Optional[int] = Field(default=None, ge=0)


class ListenBrainzEnrichRequest(BaseModel):
    note_path: str = Field(..., min_length=1)
    count: int = Field(default=10, ge=1, le=100)
    username: Optional[str] = None


class ListenBrainzEnrichResponse(BaseModel):
    status: str
    note_path: str
    listen_count: int
    error: Optional[str] = None


class DiscogsDiscoveryRequest(BaseModel):
    query: Optional[str] = None
    release_id: Optional[int] = Field(default=None, ge=1)
    limit: int = Field(default=25, ge=1, le=100)
    username: Optional[str] = None


class DiscogsWantlistRequest(BaseModel):
    release_id: int = Field(..., ge=1)
    notes: Optional[str] = None
    rating: Optional[int] = Field(default=None, ge=0, le=5)
    username: Optional[str] = None
    note_path: Optional[str] = None


class PairedRecommendationsRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=100)
    limit: int = Field(default=10, ge=1, le=100)
    listenbrainz_username: Optional[str] = None
    discogs_username: Optional[str] = None


def _validate_note_path(note_path: str) -> str:
    cleaned = note_path.strip()
    if not cleaned or cleaned.startswith("/") or "\\" in cleaned:
        raise HTTPException(status_code=400, detail="Invalid note_path")
    parts = PurePosixPath(cleaned).parts
    if ".." in parts:
        raise HTTPException(status_code=400, detail="Path traversal is not allowed")
    return cleaned


def _get_listenbrainz_client(
    request: Request,
    username: Optional[str] = None,
) -> ListenBrainzClient:
    """Return an explicit app.state client if present, else construct from env/secrets."""
    if username is None:
        state_client = getattr(request.app.state, "listenbrainz_client", None)
        if isinstance(state_client, ListenBrainzClient):
            return state_client
    return ListenBrainzClient(username=username)


def _get_discogs_client(
    request: Request,
    username: Optional[str] = None,
) -> DiscogsClient:
    """Return an explicit app.state client if present, else construct from env/secrets."""
    if username is None:
        state_client = getattr(request.app.state, "discogs_client", None)
        if isinstance(state_client, DiscogsClient):
            return state_client
    return DiscogsClient(username=username)


@router.get("/discovery/listenbrainz")
async def get_listenbrainz_discovery(
    request: Request,
    count: int = Query(default=25, ge=1, le=100),
    username: Optional[str] = Query(default=None),
    min_ts: Optional[int] = Query(default=None, ge=0),
) -> dict[str, Any]:
    """Return recent listens and CF recommendations from ListenBrainz (fail-soft)."""
    client = _get_listenbrainz_client(request, username=username)
    return await client.get_discovery(count=count, min_ts=min_ts)


@router.post("/discovery/listenbrainz")
async def post_listenbrainz_discovery(
    payload: ListenBrainzDiscoveryRequest,
    request: Request,
) -> dict[str, Any]:
    """Return recent listens and CF recommendations from ListenBrainz via POST."""
    client = _get_listenbrainz_client(request, username=payload.username)
    return await client.get_discovery(count=payload.count, min_ts=payload.min_ts)


@router.post("/discovery/listenbrainz/enrich", response_model=ListenBrainzEnrichResponse)
async def enrich_note_listenbrainz(
    payload: ListenBrainzEnrichRequest,
    request: Request,
) -> ListenBrainzEnrichResponse:
    """Enrich an existing vault note with recent ListenBrainz listens."""
    note_path = _validate_note_path(payload.note_path)
    obsidian = get_obsidian_client(request)
    content = await obsidian.get_note(note_path)
    if content is None:
        raise HTTPException(status_code=404, detail=f"Note not found: {note_path}")

    lbz_client = _get_listenbrainz_client(request, username=payload.username)
    res = await lbz_client.get_recent_listens(count=payload.count)
    listens = res.get("listens") or []
    updated = enrich_note_with_listens(content, listens)
    await write_vault_note(obsidian, note_path, updated)
    return ListenBrainzEnrichResponse(
        status=res.get("status", "unavailable"),
        note_path=note_path,
        listen_count=len(listens),
        error=res.get("error"),
    )


@router.get("/discovery/discogs")
async def get_discogs_discovery(
    request: Request,
    query: Optional[str] = Query(default=None),
    release_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    username: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    """Return Discogs wantlist and similar release suggestions (fail-soft)."""
    client = _get_discogs_client(request, username=username)
    return await client.get_discovery(
        query=query,
        release_id=release_id,
        limit=limit,
    )


@router.post("/discovery/discogs")
async def post_discogs_discovery(
    payload: DiscogsDiscoveryRequest,
    request: Request,
) -> dict[str, Any]:
    """Return Discogs wantlist and similar release suggestions via POST."""
    client = _get_discogs_client(request, username=payload.username)
    return await client.get_discovery(
        query=payload.query,
        release_id=payload.release_id,
        limit=payload.limit,
    )


@router.post("/discovery/discogs/wantlist")
async def post_discogs_wantlist(
    payload: DiscogsWantlistRequest,
    request: Request,
) -> dict[str, Any]:
    """Add or update a release in the Discogs wantlist and optionally enrich an idea note."""
    client = _get_discogs_client(request, username=payload.username)
    result = await client.add_to_wantlist(
        payload.release_id,
        notes=payload.notes,
        rating=payload.rating,
    )
    if payload.note_path:
        note_path = _validate_note_path(payload.note_path)
        obsidian = get_obsidian_client(request)
        content = await obsidian.get_note(note_path)
        if content is None:
            raise HTTPException(status_code=404, detail=f"Note not found: {note_path}")
        updated = enrich_idea_with_discogs(
            content,
            release_id=payload.release_id,
            wantlist=bool(result.get("added")),
            notes=payload.notes,
        )
        await write_vault_note(obsidian, note_path, updated)
        result["note_path"] = note_path
    return result


@router.post("/discovery/recommendations")
async def post_paired_recommendations(
    payload: PairedRecommendationsRequest,
    request: Request,
) -> dict[str, Any]:
    """Return paired ListenBrainz + Discogs vinyl/CD recommendations (fail-soft)."""
    lbz_client = _get_listenbrainz_client(request, username=payload.listenbrainz_username)
    dsc_client = _get_discogs_client(request, username=payload.discogs_username)
    return await find_paired_recommendations(
        lbz_client,
        dsc_client,
        count=payload.count,
        limit=payload.limit,
    )