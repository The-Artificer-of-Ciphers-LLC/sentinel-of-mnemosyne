"""Markdown vault persistence for practice goals under ``music/goals/`` (GAME-02)."""
from __future__ import annotations

import asyncio
from typing import Any, Protocol

from app.gamification.badges import PracticeGoal
from app.history import _parse_frontmatter
from app.notes import _format_note
from app.slugs import slugify

GOALS_DIR = "music/goals"


class GoalsVaultClient(Protocol):
    """Minimal vault interface required by the goals store."""

    async def list_directory(self, prefix: str) -> list[str]: ...

    async def get_note(self, path: str) -> str | None: ...

    async def put_note(self, path: str, content: str) -> None: ...


def goal_note_path(goal_id: str) -> str:
    """Return the canonical vault path ``music/goals/<slug>.md`` for ``goal_id``."""
    return f"{GOALS_DIR}/{slugify(goal_id)}.md"


def render_goal_note(goal: PracticeGoal) -> str:
    """Render a ``PracticeGoal`` as a zero-orphan Obsidian markdown note."""
    frontmatter: dict[str, Any] = {
        "type": "goal",
        "goal_id": goal.goal_id,
        "title": goal.title,
        "metric": goal.metric,
        "target_value": goal.target_value,
        "piece_slug": goal.piece_slug,
        "instrument": goal.instrument,
        "deadline": goal.deadline,
        "status": goal.status,
    }

    details = [
        "## Goal Details",
        f"- **Goal ID:** `{goal.goal_id}`",
        f"- **Metric:** `{goal.metric}`",
        f"- **Target:** {goal.target_value}",
        f"- **Status:** {goal.status}",
    ]
    if goal.piece_slug:
        details.append(f"- **Piece:** `{goal.piece_slug}`")
    if goal.instrument:
        details.append(f"- **Instrument:** {goal.instrument}")
    if goal.deadline:
        details.append(f"- **Deadline:** {goal.deadline}")

    sections = [
        f"# {goal.title}",
        "\n".join(details),
        "## Links\n- [[index]]",
    ]

    schema: dict[str, Any] = {
        "title": goal.title,
        "goal_id": goal.goal_id,
        "wikilinks": ["index"],
        "metric": goal.metric,
        "target_value": goal.target_value,
        "piece_slug": goal.piece_slug,
        "instrument": goal.instrument,
        "deadline": goal.deadline,
        "status": goal.status,
    }
    return _format_note(frontmatter, sections, schema)


def parse_goal_note(path: str, content: str) -> PracticeGoal | None:
    """Parse a markdown goal note into a ``PracticeGoal``."""
    fm = _parse_frontmatter(content)
    if fm is None or fm.get("type") != "goal":
        return None

    stem = path.rsplit("/", 1)[-1].removesuffix(".md")
    goal_id = str(fm.get("goal_id") or stem).strip()
    title = str(fm.get("title") or goal_id).strip()
    metric = str(fm.get("metric") or "").strip()
    raw_target = fm.get("target_value")
    if isinstance(raw_target, bool) or raw_target is None:
        return None
    try:
        target_value = float(raw_target)
    except (TypeError, ValueError):
        return None

    if not goal_id or not title or not metric or target_value <= 0:
        return None

    piece_slug = fm.get("piece_slug")
    instrument = fm.get("instrument")
    deadline = fm.get("deadline")
    status = str(fm.get("status") or "active").strip() or "active"

    return PracticeGoal(
        goal_id=goal_id,
        title=title,
        metric=metric,
        target_value=target_value,
        piece_slug=str(piece_slug).strip() if isinstance(piece_slug, str) and piece_slug.strip() else None,
        instrument=str(instrument).strip() if isinstance(instrument, str) and instrument.strip() else None,
        deadline=str(deadline).strip() if isinstance(deadline, str) and deadline.strip() else None,
        status=status,
    )


async def load_goals(client: GoalsVaultClient) -> list[PracticeGoal]:
    """Load and parse all goal notes under ``music/goals/``."""
    paths = await client.list_directory(GOALS_DIR)
    md_paths = sorted(p for p in paths if p.endswith(".md"))
    if not md_paths:
        return []

    contents = await asyncio.gather(*(client.get_note(p) for p in md_paths))
    goals: list[PracticeGoal] = []
    for path, content in zip(md_paths, contents):
        if not content:
            continue
        goal = parse_goal_note(path, content)
        if goal is not None:
            goals.append(goal)
    return goals


async def get_goal(client: GoalsVaultClient, goal_id: str) -> PracticeGoal | None:
    """Fetch a single goal by ``goal_id``."""
    path = goal_note_path(goal_id)
    content = await client.get_note(path)
    if content is None:
        return None
    return parse_goal_note(path, content)


async def save_goal(client: GoalsVaultClient, goal: PracticeGoal) -> str:
    """Persist ``goal`` to ``music/goals/<slug>.md`` and return its path."""
    path = goal_note_path(goal.goal_id)
    await client.put_note(path, render_goal_note(goal))
    return path


async def update_goal(
    client: GoalsVaultClient,
    goal_id: str,
    *,
    title: str | None = None,
    target_value: float | None = None,
    status: str | None = None,
    deadline: str | None = None,
    piece_slug: str | None = None,
    instrument: str | None = None,
) -> tuple[PracticeGoal, str] | None:
    """Update an existing goal note in place; return ``None`` if not found."""
    existing = await get_goal(client, goal_id)
    if existing is None:
        return None

    updated = PracticeGoal(
        goal_id=existing.goal_id,
        title=title.strip() if title is not None and title.strip() else existing.title,
        metric=existing.metric,
        target_value=target_value if target_value is not None else existing.target_value,
        piece_slug=piece_slug if piece_slug is not None else existing.piece_slug,
        instrument=instrument if instrument is not None else existing.instrument,
        deadline=deadline if deadline is not None else existing.deadline,
        status=status.strip() if status is not None and status.strip() else existing.status,
    )
    path = await save_goal(client, updated)
    return updated, path
