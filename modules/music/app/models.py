"""Pydantic request and response models for the music module."""
from __future__ import annotations

from datetime import date as dt_date, datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.slugs import slugify


def _validate_iso_date(value: Optional[str]) -> str:
    """Validate an optional ISO YYYY-MM-DD date string, defaulting to today UTC."""
    if value is None:
        return datetime.now(timezone.utc).date().isoformat()
    stripped = value.strip()
    try:
        parsed = dt_date.fromisoformat(stripped)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date (expected YYYY-MM-DD): {value!r}") from exc
    if len(stripped) != 10:
        raise ValueError(f"Invalid ISO date (expected YYYY-MM-DD): {value!r}")
    return parsed.isoformat()


def _require_non_empty_slug(value: str, field_name: str) -> str:
    """Ensure a string is non-empty and yields a non-empty slug."""
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty")
    slugify(stripped)
    return stripped


class PieceEntry(BaseModel):
    """A piece practiced during a practice session."""

    name: str
    bpm: Optional[int] = Field(default=None, gt=0)
    target_bpm: Optional[int] = Field(default=None, gt=0)
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        return _require_non_empty_slug(v, "piece name")


class PracticeLogRequest(BaseModel):
    """Request payload for POST /practice/log."""

    date: Optional[str] = None
    instrument: str
    duration_minutes: int = Field(..., gt=0)
    pieces: list[PieceEntry] = Field(default_factory=list)
    focus_area: Optional[str] = None
    mood: Optional[str] = None
    energy: Optional[int] = Field(default=None, ge=1, le=5)
    pre_goal: Optional[str] = None
    post_reflection: Optional[str] = None
    audio_ref: Optional[str] = None
    routine_slug: Optional[str] = None
    daw_project: Optional[str] = None
    daw_type: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("date", mode="before")
    @classmethod
    def _validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)

    @field_validator("instrument")
    @classmethod
    def _validate_instrument(cls, v: str) -> str:
        return _require_non_empty_slug(v, "instrument")

    def resolved_date(self) -> str:
        return self.date if self.date is not None else _validate_iso_date(None)


class PracticeLogResponse(BaseModel):
    """Response payload for POST /practice/log."""

    path: str
    date: str
    instrument: str
    duration_minutes: int
    piece_slugs: list[str]
    routine_slug: Optional[str] = None


class LessonLogRequest(BaseModel):
    """Request payload for POST /lesson/log."""

    date: Optional[str] = None
    instructor: str = "Self"
    instrument: Optional[str] = None
    topics: list[str] = Field(..., min_length=1)
    assignments: list[str] = Field(default_factory=list)
    pieces: list[str] = Field(default_factory=list)
    notes: Optional[str] = None

    @field_validator("date", mode="before")
    @classmethod
    def _validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_iso_date(v)

    @field_validator("instructor")
    @classmethod
    def _validate_instructor(cls, v: str) -> str:
        stripped = v.strip()
        return stripped or "Self"

    @field_validator("topics")
    @classmethod
    def _validate_topics(cls, v: list[str]) -> list[str]:
        cleaned = [item.strip() for item in v if item.strip()]
        if not cleaned:
            raise ValueError("topics must contain at least one non-empty topic")
        return cleaned

    @field_validator("pieces")
    @classmethod
    def _validate_pieces(cls, v: list[str]) -> list[str]:
        return [_require_non_empty_slug(p, "piece") for p in v]

    def resolved_date(self) -> str:
        return self.date if self.date is not None else _validate_iso_date(None)


class LessonLogResponse(BaseModel):
    """Response payload for POST /lesson/log."""

    path: str
    date: str
    instructor: str
    topics: list[str]
    piece_slugs: list[str]


class IdeaCaptureRequest(BaseModel):
    """Request payload for POST /idea/capture."""

    title: str
    key: Optional[str] = None
    bpm: Optional[int] = Field(default=None, gt=0)
    time_signature: str = "4/4"
    chords: list[str] = Field(default_factory=list)
    melody: Optional[str] = None
    instrument: Optional[str] = None
    linked_pieces: list[str] = Field(default_factory=list)
    linked_sessions: list[str] = Field(default_factory=list)
    daw_project: Optional[str] = None
    daw_type: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, v: str) -> str:
        return _require_non_empty_slug(v, "title")


class IdeaCaptureResponse(BaseModel):
    """Response payload for POST /idea/capture."""

    path: str
    slug: str
    title: str
    wikilinks: list[str]
