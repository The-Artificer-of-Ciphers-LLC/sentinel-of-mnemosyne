"""Memory projection store — per-player chat-map + NPC chat-history projections.

Two writers:

  * write_player_map_section: maintain mnemosyne/pf2e/players/{slug}.md with
    four canonical sections (## Voice Patterns, ## Notable Moments,
    ## Party Dynamics, ## Chat Timeline). GET-then-PUT; first write builds
    the file with all four headings so subsequent partial writes preserve
    the others (FCM-02).

  * append_npc_history_row: append a chat-history row under the NPC note's
    ## Foundry Chat History section (FCM-03). Two modes:
      - section already present (line-anchored regex match) -> patch_heading
        with operation='append'.
      - section missing -> GET-then-PUT with the new section appended at end.
    NPC note absent -> skipped sentinel, no writes.

Section detection regex is line-anchored (re.MULTILINE) so a mid-line literal
mention of "## Foundry Chat History" cannot trip the existing-section branch.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Canonical section order (FCM-02). First-write builds the file with all four
# empty so partial writes never lose the others.
_FOUR_SECTIONS: tuple[str, ...] = (
    "Voice Patterns",
    "Notable Moments",
    "Party Dynamics",
    "Chat Timeline",
)

_NPC_HISTORY_HEADING = "Foundry Chat History"
_NPC_HISTORY_SECTION_RE = re.compile(
    rf"^## {re.escape(_NPC_HISTORY_HEADING)}\b", re.MULTILINE
)

from app.rpg_system import PF2E_NAMESPACE

_PLAYER_MAP_PREFIX = PF2E_NAMESPACE.players_dir().rstrip("/")
_NPC_NOTE_PREFIX = PF2E_NAMESPACE.npcs_dir().rstrip("/")


# ---------------------------------------------------------------------------
# Player map (FCM-02)
# ---------------------------------------------------------------------------


def parse_player_map_sections(body: str) -> dict[str, list[str]]:
    """Split a player-map body into {section_name: [lines]} for the four canonical sections.

    Tolerant: if a heading is missing, its list is []. Lines are returned with
    trailing whitespace stripped; blank lines inside a section are dropped.
    Any pre-existing content above the first `## ` heading is discarded (the
    canonical layout has no preamble — title `# Player Map` is regenerated).
    """
    out: dict[str, list[str]] = {name: [] for name in _FOUR_SECTIONS}
    if not body:
        return out
    current: str | None = None
    for raw_line in body.splitlines():
        line = raw_line.rstrip()
        match = re.match(r"^##\s+(.+?)\s*$", line)
        if match:
            heading = match.group(1).strip()
            current = heading if heading in out else None
            continue
        if current is None:
            continue
        if not line.strip():
            continue
        out[current].append(line)
    return out


def build_player_map_markdown(sections: dict[str, list[str]]) -> str:
    """Emit the canonical player-map markdown.

    Always renders all four headings in canonical order, even if their lists
    are empty. Title `# Player Map` is regenerated each write.
    """
    parts: list[str] = ["# Player Map", ""]
    for name in _FOUR_SECTIONS:
        parts.append(f"## {name}")
        for line in sections.get(name, []):
            parts.append(line)
        parts.append("")
    body = "\n".join(parts)
    if not body.endswith("\n"):
        body += "\n"
    return body


async def write_player_map_section(
    slug: str,
    *,
    section: str,
    lines: list[str],
    obsidian: Any,
) -> None:
    """Append `lines` under `section` in the player's chat-map (GET-then-PUT)."""
    if section not in _FOUR_SECTIONS:
        raise ValueError(
            f"section must be one of {_FOUR_SECTIONS!r}, got {section!r}"
        )
    path = f"{_PLAYER_MAP_PREFIX}/{slug}.md"
    existing = await obsidian.get_note(path)
    sections = parse_player_map_sections(existing or "")
    sections[section] = list(sections.get(section, [])) + list(lines or [])
    await obsidian.put_note(path, build_player_map_markdown(sections))


# ---------------------------------------------------------------------------
# NPC chat history (FCM-03)
# ---------------------------------------------------------------------------


def _append_row_under_heading(body: str, heading: str, row: str) -> str:
    """Insert ``row`` at the end of ``## {heading}`` (or EOF) via string splice."""
    heading_re = re.compile(rf"^##\s+{re.escape(heading)}\s*$", re.MULTILINE)
    match = heading_re.search(body)
    clean_row = row.strip() + "\n"
    if match is None:
        base = body if body.endswith("\n") else body + "\n"
        return f"{base}\n## {heading}\n{clean_row}"

    section_start = match.end()
    next_heading = re.search(r"^##\s+", body[section_start:], re.MULTILINE)
    insert_at = section_start + next_heading.start() if next_heading else len(body)
    before = body[:insert_at].rstrip("\n") + "\n"
    after = body[insert_at:]
    if after:
        return f"{before}{clean_row}\n{after.lstrip(chr(10))}"
    return f"{before}{clean_row}"


async def append_npc_history_row(
    npc_slug: str,
    *,
    row: str,
    obsidian: Any,
) -> str:
    """Append `row` under the NPC note's `## Foundry Chat History` section.

    Returns one of:
      - "appended" — section existed; patch_heading (or GET-then-PUT fallback) was used.
      - "created"  — section missing; GET-then-PUT was used.
      - "skipped (npc note missing)" — NPC note absent; no writes.
    """
    path = f"{_NPC_NOTE_PREFIX}/{npc_slug}.md"
    body = await obsidian.get_note(path)
    if body is None:
        logger.info(
            "append_npc_history_row: npc note %s missing, skipping", path
        )
        return "skipped (npc note missing)"

    if _NPC_HISTORY_SECTION_RE.search(body):
        # Prefix the row with a newline so each appended entry starts on its
        # own line regardless of what the section body currently ends with.
        # Obsidian patch_heading/append concatenates verbatim — without the
        # leading \n, successive rows would run together on the same line.
        safe_row = "\n" + row.strip() + "\n"
        try:
            await obsidian.patch_heading(
                path,
                _NPC_HISTORY_HEADING,
                safe_row,
                operation="append",
            )
        except httpx.HTTPStatusError as exc:
            if exc.response is not None and exc.response.status_code in (400, 404):
                logger.warning(
                    "append_npc_history_row: patch_heading %s returned %s; falling back to GET-then-PUT",
                    path,
                    exc.response.status_code,
                )
                await obsidian.put_note(
                    path,
                    _append_row_under_heading(body, _NPC_HISTORY_HEADING, row),
                )
            else:
                raise
        return "appended"

    # Create the section at the end of the body.
    if not body.endswith("\n"):
        body += "\n"
    new_body = (
        body
        + f"\n## {_NPC_HISTORY_HEADING}\n"
        + (row if row.endswith("\n") else row + "\n")
    )
    await obsidian.put_note(path, new_body)
    return "created"
