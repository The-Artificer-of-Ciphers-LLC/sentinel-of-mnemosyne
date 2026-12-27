"""Channel binding and persona discovery HTTP routes."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.routes.note import _is_admin_route
from app.services.channel_binding import (
    ChannelAddress,
    ChannelBinding,
    InvalidDomainError,
    MethodologyConflictError,
    OwnerPrivilegeError,
    PersonalityDimensions,
)
from app.state import get_route_context

router = APIRouter()


class DimensionsPayload(BaseModel):
    warmth: str = "medium"
    opinionatedness: str = "balanced"
    formality: str = "conversational"
    emotional_awareness: str = "medium"


class BindChannelRequest(BaseModel):
    source: str
    channel_id: str
    workspace_id: str | None = None
    thread_id: str | None = None
    domain_id: str
    persona_id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    display_name: str | None = None
    avatar_url: str | None = None
    access_mode: str = "channel_members"
    dimensions: DimensionsPayload | None = None
    custom_prose: str | None = None
    actor_id: str | None = None
    user_id: str | None = None


class UnbindChannelRequest(BaseModel):
    source: str
    channel_id: str
    workspace_id: str | None = None
    thread_id: str | None = None
    actor_id: str | None = None
    user_id: str | None = None


def _binding_to_json(binding: ChannelBinding) -> dict:
    return {
        "source": binding.address.source,
        "channel_id": binding.address.channel_id,
        "workspace_id": binding.address.workspace_id,
        "thread_id": binding.address.thread_id,
        "domain_id": binding.domain_id,
        "persona_id": binding.persona_id,
        "display_name": binding.display_name,
        "avatar_url": binding.avatar_url,
        "access_mode": binding.access_mode,
        "is_bound": binding.is_bound,
        "owner_only": binding.owner_only,
        "dimensions": {
            "warmth": binding.dimensions.warmth,
            "opinionatedness": binding.dimensions.opinionatedness,
            "formality": binding.dimensions.formality,
            "emotional_awareness": binding.dimensions.emotional_awareness,
        },
    }


def _require_gateway(request: Request):
    ctx = get_route_context(request)
    gateway = getattr(ctx, "channel_gateway", None)
    if gateway is None:
        raise HTTPException(status_code=500, detail="channel gateway not configured")
    return gateway


@router.get("/channels/resolve")
async def resolve_channel(
    request: Request,
    source: str = Query(...),
    channel_id: str = Query(...),
    workspace_id: str | None = Query(default=None),
    thread_id: str | None = Query(default=None),
    user_id: str = Query(default=""),
) -> dict:
    gateway = _require_gateway(request)
    address = ChannelAddress(
        source=source,
        channel_id=channel_id,
        workspace_id=workspace_id,
        thread_id=thread_id,
    )
    is_owner = _is_admin_route(user_id) if user_id else False
    binding = gateway.resolve_binding(address, actor_id=user_id, is_owner=is_owner)
    return _binding_to_json(binding)


@router.get("/channels")
async def list_channels(
    request: Request,
    workspace_id: str | None = Query(default=None),
    domain_id: str | None = Query(default=None),
) -> dict:
    gateway = _require_gateway(request)
    bindings = gateway.list_bindings(workspace_id=workspace_id, domain_id=domain_id)
    return {"bindings": [_binding_to_json(b) for b in bindings]}


@router.post("/channels/bind")
async def bind_channel(req: BindChannelRequest, request: Request) -> dict:
    actor = req.actor_id if req.actor_id is not None else (req.user_id or "")
    if not _is_admin_route(actor):
        raise HTTPException(status_code=403, detail="admin only")

    gateway = _require_gateway(request)
    dims = (
        PersonalityDimensions(
            warmth=req.dimensions.warmth,
            opinionatedness=req.dimensions.opinionatedness,
            formality=req.dimensions.formality,
            emotional_awareness=req.dimensions.emotional_awareness,
        )
        if req.dimensions is not None
        else None
    )
    binding = ChannelBinding(
        address=ChannelAddress(
            source=req.source,
            channel_id=req.channel_id,
            workspace_id=req.workspace_id,
            thread_id=req.thread_id,
        ),
        domain_id=req.domain_id,
        persona_id=req.persona_id,
        display_name=(req.display_name or "").strip(),
        avatar_url=req.avatar_url,
        access_mode=req.access_mode,
        dimensions=dims or PersonalityDimensions(),
        custom_prose=req.custom_prose,
    )
    try:
        saved = gateway.bind_channel(binding, is_admin=True, dimensions_override=dims)
    except OwnerPrivilegeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidDomainError, MethodologyConflictError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _binding_to_json(saved)


@router.post("/channels/unbind")
async def unbind_channel(req: UnbindChannelRequest, request: Request) -> dict:
    actor = req.actor_id if req.actor_id is not None else (req.user_id or "")
    if not _is_admin_route(actor):
        raise HTTPException(status_code=403, detail="admin only")

    gateway = _require_gateway(request)
    address = ChannelAddress(
        source=req.source,
        channel_id=req.channel_id,
        workspace_id=req.workspace_id,
        thread_id=req.thread_id,
    )
    try:
        unbound = gateway.unbind_channel(address, is_admin=True)
    except OwnerPrivilegeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"unbound": unbound}


@router.get("/personas")
async def list_personas(
    request: Request,
    domain_id: str | None = Query(default=None),
) -> dict:
    gateway = _require_gateway(request)
    try:
        personas = gateway.list_personas(domain_id=domain_id)
    except InvalidDomainError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "personas": [
            {
                "persona_id": p.persona_id,
                "domain_id": p.domain_id,
                "display_name": p.display_name,
                "avatar_url": p.avatar_url,
                "dimensions": {
                    "warmth": p.dimensions.warmth,
                    "opinionatedness": p.dimensions.opinionatedness,
                    "formality": p.dimensions.formality,
                    "emotional_awareness": p.dimensions.emotional_awareness,
                },
                "custom_prose": p.custom_prose,
            }
            for p in personas
        ]
    }
