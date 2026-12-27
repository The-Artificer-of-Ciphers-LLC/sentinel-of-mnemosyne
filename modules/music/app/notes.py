"""Markdown note rendering and collision-free path resolution for music notes."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, Sequence

import yaml

from app.models import IdeaCaptureRequest, LessonLogRequest, PracticeLogRequest
from app.slugs import slugify

_WIKILINK_RE = re.compile(r"\[\[([^\[\]]+)\]\]")


class VaultReader(Protocol):
    async def get_note(self, path: str) -> str | None: ...


async def resolve_unique_path(
    client: VaultReader,
    directory: str,
    stem: str,
) -> tuple[str, str]:
    """Return ``(path, unique_stem)``, appending ``-2``, ``-3``, ... on collision."""
    candidate_stem = stem
    candidate_path = f"{directory}/{candidate_stem}.md"
    suffix = 2
    while await client.get_note(candidate_path) is not None:
        candidate_stem = f"{stem}-{suffix}"
        candidate_path = f"{directory}/{candidate_stem}.md"
        suffix += 1
    return candidate_path, candidate_stem


def _dump_yaml(data: dict[str, Any]) -> str:
    """Serialize a dict to clean YAML without key reordering."""
    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).rstrip("\n")


def _format_note(
    frontmatter: dict[str, Any],
    sections: list[str],
    schema: dict[str, Any],
) -> str:
    """Assemble frontmatter, markdown body sections, and trailing ```_schema block."""
    fm_block = f"---\n{_dump_yaml(frontmatter)}\n---"
    body = "\n\n".join(s for s in sections if s)
    schema_block = f"```_schema\n{_dump_yaml(schema)}\n```"
    return f"{fm_block}\n\n{body}\n\n{schema_block}\n"


def _normalize_wikilink_target(raw: str) -> str:
    """Strip optional [[...]] wrappers or .md suffix from a wikilink target."""
    target = raw.strip()
    if target.startswith("[[") and target.endswith("]]"):
        target = target[2:-2].strip()
    if target.endswith(".md"):
        target = target[:-3]
    if "/" in target:
        target = target.rsplit("/", 1)[-1]
    return target


@dataclass
class ParsedNoteDocument:
    """Structured representation of a Sentinel music vault markdown note."""

    frontmatter: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    schema: dict[str, Any] = field(default_factory=dict)
    has_schema: bool = False
    has_frontmatter: bool = False


def parse_note_document(content: str) -> ParsedNoteDocument:
    """Parse YAML frontmatter, markdown body, and trailing ``_schema`` block."""
    frontmatter: dict[str, Any] = {}
    has_frontmatter = False
    body_and_schema = content

    if content.startswith("---\n") or content == "---":
        lines = content.splitlines()
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is not None:
            has_frontmatter = True
            fm_raw = "\n".join(lines[1:end_idx])
            if fm_raw.strip():
                loaded = yaml.safe_load(fm_raw)
                if isinstance(loaded, dict):
                    frontmatter = dict(loaded)
            body_and_schema = "\n".join(lines[end_idx + 1 :]).lstrip("\n")

    schema: dict[str, Any] = {}
    has_schema = False
    stripped = body_and_schema.rstrip()
    schema_inner: str | None = None
    body = stripped
    if stripped.endswith("```"):
        body_without_close = stripped[:-3]
        if body_without_close.endswith("\n"):
            body_without_close = body_without_close[:-1]
            fence_idx = body_without_close.rfind("\n```_schema")
            if fence_idx != -1:
                after_fence = body_without_close[fence_idx + len("\n```_schema") :]
                if "\n" in after_fence:
                    first_line, schema_inner = after_fence.split("\n", 1)
                    if not first_line.strip():
                        has_schema = True
                        body = body_without_close[:fence_idx].rstrip()
                    else:
                        schema_inner = None
            elif body_without_close.startswith("```_schema"):
                after_fence = body_without_close[len("```_schema") :]
                if "\n" in after_fence:
                    first_line, schema_inner = after_fence.split("\n", 1)
                    if not first_line.strip():
                        has_schema = True
                        body = ""
                    else:
                        schema_inner = None
    if has_schema and schema_inner is not None:
        loaded_schema = yaml.safe_load(schema_inner)
        if isinstance(loaded_schema, dict):
            schema = dict(loaded_schema)

    return ParsedNoteDocument(
        frontmatter=frontmatter,
        body=body,
        schema=schema,
        has_schema=has_schema,
        has_frontmatter=has_frontmatter,
    )


