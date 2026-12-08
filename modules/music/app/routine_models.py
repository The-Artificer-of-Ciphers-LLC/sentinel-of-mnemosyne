"""Pydantic models for Phase 52 practice-routine generation and validation (RTN-01..07)."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.slugs import slugify

DEFAULT_SAFETY_DISCLAIMER = (
    "This routine covers structural practice planning only (time allocation, "
    "skill rotation, and tempo targets). It is not physical technique "
    "instruction or medical/ergonomic advice—consult a qualified teacher or "
    "clinician for posture, tension, or pain concerns."
)


class InstrumentType(str, Enum):
    """Supported instruments and production domains (RTN-01)."""

    ELECTRIC_GUITAR = "electric-guitar"
    ELECTRIC_BASS = "electric-bass"
    SYNTHESIZER = "synthesizer"
    PIANO = "piano"
    SAMPLER = "sampler"
    PRODUCTION = "production"


_INSTRUMENT_ALIASES: dict[str, InstrumentType] = {
    "electric-guitar": InstrumentType.ELECTRIC_GUITAR,
    "guitar": InstrumentType.ELECTRIC_GUITAR,
    "electric guitar": InstrumentType.ELECTRIC_GUITAR,
    "electric-bass": InstrumentType.ELECTRIC_BASS,
    "bass": InstrumentType.ELECTRIC_BASS,
    "electric bass": InstrumentType.ELECTRIC_BASS,
    "synthesizer": InstrumentType.SYNTHESIZER,
    "synth": InstrumentType.SYNTHESIZER,
    "sound-design": InstrumentType.SYNTHESIZER,
    "sound design": InstrumentType.SYNTHESIZER,
    "piano": InstrumentType.PIANO,
    "keys": InstrumentType.PIANO,
    "piano-keys": InstrumentType.PIANO,
    "piano/keys": InstrumentType.PIANO,
    "sampler": InstrumentType.SAMPLER,
    "sampling": InstrumentType.SAMPLER,
    "production": InstrumentType.PRODUCTION,
    "edm": InstrumentType.PRODUCTION,
    "techno": InstrumentType.PRODUCTION,
    "melodic-techno": InstrumentType.PRODUCTION,
    "melodic techno": InstrumentType.PRODUCTION,
}


def normalize_instrument(raw: str | InstrumentType) -> InstrumentType:
    """Normalize an instrument name or alias to its canonical ``InstrumentType``."""
    if isinstance(raw, InstrumentType):
        return raw
    cleaned = raw.strip().lower()
    if cleaned in _INSTRUMENT_ALIASES:
        return _INSTRUMENT_ALIASES[cleaned]
    slug_candidate = slugify(cleaned)
    if slug_candidate in _INSTRUMENT_ALIASES:
        return _INSTRUMENT_ALIASES[slug_candidate]
    supported = ", ".join(item.value for item in InstrumentType)
    raise ValueError(f"Unsupported instrument {raw!r}; expected one of: {supported}")


class SkillCategory(str, Enum):
    """Canonical skill categories for routine time-balance tracking (RTN-03)."""

    WARMUP = "warmup"
    TECHNIQUE = "technique"
    REPERTOIRE = "repertoire"
    EAR_TRAINING = "ear_training"
    THEORY = "theory"
    PRODUCTION_WORKFLOW = "production_workflow"
    COOLDOWN = "cooldown"


class SkillLevel(str, Enum):
    """Player or producer experience tier."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class ProductionTrack(str, Enum):
    """Focused production sub-track per session (FEATURES.md Part B)."""

    SOUND_DESIGN = "sound_design"
    ARRANGEMENT = "arrangement"
    MIXING = "mixing"


class TempoProgression(BaseModel):
    """Slow-to-fast metronome progression parameters for a drill block."""

    start_bpm: int = Field(..., ge=20, le=300)
    target_bpm: int = Field(..., ge=20, le=300)
    increment_bpm: int = Field(default=3, ge=1, le=10)
    clean_reps_required: int = Field(default=3, ge=2, le=10)
    foundation_bpm: Optional[int] = Field(default=None, ge=20, le=300)

    @model_validator(mode="after")
    def _validate_tempo_bounds(self) -> TempoProgression:
        if self.start_bpm > self.target_bpm:
            raise ValueError(
                f"start_bpm ({self.start_bpm}) must not exceed target_bpm ({self.target_bpm})"
            )
        if self.foundation_bpm is not None and self.foundation_bpm > self.target_bpm:
            raise ValueError(
                f"foundation_bpm ({self.foundation_bpm}) must not exceed target_bpm ({self.target_bpm})"
            )
        return self


class RoutineBlock(BaseModel):
    """A single time-boxed block within a generated practice routine."""

    title: str
    category: SkillCategory
    duration_minutes: int = Field(..., gt=0, le=180)
    description: str
    listen_for: Optional[str] = None
    piece_or_topic: Optional[str] = None
    tempo_progression: Optional[TempoProgression] = None
    rotation_group: Optional[str] = None

    @field_validator("title", "description")
    @classmethod
    def _require_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty")
        return stripped

    @model_validator(mode="after")
    def _require_listen_for_on_active_blocks(self) -> RoutineBlock:
        if self.category != SkillCategory.COOLDOWN:
            cue = (self.listen_for or "").strip()
            if not cue:
                raise ValueError(
                    f"Non-cooldown block {self.title!r} must include a deliberate-practice 'listen_for' cue"
                )
            self.listen_for = cue
        return self


