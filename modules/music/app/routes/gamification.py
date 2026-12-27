"""Gamification badge, report, and goal CRUD routes (GAME-01..02)."""
from __future__ import annotations

from typing import Any, Literal, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.gamification.badges import (
    GamificationReport,
    PracticeGoal,
    PracticeStats,
    build_gamification_report,
    compute_practice_stats,
    evaluate_goal,
    evaluate_goals,
)
from app.gamification.goals_store import (
    load_goals,
    save_goal,
    update_goal,
)
from app.history import load_practice_sessions
from app.models import _validate_iso_date
from app.routine_builder import list_saved_routines
from app.routes import get_obsidian_client
from app.slugs import slugify

router = APIRouter()

SUPPORTED_GOAL_METRICS: frozenset[str] = frozenset(
    {
        "total_hours",
        "total_minutes",
        "streak_days",
        "longest_streak_days",
        "total_sessions",
        "instrument_count",
        "piece_hours",
        "piece_minutes",
        "instrument_hours",
        "instrument_minutes",
        "completed_routines",
    }
)


class GoalCreateRequest(BaseModel):
    """Request payload for POST /gamification/goals."""

    title: str
    metric: str
    target_value: float = Field(..., gt=0)
    goal_id: Optional[str] = None
    piece_slug: Optional[str] = None
    instrument: Optional[str] = None
    deadline: Optional[str] = None
    status: Literal["active", "completed", "paused", "archived"] = "active"

    @field_validator("title")
    @classmethod
    def _validate_title(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("title must not be empty")
        slugify(stripped)
        return stripped

    @field_validator("metric")
    @classmethod
    def _validate_metric(cls, v: str) -> str:
        cleaned = v.strip()
        if cleaned not in SUPPORTED_GOAL_METRICS:
            raise ValueError(
                f"Unsupported goal metric {cleaned!r}; expected one of {sorted(SUPPORTED_GOAL_METRICS)}"
            )
        return cleaned

    @field_validator("deadline", mode="before")
    @classmethod
    def _validate_deadline(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)


class GoalUpdateRequest(BaseModel):
    """Request payload for POST /gamification/goals/update."""

    goal_id: str
    title: Optional[str] = None
    target_value: Optional[float] = Field(default=None, gt=0)
    status: Optional[Literal["active", "completed", "paused", "archived"]] = None
    deadline: Optional[str] = None
    piece_slug: Optional[str] = None
    instrument: Optional[str] = None

    @field_validator("goal_id")
    @classmethod
    def _validate_goal_id(cls, v: str) -> str:
        return slugify(v)

    @field_validator("deadline", mode="before")
    @classmethod
    def _validate_deadline(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)


async def _load_stats_and_goals(
    request: Request,
) -> tuple[Any, PracticeStats, list[PracticeGoal]]:
    client = get_obsidian_client(request)
    sessions = await load_practice_sessions(client)
    routines = await list_saved_routines(client)
    completed_routines_count = sum(1 for r in routines if r.get("completed"))
    goals = await load_goals(client)
    stats = compute_practice_stats(
        sessions,
        completed_routines_count=completed_routines_count,
    )
    return client, stats, goals


async def _build_report_for_request(request: Request) -> GamificationReport:
    client = get_obsidian_client(request)
    sessions = await load_practice_sessions(client)
    routines = await list_saved_routines(client)
    completed_routines_count = sum(1 for r in routines if r.get("completed"))
    goals = await load_goals(client)
    return build_gamification_report(
        sessions,
        goals=goals,
        completed_routines_count=completed_routines_count,
    )


@router.get("/gamification/report")
async def get_gamification_report(request: Request) -> dict[str, Any]:
    """Return full practice stats, earned/in-progress badges, and goal progress."""
    report = await _build_report_for_request(request)
    return report.to_dict()


@router.get("/gamification/badges")
async def get_gamification_badges(request: Request) -> dict[str, Any]:
    """Return earned and in-progress badges evaluated against vault history."""
    report = await _build_report_for_request(request)
    return {
        "earned_badges": [b.to_dict() for b in report.earned_badges],
        "in_progress_badges": [b.to_dict() for b in report.in_progress_badges],
        "total_badges": len(report.all_badges),
        "earned_count": len(report.earned_badges),
    }


@router.get("/gamification/goals")
async def list_gamification_goals(request: Request) -> dict[str, Any]:
    """List all persisted goals with live progress against practice history."""
    _, stats, goals = await _load_stats_and_goals(request)
    evaluated = evaluate_goals(goals, stats)
    return {"goals": [g.to_dict() for g in evaluated]}


@router.post("/gamification/goals")
async def create_gamification_goal(
    payload: GoalCreateRequest,
    request: Request,
) -> dict[str, Any]:
    """Create or overwrite a practice goal note under ``music/goals/``."""
    client, stats, _ = await _load_stats_and_goals(request)
    resolved_goal_id = slugify(payload.goal_id or payload.title)
    resolved_piece_slug = (
        slugify(payload.piece_slug)
        if payload.piece_slug and payload.piece_slug.strip()
        else None
    )
    goal = PracticeGoal(
        goal_id=resolved_goal_id,
        title=payload.title,
        metric=payload.metric,
        target_value=payload.target_value,
        piece_slug=resolved_piece_slug,
        instrument=payload.instrument.strip() if payload.instrument and payload.instrument.strip() else None,
        deadline=payload.deadline,
        status=payload.status,
    )
    try:
        path = await save_goal(client, goal)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to persist goal {resolved_goal_id}: {exc}",
        ) from exc

    return {
        "path": path,
        "goal": evaluate_goal(goal, stats).to_dict(),
    }


@router.post("/gamification/goals/update")
async def update_gamification_goal(
    payload: GoalUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    """Update an existing practice goal note under ``music/goals/``."""
    client, stats, _ = await _load_stats_and_goals(request)
    resolved_piece_slug = (
        slugify(payload.piece_slug)
        if payload.piece_slug is not None and payload.piece_slug.strip()
        else None
    )
    try:
        result = await update_goal(
            client,
            payload.goal_id,
            title=payload.title,
            target_value=payload.target_value,
            status=payload.status,
            deadline=payload.deadline,
            piece_slug=resolved_piece_slug,
            instrument=payload.instrument,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to update goal {payload.goal_id}: {exc}",
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Goal {payload.goal_id!r} not found",
        )
    updated_goal, path = result
    return {
        "path": path,
        "goal": evaluate_goal(updated_goal, stats).to_dict(),
    }