def _insert_section_before_links(body: str, new_section: str) -> str:
    """Insert ``new_section`` before ``## Links`` if present, else append."""
    links_match = re.search(r"(?m)^## Links\s*$", body)
    if links_match:
        before = body[: links_match.start()].rstrip()
        after = body[links_match.start() :].lstrip()
        if before:
            return f"{before}\n\n{new_section}\n\n{after}".rstrip()
        return f"{new_section}\n\n{after}".rstrip()
    if body:
        return f"{body}\n\n{new_section}"
    return new_section


def _apply_section_mutation(
    body: str,
    heading: str,
    content: str,
    mode: Literal["replace", "append"],
) -> str:
    """Replace or append content under ``heading`` in ``body``."""
    norm_heading = heading.strip()
    if not norm_heading.startswith("#"):
        norm_heading = f"## {norm_heading}"
    norm_content = content.strip()

    if mode == "replace":
        new_section = f"{norm_heading}\n{norm_content}" if norm_content else norm_heading
        heading_pattern = re.compile(
            rf"(?m)^{re.escape(norm_heading)}\s*(?:\n.*?)?(?=^## |\Z)",
            flags=re.DOTALL,
        )
        if heading_pattern.search(body):
            return heading_pattern.sub(new_section + "\n\n", body, count=1).rstrip()
        return _insert_section_before_links(body, new_section)

    if mode == "append":
        heading_match = re.search(rf"(?m)^{re.escape(norm_heading)}\s*$", body)
        if heading_match is None:
            new_section = f"{norm_heading}\n{norm_content}" if norm_content else norm_heading
            return _insert_section_before_links(body, new_section)
        section_start = heading_match.end()
        next_heading = re.search(r"(?m)^## ", body[section_start:])
        if next_heading is None:
            before = body.rstrip()
            return f"{before}\n{norm_content}" if norm_content else before
        insert_pos = section_start + next_heading.start()
        before = body[:insert_pos].rstrip()
        after = body[insert_pos:].lstrip("\n")
        if norm_content:
            return f"{before}\n{norm_content}\n\n{after}"
        return f"{before}\n\n{after}"

    raise ValueError(f"Unsupported section_mode: {mode!r}")


def _inject_wikilinks(body: str, targets: list[str]) -> str:
    """Ensure every target in ``targets`` appears in ``body`` (via ``## Links``)."""
    existing = {
        _normalize_wikilink_target(m.split("|", 1)[0].split("#", 1)[0])
        for m in _WIKILINK_RE.findall(body)
    }
    missing = [t for t in targets if t not in existing]
    if not missing:
        return body
    entries = "\n".join(f"- [[{t}]]" for t in missing)
    return _apply_section_mutation(body, "## Links", entries, "append")


def mutate_note_document(
    content: str,
    *,
    frontmatter_updates: dict[str, Any] | None = None,
    schema_updates: dict[str, Any] | None = None,
    section_heading: str | None = None,
    section_content: str | None = None,
    section_mode: Literal["replace", "append"] = "replace",
    wikilinks_to_add: Sequence[str] = (),
) -> str:
    """Mutate a markdown note's frontmatter, body section, wikilinks, and ``_schema``."""
    doc = parse_note_document(content)

    frontmatter = dict(doc.frontmatter)
    if frontmatter_updates:
        frontmatter.update(frontmatter_updates)

    body = doc.body
    if section_heading is not None and section_content is not None:
        body = _apply_section_mutation(body, section_heading, section_content, section_mode)

    normalized_links: list[str] = []
    for raw in wikilinks_to_add:
        target = _normalize_wikilink_target(raw)
        if target and target not in normalized_links:
            normalized_links.append(target)

    if normalized_links:
        body = _inject_wikilinks(body, normalized_links)

    emit_schema = doc.has_schema or (schema_updates is not None)
    schema_block = ""
    if emit_schema:
        schema = dict(doc.schema)
        if schema_updates:
            schema.update(schema_updates)
        if normalized_links:
            existing_schema_links = schema.get("wikilinks")
            merged = list(existing_schema_links) if isinstance(existing_schema_links, list) else []
            for target in normalized_links:
                if target not in merged:
                    merged.append(target)
            schema["wikilinks"] = merged
        schema_block = f"```_schema\n{_dump_yaml(schema)}\n```"

    fm_block = ""
    if doc.has_frontmatter or frontmatter:
        fm_block = f"---\n{_dump_yaml(frontmatter)}\n---"

    parts = [part for part in (fm_block, body, schema_block) if part]
    return "\n\n".join(parts) + "\n" if parts else ""