class HistorySummaryInput(BaseModel):
    """Deterministic HIST-01..04 summary passed into routine planning (RTN-04)."""

    total_sessions: int = Field(default=0, ge=0)
    minutes_by_category: dict[SkillCategory, int] = Field(default_factory=dict)
    under_practiced_categories: list[SkillCategory] = Field(default_factory=list)
    due_pieces: list[str] = Field(default_factory=list)
    recent_ratings_avg: Optional[float] = Field(default=None, ge=1.0, le=5.0)


class RoutineRequest(BaseModel):
    """Request payload for generating a single-session practice routine."""

    instrument: InstrumentType
    duration_minutes: int = Field(default=45, ge=10, le=240)
    skill_level: SkillLevel = SkillLevel.INTERMEDIATE
    focus_categories: list[SkillCategory] = Field(default_factory=list)
    target_pieces: list[str] = Field(default_factory=list)
    production_track: Optional[ProductionTrack] = None
    goal: Optional[str] = None
    history: Optional[HistorySummaryInput] = None

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)


class GeneratedRoutine(BaseModel):
    """Validated practice routine output conforming to AI-SPEC.md."""

    title: str
    slug: str
    instrument: InstrumentType
    duration_minutes: int = Field(..., ge=10, le=240)
    skill_level: SkillLevel
    blocks: list[RoutineBlock] = Field(..., min_length=1)
    disclaimer: str = Field(default=DEFAULT_SAFETY_DISCLAIMER)
    adapted_from_history: bool = False

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("title must not be empty")
        return stripped

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, v: str) -> str:
        return slugify(v)

    @model_validator(mode="after")
    def _validate_duration_sum(self) -> GeneratedRoutine:
        total = sum(block.duration_minutes for block in self.blocks)
        if total != self.duration_minutes:
            raise ValueError(
                f"Sum of block durations ({total}m) must equal routine duration_minutes ({self.duration_minutes}m)"
            )
        return self

    def category_minutes(self) -> dict[SkillCategory, int]:
        """Return total allocated minutes per skill category."""
        totals: dict[SkillCategory, int] = {}
        for block in self.blocks:
            totals[block.category] = totals.get(block.category, 0) + block.duration_minutes
        return totals


class MultiWeekPlanRequest(BaseModel):
    """Request payload for generating a multi-week periodized plan (RTN-06)."""

    instrument: InstrumentType
    weeks: int = Field(default=4, ge=2, le=12)
    sessions_per_week: int = Field(default=4, ge=1, le=7)
    session_duration_minutes: int = Field(default=45, ge=10, le=240)
    skill_level: SkillLevel = SkillLevel.INTERMEDIATE
    goal: Optional[str] = None
    history: Optional[HistorySummaryInput] = None

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)


class WeekPlan(BaseModel):
    """A single week within a multi-week periodized practice plan."""

    week_number: int = Field(..., ge=1, le=12)
    theme: str
    intensity_factor: float = Field(..., ge=0.5, le=1.5)
    target_bpm_delta: int = Field(default=0, ge=0)
    sessions: list[GeneratedRoutine] = Field(default_factory=list)


class MultiWeekPlan(BaseModel):
    """Multi-week progressive practice plan (RTN-06)."""

    title: str
    instrument: InstrumentType
    weeks: int = Field(..., ge=2, le=12)
    sessions_per_week: int = Field(..., ge=1, le=7)
    weekly_plans: list[WeekPlan] = Field(..., min_length=2)
    disclaimer: str = Field(default=DEFAULT_SAFETY_DISCLAIMER)

    @field_validator("instrument", mode="before")
    @classmethod
    def _parse_instrument(cls, v: str | InstrumentType) -> InstrumentType:
        return normalize_instrument(v)

    @model_validator(mode="after")
    def _validate_week_count(self) -> MultiWeekPlan:
        if len(self.weekly_plans) != self.weeks:
            raise ValueError(
                f"weekly_plans length ({len(self.weekly_plans)}) must equal weeks ({self.weeks})"
            )
        return self


class RoutineRatingRequest(BaseModel):
    """Request payload for rating a completed routine's effectiveness (RTN-07)."""

    routine_slug: str
    rating: int = Field(..., ge=1, le=5)
    completed_duration_minutes: Optional[int] = Field(default=None, gt=0)
    feedback: Optional[str] = None

    @field_validator("routine_slug")
    @classmethod
    def _validate_routine_slug(cls, v: str) -> str:
        return slugify(v)


class RoutineRatingResponse(BaseModel):
    """Response payload after recording a routine rating."""

    routine_slug: str
    rating: int
    recorded: bool = True


class RoutineValidationResult(BaseModel):
    """Result of deterministic AI-SPEC.md guardrail validation."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    prohibited_matches: list[str] = Field(default_factory=list)
