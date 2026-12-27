"""Practice routine builder routes (POST /routine/build, GET /routine/list, POST /routine/feedback)."""
from __future__ import annotations

from typing import Any, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.models import _require_non_empty_slug
from app.routine_builder import (
    ROUTINES_DIR,
    append_feedback_to_note,
    generate_multi_week_plan,
    generate_routine,
    list_saved_routines,
)
from app.routine_models import (
    GeneratedRoutine,
    HistorySummaryInput,
    InstrumentType,
    MultiWeekPlan,
    MultiWeekPlanRequest,
    ProductionTrack,
    RoutineRequest,
    SkillCategory,
    SkillLevel,
    normalize_instrument,
)
from app.routes import get_obsidian_client, write_vault_note
from app.slugs import slugify

router = APIRouter()


class RoutineBuildHttpRequest(BaseModel):
    """HTTP request payload for POST /routine/build."""

    instrument: InstrumentType
    duration_minutes: int = Field(default=45, ge=10, le=240)
    skill_level: SkillLevel = SkillLevel.INTERMEDIATE
    focus_areas: list[SkillCategory] = Field(default_factory=list)
    focus_categories: list[SkillCategory] = Field(default_factory=list)
    piece_slugs: list[str] = Field(default_factory=list)
    target_pieces: list[str] = Field(default_factory=list)
    production_track: Optional[ProductionTrack] = None
    goal: Optional[str] = None
    history: Optional[HistorySummaryInput] = None
    save: bool = True

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)

    @field_validator("focus_areas", "focus_categories", mode="before")
    @classmethod
    def _normalize_focus_categories(cls, v: Any) -> Any:
        if not isinstance(v, list):
            return v
        normalized = []
        for item in v:
            if isinstance(item, str):
                normalized.append(item.strip().lower().replace("-", "_").replace(" ", "_"))
            else:
                normalized.append(item)
        return normalized

    def to_routine_request(self) -> RoutineRequest:
        """Convert HTTP payload into canonical ``RoutineRequest``."""
        merged_focus = self.focus_areas or self.focus_categories
        merged_pieces = self.piece_slugs or self.target_pieces
        return RoutineRequest(
            instrument=self.instrument,
            duration_minutes=self.duration_minutes,
            skill_level=self.skill_level,
            focus_categories=merged_focus,
            target_pieces=merged_pieces,
            production_track=self.production_track,
            goal=self.goal,
            history=self.history,
        )


class RoutineBuildResponse(BaseModel):
    """Response payload for POST /routine/build."""

    routine: GeneratedRoutine
    saved_path: Optional[str] = None


class RoutineListResponse(BaseModel):
    """Response payload for GET /routine/list."""

    routines: list[dict[str, Any]]


class RoutineFeedbackRequest(BaseModel):
    """Request payload for POST /routine/feedback."""

    routine_slug: str
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: str = ""
    completed: bool = True

    @field_validator("routine_slug")
    @classmethod
    def _validate_routine_slug(cls, v: str) -> str:
        _require_non_empty_slug(v, "routine_slug")
        return slugify(v)


class RoutineFeedbackResponse(BaseModel):
    """Response payload for POST /routine/feedback."""

    routine_slug: str
    path: str
    recorded: bool = True


@router.post("/routine/build", response_model=RoutineBuildResponse)
async def build_routine_endpoint(
    payload: RoutineBuildHttpRequest,
    request: Request,
) -> RoutineBuildResponse:
    """Generate a history-aware practice routine and optionally save it to the vault."""
    client = get_obsidian_client(request)
    routine_req = payload.to_routine_request()
    try:
        routine, saved_path = await generate_routine(
            routine_req,
            client,
            save=payload.save,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to persist routine note: {exc}",
        ) from exc
    return RoutineBuildResponse(routine=routine, saved_path=saved_path)


class RoutinePlanHttpRequest(BaseModel):
    """HTTP request payload for POST /routine/plan."""

    instrument: InstrumentType
    weeks: int = Field(default=4, ge=2, le=12)
    sessions_per_week: int = Field(default=4, ge=1, le=7)
    session_duration_minutes: int = Field(default=45, ge=10, le=240)
    skill_level: SkillLevel = SkillLevel.INTERMEDIATE
    goal: Optional[str] = None
    history: Optional[HistorySummaryInput] = None
    save: bool = True

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)

    def to_plan_request(self) -> MultiWeekPlanRequest:
        """Convert HTTP payload into canonical ``MultiWeekPlanRequest``."""
        return MultiWeekPlanRequest(
            instrument=self.instrument,
            weeks=self.weeks,
            sessions_per_week=self.sessions_per_week,
            session_duration_minutes=self.session_duration_minutes,
            skill_level=self.skill_level,
            goal=self.goal,
            history=self.history,
        )


class RoutinePlanResponse(BaseModel):
    """Response payload for POST /routine/plan."""

    plan: MultiWeekPlan
    saved_path: Optional[str] = None


@router.post("/routine/plan", response_model=RoutinePlanResponse)
async def plan_routine_endpoint(
    payload: RoutinePlanHttpRequest,
    request: Request,
) -> RoutinePlanResponse:
    """Generate a multi-week progressive practice plan and optionally save it."""
    client = get_obsidian_client(request)
    plan_req = payload.to_plan_request()
    try:
        plan, saved_path = await generate_multi_week_plan(
            plan_req,
            client,
            save=payload.save,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to persist multi-week plan note: {exc}",
        ) from exc
    return RoutinePlanResponse(plan=plan, saved_path=saved_path)


@router.get("/routine/list", response_model=RoutineListResponse)
async def list_routines_endpoint(request: Request) -> RoutineListResponse:
    """List saved practice routine notes under ``music/routines/``."""
    client = get_obsidian_client(request)
    routines = await list_saved_routines(client)
    return RoutineListResponse(routines=routines)


@router.post("/routine/feedback", response_model=RoutineFeedbackResponse)
async def record_routine_feedback(
    payload: RoutineFeedbackRequest,
    request: Request,
) -> RoutineFeedbackResponse:
    """Append feedback and optional rating to an existing saved routine note."""
    client = get_obsidian_client(request)
    path = f"{ROUTINES_DIR}/{payload.routine_slug}.md"
    existing = await client.get_note(path)
    if existing is None:
        raise HTTPException(
            status_code=404,
            detail=f"Routine {payload.routine_slug!r} not found at {path}",
        )
    updated = append_feedback_to_note(
        existing,
        rating=payload.rating,
        notes=payload.notes,
        completed=payload.completed,
    )
    await write_vault_note(client, path, updated)
    return RoutineFeedbackResponse(
        routine_slug=payload.routine_slug,
        path=path,
        recorded=True,
    )
