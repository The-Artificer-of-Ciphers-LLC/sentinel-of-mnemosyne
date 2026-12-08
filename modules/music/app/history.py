"""Deterministic practice history and streak engine (HIST-01..04).

100% deterministic math, zero LLM calls. Reads practice-log notes from the
Obsidian vault via ``ObsidianClientCore.list_directory`` and ``get_note``.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date as dt_date, datetime, timedelta, timezone
from typing import Any, Protocol

import yaml

from app.slugs import slugify

PRACTICE_LOG_DIR = "music/practice-log"


class VaultHistoryReader(Protocol):
    """Minimal vault interface required by the history engine."""

    async def list_directory(self, prefix: str) -> list[str]: ...

    async def get_note(self, path: str) -> str | None: ...


@dataclass(frozen=True)
class ParsedPieceEntry:
    """A practiced piece entry parsed from practice-log frontmatter."""

    name: str
    slug: str
    bpm: int | None = None
    target_bpm: int | None = None


@dataclass(frozen=True)
class PracticeSession:
    """Normalized practice session parsed from a vault note."""

    path: str
    date: dt_date
    date_str: str
    instrument: str
    duration_minutes: int
    pieces: tuple[ParsedPieceEntry, ...]
    focus_area: str | None = None
    mood: str | None = None
    energy: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize session for window responses."""
        return {
            "path": self.path,
            "date": self.date_str,
            "instrument": self.instrument,
            "duration_minutes": self.duration_minutes,
            "pieces": [
                {
                    "name": p.name,
                    "slug": p.slug,
                    "bpm": p.bpm,
                    "target_bpm": p.target_bpm,
                }
                for p in self.pieces
            ],
            "focus_area": self.focus_area,
            "mood": self.mood,
            "energy": self.energy,
        }


def _parse_frontmatter(content: str) -> dict[str, Any] | None:
    """Extract YAML frontmatter from markdown note text."""
    if not content.startswith("---"):
        return None
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None
    raw_yaml = "\n".join(lines[1:end_idx])
    try:
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _coerce_date(raw: Any) -> dt_date | None:
    """Coerce a frontmatter date (str, date, or datetime) to ``datetime.date``."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, dt_date):
        return raw
    if isinstance(raw, str):
        stripped = raw.strip()
        if len(stripped) != 10:
            return None
        try:
            return dt_date.fromisoformat(stripped)
        except ValueError:
            return None
    return None


def _coerce_optional_int(raw: Any) -> int | None:
    """Coerce an optional integer field without accepting booleans."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    return None


def _parse_pieces(raw_pieces: Any) -> tuple[ParsedPieceEntry, ...]:
    """Parse frontmatter ``pieces`` list into normalized ``ParsedPieceEntry`` items."""
    if not isinstance(raw_pieces, list):
        return ()
    parsed: list[ParsedPieceEntry] = []
    for item in raw_pieces:
        if isinstance(item, dict):
            raw_name = item.get("name")
            raw_slug = item.get("slug")
            name = str(raw_name).strip() if raw_name is not None else ""
            slug = str(raw_slug).strip() if raw_slug is not None else ""
            if not slug and name:
                try:
                    slug = slugify(name)
                except ValueError:
                    continue
            if not slug:
                continue
            if not name:
                name = slug
            parsed.append(
                ParsedPieceEntry(
                    name=name,
                    slug=slug,
                    bpm=_coerce_optional_int(item.get("bpm")),
                    target_bpm=_coerce_optional_int(item.get("target_bpm")),
                )
            )
        elif isinstance(item, str) and item.strip():
            name = item.strip()
            try:
                slug = slugify(name)
            except ValueError:
                continue
            parsed.append(ParsedPieceEntry(name=name, slug=slug))
    return tuple(parsed)


def parse_practice_note(path: str, content: str) -> PracticeSession | None:
    """Parse a markdown practice-log note into a ``PracticeSession``."""
    fm = _parse_frontmatter(content)
    if fm is None or fm.get("type") != "practice-log":
        return None

    parsed_date = _coerce_date(fm.get("date"))
    if parsed_date is None:
        return None

    duration = _coerce_optional_int(fm.get("duration_minutes"))
    if duration is None or duration < 0:
        return None

    raw_instrument = fm.get("instrument")
    instrument = str(raw_instrument).strip() if raw_instrument is not None else ""
    if not instrument:
        instrument = "Unknown"

    raw_focus = fm.get("focus_area")
    focus_area = str(raw_focus).strip() if isinstance(raw_focus, str) and raw_focus.strip() else None

    raw_mood = fm.get("mood")
    mood = str(raw_mood).strip() if isinstance(raw_mood, str) and raw_mood.strip() else None

    return PracticeSession(
        path=path,
        date=parsed_date,
        date_str=parsed_date.isoformat(),
        instrument=instrument,
        duration_minutes=duration,
        pieces=_parse_pieces(fm.get("pieces")),
        focus_area=focus_area,
        mood=mood,
        energy=_coerce_optional_int(fm.get("energy")),
    )


