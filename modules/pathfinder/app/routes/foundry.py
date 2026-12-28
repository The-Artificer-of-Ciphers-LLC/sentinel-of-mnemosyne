"""POST /foundry/event — Foundry VTT event ingest route (FVT-01..03).

Receives roll and chat events from the Foundry JS module (sentinel-connector.js).
Validates X-Sentinel-Key, dispatches to app.foundry helpers for LLM narration
and Discord notification.

Module-level singleton:
  discord_bot_url — set by main.py lifespan (set to settings.discord_bot_internal_url)

Tests patch app.foundry.generate_foundry_narrative / app.foundry.notify_discord_bot.
"""
from __future__ import annotations

import logging
import os
from typing import Annotated, Literal, Optional, Union

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import app.foundry as _foundry
from app.config import settings
from app.foundry_chat_import import import_nedb_chatlogs_from_inbox
from app.foundry_search import search_foundry_chat, summarize_foundry_chat
from app.foundry_stats import CampaignStats
from app.rpg_system import CapabilityUnsupportedError, UnknownRulesetError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/foundry", tags=["foundry"])

# Module-level singleton — set by main.py lifespan.
# Holds the Discord bot internal URL so tests can patch it without touching settings.
discord_bot_url: str = ""
obsidian = None  # set by app.main lifespan

# X-Sentinel-Key — read from env or settings (Docker secrets).
_SENTINEL_API_KEY: str = os.environ.get("SENTINEL_API_KEY") or settings.sentinel_api_key


# ---------------------------------------------------------------------------
# Pydantic models (D-05, D-06)
# ---------------------------------------------------------------------------

class FoundryRollEvent(BaseModel):
    event_type: Literal["roll"]
    roll_type: str
    actor_name: str
    target_name: Optional[str] = None
    outcome: Optional[str] = None  # CR-01: None for hidden-DC rolls where outcome is unknown
    roll_total: int
    dc: Optional[int] = None
    dc_hidden: bool = False
    item_name: Optional[str] = None
    timestamp: str


class FoundryChatEvent(BaseModel):
    event_type: Literal["chat"]
    actor_name: str
    content: str
    timestamp: str


FoundryEventUnion = Annotated[
    Union[FoundryRollEvent, FoundryChatEvent],
    Field(discriminator="event_type"),
]


class FoundryImportRequest(BaseModel):
    inbox_dir: str = "/vault/inbox"
    dry_run: bool = True
    limit: int | None = None
    # Plan 37-12: per-target projection toggles. Default True so existing
    # callers automatically get player-map + npc-history projection.
    project_player_maps: bool = True
    project_npc_history: bool = True


class FoundrySearchRequest(BaseModel):
    query: str = ""
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = 10


class FoundrySearchHit(BaseModel):
    path: str
    date: Optional[str] = None
    score: float
    match_count: int
    snippet: str
    matched_rows: list[dict[str, str]] = Field(default_factory=list)


class FoundrySearchResponse(BaseModel):
    query: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    total_matches: int
    results: list[FoundrySearchHit] = Field(default_factory=list)


class FoundrySummarizeRequest(BaseModel):
    query: str = ""
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = 20


class FoundrySpeakerCount(BaseModel):
    speaker: str
    count: int


class FoundrySummarizeHighlight(BaseModel):
    date: Optional[str] = None
    speaker: str
    msg_class: str
    content: str
    path: str


class FoundrySummarizeResponse(BaseModel):
    query: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    notes_matched: int
    total_rows: int
    class_counts: dict[str, int]
    speakers: list[FoundrySpeakerCount] = Field(default_factory=list)
    highlights: list[FoundrySummarizeHighlight] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    summary_text: str


class FoundryStatsRequest(BaseModel):
    player: Optional[str] = None
    narrative: bool = False
    ruleset_id: Optional[str] = None


class FoundryStatsRebuildRequest(BaseModel):
    inbox_dir: str = "/vault/inbox"
    ruleset_id: Optional[str] = None
    include_imported: bool = True


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------

