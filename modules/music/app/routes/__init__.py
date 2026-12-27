"""Route package and shared vault-write helpers for the music module."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.obsidian import ObsidianClient


def get_obsidian_client(request: Request) -> ObsidianClient:
    """Return the persistent ObsidianClient stored on ``app.state``."""
    client = getattr(request.app.state, "obsidian_client", None)
    if client is None:
        raise HTTPException(status_code=503, detail="Obsidian client not initialized")
    return client


async def write_vault_note(client: ObsidianClient, path: str, content: str) -> None:
    """Write ``content`` to ``path`` via ``ObsidianClient.put_note``."""
    try:
        await client.put_note(path, content)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to write vault note {path}: {exc}",
        ) from exc


from app.routes.audio import router as audio_router  # noqa: E402
from app.routes.daw import router as daw_router  # noqa: E402
from app.routes.discovery import router as discovery_router  # noqa: E402
from app.routes.gamification import router as gamification_router  # noqa: E402
from app.routes.history import router as history_router  # noqa: E402
from app.routes.routine import router as routine_router  # noqa: E402

router = APIRouter()
router.include_router(history_router)
router.include_router(routine_router)
router.include_router(discovery_router)
router.include_router(audio_router)
router.include_router(daw_router)
router.include_router(gamification_router)
