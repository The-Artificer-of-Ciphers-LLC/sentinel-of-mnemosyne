"""Deterministic streak, hours, diversity, milestone badges & goal progress (GAME-01..02)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date as dt_date
from typing import Any, Sequence

from app.history import PracticeSession, compute_streaks


@dataclass(frozen=True)
class BadgeDefinition:
    """Static definition of an achievement badge."""

    id: str
    name: str
    category: str  # "streak" | "hours" | "diversity" | "milestone"
    description: str
    threshold: float
    unit: str


DEFAULT_BADGE_CATALOG: tuple[BadgeDefinition, ...] = (
    # Streak badges
    BadgeDefinition(
        id="streak_3",
        name="3-Day Spark",
        category="streak",
        description="Practice for 3 consecutive days.",
        threshold=3,
        unit="days",
    ),
    BadgeDefinition(
        id="streak_7",
        name="Weekly Rhythm",
        category="streak",
        description="Practice for 7 consecutive days.",
        threshold=7,
        unit="days",
    ),
    BadgeDefinition(
        id="streak_30",
        name="Monthly Groove",
        category="streak",
        description="Practice for 30 consecutive days.",
        threshold=30,
        unit="days",
    ),
    # Total-hours badges
    BadgeDefinition(
        id="hours_1",
        name="First Hour",
        category="hours",
        description="Log 1 total hour of practice.",
        threshold=1.0,
        unit="hours",
    ),
    BadgeDefinition(
        id="hours_10",
        name="Dedicated Apprentice",
        category="hours",
        description="Log 10 total hours of practice.",
        threshold=10.0,
        unit="hours",
    ),
    BadgeDefinition(
        id="hours_50",
        name="Studio Regular",
        category="hours",
        description="Log 50 total hours of practice.",
        threshold=50.0,
        unit="hours",
    ),
    BadgeDefinition(
        id="hours_100",
        name="Century Musician",
        category="hours",
        description="Log 100 total hours of practice.",
        threshold=100.0,
        unit="hours",
    ),
    # Instrument-diversity badges
    BadgeDefinition(
        id="diversity_2",
        name="Multi-Instrumentalist",
        category="diversity",
        description="Practice 2 distinct instruments.",
        threshold=2,
        unit="instruments",
    ),
    BadgeDefinition(
        id="diversity_4",
        name="Ensemble Mind",
        category="diversity",
        description="Practice 4 distinct instruments.",
        threshold=4,
        unit="instruments",
    ),
    # Session milestone badges
    BadgeDefinition(
        id="sessions_1",
        name="Downbeat",
        category="milestone",
        description="Complete your first practice session.",
        threshold=1,
        unit="sessions",
    ),
    BadgeDefinition(
        id="sessions_10",
        name="Double Digits",
        category="milestone",
        description="Complete 10 practice sessions.",
        threshold=10,
        unit="sessions",
    ),
    BadgeDefinition(
        id="sessions_50",
        name="Fifty Strong",
        category="milestone",
        description="Complete 50 practice sessions.",
        threshold=50,
        unit="sessions",
    ),
)


@dataclass(frozen=True)
class PracticeStats:
    """Aggregated deterministic practice metrics."""

    current_streak_days: int
    longest_streak_days: int
    total_minutes: int
    total_hours: float
    total_sessions: int
    distinct_instruments: tuple[str, ...]
    instrument_count: int
    minutes_by_instrument: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_streak_days": self.current_streak_days,
            "longest_streak_days": self.longest_streak_days,
            "total_minutes": self.total_minutes,
            "total_hours": self.total_hours,
            "total_sessions": self.total_sessions,
            "distinct_instruments": list(self.distinct_instruments),
            "instrument_count": self.instrument_count,
            "minutes_by_instrument": dict(self.minutes_by_instrument),
        }


@dataclass(frozen=True)
class BadgeEvaluation:
    """Evaluation of a single badge against ``PracticeStats``."""

    badge: BadgeDefinition
    earned: bool
    current_value: float
    progress_ratio: float
    remaining: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.badge.id,
            "name": self.badge.name,
            "category": self.badge.category,
            "description": self.badge.description,
            "threshold": self.badge.threshold,
            "unit": self.badge.unit,
            "earned": self.earned,
            "current_value": self.current_value,
            "progress_ratio": self.progress_ratio,
            "remaining": self.remaining,
        }


@dataclass(frozen=True)
class PracticeGoal:
    """User-defined practice goal target."""

    goal_id: str
    title: str
    metric: str
    target_value: float

    def __post_init__(self) -> None:
        if self.target_value <= 0:
            raise ValueError("PracticeGoal target_value must be > 0")


@dataclass(frozen=True)
class GoalProgress:
    """Deterministic progress toward a ``PracticeGoal``."""

    goal: PracticeGoal
    current_value: float
    target_value: float
    progress_ratio: float
    percent_complete: float
    completed: bool
    remaining: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal_id": self.goal.goal_id,
            "title": self.goal.title,
            "metric": self.goal.metric,
            "current_value": self.current_value,
            "target_value": self.target_value,
            "progress_ratio": self.progress_ratio,
            "percent_complete": self.percent_complete,
            "completed": self.completed,
            "remaining": self.remaining,
        }


@dataclass(frozen=True)
class GamificationReport:
    """Complete deterministic badge and goal evaluation report."""

    stats: PracticeStats
    earned_badges: tuple[BadgeEvaluation, ...]
    in_progress_badges: tuple[BadgeEvaluation, ...]
    all_badges: tuple[BadgeEvaluation, ...]
    goals: tuple[GoalProgress, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "stats": self.stats.to_dict(),
            "earned_badges": [b.to_dict() for b in self.earned_badges],
            "in_progress_badges": [b.to_dict() for b in self.in_progress_badges],
            "goals": [g.to_dict() for g in self.goals],
        }


def compute_practice_stats(
    sessions: Sequence[PracticeSession],
    *,
    today: dt_date | None = None,
) -> PracticeStats:
    """Compute normalized ``PracticeStats`` from ``PracticeSession`` records."""
    total_minutes = 0
    minutes_by_instrument: dict[str, int] = {}
    practice_dates: set[dt_date] = set()

    for session in sessions:
        total_minutes += max(0, session.duration_minutes)
        practice_dates.add(session.date)
        inst = session.instrument.strip().lower()
        if inst:
            minutes_by_instrument[inst] = (
                minutes_by_instrument.get(inst, 0) + max(0, session.duration_minutes)
            )

    current_streak, longest_streak = compute_streaks(practice_dates, today=today)
    distinct_instruments = tuple(sorted(minutes_by_instrument.keys()))

    return PracticeStats(
        current_streak_days=current_streak,
        longest_streak_days=longest_streak,
        total_minutes=total_minutes,
        total_hours=round(total_minutes / 60.0, 2),
        total_sessions=len(sessions),
        distinct_instruments=distinct_instruments,
        instrument_count=len(distinct_instruments),
        minutes_by_instrument=minutes_by_instrument,
    )


def _metric_for_badge(badge: BadgeDefinition, stats: PracticeStats) -> float:
    if badge.category == "streak":
        return float(max(stats.current_streak_days, stats.longest_streak_days))
    if badge.category == "hours":
        return float(stats.total_hours)
    if badge.category == "diversity":
        return float(stats.instrument_count)
    if badge.category == "milestone":
        return float(stats.total_sessions)
    raise ValueError(f"Unsupported badge category: {badge.category!r}")


def evaluate_badges(
    stats: PracticeStats,
    *,
    catalog: Sequence[BadgeDefinition] = DEFAULT_BADGE_CATALOG,
) -> list[BadgeEvaluation]:
    """Evaluate all badges in ``catalog`` against ``stats``."""
    results: list[BadgeEvaluation] = []
    for badge in catalog:
        if badge.threshold <= 0:
            raise ValueError(f"Badge {badge.id!r} threshold must be > 0")
        current = _metric_for_badge(badge, stats)
        ratio = min(1.0, max(0.0, current / badge.threshold))
        remaining = max(0.0, round(badge.threshold - current, 2))
        results.append(
            BadgeEvaluation(
                badge=badge,
                earned=current >= badge.threshold,
                current_value=round(current, 2),
                progress_ratio=round(ratio, 4),
                remaining=remaining,
            )
        )
    return results


def _metric_for_goal(metric: str, stats: PracticeStats) -> float:
    mapping: dict[str, float] = {
        "total_hours": float(stats.total_hours),
        "total_minutes": float(stats.total_minutes),
        "streak_days": float(stats.current_streak_days),
        "longest_streak_days": float(stats.longest_streak_days),
        "total_sessions": float(stats.total_sessions),
        "instrument_count": float(stats.instrument_count),
    }
    if metric not in mapping:
        raise ValueError(f"Unsupported goal metric: {metric!r}")
    return mapping[metric]


def evaluate_goal(goal: PracticeGoal, stats: PracticeStats) -> GoalProgress:
    """Calculate deterministic progress for a single ``PracticeGoal``."""
    current = _metric_for_goal(goal.metric, stats)
    ratio = min(1.0, max(0.0, current / goal.target_value))
    remaining = max(0.0, round(goal.target_value - current, 2))
    return GoalProgress(
        goal=goal,
        current_value=round(current, 2),
        target_value=goal.target_value,
        progress_ratio=round(ratio, 4),
        percent_complete=round(ratio * 100.0, 2),
        completed=current >= goal.target_value,
        remaining=remaining,
    )


def evaluate_goals(
    goals: Sequence[PracticeGoal],
    stats: PracticeStats,
) -> list[GoalProgress]:
    """Evaluate a sequence of ``PracticeGoal`` objects against ``stats``."""
    return [evaluate_goal(goal, stats) for goal in goals]


def build_gamification_report(
    sessions: Sequence[PracticeSession],
    *,
    goals: Sequence[PracticeGoal] = (),
    today: dt_date | None = None,
    catalog: Sequence[BadgeDefinition] = DEFAULT_BADGE_CATALOG,
) -> GamificationReport:
    """Compute stats, evaluate badges and goals, and return a complete report."""
    stats = compute_practice_stats(sessions, today=today)
    all_badges = tuple(evaluate_badges(stats, catalog=catalog))
    earned = tuple(b for b in all_badges if b.earned)
    in_progress = tuple(b for b in all_badges if not b.earned)
    evaluated_goals = tuple(evaluate_goals(goals, stats))
    return GamificationReport(
        stats=stats,
        earned_badges=earned,
        in_progress_badges=in_progress,
        all_badges=all_badges,
        goals=evaluated_goals,
    )