@router.post("/event")
async def foundry_event(
    req: FoundryEventUnion,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    """Receive a Foundry VTT event (roll or chat) from sentinel-connector.js (FVT-01..03).

    Auth: X-Sentinel-Key header required — 401 if missing or wrong.
    Validation: Pydantic discriminated union on event_type — 422 if schema invalid.
    """
    # Resolve API key at request time (respects runtime env changes in tests)
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if isinstance(req, FoundryRollEvent):
        return await _handle_roll(req)
    # FoundryChatEvent is the only other discriminated branch
    return _handle_chat(req)  # type: ignore[arg-type]


async def _handle_roll(event: FoundryRollEvent) -> JSONResponse:
    """Process a roll event: narrate via LLM, dispatch to Discord bot (FVT-02, FVT-03).

    Phase 42 (D-09, SC-6): no model/api_base/profile resolution here — core
    resolves provider+model itself via SentinelCoreClient.complete(). The
    prior settings.foundry_narration_model / settings.litellm_model chat
    defaults (and the get_profile() LM Studio lookup they fed) are removed;
    neither field exists in app/config.py anymore.
    """
    # D-11: LLM narrative (max 20 words)
    narrative = await _foundry.generate_foundry_narrative(
        actor_name=event.actor_name,
        target_name=event.target_name,
        item_name=event.item_name,
        outcome=event.outcome,
        roll_total=event.roll_total,
        dc=event.dc,
    )
    # D-13: LLM failure fallback — plain-text summary
    if not narrative:
        narrative = _foundry.build_narrative_fallback(
            outcome=event.outcome,
            actor_name=event.actor_name,
            target_name=event.target_name,
            roll_type=event.roll_type,
            roll_total=event.roll_total,
            dc=event.dc,
            dc_hidden=event.dc_hidden,
        )

    # D-14: Notify Discord bot internal endpoint
    bot_url = discord_bot_url or settings.discord_bot_internal_url
    sentinel_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    notify_payload = {
        "event_type": "roll",
        "roll_type": event.roll_type,
        "actor_name": event.actor_name,
        "target_name": event.target_name,
        "outcome": event.outcome,
        "roll_total": event.roll_total,
        "dc": event.dc,
        "dc_hidden": event.dc_hidden,
        "item_name": event.item_name,
        "narrative": narrative,
    }
    await _foundry.notify_discord_bot(notify_payload, bot_url, sentinel_key)

    logger.info(
        "foundry_event: roll actor=%s outcome=%s roll=%d dc=%s",
        event.actor_name,
        event.outcome,
        event.roll_total,
        event.dc,
    )
    return JSONResponse({"status": "ok", "event_type": "roll"})


@router.post("/messages/import")
async def foundry_messages_import(
    req: FoundryImportRequest,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if obsidian is None:
        raise HTTPException(status_code=503, detail={"error": "obsidian client not initialised"})

    # Plan 37-12: build projection seams (identity_resolver + npc_matcher).
    # Function-scope imports keep the route module's import graph cheap — these
    # pull in vault-probe + NPC routing helpers that are unnecessary for the
    # /foundry/event hot path.
    from app.npc_matcher import match_npc_speaker
    from app.player_identity_resolver import (
        load_alias_map,
        load_foundry_alias_map,
        resolve_foundry_speaker,
    )
    from app.routes import session as _session_mod

    alias_map = await load_alias_map(obsidian)
    foundry_alias_map = await load_foundry_alias_map(obsidian)
    npc_roster = _session_mod.npc_roster_cache or {}

    def _identity_resolver(speaker_token: str):
        # Plan 37-14 fix: foundry_memory_projection calls this with a string
        # speaker token (already extracted by _speaker(record)), not the raw
        # record dict. Accept the string directly; legacy dict-call remains
        # tolerated as a defensive fallback so older callers don't blow up.
        if isinstance(speaker_token, dict):  # legacy shape — extract and warn
            speaker = speaker_token.get("speaker")
            actor = ""
            if isinstance(speaker, dict):
                actor = str(speaker.get("alias") or "")
        else:
            actor = str(speaker_token or "")
        return resolve_foundry_speaker(
            actor=actor,
            alias_map=foundry_alias_map,
            npc_roster=npc_roster,
            pc_character_names=alias_map,
        )

    async def _npc_matcher(alias: str):
        return await match_npc_speaker(
            alias, obsidian_client=obsidian, npc_roster=npc_roster
        )

    try:
        result = await import_nedb_chatlogs_from_inbox(
            inbox_dir=req.inbox_dir,
            dry_run=req.dry_run,
            limit=req.limit,
            obsidian_client=obsidian,
            project_player_maps=req.project_player_maps,
            project_npc_history=req.project_npc_history,
            identity_resolver=_identity_resolver,
            npc_matcher=_npc_matcher,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.exception("foundry messages import failed")
        raise HTTPException(status_code=500, detail=f"foundry messages import failed: {exc}")

    return JSONResponse(result)


@router.post("/search", response_model=FoundrySearchResponse)
async def foundry_search(
    req: FoundrySearchRequest,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    """Search imported Foundry chat notes under mnemosyne/pf2e/sessions/foundry-chat/."""
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if obsidian is None:
        raise HTTPException(status_code=503, detail={"error": "obsidian client not initialised"})

    try:
        result = await search_foundry_chat(
            obsidian,
            query=req.query,
            date_from=req.date_from,
            date_to=req.date_to,
            limit=req.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return JSONResponse(FoundrySearchResponse(**result).model_dump())


@router.post("/summarize", response_model=FoundrySummarizeResponse)
async def foundry_summarize(
    req: FoundrySummarizeRequest,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    """Summarize imported Foundry chat notes by query and/or date range."""
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if obsidian is None:
        raise HTTPException(status_code=503, detail={"error": "obsidian client not initialised"})

    try:
        result = await summarize_foundry_chat(
            obsidian,
            query=req.query,
            date_from=req.date_from,
            date_to=req.date_to,
            limit=req.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return JSONResponse(FoundrySummarizeResponse(**result).model_dump())


@router.post("/stats")
async def foundry_stats(
    req: FoundryStatsRequest,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    """Return deterministic Foundry campaign/player stats and optional Bard's Tally."""
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if obsidian is None:
        raise HTTPException(status_code=503, detail={"error": "obsidian client not initialised"})

    try:
        engine = CampaignStats(vault=obsidian)
        result = await engine.query(
            player=req.player,
            narrative=req.narrative,
            ruleset_id=req.ruleset_id,
        )
    except (UnknownRulesetError, CapabilityUnsupportedError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return JSONResponse(result)


@router.post("/stats/rebuild")
async def foundry_stats_rebuild(
    req: FoundryStatsRebuildRequest,
    x_sentinel_key: str = Header(default=""),
) -> JSONResponse:
    """Rebuild the Foundry stats ledger from an inbox without rewriting chat notes."""
    api_key = os.environ.get("SENTINEL_API_KEY") or _SENTINEL_API_KEY or settings.sentinel_api_key
    if x_sentinel_key != api_key:
        raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    if obsidian is None:
        raise HTTPException(status_code=503, detail={"error": "obsidian client not initialised"})

    from app.player_identity_resolver import load_foundry_alias_map  # noqa: PLC0415

    alias_map = await load_foundry_alias_map(obsidian)
    try:
        engine = CampaignStats(vault=obsidian)
        result = await engine.rebuild(
            req.inbox_dir,
            ruleset_id=req.ruleset_id,
            alias_map=alias_map,
            include_imported=req.include_imported,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (UnknownRulesetError, CapabilityUnsupportedError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return JSONResponse(result)


def _handle_chat(event: FoundryChatEvent) -> JSONResponse:
    """Process a forwarded chat event (D-06). No Discord notify in Phase 35 MVP."""
    logger.info(
        "foundry_event: chat actor=%s content_len=%d",
        event.actor_name,
        len(event.content),
    )
    return JSONResponse({"status": "ok", "event_type": "chat"})
