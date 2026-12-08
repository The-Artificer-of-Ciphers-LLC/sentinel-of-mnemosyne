"""Deterministic gamification badges and goal progress engine (GAME-01..02)."""
from __future__ import annotations

from app.gamification.badges import (
    DEFAULT_BADGE_CATALOG,
    BadgeDefinition,
    BadgeEvaluation,
    GamificationReport,
    GoalProgress,
    PracticeGoal,
    PracticeStats,
    build_gamification_report,
    compute_practice_stats,
    evaluate_badges,
    evaluate_goal,
    evaluate_goals,
)

__all__ = [
    "BadgeDefinition",
    "BadgeEvaluation",
    "DEFAULT_BADGE_CATALOG",
    "GamificationReport",
    "GoalProgress",
    "PracticeGoal",
    "PracticeStats",
    "build_gamification_report",
    "compute_practice_stats",
    "evaluate_badges",
    "evaluate_goal",
    "evaluate_goals",
]