def render_practice_note(
    req: PracticeLogRequest,
    date_str: str,
) -> tuple[str, list[str]]:
    """Render a practice-log markdown note and return ``(markdown, piece_slugs)``."""
    instrument_slug = slugify(req.instrument)
    piece_entries: list[dict[str, Any]] = []
    piece_slugs: list[str] = []
    for piece in req.pieces:
        p_slug = slugify(piece.name)
        piece_slugs.append(p_slug)
        piece_entries.append(
            {
                "name": piece.name,
                "slug": p_slug,
                "bpm": piece.bpm,
                "target_bpm": piece.target_bpm,
            }
        )

    title = f"Practice Log — {date_str} ({req.instrument})"
    frontmatter: dict[str, Any] = {
        "type": "practice-log",
        "date": date_str,
        "instrument": req.instrument,
        "instrument_slug": instrument_slug,
        "duration_minutes": req.duration_minutes,
        "pieces": piece_entries,
        "focus_area": req.focus_area,
        "mood": req.mood,
        "energy": req.energy,
        "pre_goal": req.pre_goal,
        "post_reflection": req.post_reflection,
        "audio_ref": req.audio_ref,
        "routine_slug": req.routine_slug,
        "daw_project": req.daw_project,
        "daw_type": req.daw_type,
        "listenbrainz_context": None,
        "discogs_context": None,
    }

    details_lines = [
        "## Session Details",
        f"- **Date:** {date_str}",
        f"- **Instrument:** {req.instrument}",
        f"- **Duration:** {req.duration_minutes} minutes",
    ]
    if req.focus_area:
        details_lines.append(f"- **Focus Area:** {req.focus_area}")
    if req.mood:
        details_lines.append(f"- **Mood:** {req.mood}")
    if req.energy is not None:
        details_lines.append(f"- **Energy:** {req.energy}/5")
    if req.pre_goal:
        details_lines.append(f"- **Pre-Session Goal:** {req.pre_goal}")
    if req.post_reflection:
        details_lines.append(f"- **Post-Session Reflection:** {req.post_reflection}")
    if req.audio_ref:
        details_lines.append(f"- **Audio Reference:** {req.audio_ref}")
    if req.routine_slug:
        routine_target = _normalize_wikilink_target(req.routine_slug)
        details_lines.append(f"- **Routine:** [[{routine_target}]]")
    if req.daw_project:
        details_lines.append(f"- **DAW Project:** {req.daw_project}")
    if req.daw_type:
        details_lines.append(f"- **DAW:** {req.daw_type}")

    sections: list[str] = [f"# {title}", "\n".join(details_lines)]

    if req.pieces:
        piece_lines = ["## Pieces"]
        for piece, p_slug in zip(req.pieces, piece_slugs):
            tempo_parts: list[str] = []
            if piece.bpm is not None:
                tempo_parts.append(f"{piece.bpm} BPM")
            if piece.target_bpm is not None:
                tempo_parts.append(f"target {piece.target_bpm} BPM")
            tempo_str = f" ({', '.join(tempo_parts)})" if tempo_parts else ""
            note_str = f" — {piece.notes}" if piece.notes else ""
            piece_lines.append(f"- **{piece.name}** (`{p_slug}`){tempo_str}{note_str}")
        sections.append("\n".join(piece_lines))

    if req.notes:
        sections.append(f"## Notes\n{req.notes}")

    wikilinks = ["practice-log-index"]
    if req.routine_slug:
        routine_target = _normalize_wikilink_target(req.routine_slug)
        if routine_target and routine_target not in wikilinks:
            wikilinks.append(routine_target)
    sections.append("## Links\n" + "\n".join(f"- [[{link}]]" for link in wikilinks))

    schema: dict[str, Any] = {
        "title": title,
        "wikilinks": wikilinks,
        "piece_slugs": piece_slugs,
        "listenbrainz_context": None,
        "discogs_context": None,
    }
    if req.routine_slug:
        schema["routine_slug"] = req.routine_slug
    if req.daw_project:
        schema["daw_project"] = req.daw_project
    if req.daw_type:
        schema["daw_type"] = req.daw_type
    return _format_note(frontmatter, sections, schema), piece_slugs


