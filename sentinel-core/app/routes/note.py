"""Routes for the 2nd-brain note-import + inbox flow (260427-vl1).

Endpoints:
  POST /note/classify           — classify content; file directly or inbox or drop
  GET  /inbox                   — list pending entries with discord-rendered string
  POST /inbox/classify          — file an existing inbox entry under a topic
  POST /inbox/discard           — drop an entry from inbox without filing
  POST /vault/sweep/start       — admin-gated; spawns a sweep task and returns sweep_id
  GET  /vault/sweep/status      — current sweep progress (idle/running/complete)

All Obsidian I/O goes through ``request.app.state.route_ctx`` — a single
dataclass that bundles every dependency (Q4(b) consolidation).
"""
from __future__ import annotations

import logging
import os
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.errors import EntryNotFound, InboxChangedConflict
from app.services.inbox import INBOX_PATH, parse_inbox, render_for_discord
from app.services.note_classifier import classify_note  # noqa: F401 — re-exported for test patching
from app.services.note_intake import NoteIntake
from app.state import get_route_context

logger = logging.getLogger(__name__)
router = APIRouter()


# --- Request / response models ---


class ClassifyRequest(BaseModel):
    content: str
    topic: str | None = None


class ClassifyResponse(BaseModel):
    action: str  # filed | inboxed | dropped
    path: str | None = None
    topic: str | None = None
    confidence: float | None = None
    reason: str | None = None
    entry_n: int | None = None


class InboxClassifyRequest(BaseModel):
    entry_n: int
    topic: str


class InboxDiscardRequest(BaseModel):
    entry_n: int


# --- Helpers ---


# --- Routes ---


@router.post("/note/classify", response_model=ClassifyResponse)
async def classify_and_file(req: ClassifyRequest, request: Request) -> ClassifyResponse:
    ctx = get_route_context(request)
    intake = NoteIntake(ctx.vault, ctx.classify)
    result = await intake.classify_and_apply(req.content, req.topic)
    return ClassifyResponse(**result)


@router.get("/inbox")
async def get_inbox(request: Request):
    ctx = get_route_context(request)
    vault = ctx.vault
    body = await vault.read_note(INBOX_PATH)
    entries = parse_inbox(body)
    rendered = render_for_discord(entries)
    return {
        "entries": [e.model_dump() for e in entries],
        "rendered": rendered,
    }


@router.post("/inbox/classify")
async def inbox_classify(req: InboxClassifyRequest, request: Request):
    ctx = get_route_context(request)
    intake = NoteIntake(ctx.vault, ctx.classify)
    try:
        return await intake.inbox_classify(req.entry_n, req.topic)
    except EntryNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InboxChangedConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/inbox/discard")
async def inbox_discard(req: InboxDiscardRequest, request: Request):
    ctx = get_route_context(request)
    intake = NoteIntake(ctx.vault, ctx.classify)
    try:
        return await intake.inbox_discard(req.entry_n)
    except EntryNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InboxChangedConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


# --- 260427-vl1 Task 7: vault sweeper routes ---


from app.services.model_selector import (
    probe_classifier_model_ready,
    probe_embedding_model_loaded,
)
from app.services.note_sweep_runner import start_sweep
from app.services.vault_sweeper import get_status, reset_status_for_tests  # noqa: F401


class SweepStartRequest(BaseModel):
    user_id: str
    force_reclassify: bool = False
    dry_run: bool = False  # preview moves without modifying the vault
    source_folder: str = ""  # restrict sweep to a specific vault folder; "" = whole vault


def _is_admin_route(user_id: str) -> bool:
    """Defense-in-depth admin gate at the route layer (Task 8 also gates at bot)."""
    raw = os.environ.get("SENTINEL_ADMIN_USER_IDS", "")
    if raw.strip() == "*":
        return True
    allowed = {u.strip() for u in raw.split(",") if u.strip()}
    return bool(allowed) and user_id in allowed


@router.post("/vault/sweep/start")
async def vault_sweep_start(req: SweepStartRequest, request: Request):
    if not _is_admin_route(req.user_id):
        raise HTTPException(status_code=403, detail="admin only")

    ctx = get_route_context(request)
    vault = ctx.vault
    classifier = ctx.classify
    embedder = ctx.embedder

    # Build the fail-closed runtime safety probe for the live (non-dry-run) path.
    # The probe is a closure that returns True ONLY when BOTH:
    #   (i)  probe_embedding_model_loaded reports the embedding model is loaded, AND
    #   (ii) probe_classifier_model_ready reports that the model the structured
    #        path would use genuinely CARRIES the tool_use capability that
    #        classify_note needs (ADR-0007: read off the backend, not scored).
    # Resolvable is not ready: a model can be selectable — the sole candidate, or an
    # explicit operator pin — while being incapable, and a degraded classifier must
    # never drive vault mutations (round-2 item B, T-40-24). A resolution that RAISES
    # is absorbed by the probe and answered not-ready, never surfaced here as a 500.
    # This closure is passed into start_sweep and forwarded to run_sweep where
    # it is re-evaluated IMMEDIATELY BEFORE EACH destructive move — not once per run.
    #
    # The admin endpoint CANNOT bypass the guard:
    # - run_sweep evaluates the injected probe at runtime before each move.
    # - The probe fails closed on a degraded classifier.
    # - An absent probe is itself treated as unsafe (run_sweep fails closed without one).
    if not req.dry_run:
        async def _safe_to_mutate_probe() -> bool:
            if ctx.http_client is None or ctx.settings is None:
                return False
            embedding_ready = await probe_embedding_model_loaded(
                ctx.http_client,
                ctx.settings.embedding_base_url,
                ctx.settings.embedding_model,
                api_key=getattr(ctx.settings, "embedding_api_key", ""),
            )
            if not embedding_ready:
                return False
            provider = getattr(ctx.settings, "ai_provider", "lmstudio")
            if provider == "mlx-serve":
                base_url = ctx.settings.mlx_serve_base_url
                probe_model = getattr(ctx.settings, "mlx_serve_model", ctx.settings.model_name)
                probe_api_key = getattr(ctx.settings, "mlx_serve_api_key", "")
            elif provider == "llamacpp":
                base_url = ctx.settings.llamacpp_base_url
                probe_model = getattr(ctx.settings, "llamacpp_model", ctx.settings.model_name)
                probe_api_key = getattr(ctx.settings, "llamacpp_api_key", "")
            else:
                base_url = ctx.settings.lmstudio_base_url
                probe_model = ctx.settings.model_name
                probe_api_key = getattr(ctx.settings, "lmstudio_api_key", "")
            classifier_ready = await probe_classifier_model_ready(
                ctx.http_client,
                base_url,
                model_name=probe_model,
                model_preferred=ctx.settings.model_preferred,
                provider=provider,
                api_key=probe_api_key,
            )
            return classifier_ready

        safe_to_mutate = _safe_to_mutate_probe
    else:
        # Dry-run: no probe needed (preview performs no vault mutations regardless)
        safe_to_mutate = None

    return await start_sweep(
        vault=vault,
        classifier=classifier,
        embedder=embedder,
        force_reclassify=req.force_reclassify,
        dry_run=req.dry_run,
        source_folder=req.source_folder,
        safe_to_mutate=safe_to_mutate,
    )


@router.get("/vault/sweep/status")
async def vault_sweep_status():
    return get_status()
