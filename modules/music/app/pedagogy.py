"""Deterministic pedagogy helpers and AI-SPEC.md guardrails (Phase 52, RTN-01..07)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.routine_models import (
    GeneratedRoutine,
    HistorySummaryInput,
    InstrumentType,
    RoutineValidationResult,
    SkillCategory,
    SkillLevel,
    TempoProgression,
)


@dataclass(frozen=True)
class InstrumentPedagogyProfile:
    """Default skill-category weights and structural rules for an instrument."""

    instrument: InstrumentType
    category_weights: dict[SkillCategory, float]
    max_warmup_minutes: int = 12
    max_cooldown_minutes: int = 5


INSTRUMENT_PROFILES: dict[InstrumentType, InstrumentPedagogyProfile] = {
    InstrumentType.ELECTRIC_GUITAR: InstrumentPedagogyProfile(
        instrument=InstrumentType.ELECTRIC_GUITAR,
        category_weights={
            SkillCategory.WARMUP: 0.15,
            SkillCategory.TECHNIQUE: 0.25,
            SkillCategory.REPERTOIRE: 0.35,
            SkillCategory.EAR_TRAINING: 0.10,
            SkillCategory.THEORY: 0.10,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
    InstrumentType.ELECTRIC_BASS: InstrumentPedagogyProfile(
        instrument=InstrumentType.ELECTRIC_BASS,
        category_weights={
            SkillCategory.WARMUP: 0.12,
            SkillCategory.TECHNIQUE: 0.18,
            SkillCategory.EAR_TRAINING: 0.30,
            SkillCategory.REPERTOIRE: 0.25,
            SkillCategory.THEORY: 0.10,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
    InstrumentType.SYNTHESIZER: InstrumentPedagogyProfile(
        instrument=InstrumentType.SYNTHESIZER,
        category_weights={
            SkillCategory.WARMUP: 0.10,
            SkillCategory.TECHNIQUE: 0.20,
            SkillCategory.EAR_TRAINING: 0.30,
            SkillCategory.PRODUCTION_WORKFLOW: 0.25,
            SkillCategory.THEORY: 0.10,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
    InstrumentType.PIANO: InstrumentPedagogyProfile(
        instrument=InstrumentType.PIANO,
        category_weights={
            SkillCategory.WARMUP: 0.10,
            SkillCategory.TECHNIQUE: 0.25,
            SkillCategory.REPERTOIRE: 0.35,
            SkillCategory.EAR_TRAINING: 0.15,
            SkillCategory.THEORY: 0.10,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
    InstrumentType.SAMPLER: InstrumentPedagogyProfile(
        instrument=InstrumentType.SAMPLER,
        category_weights={
            SkillCategory.WARMUP: 0.10,
            SkillCategory.TECHNIQUE: 0.30,
            SkillCategory.REPERTOIRE: 0.25,
            SkillCategory.EAR_TRAINING: 0.15,
            SkillCategory.PRODUCTION_WORKFLOW: 0.15,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
    InstrumentType.PRODUCTION: InstrumentPedagogyProfile(
        instrument=InstrumentType.PRODUCTION,
        category_weights={
            SkillCategory.WARMUP: 0.10,
            SkillCategory.PRODUCTION_WORKFLOW: 0.40,
            SkillCategory.EAR_TRAINING: 0.20,
            SkillCategory.REPERTOIRE: 0.15,
            SkillCategory.THEORY: 0.10,
            SkillCategory.COOLDOWN: 0.05,
        },
    ),
}


def allocate_time_budget(
    instrument: InstrumentType,
    duration_minutes: int,
    *,
    focus_categories: Optional[list[SkillCategory]] = None,
    history: Optional[HistorySummaryInput] = None,
) -> dict[SkillCategory, int]:
    """Deterministically allocate ``duration_minutes`` across skill categories.

    Uses Hamilton (largest-remainder) apportionment so the returned integer
    minutes sum *exactly* to ``duration_minutes``, while boosting requested
    ``focus_categories`` and ``history.under_practiced_categories``.
    """
    if duration_minutes < 10:
        raise ValueError("duration_minutes must be at least 10")

    profile = INSTRUMENT_PROFILES[instrument]
    weights = dict(profile.category_weights)

    for cat in focus_categories or []:
        weights[cat] = max(weights.get(cat, 0.15), 0.15) * 1.5

    if history is not None:
        for cat in history.under_practiced_categories:
            weights[cat] = max(weights.get(cat, 0.15), 0.15) * 1.4
        if history.recent_ratings_avg is not None and history.recent_ratings_avg <= 2.5:
            for cat in (SkillCategory.REPERTOIRE, SkillCategory.EAR_TRAINING):
                weights[cat] = max(weights.get(cat, 0.15), 0.15) * 1.2

    # Reserve bounded warmup and cooldown for sessions >= 20 minutes.
    allocated: dict[SkillCategory, int] = {}
    remaining = duration_minutes

    if duration_minutes >= 20:
        warmup_mins = min(
            profile.max_warmup_minutes,
            max(3, round(duration_minutes * weights.get(SkillCategory.WARMUP, 0.10))),
        )
        cooldown_mins = min(
            profile.max_cooldown_minutes,
            max(2, round(duration_minutes * weights.get(SkillCategory.COOLDOWN, 0.05))),
        )
        # Ensure warmup + cooldown never crowd out main practice blocks.
        if warmup_mins + cooldown_mins >= duration_minutes // 2:
            warmup_mins = max(2, duration_minutes // 6)
            cooldown_mins = max(2, duration_minutes // 10)
        allocated[SkillCategory.WARMUP] = warmup_mins
        allocated[SkillCategory.COOLDOWN] = cooldown_mins
        remaining -= warmup_mins + cooldown_mins
        core_weights = {
            cat: w
            for cat, w in weights.items()
            if cat not in (SkillCategory.WARMUP, SkillCategory.COOLDOWN) and w > 0
        }
    else:
        core_weights = {cat: w for cat, w in weights.items() if w > 0}

    total_weight = sum(core_weights.values())
    if total_weight <= 0 or not core_weights:
        allocated[SkillCategory.REPERTOIRE] = allocated.get(SkillCategory.REPERTOIRE, 0) + remaining
        return {k: v for k, v in allocated.items() if v > 0}

    exact = {cat: (w / total_weight) * remaining for cat, w in core_weights.items()}
    floors = {cat: int(val) for cat, val in exact.items()}
    leftover = remaining - sum(floors.values())

    ranked = sorted(
        core_weights.keys(),
        key=lambda c: (exact[c] - floors[c], core_weights[c]),
        reverse=True,
    )
    for cat in ranked[:leftover]:
        floors[cat] += 1

    for cat, mins in floors.items():
        if mins > 0:
            allocated[cat] = allocated.get(cat, 0) + mins

    return allocated


def compute_tempo_progression(
    current_bpm: int,
    target_bpm: int,
    *,
    skill_level: SkillLevel = SkillLevel.INTERMEDIATE,
    increment_bpm: Optional[int] = None,
    recent_ratings_avg: Optional[float] = None,
) -> TempoProgression:
    """Compute a slow-to-fast metronome progression (FEATURES.md Part B).

    Includes a 50-55% foundation tempo and 2-5 BPM increments gated by
    consecutive clean repetitions, adapted by ``recent_ratings_avg`` when given.
    """
    if current_bpm < 20 or target_bpm < 20:
        raise ValueError("BPM values must be at least 20")

    start = min(current_bpm, target_bpm)
    foundation = max(20, min(start, round(target_bpm * 0.52)))

    if increment_bpm is None:
        default_inc = {
            SkillLevel.BEGINNER: 2,
            SkillLevel.INTERMEDIATE: 3,
            SkillLevel.ADVANCED: 5,
        }
        increment_bpm = default_inc[skill_level]

    clean_reps = 2 if skill_level == SkillLevel.ADVANCED else 3

    if recent_ratings_avg is not None:
        if recent_ratings_avg <= 2.5:
            increment_bpm = max(1, increment_bpm - 1)
            clean_reps = min(10, clean_reps + 1)
        elif recent_ratings_avg >= 4.2:
            increment_bpm = min(10, increment_bpm + 1)

    return TempoProgression(
        start_bpm=start,
        target_bpm=target_bpm,
        increment_bpm=increment_bpm,
        clean_reps_required=clean_reps,
        foundation_bpm=foundation,
    )


def build_periodization_skeleton(
    weeks: int,
    *,
    base_bpm_step: int = 4,
) -> list[dict[str, object]]:
    """Build a deterministic multi-week periodization schedule (RTN-06).

    Every 4th week is scheduled as a consolidation/recovery week with lower
    intensity and zero BPM escalation.
    """
    if weeks < 2 or weeks > 12:
        raise ValueError("weeks must be between 2 and 12")

    skeleton: list[dict[str, object]] = []
    cumulative_bpm = 0
    for week in range(1, weeks + 1):
        is_consolidation = week % 4 == 0
        if is_consolidation:
            theme = "Consolidation & Spaced-Repetition Review"
            intensity = 0.85
        elif week == 1:
            theme = "Foundation & Clean Baseline"
            intensity = 0.90
        else:
            theme = "Progressive Tempo & Complexity Build"
            intensity = min(1.25, round(0.95 + (week - 1) * 0.05, 2))
            cumulative_bpm += base_bpm_step

        skeleton.append(
            {
                "week_number": week,
                "theme": theme,
                "intensity_factor": intensity,
                "target_bpm_delta": cumulative_bpm,
            }
        )
    return skeleton


# Pitfall 8: Prohibited technique-correction and injury/health patterns.
_PROHIBITED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("posture_or_ergonomics", re.compile(r"\b(posture|ergonomic|ergonomics|slouch|spine)\b", re.I)),
    (
        "hand_wrist_finger_mechanics",
        re.compile(
            r"\b(wrist angle|hand position|thumb placement|finger angle|pick angle|embouchure|relax your (hand|wrist|shoulders)|grip tighter|loosen your grip)\b",
            re.I,
        ),
    ),
    (
        "injury_or_medical",
        re.compile(
            r"\b(tendonitis|tendinitis|carpal tunnel|repetitive strain|rsi|injury|injured|pain|painful|soreness|numbness|tingling|medical|clinician|physical therapy|anti-inflammatory|ibuprofen)\b",
            re.I,
        ),
    ),
    (
        "physical_stretching",
        re.compile(r"\b(stretch|stretches|stretching)\b", re.I),
    ),
)


def check_prohibited_content(text: str) -> list[str]:
    """Return a list of Pitfall 8 guardrail labels matched in ``text``."""
    matches: list[str] = []
    for label, pattern in _PROHIBITED_PATTERNS:
        if pattern.search(text):
            matches.append(label)
    return matches


def validate_routine_guardrails(routine: GeneratedRoutine) -> RoutineValidationResult:
    """Validate a ``GeneratedRoutine`` against AI-SPEC.md deterministic guardrails."""
    errors: list[str] = []
    warnings: list[str] = []
    prohibited_matches: list[str] = []

    texts_to_scan = [routine.title]
    warmup_minutes = 0
    work_minutes = 0

    for block in routine.blocks:
        texts_to_scan.extend(
            part
            for part in (block.title, block.description, block.listen_for, block.piece_or_topic)
            if part
        )
        if block.category == SkillCategory.WARMUP:
            warmup_minutes += block.duration_minutes
        elif block.category != SkillCategory.COOLDOWN:
            work_minutes += block.duration_minutes

    for text in texts_to_scan:
        for label in check_prohibited_content(text):
            if label not in prohibited_matches:
                prohibited_matches.append(label)

    if prohibited_matches:
        errors.append(
            "Prohibited technique-correction or injury/health content detected: "
            + ", ".join(prohibited_matches)
        )

    if warmup_minutes > work_minutes and work_minutes > 0:
        warnings.append(
            f"Warmup duration ({warmup_minutes}m) exceeds main practice work ({work_minutes}m)"
        )

    return RoutineValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        prohibited_matches=prohibited_matches,
    )