def render_lesson_note(
    req: LessonLogRequest,
    date_str: str,
) -> tuple[str, list[str]]:
    """Render a lesson markdown note and return ``(markdown, piece_slugs)``."""
    piece_slugs = [slugify(p) for p in req.pieces]
    title = f"Lesson — {date_str} ({req.instructor})"

    frontmatter: dict[str, Any] = {
        "type": "lesson",
        "date": date_str,
        "instructor": req.instructor,
        "instrument": req.instrument,
        "topics": req.topics,
        "assignments": req.assignments,
        "pieces": req.pieces,
        "piece_slugs": piece_slugs,
        "listenbrainz_context": None,
        "discogs_context": None,
    }

    meta_lines = [
        "## Lesson Details",
        f"- **Date:** {date_str}",
        f"- **Instructor:** {req.instructor}",
    ]
    if req.instrument:
        meta_lines.append(f"- **Instrument:** {req.instrument}")

    sections: list[str] = [
        f"# {title}",
        "\n".join(meta_lines),
        "## Topics\n" + "\n".join(f"- {topic}" for topic in req.topics),
    ]

    if req.assignments:
        sections.append(
            "## Assignments\n" + "\n".join(f"- {item}" for item in req.assignments)
        )

    if req.pieces:
        sections.append(
            "## Pieces\n"
            + "\n".join(
                f"- {name} (`{p_slug}`)"
                for name, p_slug in zip(req.pieces, piece_slugs)
            )
        )

    if req.notes:
        sections.append(f"## Notes\n{req.notes}")

    wikilinks = ["lessons-index"]
    sections.append("## Links\n- [[lessons-index]]")

    schema: dict[str, Any] = {
        "title": title,
        "wikilinks": wikilinks,
        "piece_slugs": piece_slugs,
        "listenbrainz_context": None,
        "discogs_context": None,
    }
    return _format_note(frontmatter, sections, schema), piece_slugs


def _format_chord_grid(chords: list[str]) -> str:
    """Render a plain-text chord grid (4 bars per line)."""
    if not chords:
        return "No chords recorded."
    rows: list[str] = []
    for idx in range(0, len(chords), 4):
        chunk = chords[idx : idx + 4]
        rows.append("| " + " | ".join(chunk) + " |")
    return "\n".join(rows)


def render_idea_note(
    req: IdeaCaptureRequest,
    slug: str,
) -> tuple[str, list[str]]:
    """Render an idea markdown note and return ``(markdown, wikilinks)``."""
    frontmatter: dict[str, Any] = {
        "type": "idea",
        "title": req.title,
        "slug": slug,
        "key": req.key,
        "bpm": req.bpm,
        "time_signature": req.time_signature,
        "instrument": req.instrument,
        "daw_project": req.daw_project,
        "daw_type": req.daw_type,
        "discogs_release_id": None,
        "discogs_wantlist": False,
        "discogs_notes": None,
        "listenbrainz_recording_mbid": None,
    }

    meta_lines = ["## Idea Details", f"- **Time Signature:** {req.time_signature}"]
    if req.key:
        meta_lines.append(f"- **Key:** {req.key}")
    if req.bpm is not None:
        meta_lines.append(f"- **Tempo:** {req.bpm} BPM")
    if req.instrument:
        meta_lines.append(f"- **Instrument:** {req.instrument}")
    if req.daw_project:
        meta_lines.append(f"- **DAW Project:** {req.daw_project}")
    if req.daw_type:
        meta_lines.append(f"- **DAW:** {req.daw_type}")

    sections: list[str] = [
        f"# {req.title}",
        "\n".join(meta_lines),
        "## Chord Grid\n" + _format_chord_grid(req.chords),
    ]

    if req.melody:
        sections.append(f"## Melody\n{req.melody}")
    if req.notes:
        sections.append(f"## Notes\n{req.notes}")

    wikilinks: list[str] = ["ideas-index"]
    for raw in [*req.linked_pieces, *req.linked_sessions]:
        target = _normalize_wikilink_target(raw)
        if target and target not in wikilinks:
            wikilinks.append(target)

    sections.append("## Links\n" + "\n".join(f"- [[{link}]]" for link in wikilinks))

    schema: dict[str, Any] = {
        "title": req.title,
        "wikilinks": wikilinks,
        "listenbrainz_context": None,
        "discogs_context": None,
    }
    if req.daw_project:
        schema["daw_project"] = req.daw_project
    if req.daw_type:
        schema["daw_type"] = req.daw_type
    return _format_note(frontmatter, sections, schema), wikilinks
