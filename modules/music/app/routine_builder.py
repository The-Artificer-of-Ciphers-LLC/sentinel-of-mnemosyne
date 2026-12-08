"""Practice routine builder engine (Phase 52, RTN-01..07).

Combines deterministic practice history (``app.history``), deterministic
pedagogy allocation & tempo progression (``app.pedagogy``), strict Pitfall 8
guardrails (``AI-SPEC.md``), optional Core ``POST /provider/complete``
enrichment with deterministic fallback, and Obsidian vault persistence under
``music/routines/<slug>.md``.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date as dt_date, datetime, timezone
from typing import Any, Optional, Protocol

import httpx
import yaml

try:
    from sentinel_client import SentinelCoreClient
except ImportError:  # pragma: no cover - container without sentinel_client.py
    SentinelCoreClient = None  # type: ignore[assignment,misc]

from app.config import settings
from app.history import (
    PracticeSession,
    _parse_frontmatter,
    load_practice_sessions,
)
from app.notes import _dump_yaml, resolve_unique_path
from app.pedagogy import (
    INSTRUMENT_PROFILES,
    allocate_time_budget,
    compute_tempo_progression,
    validate_routine_guardrails,
)
from app.routine_models import (
    DEFAULT_SAFETY_DISCLAIMER,
    GeneratedRoutine,
    HistorySummaryInput,
    InstrumentType,
    ProductionTrack,
    RoutineBlock,
    RoutineRequest,
    SkillCategory,
    SkillLevel,
    TempoProgression,
    normalize_instrument,
)
from app.slugs import slugify

logger = logging.getLogger(__name__)

ROUTINES_DIR = "music/routines"

_ORDERED_CATEGORIES: tuple[SkillCategory, ...] = (
    SkillCategory.WARMUP,
    SkillCategory.TECHNIQUE,
    SkillCategory.EAR_TRAINING,
    SkillCategory.THEORY,
    SkillCategory.PRODUCTION_WORKFLOW,
    SkillCategory.REPERTOIRE,
    SkillCategory.COOLDOWN,
)

_INSTRUMENT_DISPLAY: dict[InstrumentType, str] = {
    InstrumentType.ELECTRIC_GUITAR: "Electric Guitar",
    InstrumentType.ELECTRIC_BASS: "Electric Bass",
    InstrumentType.SYNTHESIZER: "Synthesizer",
    InstrumentType.PIANO: "Piano / Keys",
    InstrumentType.SAMPLER: "Sampler",
    InstrumentType.PRODUCTION: "Music Production",
}

_FOCUS_KEYWORD_MAP: tuple[tuple[tuple[str, ...], SkillCategory], ...] = (
    (("warmup", "warm-up", "warm up", "activation"), SkillCategory.WARMUP),
    (("technique", "scale", "arpeggio", "picking", "rudiment", "dexterity", "chops"), SkillCategory.TECHNIQUE),
    (("ear", "transcrib", "interval", "listening"), SkillCategory.EAR_TRAINING),
    (("theory", "harmony", "chord", "rhythm", "meter"), SkillCategory.THEORY),
    (("production", "mix", "mixing", "arrange", "arrangement", "sound design", "patch", "beat"), SkillCategory.PRODUCTION_WORKFLOW),
    (("repertoire", "song", "piece", "bassline", "tune"), SkillCategory.REPERTOIRE),
    (("cooldown", "cool-down", "cool down", "review"), SkillCategory.COOLDOWN),
)


class RoutineVaultClient(Protocol):
    """Minimal vault interface required by the routine builder."""

    async def list_directory(self, prefix: str) -> list[str]: ...

    async def get_note(self, path: str) -> str | None: ...

    async def put_note(self, path: str, content: str) -> None: ...


def _safe_normalize_instrument(raw: str) -> InstrumentType | None:
    try:
        return normalize_instrument(raw)
    except ValueError:
        return None


def _map_focus_to_category(focus_area: str | None) -> SkillCategory | None:
    if not focus_area:
        return None
    normalized = focus_area.strip().lower().replace("-", "_").replace(" ", "_")
    try:
        return SkillCategory(normalized)
    except ValueError:
        pass
    lowered = focus_area.strip().lower()
    for keywords, category in _FOCUS_KEYWORD_MAP:
        if any(kw in lowered for kw in keywords):
            return category
    return None


def _extract_piece_tempos(
    sessions: list[PracticeSession],
) -> dict[str, tuple[int, int]]:
    """Return latest ``{piece_slug: (current_bpm, target_bpm)}`` from sessions."""
    tempos: dict[str, tuple[int, int]] = {}
    for session in sorted(sessions, key=lambda s: (s.date, s.path)):
        for piece in session.pieces:
            if piece.bpm is not None or piece.target_bpm is not None:
                prev_curr, prev_target = tempos.get(piece.slug, (80, 110))
                curr = piece.bpm if piece.bpm is not None else prev_curr
                target = piece.target_bpm if piece.target_bpm is not None else max(curr + 12, prev_target)
                if target < curr:
                    target = curr
                tempos[piece.slug] = (curr, target)
    return tempos


async def load_routine_ratings(
    client: RoutineVaultClient,
    instrument: InstrumentType | None = None,
) -> list[int]:
    """Load recorded 1..5 ratings from saved routine notes under ``music/routines/``."""
    paths = await client.list_directory(ROUTINES_DIR)
    md_paths = sorted(p for p in paths if p.endswith(".md"))
    if not md_paths:
        return []

    contents = await asyncio.gather(*(client.get_note(p) for p in md_paths))
    ratings: list[int] = []
    for content in contents:
        if not content:
            continue
        fm = _parse_frontmatter(content)
        if not fm or fm.get("type") != "routine":
            continue
        if instrument is not None:
            fm_inst = fm.get("instrument_slug") or fm.get("instrument")
            if isinstance(fm_inst, str) and _safe_normalize_instrument(fm_inst) != instrument:
                continue
        raw_rating = fm.get("rating")
        if isinstance(raw_rating, int) and not isinstance(raw_rating, bool) and 1 <= raw_rating <= 5:
            ratings.append(raw_rating)
    return ratings


async def build_history_summary(
    client: RoutineVaultClient,
    instrument: InstrumentType,
    *,
    today: dt_date | None = None,
) -> tuple[HistorySummaryInput, dict[str, tuple[int, int]]]:
    """Build deterministic ``HistorySummaryInput`` and piece BPM map from vault logs."""
    sessions = await load_practice_sessions(client)
    matching = [
        s for s in sessions if _safe_normalize_instrument(s.instrument) == instrument
    ]
    scoped = matching if matching else sessions

    minutes_by_category: dict[SkillCategory, int] = {}
    last_practiced_by_piece: dict[str, dt_date] = {}

    for session in scoped:
        cat = _map_focus_to_category(session.focus_area)
        if cat is not None:
            minutes_by_category[cat] = minutes_by_category.get(cat, 0) + session.duration_minutes
        for piece in session.pieces:
            prev = last_practiced_by_piece.get(piece.slug)
            if prev is None or session.date > prev:
                last_practiced_by_piece[piece.slug] = session.date

    under_practiced: list[SkillCategory] = []
    total_cat_mins = sum(minutes_by_category.values())
    profile = INSTRUMENT_PROFILES[instrument]
    if scoped:
        for cat, weight in profile.category_weights.items():
            if cat in (SkillCategory.WARMUP, SkillCategory.COOLDOWN):
                continue
            actual = minutes_by_category.get(cat, 0)
            if total_cat_mins == 0 or actual < total_cat_mins * weight * 0.5:
                under_practiced.append(cat)

    ref_today = today if today is not None else datetime.now(timezone.utc).date()
    due_pieces = sorted(
        slug
        for slug, last_date in last_practiced_by_piece.items()
        if (ref_today - last_date).days >= 2
    )

    ratings = await load_routine_ratings(client, instrument=instrument)
    ratings_avg = round(sum(ratings) / len(ratings), 2) if ratings else None

    summary = HistorySummaryInput(
        total_sessions=len(scoped),
        minutes_by_category=minutes_by_category,
        under_practiced_categories=under_practiced,
        due_pieces=due_pieces,
        recent_ratings_avg=ratings_avg,
    )
    return summary, _extract_piece_tempos(scoped)


def _deterministic_block(
    category: SkillCategory,
    duration_minutes: int,
    request: RoutineRequest,
    piece_tempos: dict[str, tuple[int, int]],
    due_pieces: list[str],
) -> RoutineBlock:
    """Construct a guardrail-compliant deterministic ``RoutineBlock``."""
    inst_name = _INSTRUMENT_DISPLAY[request.instrument]
    active_pieces = request.target_pieces or due_pieces
    primary_piece = active_pieces[0] if active_pieces else None
    track_label = (
        request.production_track.value.replace("_", " ")
        if request.production_track
        else "arrangement"
    )

    if category == SkillCategory.WARMUP:
        return RoutineBlock(
            title=f"{inst_name} Activation Warmup",
            category=SkillCategory.WARMUP,
            duration_minutes=duration_minutes,
            description=(
                f"Low-intensity {inst_name.lower()} activation patterns at comfortable "
                "tempo to establish timing and tone before main work."
            ),
            listen_for="Even note spacing, steady pulse, and clean articulation.",
            rotation_group="activation",
        )

    if category == SkillCategory.TECHNIQUE:
        default_curr = 65 if request.skill_level == SkillLevel.BEGINNER else (85 if request.skill_level == SkillLevel.INTERMEDIATE else 105)
        default_target = default_curr + 15
        if primary_piece and primary_piece in piece_tempos:
            default_curr, default_target = piece_tempos[primary_piece]
        tempo = compute_tempo_progression(
            default_curr,
            default_target,
            skill_level=request.skill_level,
        )
        return RoutineBlock(
            title=f"{inst_name} Control & Tempo Ladder",
            category=SkillCategory.TECHNIQUE,
            duration_minutes=duration_minutes,
            description=(
                f"Isolated {inst_name.lower()} control drill stepping from "
                f"{tempo.start_bpm} to {tempo.target_bpm} BPM after "
                f"{tempo.clean_reps_required} consecutive clean repetitions."
            ),
            listen_for="Locked subdivision against the click and uniform dynamic control.",
            piece_or_topic=primary_piece,
            tempo_progression=tempo,
            rotation_group="core-a",
        )

    if category == SkillCategory.EAR_TRAINING:
        return RoutineBlock(
            title="Active Ear Training & Transcription",
            category=SkillCategory.EAR_TRAINING,
            duration_minutes=duration_minutes,
            description=(
                "Call-and-response interval recognition, melodic phrase transcription, "
                "or patch/tone matching by ear against a reference."
            ),
            listen_for="Accurate pitch/interval relationships and rhythmic placement.",
            rotation_group="core-b",
        )

    if category == SkillCategory.THEORY:
        return RoutineBlock(
            title="Harmonic & Rhythmic Mapping",
            category=SkillCategory.THEORY,
            duration_minutes=duration_minutes,
            description=(
                "Map chord tones, scale degrees, or rhythmic subdivisions across "
                "the current key center."
            ),
            listen_for="Clear resolution of guide tones and awareness of bar boundaries.",
            rotation_group="core-b",
        )

    if category == SkillCategory.PRODUCTION_WORKFLOW:
        return RoutineBlock(
            title=f"Focused {track_label.title()} Pass",
            category=SkillCategory.PRODUCTION_WORKFLOW,
            duration_minutes=duration_minutes,
            description=(
                f"Single-track {track_label} pass evaluated in full-beat context "
                "using A/B reference checks."
            ),
            listen_for="Low-end clarity, headroom balance, and arrangement contrast.",
            piece_or_topic=primary_piece or track_label,
            rotation_group="core-a",
        )

    if category == SkillCategory.REPERTOIRE:
        topic = primary_piece or "Current Repertoire Piece"
        tempo: Optional[TempoProgression] = None
        if primary_piece and primary_piece in piece_tempos:
            curr, target = piece_tempos[primary_piece]
            tempo = compute_tempo_progression(curr, target, skill_level=request.skill_level)
        return RoutineBlock(
            title=f"Repertoire Focus: {topic}",
            category=SkillCategory.REPERTOIRE,
            duration_minutes=duration_minutes,
            description=(
                f"Sectional isolation and spaced-repetition run-throughs on {topic}."
            ),
            listen_for="Consistent rhythmic pocket, clean transitions, and dynamic phrasing.",
            piece_or_topic=topic,
            tempo_progression=tempo,
            rotation_group="core-a",
        )

    return RoutineBlock(
        title="Session Wrap-Up & Progress Log",
        category=SkillCategory.COOLDOWN,
        duration_minutes=duration_minutes,
        description=(
            "Record achieved tempos, note clean-rep milestones, and queue next "
            "session revisit targets."
        ),
    )


def build_deterministic_routine(
    request: RoutineRequest,
    *,
    history_summary: HistorySummaryInput | None = None,
    piece_tempos: dict[str, tuple[int, int]] | None = None,
    slug_override: str | None = None,
) -> GeneratedRoutine:
    """Build a 100% deterministic, AI-SPEC.md-compliant ``GeneratedRoutine``."""
    effective_history = history_summary or request.history
    allocation = allocate_time_budget(
        request.instrument,
        request.duration_minutes,
        focus_categories=request.focus_categories,
        history=effective_history,
    )

    due_pieces = effective_history.due_pieces if effective_history else []
    tempos = piece_tempos or {}

    blocks: list[RoutineBlock] = []
    for category in _ORDERED_CATEGORIES:
        mins = allocation.get(category, 0)
        if mins <= 0:
            continue
        blocks.append(
            _deterministic_block(
                category,
                mins,
                request,
                tempos,
                due_pieces,
            )
        )

    inst_display = _INSTRUMENT_DISPLAY[request.instrument]
    title = f"{inst_display} Practice Routine ({request.duration_minutes}m)"
    raw_slug = slug_override or f"{request.instrument.value}-{request.duration_minutes}m"
    adapted = bool(
        effective_history
        and (
            effective_history.total_sessions > 0
            or effective_history.under_practiced_categories
            or effective_history.due_pieces
        )
    )

    routine = GeneratedRoutine(
        title=title,
        slug=slugify(raw_slug),
        instrument=request.instrument,
        duration_minutes=request.duration_minutes,
        skill_level=request.skill_level,
        blocks=blocks,
        disclaimer=DEFAULT_SAFETY_DISCLAIMER,
        adapted_from_history=adapted,
    )
    return routine


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text, count=1)
        text = re.sub(r"\n?```\s*$", "", text, count=1)
    return text.strip()


async def _try_llm_enrichment(
    baseline: GeneratedRoutine,
    request: RoutineRequest,
    history_summary: HistorySummaryInput | None,
    core_client: SentinelCoreClient | None = None,
) -> GeneratedRoutine:
    """Optionally enrich routine descriptions/cues via Core ``POST /provider/complete``.

    Falls back to ``baseline`` on any network error, parse failure, schema
    violation, or Pitfall 8 guardrail violation.
    """
    if core_client is None and SentinelCoreClient is None:
        return baseline
    client = core_client or SentinelCoreClient(
        base_url=settings.sentinel_core_url,
        api_key=settings.sentinel_api_key,
        timeout=8.0,
    )
    allocation_map = {
        cat.value: mins for cat, mins in baseline.category_minutes().items()
    }
    system_prompt = (
        "You are a structural music practice planner. "
        "STRICT PROHIBITIONS (Pitfall 8 / RTN-02): NEVER include physical technique "
        "corrections (posture, grip, hand/wrist/finger angle, thumb placement, "
        "embouchure, ergonomics) or injury/pain/medical/stretching advice. "
        "Respond ONLY with valid JSON matching the GeneratedRoutine schema."
    )
    user_payload = {
        "instrument": request.instrument.value,
        "duration_minutes": request.duration_minutes,
        "skill_level": request.skill_level.value,
        "locked_category_minutes": allocation_map,
        "target_pieces": request.target_pieces,
        "production_track": request.production_track.value if request.production_track else None,
        "goal": request.goal,
        "history": history_summary.model_dump(mode="json") if history_summary else None,
        "baseline_routine": baseline.model_dump(mode="json"),
    }
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_payload)},
    ]

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=1.5)) as http_client:
            resp = await client.complete(
                messages=messages,
                client=http_client,
                temperature=0.3,
                task="structured",
            )
        raw_content = _strip_json_fences(str(resp.get("content", "")))
        parsed = json.loads(raw_content)
        candidate = GeneratedRoutine.model_validate(parsed)
    except Exception as exc:
        logger.debug("Routine LLM enrichment unavailable, using deterministic baseline: %s", exc)
        return baseline

    if candidate.duration_minutes != baseline.duration_minutes:
        return baseline
    if candidate.instrument != baseline.instrument:
        return baseline
    if not validate_routine_guardrails(candidate).valid:
        logger.warning("LLM-enriched routine failed Pitfall 8 guardrails; falling back")
        return baseline
    return candidate


def render_routine_note(routine: GeneratedRoutine) -> str:
    """Render a ``GeneratedRoutine`` as a zero-orphan Obsidian markdown note."""
    frontmatter: dict[str, Any] = {
        "type": "routine",
        "slug": routine.slug,
        "title": routine.title,
        "instrument": _INSTRUMENT_DISPLAY[routine.instrument],
        "instrument_slug": routine.instrument.value,
        "duration_minutes": routine.duration_minutes,
        "skill_level": routine.skill_level.value,
        "adapted_from_history": routine.adapted_from_history,
        "rating": None,
        "completed": False,
        "feedback": [],
        "listenbrainz_context": None,
        "discogs_context": None,
    }

    table_lines = [
        "## Practice Blocks",
        "| Block | Category | Duration | Tempo | Listen For | Topic |",
        "|---|---|---|---|---|---|",
    ]
    for block in routine.blocks:
        tempo_str = (
            f"{block.tempo_progression.start_bpm}→{block.tempo_progression.target_bpm} BPM "
            f"(+{block.tempo_progression.increment_bpm}, {block.tempo_progression.clean_reps_required}x clean)"
            if block.tempo_progression
            else "—"
        )
        listen_str = block.listen_for or "—"
        topic_str = block.piece_or_topic or "—"
        table_lines.append(
            f"| {block.title} | `{block.category.value}` | {block.duration_minutes}m "
            f"| {tempo_str} | {listen_str} | {topic_str} |"
        )

    sections = [
        f"# {routine.title}",
        f"> {routine.disclaimer}",
        "\n".join(table_lines),
        "## Links\n- [[index]]",
    ]

    schema: dict[str, Any] = {
        "title": routine.title,
        "slug": routine.slug,
        "wikilinks": ["index"],
        "instrument": routine.instrument.value,
        "duration_minutes": routine.duration_minutes,
        "skill_level": routine.skill_level.value,
        "adapted_from_history": routine.adapted_from_history,
        "blocks": [b.model_dump(mode="json") for b in routine.blocks],
        "disclaimer": routine.disclaimer,
        "listenbrainz_context": None,
        "discogs_context": None,
    }

    fm_block = f"---\n{_dump_yaml(frontmatter)}\n---"
    body = "\n\n".join(sections)
    schema_block = f"```_schema\n{_dump_yaml(schema)}\n```"
    return f"{fm_block}\n\n{body}\n\n{schema_block}\n"


async def generate_routine(
    request: RoutineRequest,
    vault_client: RoutineVaultClient | None = None,
    *,
    save: bool = True,
    use_llm: bool = True,
    core_client: SentinelCoreClient | None = None,
) -> tuple[GeneratedRoutine, str | None]:
    """Generate, guardrail-validate, and optionally persist a practice routine."""
    history_summary = request.history
    piece_tempos: dict[str, tuple[int, int]] = {}
    if vault_client is not None and history_summary is None:
        history_summary, piece_tempos = await build_history_summary(
            vault_client, request.instrument
        )

    baseline = build_deterministic_routine(
        request,
        history_summary=history_summary,
        piece_tempos=piece_tempos,
    )
    routine = (
        await _try_llm_enrichment(
            baseline, request, history_summary, core_client=core_client
        )
        if use_llm
        else baseline
    )

    validation = validate_routine_guardrails(routine)
    if not validation.valid:
        routine = baseline

    saved_path: str | None = None
    if save and vault_client is not None:
        path, unique_slug = await resolve_unique_path(
            vault_client, ROUTINES_DIR, routine.slug
        )
        if unique_slug != routine.slug:
            routine = routine.model_copy(update={"slug": unique_slug})
        note_markdown = render_routine_note(routine)
        await vault_client.put_note(path, note_markdown)
        saved_path = path

    return routine, saved_path


async def list_saved_routines(vault_client: RoutineVaultClient) -> list[dict[str, Any]]:
    """List saved routine notes under ``music/routines/``."""
    paths = await vault_client.list_directory(ROUTINES_DIR)
    md_paths = sorted(p for p in paths if p.endswith(".md"))
    if not md_paths:
        return []

    contents = await asyncio.gather(*(vault_client.get_note(p) for p in md_paths))
    routines: list[dict[str, Any]] = []
    for path, content in zip(md_paths, contents):
        if not content:
            continue
        fm = _parse_frontmatter(content)
        if not fm or fm.get("type") != "routine":
            continue
        slug = str(fm.get("slug") or path.rsplit("/", 1)[-1].removesuffix(".md"))
        feedback = fm.get("feedback") if isinstance(fm.get("feedback"), list) else []
        routines.append(
            {
                "slug": slug,
                "path": path,
                "title": fm.get("title", slug),
                "instrument": fm.get("instrument"),
                "instrument_slug": fm.get("instrument_slug"),
                "duration_minutes": fm.get("duration_minutes"),
                "skill_level": fm.get("skill_level"),
                "rating": fm.get("rating"),
                "completed": bool(fm.get("completed", False)),
                "feedback_count": len(feedback),
            }
        )
    return routines


def append_feedback_to_note(
    content: str,
    *,
    rating: int | None,
    notes: str,
    completed: bool,
    recorded_date: str | None = None,
) -> str:
    """Update YAML frontmatter and append a feedback entry to a routine note."""
    date_str = recorded_date or datetime.now(timezone.utc).date().isoformat()
    fm = _parse_frontmatter(content) or {}
    if rating is not None:
        fm["rating"] = rating
    fm["completed"] = completed
    existing_feedback = fm.get("feedback")
    feedback_list = list(existing_feedback) if isinstance(existing_feedback, list) else []
    feedback_list.append(
        {
            "date": date_str,
            "rating": rating,
            "completed": completed,
            "notes": notes,
        }
    )
    fm["feedback"] = feedback_list

    # Strip existing frontmatter to rebuild cleanly.
    body = content
    if content.startswith("---"):
        lines = content.splitlines()
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                body = "\n".join(lines[idx + 1 :]).lstrip("\n")
                break

    rating_label = f" | Rating: {rating}/5" if rating is not None else ""
    status_label = "Completed" if completed else "Incomplete"
    entry_line = f"- **{date_str}** ({status_label}{rating_label}): {notes}".rstrip()

    schema_match = re.search(r"\n```_schema\n", body)
    if schema_match:
        main_body = body[: schema_match.start()].rstrip("\n")
        schema_tail = body[schema_match.start() :].lstrip("\n")
    else:
        main_body = body.rstrip("\n")
        schema_tail = ""

    if "## Feedback" in main_body:
        main_body = f"{main_body}\n{entry_line}"
    else:
        main_body = f"{main_body}\n\n## Feedback\n{entry_line}"

    fm_block = f"---\n{_dump_yaml(fm)}\n---"
    if schema_tail:
        return f"{fm_block}\n\n{main_body}\n\n{schema_tail}\n"
    return f"{fm_block}\n\n{main_body}\n"
