"""NPC attribution hardening (PF2E Roadmap Priority 3).

Provides deterministic speaker-to-NPC confidence scoring, alias collision
detection, and explicit capture of unresolved or ambiguous attributions into
an Obsidian review queue note.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal

from app.rpg_system import PF2E_NAMESPACE

_NPC_PATH_PREFIX = PF2E_NAMESPACE.npcs_dir().rstrip("/")
REVIEW_QUEUE_NOTE_PATH = PF2E_NAMESPACE.npc_attribution_queue()

_NON_NPC_SPEAKERS = frozenset({"unknown", "system", "gamemaster", "gm", "narrator"})
_PUNCT_RE = re.compile(r"[^a-z0-9\s]+")
_WS_RE = re.compile(r"\s+")

_EXACT_CONFIDENCE = 1.0
_CASE_INSENSITIVE_CONFIDENCE = 0.95
_NORMALIZED_CONFIDENCE = 0.90
_VAULT_PROBE_CONFIDENCE = 0.85
_COLLISION_MARGIN = 0.15
_DEFAULT_MIN_CONFIDENCE = 0.75


@dataclass(frozen=True)
class AttributionCandidate:
    slug: str
    matched_alias: str
    confidence: float
    match_reason: str


@dataclass(frozen=True)
class AttributionResult:
    speaker: str
    status: Literal["resolved", "ambiguous", "unresolved"]
    npc_slug: str | None
    confidence: float
    candidates: tuple[AttributionCandidate, ...]
    collision_detected: bool
    reason: str


@dataclass(frozen=True)
class ReviewQueueEntry:
    speaker: str
    status: Literal["ambiguous", "unresolved"]
    candidates: tuple[AttributionCandidate, ...]
    sample_content: str = ""
    source: str = ""
    reason: str = ""


def _normalize_alias(text: str) -> str:
    cleaned = _PUNCT_RE.sub(" ", text.lower())
    return _WS_RE.sub(" ", cleaned).strip()


def _tokenize_normalized(text: str) -> set[str]:
    norm = _normalize_alias(text)
    return {tok for tok in norm.split() if tok}


def detect_alias_collisions(npc_roster: dict[str, str] | None) -> dict[str, list[str]]:
    """Detect normalized aliases in ``npc_roster`` that map to multiple distinct NPC slugs."""
    if not npc_roster:
        return {}
    by_alias: dict[str, set[str]] = {}
    for alias, slug in npc_roster.items():
        if not isinstance(alias, str) or not isinstance(slug, str):
            continue
        norm = _normalize_alias(alias)
        if not norm or not slug.strip():
            continue
        by_alias.setdefault(norm, set()).add(slug.strip())
    return {
        alias: sorted(slugs)
        for alias, slugs in sorted(by_alias.items())
        if len(slugs) > 1
    }


def _score_roster_candidates(
    speaker: str,
    npc_roster: dict[str, str],
) -> list[AttributionCandidate]:
    speaker_stripped = speaker.strip()
    speaker_lower = speaker_stripped.lower()
    speaker_norm = _normalize_alias(speaker_stripped)
    speaker_tokens = _tokenize_normalized(speaker_stripped)

    best_by_slug: dict[str, AttributionCandidate] = {}

    for alias, slug in npc_roster.items():
        if not isinstance(alias, str) or not isinstance(slug, str):
            continue
        alias_stripped = alias.strip()
        slug_stripped = slug.strip()
        if not alias_stripped or not slug_stripped:
            continue

        alias_norm = _normalize_alias(alias_stripped)
        if alias_stripped == speaker_stripped:
            cand = AttributionCandidate(
                slug=slug_stripped,
                matched_alias=alias_stripped,
                confidence=_EXACT_CONFIDENCE,
                match_reason="exact_roster",
            )
        elif alias_stripped.lower() == speaker_lower:
            cand = AttributionCandidate(
                slug=slug_stripped,
                matched_alias=alias_stripped,
                confidence=_CASE_INSENSITIVE_CONFIDENCE,
                match_reason="case_insensitive_roster",
            )
        elif speaker_norm and alias_norm == speaker_norm:
            cand = AttributionCandidate(
                slug=slug_stripped,
                matched_alias=alias_stripped,
                confidence=_NORMALIZED_CONFIDENCE,
                match_reason="normalized_roster",
            )
        else:
            alias_tokens = _tokenize_normalized(alias_stripped)
            if not speaker_tokens or not alias_tokens:
                continue
            overlap = speaker_tokens & alias_tokens
            if not overlap:
                continue
            union = speaker_tokens | alias_tokens
            jaccard = len(overlap) / len(union)
            if speaker_tokens <= alias_tokens or alias_tokens <= speaker_tokens:
                score = round(0.65 + 0.15 * jaccard, 4)
                reason = "token_subset_roster"
            else:
                score = round(0.50 + 0.25 * jaccard, 4)
                reason = "token_overlap_roster"
            cand = AttributionCandidate(
                slug=slug_stripped,
                matched_alias=alias_stripped,
                confidence=score,
                match_reason=reason,
            )

        prev = best_by_slug.get(slug_stripped)
        if prev is None or cand.confidence > prev.confidence:
            best_by_slug[slug_stripped] = cand

    candidates = list(best_by_slug.values())
    candidates.sort(key=lambda c: (-c.confidence, c.slug, c.matched_alias))
    return candidates


async def attribute_npc_speaker(
    speaker: str,
    *,
    npc_roster: dict[str, str] | None = None,
    obsidian_client: Any | None = None,
    min_confidence: float = _DEFAULT_MIN_CONFIDENCE,
) -> AttributionResult:
    """Resolve a Foundry speaker to an NPC slug with confidence and collision checks."""
    if not isinstance(speaker, str) or not speaker.strip():
        return AttributionResult(
            speaker=str(speaker or ""),
            status="unresolved",
            npc_slug=None,
            confidence=0.0,
            candidates=(),
            collision_detected=False,
            reason="empty speaker",
        )

    cleaned = speaker.strip()
    if cleaned.lower() in _NON_NPC_SPEAKERS:
        return AttributionResult(
            speaker=cleaned,
            status="unresolved",
            npc_slug=None,
            confidence=0.0,
            candidates=(),
            collision_detected=False,
            reason="generic non-NPC speaker",
        )

    candidates = _score_roster_candidates(cleaned, npc_roster or {})

    if not candidates and obsidian_client is not None:
        from app.routes.npc import slugify  # noqa: PLC0415

        probe_slug = slugify(cleaned)
        if probe_slug:
            note = await obsidian_client.get_note(f"{_NPC_PATH_PREFIX}/{probe_slug}.md")
            if note is not None:
                candidates = [
                    AttributionCandidate(
                        slug=probe_slug,
                        matched_alias=cleaned,
                        confidence=_VAULT_PROBE_CONFIDENCE,
                        match_reason="vault_probe",
                    )
                ]

    if not candidates:
        return AttributionResult(
            speaker=cleaned,
            status="unresolved",
            npc_slug=None,
            confidence=0.0,
            candidates=(),
            collision_detected=False,
            reason="no matching NPC candidate",
        )

    top = candidates[0]
    if len(candidates) > 1:
        second = candidates[1]
        if (top.confidence - second.confidence) <= _COLLISION_MARGIN or (
            second.confidence >= min_confidence
        ):
            return AttributionResult(
                speaker=cleaned,
                status="ambiguous",
                npc_slug=None,
                confidence=top.confidence,
                candidates=tuple(candidates),
                collision_detected=True,
                reason=(
                    f"alias collision between {top.slug} ({top.confidence:.2f}) "
                    f"and {second.slug} ({second.confidence:.2f})"
                ),
            )

    if top.confidence < min_confidence:
        return AttributionResult(
            speaker=cleaned,
            status="ambiguous",
            npc_slug=None,
            confidence=top.confidence,
            candidates=tuple(candidates),
            collision_detected=False,
            reason=(
                f"top candidate {top.slug} confidence {top.confidence:.2f} "
                f"below threshold {min_confidence:.2f}"
            ),
        )

    return AttributionResult(
        speaker=cleaned,
        status="resolved",
        npc_slug=top.slug,
        confidence=top.confidence,
        candidates=tuple(candidates),
        collision_detected=False,
        reason=top.match_reason,
    )


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _format_review_row(entry: ReviewQueueEntry) -> str:
    cand_str = (
        ", ".join(f"{c.slug} ({c.confidence:.2f})" for c in entry.candidates)
        or "none"
    )
    sample = _escape_cell(entry.sample_content[:80])
    source = _escape_cell(entry.source)
    reason = _escape_cell(entry.reason)
    return (
        f"| {_escape_cell(entry.speaker)} | {entry.status} | "
        f"{_escape_cell(cand_str)} | {reason} | {sample} | {source} |"
    )


def build_review_queue_markdown(
    entries: list[ReviewQueueEntry],
    *,
    existing_markdown: str | None = None,
) -> tuple[str, int]:
    """Merge ``entries`` into the attribution review queue markdown idempotently."""
    header = [
        "# NPC Attribution Review Queue",
        "",
        "| speaker | status | candidates | reason | sample | source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    existing_rows: list[str] = []
    seen_keys: set[tuple[str, str, str]] = set()

    if existing_markdown:
        for raw in existing_markdown.splitlines():
            line = raw.strip()
            if (
                line.startswith("|")
                and line.endswith("|")
                and not line.startswith("| speaker |")
                and not line.startswith("| --- |")
            ):
                parts = [p.strip() for p in line[1:-1].split("|")]
                if len(parts) >= 3:
                    key = (parts[0], parts[1], parts[2])
                    if key not in seen_keys:
                        seen_keys.add(key)
                        existing_rows.append(line)

    added = 0
    new_rows: list[str] = []
    for entry in entries:
        cand_str = (
            ", ".join(f"{c.slug} ({c.confidence:.2f})" for c in entry.candidates)
            or "none"
        )
        key = (_escape_cell(entry.speaker), entry.status, _escape_cell(cand_str))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        new_rows.append(_format_review_row(entry))
        added += 1

    all_rows = existing_rows + new_rows
    body = "\n".join([*header, *all_rows, ""])
    return body, added


async def record_attribution_review_queue(
    entries: list[ReviewQueueEntry],
    *,
    obsidian_client: Any,
    note_path: str = REVIEW_QUEUE_NOTE_PATH,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Persist unresolved/ambiguous speaker entries to the Obsidian review queue note."""
    existing = await obsidian_client.get_note(note_path)
    updated_md, added_count = build_review_queue_markdown(
        entries, existing_markdown=existing
    )
    if not dry_run and added_count > 0:
        await obsidian_client.put_note(note_path, updated_md)
    total_rows = max(
        0,
        sum(
            1
            for line in updated_md.splitlines()
            if line.strip().startswith("|")
            and not line.strip().startswith("| speaker |")
            and not line.strip().startswith("| --- |")
        ),
    )
    return {
        "note_path": note_path,
        "added_count": added_count,
        "total_count": total_rows,
        "dry_run": dry_run,
    }