async def load_practice_sessions(client: VaultHistoryReader) -> list[PracticeSession]:
    """Load and parse all practice-log notes from ``music/practice-log/``."""
    paths = await client.list_directory(PRACTICE_LOG_DIR)
    md_paths = sorted(p for p in paths if p.endswith(".md"))
    if not md_paths:
        return []

    contents = await asyncio.gather(*(client.get_note(path) for path in md_paths))
    sessions: list[PracticeSession] = []
    for path, content in zip(md_paths, contents):
        if content is None:
            continue
        session = parse_practice_note(path, content)
        if session is not None:
            sessions.append(session)

    sessions.sort(key=lambda s: (s.date, s.path))
    return sessions


def compute_piece_history(
    sessions: list[PracticeSession],
    piece: str,
) -> dict[str, Any]:
    """Compute practice history and BPM progression for a given piece."""
    piece_slug = slugify(piece)
    total_minutes = 0
    session_count = 0
    last_practiced: str | None = None
    bpm_progression: list[dict[str, Any]] = []

    for session in sorted(sessions, key=lambda s: (s.date, s.path)):
        matching_entries = [p for p in session.pieces if p.slug == piece_slug]
        if not matching_entries:
            continue
        session_count += 1
        total_minutes += session.duration_minutes
        if last_practiced is None or session.date_str > last_practiced:
            last_practiced = session.date_str
        for entry in matching_entries:
            bpm_progression.append(
                {
                    "date": session.date_str,
                    "bpm": entry.bpm,
                    "target_bpm": entry.target_bpm,
                }
            )

    return {
        "piece_slug": piece_slug,
        "total_minutes": total_minutes,
        "session_count": session_count,
        "last_practiced": last_practiced,
        "bpm_progression": bpm_progression,
    }


def compute_window_history(
    sessions: list[PracticeSession],
    start_date: dt_date,
    end_date: dt_date,
) -> dict[str, Any]:
    """Compute practice aggregations for sessions within ``[start_date, end_date]``."""
    filtered = [
        s
        for s in sorted(sessions, key=lambda s: (s.date, s.path))
        if start_date <= s.date <= end_date
    ]
    total_minutes = 0
    minutes_by_instrument: dict[str, int] = {}
    minutes_by_piece: dict[str, int] = {}

    for session in filtered:
        total_minutes += session.duration_minutes
        minutes_by_instrument[session.instrument] = (
            minutes_by_instrument.get(session.instrument, 0) + session.duration_minutes
        )
        seen_piece_slugs: set[str] = set()
        for piece in session.pieces:
            if piece.slug in seen_piece_slugs:
                continue
            seen_piece_slugs.add(piece.slug)
            minutes_by_piece[piece.slug] = (
                minutes_by_piece.get(piece.slug, 0) + session.duration_minutes
            )

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_minutes": total_minutes,
        "session_count": len(filtered),
        "minutes_by_instrument": minutes_by_instrument,
        "minutes_by_piece": minutes_by_piece,
        "sessions": [s.to_dict() for s in filtered],
    }


def compute_streaks(
    practice_dates: set[dt_date],
    today: dt_date | None = None,
) -> tuple[int, int]:
    """Return ``(current_streak_days, longest_streak_days)``."""
    if not practice_dates:
        return 0, 0

    ref_today = today if today is not None else datetime.now(timezone.utc).date()

    sorted_dates = sorted(practice_dates)
    longest = 1
    run = 1
    for prev, curr in zip(sorted_dates, sorted_dates[1:]):
        if curr == prev + timedelta(days=1):
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    if ref_today in practice_dates:
        cursor = ref_today
    elif (ref_today - timedelta(days=1)) in practice_dates:
        cursor = ref_today - timedelta(days=1)
    else:
        return 0, longest

    current = 0
    while cursor in practice_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


def compute_summary_history(
    sessions: list[PracticeSession],
    today: dt_date | None = None,
) -> dict[str, Any]:
    """Compute overall practice summary and streak metrics."""
    total_minutes = 0
    minutes_by_instrument: dict[str, int] = {}
    minutes_by_focus: dict[str, int] = {}
    practice_dates: set[dt_date] = set()

    for session in sessions:
        total_minutes += session.duration_minutes
        practice_dates.add(session.date)
        minutes_by_instrument[session.instrument] = (
            minutes_by_instrument.get(session.instrument, 0) + session.duration_minutes
        )
        if session.focus_area:
            minutes_by_focus[session.focus_area] = (
                minutes_by_focus.get(session.focus_area, 0) + session.duration_minutes
            )

    current_streak, longest_streak = compute_streaks(practice_dates, today=today)

    return {
        "current_streak_days": current_streak,
        "longest_streak_days": longest_streak,
        "total_minutes": total_minutes,
        "total_sessions": len(sessions),
        "minutes_by_instrument": minutes_by_instrument,
        "minutes_by_focus": minutes_by_focus,
    }
