"""External music discovery routes (LBZ-01..03, DSC-01..03)."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Query, Request

from app.integrations.discogs import DiscogsClient
from app.integrations.listenbrainz import ListenBrainzClient

router = APIRouter()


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
) -> dict[str, Any]:
    """Return recent listens and CF recommendations from ListenBrainz (fail-soft)."""
    client = _get_listenbrainz_client(request, username=username)
    return await client.get_discovery(count=count)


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
