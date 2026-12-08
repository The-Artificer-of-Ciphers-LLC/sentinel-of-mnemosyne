"""Markdown note rendering and collision-free path resolution for music notes."""
from __future__ import annotations

from typing import Any, Protocol

import yaml

from app.models import IdeaCaptureRequest, LessonLogRequest, PracticeLogRequest
from app.slugs import slugify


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
    sections.append("## Links\n- [[practice-log-index]]")

    schema: dict[str, Any] = {
        "title": title,
        "wikilinks": wikilinks,
        "piece_slugs": piece_slugs,
        "listenbrainz_context": None,
        "discogs_context": None,
    }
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
    return _format_note(frontmatter, sections, schema), wikilinks
