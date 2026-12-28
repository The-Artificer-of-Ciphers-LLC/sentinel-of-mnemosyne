"""Foundry timeline query and summarization (PF2E Roadmap Priority 2).

Searches and summarizes imported Foundry chat notes stored under
``mnemosyne/pf2e/sessions/foundry-chat/`` with deterministic scoring,
date-range filtering, limit enforcement, and source path attribution.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from app.rpg_system import PF2E_NAMESPACE

FOUNDRY_CHAT_PREFIX = PF2E_NAMESPACE.foundry_chat_dir()

_PATH_DATE_RE = re.compile(r"foundry-chat/(\d{4}-\d{2}-\d{2})/")
_FRONTMATTER_IMPORTED_AT_RE = re.compile(
    r"^imported_at:\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE
)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SNIPPET_MAX_LEN = 160


def validate_iso_date(value: str | None, field_name: str = "date") -> str | None:
    """Validate an optional YYYY-MM-DD date string, returning it or None."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not _ISO_DATE_RE.match(cleaned):
        raise ValueError(f"{field_name} must be YYYY-MM-DD, got {value!r}")
    try:
        dt.date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not a valid calendar date: {value!r}") from exc
    return cleaned


def _extract_note_date(path: str, markdown: str) -> str | None:
    """Extract YYYY-MM-DD date from note path or frontmatter imported_at."""
    m = _PATH_DATE_RE.search(path)
    if m:
        return m.group(1)
    fm = _FRONTMATTER_IMPORTED_AT_RE.search(markdown)
    if fm:
        return fm.group(1)
    return None


def _in_date_range(
    note_date: str | None,
    date_from: str | None,
    date_to: str | None,
) -> bool:
    """Return True if note_date falls within [date_from, date_to] inclusive."""
    if date_from is None and date_to is None:
        return True
    if note_date is None:
        return False
    if date_from is not None and note_date < date_from:
        return False
    if date_to is not None and note_date > date_to:
        return False
    return True


def _parse_chat_rows(markdown: str) -> list[dict[str, str]]:
    """Parse ``| class | speaker | content |`` markdown table rows."""
    rows: list[dict[str, str]] = []
    in_table = False
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if line == "| class | speaker | content |":
            in_table = True
            continue
        if in_table and line.startswith("| ---"):
            continue
        if in_table and line.startswith("|") and line.endswith("|"):
            parts = [part.strip() for part in line[1:-1].split("|", 2)]
            if len(parts) == 3:
                rows.append(
                    {
                        "msg_class": parts[0],
                        "speaker": parts[1],
                        "content": parts[2],
                    }
                )
        elif in_table and not line:
            in_table = False
    return rows


def _tokenize_query(query: str | None) -> list[str]:
    if not query:
        return []
    return [tok.lower() for tok in query.split() if tok.strip()]


def _count_token_hits(text: str, tokens: list[str]) -> int:
    haystack = text.lower()
    return sum(haystack.count(tok) for tok in tokens)


def _format_row_snippet(row: dict[str, str]) -> str:
    text = f"[{row['msg_class']}] {row['speaker']}: {row['content']}"
    if len(text) <= _SNIPPET_MAX_LEN:
        return text
    return text[: _SNIPPET_MAX_LEN - 3].rstrip() + "..."


def _score_note(
    markdown: str,
    rows: list[dict[str, str]],
    tokens: list[str],
) -> tuple[float, int, str, list[dict[str, str]]]:
    """Score one Foundry chat note against query tokens.

    Returns ``(score, match_count, snippet, matched_rows)``.
    When ``tokens`` is empty, every note matches with ``score=0.0`` and a
    deterministic fallback snippet.
    """
    if not tokens:
        fallback = _format_row_snippet(rows[0]) if rows else markdown[:_SNIPPET_MAX_LEN].strip()
        return (0.0, 0, fallback, rows[:5])

    matched_rows: list[dict[str, str]] = []
    total_hits = 0

    for row in rows:
        row_text = f"{row['msg_class']} {row['speaker']} {row['content']}"
        hits = _count_token_hits(row_text, tokens)
        if hits > 0:
            total_hits += hits
            matched_rows.append(row)

    if matched_rows:
        snippet = _format_row_snippet(matched_rows[0])
        return (float(total_hits), total_hits, snippet, matched_rows)

    # Fallback: match against full markdown body when no table rows matched
    body_hits = _count_token_hits(markdown, tokens)
    if body_hits == 0:
        return (0.0, 0, "", [])

    idx = markdown.lower().find(tokens[0])
    start = max(0, idx - 40)
    end = min(len(markdown), idx + 120)
    snippet = markdown[start:end].strip()
    return (float(body_hits), body_hits, snippet, [])


