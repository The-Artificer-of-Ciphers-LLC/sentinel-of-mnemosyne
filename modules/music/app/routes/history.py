"""Practice history and streak routes (HIST-01..04)."""
from __future__ import annotations

from datetime import date as dt_date, datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, field_validator, model_validator

from app.history import (
    compute_piece_history,
    compute_summary_history,
    compute_window_history,
    load_practice_sessions,
)
from app.models import _require_non_empty_slug, _validate_iso_date
from app.routes import get_obsidian_client

router = APIRouter()


class PieceHistoryRequest(BaseModel):
    """Request payload for POST /history/piece."""

    piece: str

    @field_validator("piece")
    @classmethod
    def _validate_piece(cls, v: str) -> str:
        return _require_non_empty_slug(v, "piece")


class BpmProgressionPoint(BaseModel):
    """A single date's BPM measurement for a piece."""

    date: str
    bpm: Optional[int] = None
    target_bpm: Optional[int] = None


class PieceHistoryResponse(BaseModel):
    """Response payload for POST /history/piece."""

    piece_slug: str
    total_minutes: int
    session_count: int
    last_practiced: Optional[str] = None
    bpm_progression: list[BpmProgressionPoint]


class WindowHistoryRequest(BaseModel):
    """Request payload for POST /history/window."""

    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days: int = Field(default=7, ge=1)

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def _validate_optional_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)

    @model_validator(mode="after")
    def _validate_range(self) -> WindowHistoryRequest:
        start, end = self.resolve_dates()
        if start > end:
            raise ValueError(
                f"start_date ({start.isoformat()}) must not be after end_date ({end.isoformat()})"
            )
        return self

    def resolve_dates(self) -> tuple[dt_date, dt_date]:
        """Resolve inclusive ``(start_date, end_date)`` bounds."""
        end = (
            dt_date.fromisoformat(self.end_date)
            if self.end_date is not None
            else datetime.now(timezone.utc).date()
        )
        start = (
            dt_date.fromisoformat(self.start_date)
            if self.start_date is not None
            else end - timedelta(days=self.days - 1)
        )
        return start, end


class WindowHistoryResponse(BaseModel):
    """Response payload for POST /history/window."""

    start_date: str
    end_date: str
    total_minutes: int
    session_count: int
    minutes_by_instrument: dict[str, int]
    minutes_by_piece: dict[str, int]
    sessions: list[dict[str, Any]]


class SummaryHistoryResponse(BaseModel):
    """Response payload for GET /history/summary."""

    current_streak_days: int
    longest_streak_days: int
    total_minutes: int
    total_sessions: int
    minutes_by_instrument: dict[str, int]
    minutes_by_focus: dict[str, int]


@router.post("/history/piece", response_model=PieceHistoryResponse)
async def get_piece_history(
    payload: PieceHistoryRequest,
    request: Request,
) -> PieceHistoryResponse:
    """Return cumulative practice stats and BPM progression for a piece."""
    client = get_obsidian_client(request)
    sessions = await load_practice_sessions(client)
    return PieceHistoryResponse(**compute_piece_history(sessions, payload.piece))


@router.post("/history/window", response_model=WindowHistoryResponse)
async def get_window_history(
    payload: WindowHistoryRequest,
    request: Request,
) -> WindowHistoryResponse:
    """Return practice stats and sessions within a date window."""
    client = get_obsidian_client(request)
    sessions = await load_practice_sessions(client)
    start_date, end_date = payload.resolve_dates()
    return WindowHistoryResponse(
        **compute_window_history(sessions, start_date, end_date)
    )


@router.get("/history/summary", response_model=SummaryHistoryResponse)
async def get_summary_history(request: Request) -> SummaryHistoryResponse:
    """Return overall practice totals, streaks, and breakdowns."""
    client = get_obsidian_client(request)
    sessions = await load_practice_sessions(client)
    return SummaryHistoryResponse(**compute_summary_history(sessions))