async def attribute_speakers_batch(
    records: list[dict[str, Any]],
    *,
    npc_roster: dict[str, str] | None = None,
    obsidian_client: Any | None = None,
    min_confidence: float = _DEFAULT_MIN_CONFIDENCE,
    write_review_queue: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Attribute a batch of speaker records and collect review-queue entries."""
    attributions: list[AttributionResult] = []
    review_entries: list[ReviewQueueEntry] = []

    for rec in records:
        speaker = str(rec.get("speaker") or "")
        result = await attribute_npc_speaker(
            speaker,
            npc_roster=npc_roster,
            obsidian_client=obsidian_client,
            min_confidence=min_confidence,
        )
        attributions.append(result)
        if result.status in {"ambiguous", "unresolved"}:
            review_entries.append(
                ReviewQueueEntry(
                    speaker=result.speaker or speaker,
                    status=result.status,
                    candidates=result.candidates,
                    sample_content=str(rec.get("content") or ""),
                    source=str(rec.get("source") or ""),
                    reason=result.reason,
                )
            )

    queue_result: dict[str, Any] | None = None
    if write_review_queue and obsidian_client is not None and review_entries:
        queue_result = await record_attribution_review_queue(
            review_entries,
            obsidian_client=obsidian_client,
            dry_run=dry_run,
        )

    return {
        "attributions": attributions,
        "review_entries": review_entries,
        "review_queue": queue_result,
    }


__all__ = [
    "AttributionCandidate",
    "AttributionResult",
    "REVIEW_QUEUE_NOTE_PATH",
    "ReviewQueueEntry",
    "attribute_npc_speaker",
    "attribute_speakers_batch",
    "build_review_queue_markdown",
    "detect_alias_collisions",
    "record_attribution_review_queue",
]