async def search_foundry_chat(
    obsidian_client: Any,
    *,
    query: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search imported Foundry chat notes under ``mnemosyne/pf2e/sessions/foundry-chat/``.

    Returns deterministic results ordered by ``(-score, -date, path)``.
    """
    norm_from = validate_iso_date(date_from, "date_from")
    norm_to = validate_iso_date(date_to, "date_to")
    if norm_from and norm_to and norm_from > norm_to:
        raise ValueError(f"date_from ({norm_from}) must be <= date_to ({norm_to})")

    cleaned_query = (query or "").strip()
    if limit <= 0:
        return {
            "query": cleaned_query,
            "date_from": norm_from,
            "date_to": norm_to,
            "total_matches": 0,
            "results": [],
        }

    paths = await obsidian_client.list_directory(FOUNDRY_CHAT_PREFIX)
    if not paths:
        return {
            "query": cleaned_query,
            "date_from": norm_from,
            "date_to": norm_to,
            "total_matches": 0,
            "results": [],
        }

    tokens = _tokenize_query(cleaned_query)
    matches: list[dict[str, Any]] = []

    for path in sorted(paths):
        if not isinstance(path, str) or not path.startswith(FOUNDRY_CHAT_PREFIX):
            continue
        if not path.endswith(".md"):
            continue
        markdown = await obsidian_client.get_note(path)
        if not markdown:
            continue

        note_date = _extract_note_date(path, markdown)
        if not _in_date_range(note_date, norm_from, norm_to):
            continue

        rows = _parse_chat_rows(markdown)
        score, match_count, snippet, matched_rows = _score_note(markdown, rows, tokens)
        if tokens and match_count == 0:
            continue

        matches.append(
            {
                "path": path,
                "date": note_date,
                "score": score,
                "match_count": match_count,
                "snippet": snippet,
                "matched_rows": matched_rows[:5],
            }
        )

    matches.sort(
        key=lambda item: (
            -float(item["score"]),
            -(dt.date.fromisoformat(item["date"]).toordinal() if item["date"] else 0),
            str(item["path"]),
        )
    )

    return {
        "query": cleaned_query,
        "date_from": norm_from,
        "date_to": norm_to,
        "total_matches": len(matches),
        "results": matches[:limit],
    }


async def summarize_foundry_chat(
    obsidian_client: Any,
    *,
    query: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Summarize matching Foundry chat notes for session prep and recall."""
    search_result = await search_foundry_chat(
        obsidian_client,
        query=query,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )
    results = search_result["results"]
    tokens = _tokenize_query(search_result["query"])

    class_counts = {"ic": 0, "roll": 0, "ooc": 0, "system": 0}
    speaker_counts: dict[str, int] = {}
    highlights: list[dict[str, Any]] = []
    sources: list[str] = []
    total_rows = 0

    for item in results:
        path = str(item["path"])
        sources.append(path)
        markdown = await obsidian_client.get_note(path) or ""
        rows = _parse_chat_rows(markdown)
        selected_rows = (
            [
                r
                for r in rows
                if _count_token_hits(
                    f"{r['msg_class']} {r['speaker']} {r['content']}", tokens
                )
                > 0
            ]
            if tokens
            else rows
        )
        for row in selected_rows:
            total_rows += 1
            msg_class = row["msg_class"].lower()
            if msg_class in class_counts:
                class_counts[msg_class] += 1
            speaker = row["speaker"] or "Unknown"
            speaker_counts[speaker] = speaker_counts.get(speaker, 0) + 1
            if len(highlights) < 10 and msg_class in {"ic", "roll"}:
                highlights.append(
                    {
                        "date": item["date"],
                        "speaker": speaker,
                        "msg_class": msg_class,
                        "content": row["content"],
                        "path": path,
                    }
                )

    top_speakers = [
        {"speaker": speaker, "count": count}
        for speaker, count in sorted(
            speaker_counts.items(), key=lambda kv: (-kv[1], kv[0])
        )[:10]
    ]

    if not results:
        summary_text = "No matching Foundry chat notes found."
    else:
        scope_parts: list[str] = []
        if search_result["query"]:
            scope_parts.append(f"query={search_result['query']!r}")
        if search_result["date_from"] or search_result["date_to"]:
            scope_parts.append(
                f"dates={search_result['date_from'] or '*'}..{search_result['date_to'] or '*'}"
            )
        scope = f" ({', '.join(scope_parts)})" if scope_parts else ""
        speaker_str = (
            ", ".join(f"{s['speaker']} ({s['count']})" for s in top_speakers[:5])
            or "none"
        )
        lines = [
            f"Foundry Timeline Summary{scope}: {len(results)} note(s), {total_rows} row(s).",
            f"Classes: IC {class_counts['ic']} | Rolls {class_counts['roll']} | OOC {class_counts['ooc']} | System {class_counts['system']}.",
            f"Top speakers: {speaker_str}.",
        ]
        if highlights:
            lines.append("Highlights:")
            for h in highlights[:5]:
                lines.append(f"- [{h['date'] or '?'}] {h['speaker']}: {h['content']}")
        summary_text = "\n".join(lines)

    return {
        "query": search_result["query"],
        "date_from": search_result["date_from"],
        "date_to": search_result["date_to"],
        "notes_matched": len(results),
        "total_rows": total_rows,
        "class_counts": class_counts,
        "speakers": top_speakers,
        "highlights": highlights,
        "sources": sources,
        "summary_text": summary_text,
    }


__all__ = [
    "FOUNDRY_CHAT_PREFIX",
    "search_foundry_chat",
    "summarize_foundry_chat",
    "validate_iso_date",
]
