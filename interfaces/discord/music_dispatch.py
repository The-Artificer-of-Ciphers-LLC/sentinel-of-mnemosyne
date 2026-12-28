"""Discord ``:music`` command parser, dispatcher, and response formatter."""
from __future__ import annotations

from dataclasses import dataclass
import datetime
import logging
from typing import Callable

import httpx

from music_contract import (
    MusicModuleCall,
    audio_analyze_call,
    audio_transcribe_call,
    daw_link_call,
    daw_parse_call,
    discogs_discovery_call,
    discogs_wantlist_call,
    gamification_badges_call,
    gamification_goal_create_call,
    gamification_goal_update_call,
    gamification_goals_list_call,
    healthz_call,
    history_piece_call,
    history_summary_call,
    history_window_call,
    idea_capture_call,
    lesson_log_call,
    listenbrainz_discovery_call,
    listenbrainz_enrich_call,
    metronome_grid_call,
    metronome_tap_call,
    paired_recommendations_call,
    practice_log_call,
    routine_build_call,
    routine_feedback_call,
    routine_list_call,
    routine_plan_call,
    tuner_analyze_call,
    tuner_presets_call,
)

logger = logging.getLogger(__name__)

MUSIC_HELP = """\
**Music Module Commands** (`:music ...`)
`:music help` — show this usage guide | `:music status` — module health
`:music practice|log <instrument> | <minutes> [| pieces=... focus= mood= energy=1..5 goal= reflection= audio= routine= daw= notes= date=]`
`:music lesson <topics> [| instructor= instrument= assignments= pieces= notes= date=]`
`:music idea <title> [| key= bpm= time=4/4 chords= melody= instrument= pieces= sessions= daw= notes=]`
`:music history [piece | days=N | YYYY-MM-DD..YYYY-MM-DD]` — practice history
`:music stats` / `:music streak` — totals, breakdowns, and streaks
`:music routine <instrument> [minutes=N level= focus= pieces= track= save=true|false]`
`:music routine plan <instrument> [weeks=4 sessions=4 minutes=45 level= goal= save=true|false]`
`:music routine feedback <slug> <notes> [| rating=1..5 completed=true|false]`
`:music routines` — list saved routines
`:music listens [count=10]` — ListenBrainz recent listens & recs
`:music enrich <note_path> [count=5]` — attach recent listens to a note
`:music discogs [query=... | release=123] [limit=10]` — Discogs discovery
`:music want <release_id> [| notes= idea=<slug>]` — add to Discogs wantlist
`:music recs [count=10] [limit=10]` — paired ListenBrainz + Discogs recs
`:music metronome <bpm> [time=4/4 bars=4 sub=1 countin=0]` — beat grid
`:music tap <ms1,ms2,...>` — estimate BPM from tap timestamps
`:music tuner <hz> [preset=guitar_standard]` / `:music tuner presets`
`:music audio analyze <file_or_b64> [| note=<path>]`
`:music audio transcribe <file_or_b64> [| title= instrument= save=true|false note=<path>]`
`:music daw parse <file_path> [| create=idea|practice instrument= minutes=]`
`:music daw link <note_path> | <project_path> [| daw=...]`
`:music badges` / `:music goals` — badges and practice goals
`:music goal set <title> | <metric>=<target> [| piece= instrument= deadline=YYYY-MM-DD]`
`:music goal update <goal_id> | status=<active|completed|paused|archived>`"""

_PRACTICE_USAGE = (
    "Usage: `:music practice <instrument> | <minutes> "
    "[| pieces=Name@118/128,Other | focus=... | mood=... | energy=1..5 | "
    "goal=... | reflection=... | audio=... | routine=... | daw=... | "
    "daw_type=... | notes=... | date=YYYY-MM-DD]`"
)
_LESSON_USAGE = (
    "Usage: `:music lesson <topics comma-separated> "
    "[| instructor=... | instrument=... | assignments=a,b | pieces=p1,p2 | "
    "notes=... | date=YYYY-MM-DD]`"
)
_IDEA_USAGE = (
    "Usage: `:music idea <title> "
    "[| key=... | bpm=... | time=4/4 | chords=a,b | melody=... | "
    "instrument=... | pieces=p1,p2 | sessions=s1,s2 | daw=... | daw_type=... | notes=...]`"
)
_HISTORY_USAGE = "Usage: `:music history [piece | days=N | YYYY-MM-DD..YYYY-MM-DD]`"
_ROUTINE_USAGE = (
    "Usage: `:music routine <instrument> [minutes=N] [level=...] [focus=a,b] "
    "[pieces=p1,p2] [track=...] [save=true|false]`"
)
_ROUTINE_PLAN_USAGE = (
    "Usage: `:music routine plan <instrument> [weeks=4] [sessions=4] "
    "[minutes=45] [level=...] [goal=...] [save=true|false]`"
)
_ROUTINE_FEEDBACK_USAGE = (
    "Usage: `:music routine feedback <slug> <notes> "
    "[| rating=1..5 | completed=true|false]`"
)
_LISTENS_USAGE = "Usage: `:music listens [count=10] [username=...]`"
_ENRICH_USAGE = "Usage: `:music enrich <note_path> [count=5] [username=...]`"
_DISCOGS_USAGE = "Usage: `:music discogs [query=... | release=123] [limit=10]`"
_WANT_USAGE = "Usage: `:music want <release_id> [| notes=... | idea=<slug> | rating=0..5]`"
_RECS_USAGE = "Usage: `:music recs [count=10] [limit=10]`"
_METRONOME_USAGE = "Usage: `:music metronome <bpm> [time=4/4] [bars=4] [sub=1] [countin=0]`"
_TAP_USAGE = "Usage: `:music tap <ms1,ms2,...>`"
_TUNER_USAGE = "Usage: `:music tuner <hz> [preset=guitar_standard]` or `:music tuner presets`"
_AUDIO_ANALYZE_USAGE = "Usage: `:music audio analyze <file_or_b64> [| note=<path>]`"
_AUDIO_TRANSCRIBE_USAGE = (
    "Usage: `:music audio transcribe <file_or_b64> "
    "[| title=... | instrument=... | save=true|false | note=<path>]`"
)
_DAW_PARSE_USAGE = (
    "Usage: `:music daw parse <file_path> "
    "[| create=idea|practice | instrument=... | minutes=... | daw=... | title=... | date=YYYY-MM-DD]`"
)
_DAW_LINK_USAGE = "Usage: `:music daw link <note_path> | <project_path> [| daw=... | title=... | bpm=...]`"
_GOAL_SET_USAGE = (
    "Usage: `:music goal set <title> | <metric>=<target> "
    "[| piece=... | instrument=... | deadline=YYYY-MM-DD]`"
)
_GOAL_UPDATE_USAGE = (
    "Usage: `:music goal update <goal_id> | status=<active|completed|paused|archived> "
    "[| target=... | title=... | deadline=YYYY-MM-DD]`"
)


# ---------------------------------------------------------------------------
# Shared parsing helpers
# ---------------------------------------------------------------------------


def _split_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_kv_segments(segments: list[str]) -> tuple[dict[str, str] | None, str | None]:
    """Parse ``key=value`` pipe/token segments; return ``(opts, error_msg)``."""
    opts: dict[str, str] = {}
    for seg in segments:
        if not seg:
            continue
        key, sep, val = seg.partition("=")
        if not sep:
            return None, f"Invalid option `{seg}` — expected `key=value`."
        k = key.strip().lower()
        if not k:
            return None, f"Invalid option `{seg}` — empty key."
        opts[k] = val.strip()
    return opts, None


def _parse_head_and_kv(
    rest: str,
    usage: str,
    *,
    allow_equals_in_head: bool = False,
) -> tuple[str | None, dict[str, str] | None, str | None]:
    """Split ``<head> [| k=v ...]`` or ``<head tokens> [k=v ...]`` cleanly."""
    if "|" in rest:
        segments = [s.strip() for s in rest.split("|")]
        head = segments[0]
        if not head or (not allow_equals_in_head and "=" in head):
            return None, None, usage
        opts, err = _parse_kv_segments(segments[1:])
        if err or opts is None:
            return None, None, f"{err}\n{usage}"
        return head, opts, None

    tokens = rest.split()
    head_tokens: list[str] = []
    kv_tokens: list[str] = []
    for idx, tok in enumerate(tokens):
        if "=" in tok and not (allow_equals_in_head and tok.endswith("=")):
            kv_tokens = tokens[idx:]
            break
        head_tokens.append(tok)
    head = " ".join(head_tokens).strip()
    if not head:
        return None, None, usage
    opts, err = _parse_kv_segments(kv_tokens)
    if err or opts is None:
        return None, None, f"{err}\n{usage}"
    return head, opts, None


def _parse_flex_kv(rest: str, usage: str) -> tuple[dict[str, str] | None, str | None]:
    """Parse zero or more ``key=value`` options separated by ``|`` or whitespace."""
    if not rest:
        return {}, None
    segments = [s.strip() for s in rest.split("|")] if "|" in rest else rest.split()
    opts, err = _parse_kv_segments(segments)
    if err or opts is None:
        return None, f"{err}\n{usage}"
    return opts, None


def _validate_allowed_opts(
    opts: dict[str, str],
    allowed: set[str],
    label: str,
    usage: str,
) -> str | None:
    unknown = sorted(set(opts) - allowed)
    if unknown:
        return f"Unknown {label} option(s): {', '.join(unknown)}.\n{usage}"
    return None


def _parse_positive_int(raw: str, label: str) -> tuple[int | None, str | None]:
    try:
        value = int(raw)
    except ValueError:
        return None, f"{label} must be a positive integer (got `{raw}`)."
    if value <= 0:
        return None, f"{label} must be greater than 0 (got `{raw}`)."
    return value, None


def _parse_non_negative_int(raw: str, label: str) -> tuple[int | None, str | None]:
    try:
        value = int(raw)
    except ValueError:
        return None, f"{label} must be a non-negative integer (got `{raw}`)."
    if value < 0:
        return None, f"{label} must be >= 0 (got `{raw}`)."
    return value, None


def _parse_positive_float(raw: str, label: str) -> tuple[float | None, str | None]:
    try:
        value = float(raw)
    except ValueError:
        return None, f"{label} must be a positive number (got `{raw}`)."
    if value <= 0:
        return None, f"{label} must be greater than 0 (got `{raw}`)."
    return value, None


def _parse_bool(raw: str, label: str) -> tuple[bool | None, str | None]:
    lowered = raw.strip().lower()
    if lowered in {"true", "yes", "1"}:
        return True, None
    if lowered in {"false", "no", "0"}:
        return False, None
    return None, f"{label} must be `true` or `false` (got `{raw}`)."


def _validate_iso_date(raw: str) -> str | None:
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return f"Invalid date `{raw}` — expected ISO `YYYY-MM-DD`."
    return None


def _split_audio_source(target: str) -> tuple[str | None, str | None]:
    """Return ``(wav_path, audio_base64)`` from a CLI ``<file_or_b64>`` argument."""
    cleaned = target.strip()
    if cleaned.startswith("b64:"):
        return None, cleaned[4:].strip()
    if cleaned.lower().endswith(".wav") or "/" in cleaned or "\\" in cleaned:
        return cleaned, None
    return None, cleaned


def _resolve_idea_note_path(raw: str) -> str:
    cleaned = raw.strip()
    if "/" in cleaned or cleaned.endswith(".md"):
        return cleaned
    return f"music/ideas/{cleaned}.md"


def _parse_pieces_spec(raw: str) -> tuple[list[dict[str, object]] | None, str | None]:
    """Parse ``Name@118/128,Other`` into backend PieceEntry dicts."""
    entries: list[dict[str, object]] = []
    for item in _split_csv(raw):
        if "@" in item:
            name_part, _, tempo_part = item.partition("@")
            name = name_part.strip()
            if not name:
                return None, f"Invalid piece entry `{item}` — missing piece name."
            entry: dict[str, object] = {"name": name}
            tempo_part = tempo_part.strip()
            if "/" in tempo_part:
                bpm_s, _, target_s = tempo_part.partition("/")
                if bpm_s.strip():
                    bpm, err = _parse_positive_int(bpm_s.strip(), f"BPM for `{name}`")
                    if err:
                        return None, err
                    entry["bpm"] = bpm
                if target_s.strip():
                    target_bpm, err = _parse_positive_int(target_s.strip(), f"Target BPM for `{name}`")
                    if err:
                        return None, err
                    entry["target_bpm"] = target_bpm
            elif tempo_part:
                bpm, err = _parse_positive_int(tempo_part, f"BPM for `{name}`")
                if err:
                    return None, err
                entry["bpm"] = bpm
            entries.append(entry)
        else:
            entries.append({"name": item})
    return entries, None


# ---------------------------------------------------------------------------
# Builders (parse args -> MusicModuleCall | error)
# ---------------------------------------------------------------------------


def _build_status_call(_rest: str) -> tuple[MusicModuleCall | None, str | None]:
    return healthz_call(), None


def _build_practice_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    segments = [s.strip() for s in rest.split("|")]
    if len(segments) < 2 or not segments[0] or not segments[1]:
        return None, _PRACTICE_USAGE

    instrument = segments[0]
    duration_minutes, err = _parse_positive_int(segments[1], "Duration (minutes)")
    if err or duration_minutes is None:
        return None, f"{err}\n{_PRACTICE_USAGE}"

    opts, err = _parse_kv_segments(segments[2:])
    if err or opts is None:
        return None, f"{err}\n{_PRACTICE_USAGE}"

    allowed = {
        "pieces", "focus", "mood", "energy", "goal", "reflection",
        "audio", "routine", "daw", "daw_type", "notes", "date",
    }
    if err := _validate_allowed_opts(opts, allowed, "practice", _PRACTICE_USAGE):
        return None, err

    pieces: list[dict[str, object]] | None = None
    if "pieces" in opts:
        pieces, err = _parse_pieces_spec(opts["pieces"])
        if err:
            return None, err

    energy: int | None = None
    if "energy" in opts:
        energy, err = _parse_positive_int(opts["energy"], "Energy")
        if err or energy is None or energy > 5:
            return None, "Energy must be an integer between 1 and 5."

    date_val: str | None = None
    if "date" in opts:
        err = _validate_iso_date(opts["date"])
        if err:
            return None, err
        date_val = opts["date"]

    return (
        practice_log_call(
            instrument=instrument,
            duration_minutes=duration_minutes,
            pieces=pieces,
            focus_area=opts.get("focus"),
            mood=opts.get("mood"),
            energy=energy,
            pre_goal=opts.get("goal"),
            post_reflection=opts.get("reflection"),
            audio_ref=opts.get("audio"),
            notes=opts.get("notes"),
            date=date_val,
            routine_slug=opts.get("routine") or None,
            daw_project=opts.get("daw") or None,
            daw_type=opts.get("daw_type") or None,
        ),
        None,
    )


def _build_lesson_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    segments = [s.strip() for s in rest.split("|")]
    if not segments or not segments[0]:
        return None, _LESSON_USAGE

    topics = _split_csv(segments[0])
    if not topics:
        return None, _LESSON_USAGE

    opts, err = _parse_kv_segments(segments[1:])
    if err or opts is None:
        return None, f"{err}\n{_LESSON_USAGE}"

    allowed = {"instructor", "instrument", "assignments", "pieces", "notes", "date"}
    if err := _validate_allowed_opts(opts, allowed, "lesson", _LESSON_USAGE):
        return None, err

    date_val: str | None = None
    if "date" in opts:
        err = _validate_iso_date(opts["date"])
        if err:
            return None, err
        date_val = opts["date"]

    return (
        lesson_log_call(
            topics=topics,
            instructor=opts.get("instructor") or "Self",
            instrument=opts.get("instrument"),
            assignments=_split_csv(opts["assignments"]) if "assignments" in opts else None,
            pieces=_split_csv(opts["pieces"]) if "pieces" in opts else None,
            notes=opts.get("notes"),
            date=date_val,
        ),
        None,
    )


def _build_idea_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    segments = [s.strip() for s in rest.split("|")]
    if not segments or not segments[0]:
        return None, _IDEA_USAGE

    title = segments[0]
    opts, err = _parse_kv_segments(segments[1:])
    if err or opts is None:
        return None, f"{err}\n{_IDEA_USAGE}"

    allowed = {
        "key", "bpm", "time", "chords", "melody", "instrument",
        "pieces", "sessions", "daw", "daw_type", "notes",
    }
    if err := _validate_allowed_opts(opts, allowed, "idea", _IDEA_USAGE):
        return None, err

    bpm: int | None = None
    if "bpm" in opts:
        bpm, err = _parse_positive_int(opts["bpm"], "BPM")
        if err:
            return None, err

    return (
        idea_capture_call(
            title=title,
            key=opts.get("key"),
            bpm=bpm,
            time_signature=opts.get("time") or "4/4",
            chords=_split_csv(opts["chords"]) if "chords" in opts else None,
            melody=opts.get("melody"),
            instrument=opts.get("instrument"),
            linked_pieces=_split_csv(opts["pieces"]) if "pieces" in opts else None,
            linked_sessions=_split_csv(opts["sessions"]) if "sessions" in opts else None,
            notes=opts.get("notes"),
            daw_project=opts.get("daw") or None,
            daw_type=opts.get("daw_type") or None,
        ),
        None,
    )


def _build_history_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return history_window_call(days=7), None

    if rest.lower().startswith("days="):
        days_raw = rest[5:].strip()
        days, err = _parse_positive_int(days_raw, "Days")
        if err or days is None:
            return None, f"{err}\n{_HISTORY_USAGE}"
        return history_window_call(days=days), None

    if ".." in rest:
        start_raw, _, end_raw = rest.partition("..")
        start_s = start_raw.strip()
        end_s = end_raw.strip()
        if ".." in end_s or not start_s or not end_s:
            return None, _HISTORY_USAGE
        if err := _validate_iso_date(start_s):
            return None, f"{err}\n{_HISTORY_USAGE}"
        if err := _validate_iso_date(end_s):
            return None, f"{err}\n{_HISTORY_USAGE}"
        if datetime.date.fromisoformat(start_s) > datetime.date.fromisoformat(end_s):
            return None, f"Start date `{start_s}` must not be after end date `{end_s}`.\n{_HISTORY_USAGE}"
        return history_window_call(start_date=start_s, end_date=end_s), None

    return history_piece_call(piece=rest), None


def _build_summary_call(_rest: str) -> tuple[MusicModuleCall | None, str | None]:
    return history_summary_call(), None


def _build_routines_list_call(_rest: str) -> tuple[MusicModuleCall | None, str | None]:
    return routine_list_call(), None


def _build_routine_feedback_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _ROUTINE_FEEDBACK_USAGE

    segments = [s.strip() for s in rest.split("|")]
    main_part = segments[0]
    if not main_part:
        return None, _ROUTINE_FEEDBACK_USAGE

    slug, _, notes = main_part.partition(" ")
    slug = slug.strip()
    notes = notes.strip()
    if not slug or not notes:
        return None, _ROUTINE_FEEDBACK_USAGE

    opts, err = _parse_kv_segments(segments[1:])
    if err or opts is None:
        return None, f"{err}\n{_ROUTINE_FEEDBACK_USAGE}"

    if err := _validate_allowed_opts(opts, {"rating", "completed"}, "routine feedback", _ROUTINE_FEEDBACK_USAGE):
        return None, err

    rating: int | None = None
    if "rating" in opts:
        rating, err = _parse_positive_int(opts["rating"], "Rating")
        if err or rating is None or rating > 5:
            return None, "Rating must be an integer between 1 and 5."

    completed = True
    if "completed" in opts:
        parsed_bool, err = _parse_bool(opts["completed"], "Completed")
        if err or parsed_bool is None:
            return None, f"{err}\n{_ROUTINE_FEEDBACK_USAGE}"
        completed = parsed_bool

    return (
        routine_feedback_call(
            routine_slug=slug,
            notes=notes,
            rating=rating,
            completed=completed,
        ),
        None,
    )


def _build_routine_plan_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _ROUTINE_PLAN_USAGE

    instrument, opts, err = _parse_head_and_kv(rest, _ROUTINE_PLAN_USAGE)
    if err or instrument is None or opts is None:
        return None, err

    allowed = {"weeks", "sessions", "minutes", "level", "goal", "save"}
    if err := _validate_allowed_opts(opts, allowed, "routine plan", _ROUTINE_PLAN_USAGE):
        return None, err

    weeks = 4
    if "weeks" in opts:
        parsed_weeks, err = _parse_positive_int(opts["weeks"], "Weeks")
        if err or parsed_weeks is None or parsed_weeks < 2 or parsed_weeks > 12:
            return None, f"Weeks must be between 2 and 12.\n{_ROUTINE_PLAN_USAGE}"
        weeks = parsed_weeks

    sessions = 4
    if "sessions" in opts:
        parsed_sessions, err = _parse_positive_int(opts["sessions"], "Sessions")
        if err or parsed_sessions is None or parsed_sessions > 7:
            return None, f"Sessions per week must be between 1 and 7.\n{_ROUTINE_PLAN_USAGE}"
        sessions = parsed_sessions

    minutes = 45
    if "minutes" in opts:
        parsed_mins, err = _parse_positive_int(opts["minutes"], "Duration (minutes)")
        if err or parsed_mins is None:
            return None, f"{err}\n{_ROUTINE_PLAN_USAGE}"
        minutes = parsed_mins

    skill_level = "intermediate"
    if "level" in opts:
        if not opts["level"]:
            return None, f"Level must not be empty.\n{_ROUTINE_PLAN_USAGE}"
        skill_level = opts["level"]

    save = True
    if "save" in opts:
        parsed_save, err = _parse_bool(opts["save"], "Save")
        if err or parsed_save is None:
            return None, f"{err}\n{_ROUTINE_PLAN_USAGE}"
        save = parsed_save

    return (
        routine_plan_call(
            instrument=instrument,
            weeks=weeks,
            sessions_per_week=sessions,
            session_duration_minutes=minutes,
            skill_level=skill_level,
            goal=opts.get("goal") or None,
            save=save,
        ),
        None,
    )


def _build_routine_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _ROUTINE_USAGE

    head, _, tail = rest.partition(" ")
    if head.lower() == "feedback":
        return _build_routine_feedback_call(tail.strip())
    if head.lower() == "plan":
        return _build_routine_plan_call(tail.strip())

    instrument, opts, err = _parse_head_and_kv(rest, _ROUTINE_USAGE)
    if err or instrument is None or opts is None:
        return None, err

    allowed = {"minutes", "level", "focus", "pieces", "track", "save"}
    if err := _validate_allowed_opts(opts, allowed, "routine", _ROUTINE_USAGE):
        return None, err

    duration_minutes = 30
    if "minutes" in opts:
        parsed_mins, err = _parse_positive_int(opts["minutes"], "Duration (minutes)")
        if err or parsed_mins is None:
            return None, f"{err}\n{_ROUTINE_USAGE}"
        duration_minutes = parsed_mins

    skill_level = "intermediate"
    if "level" in opts:
        if not opts["level"]:
            return None, f"Level must not be empty.\n{_ROUTINE_USAGE}"
        skill_level = opts["level"]

    save = True
    if "save" in opts:
        parsed_save, err = _parse_bool(opts["save"], "Save")
        if err or parsed_save is None:
            return None, f"{err}\n{_ROUTINE_USAGE}"
        save = parsed_save

    return (
        routine_build_call(
            instrument=instrument,
            duration_minutes=duration_minutes,
            skill_level=skill_level,
            focus_areas=_split_csv(opts["focus"]) if "focus" in opts else [],
            piece_slugs=_split_csv(opts["pieces"]) if "pieces" in opts else [],
            production_track=opts.get("track") or None,
            save=save,
        ),
        None,
    )


def _build_listens_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return listenbrainz_discovery_call(count=10), None
    if rest.isdigit():
        count, err = _parse_positive_int(rest, "Count")
        if err or count is None or count > 100:
            return None, f"Count must be between 1 and 100.\n{_LISTENS_USAGE}"
        return listenbrainz_discovery_call(count=count), None

    opts, err = _parse_flex_kv(rest, _LISTENS_USAGE)
    if err or opts is None:
        return None, err
    if err := _validate_allowed_opts(opts, {"count", "username"}, "listens", _LISTENS_USAGE):
        return None, err

    count = 10
    if "count" in opts:
        parsed_count, err = _parse_positive_int(opts["count"], "Count")
        if err or parsed_count is None or parsed_count > 100:
            return None, f"Count must be between 1 and 100.\n{_LISTENS_USAGE}"
        count = parsed_count

    return listenbrainz_discovery_call(count=count, username=opts.get("username") or None), None


def _build_enrich_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _ENRICH_USAGE
    note_path, opts, err = _parse_head_and_kv(rest, _ENRICH_USAGE)
    if err or note_path is None or opts is None:
        return None, err
    if err := _validate_allowed_opts(opts, {"count", "username"}, "enrich", _ENRICH_USAGE):
        return None, err

    count = 5
    if "count" in opts:
        parsed_count, err = _parse_positive_int(opts["count"], "Count")
        if err or parsed_count is None or parsed_count > 100:
            return None, f"Count must be between 1 and 100.\n{_ENRICH_USAGE}"
        count = parsed_count

    return (
        listenbrainz_enrich_call(
            note_path=note_path,
            count=count,
            username=opts.get("username") or None,
        ),
        None,
    )


def _build_discogs_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    opts, err = _parse_flex_kv(rest, _DISCOGS_USAGE)
    if err or opts is None:
        return None, err
    if err := _validate_allowed_opts(opts, {"query", "release", "limit", "username"}, "discogs", _DISCOGS_USAGE):
        return None, err

    release_id: int | None = None
    if "release" in opts:
        release_id, err = _parse_positive_int(opts["release"], "Release ID")
        if err:
            return None, f"{err}\n{_DISCOGS_USAGE}"

    limit = 10
    if "limit" in opts:
        parsed_limit, err = _parse_positive_int(opts["limit"], "Limit")
        if err or parsed_limit is None or parsed_limit > 100:
            return None, f"Limit must be between 1 and 100.\n{_DISCOGS_USAGE}"
        limit = parsed_limit

    return (
        discogs_discovery_call(
            query=opts.get("query") or None,
            release_id=release_id,
            limit=limit,
            username=opts.get("username") or None,
        ),
        None,
    )


def _build_want_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _WANT_USAGE
    head, opts, err = _parse_head_and_kv(rest, _WANT_USAGE)
    if err or head is None or opts is None:
        return None, err

    release_id, err = _parse_positive_int(head, "Release ID")
    if err or release_id is None:
        return None, f"{err}\n{_WANT_USAGE}"

    allowed = {"notes", "idea", "note", "rating", "username"}
    if err := _validate_allowed_opts(opts, allowed, "want", _WANT_USAGE):
        return None, err

    rating: int | None = None
    if "rating" in opts:
        rating, err = _parse_non_negative_int(opts["rating"], "Rating")
        if err or rating is None or rating > 5:
            return None, "Rating must be an integer between 0 and 5."

    raw_note = opts.get("idea") or opts.get("note")
    note_path = _resolve_idea_note_path(raw_note) if raw_note else None

    return (
        discogs_wantlist_call(
            release_id=release_id,
            notes=opts.get("notes") or None,
            rating=rating,
            username=opts.get("username") or None,
            note_path=note_path,
        ),
        None,
    )


def _build_recs_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    opts, err = _parse_flex_kv(rest, _RECS_USAGE)
    if err or opts is None:
        return None, err
    if err := _validate_allowed_opts(opts, {"count", "limit"}, "recs", _RECS_USAGE):
        return None, err

    count = 10
    if "count" in opts:
        parsed_count, err = _parse_positive_int(opts["count"], "Count")
        if err or parsed_count is None or parsed_count > 100:
            return None, f"Count must be between 1 and 100.\n{_RECS_USAGE}"
        count = parsed_count

    limit = 10
    if "limit" in opts:
        parsed_limit, err = _parse_positive_int(opts["limit"], "Limit")
        if err or parsed_limit is None or parsed_limit > 100:
            return None, f"Limit must be between 1 and 100.\n{_RECS_USAGE}"
        limit = parsed_limit

    return paired_recommendations_call(count=count, limit=limit), None


def _build_metronome_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _METRONOME_USAGE
    head, opts, err = _parse_head_and_kv(rest, _METRONOME_USAGE)
    if err or head is None or opts is None:
        return None, err

    bpm, err = _parse_positive_float(head, "BPM")
    if err or bpm is None:
        return None, f"{err}\n{_METRONOME_USAGE}"

    if err := _validate_allowed_opts(opts, {"time", "bars", "sub", "countin"}, "metronome", _METRONOME_USAGE):
        return None, err

    numerator, denominator = 4, 4
    if "time" in opts:
        num_s, sep, den_s = opts["time"].partition("/")
        if not sep:
            return None, f"Invalid time signature `{opts['time']}` — expected `N/D`.\n{_METRONOME_USAGE}"
        num_v, err = _parse_positive_int(num_s.strip(), "Time signature numerator")
        if err or num_v is None:
            return None, f"{err}\n{_METRONOME_USAGE}"
        den_v, err = _parse_positive_int(den_s.strip(), "Time signature denominator")
        if err or den_v is None:
            return None, f"{err}\n{_METRONOME_USAGE}"
        numerator, denominator = num_v, den_v

    bars = 4
    if "bars" in opts:
        parsed_bars, err = _parse_positive_int(opts["bars"], "Bars")
        if err or parsed_bars is None:
            return None, f"{err}\n{_METRONOME_USAGE}"
        bars = parsed_bars

    sub = 1
    if "sub" in opts:
        parsed_sub, err = _parse_positive_int(opts["sub"], "Subdivisions")
        if err or parsed_sub is None or parsed_sub > 16:
            return None, f"Subdivisions must be between 1 and 16.\n{_METRONOME_USAGE}"
        sub = parsed_sub

    countin = 0
    if "countin" in opts:
        parsed_countin, err = _parse_non_negative_int(opts["countin"], "Count-in bars")
        if err or parsed_countin is None:
            return None, f"{err}\n{_METRONOME_USAGE}"
        countin = parsed_countin

    return (
        metronome_grid_call(
            bpm=bpm,
            bars=bars,
            numerator=numerator,
            denominator=denominator,
            subdivisions=sub,
            count_in_bars=countin,
        ),
        None,
    )


def _build_tap_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _TAP_USAGE
    parts = [p.strip() for p in (rest.split(",") if "," in rest else rest.split()) if p.strip()]
    if len(parts) < 2:
        return None, f"Provide at least 2 tap timestamps in ms.\n{_TAP_USAGE}"
    timestamps: list[float] = []
    for part in parts:
        try:
            timestamps.append(float(part))
        except ValueError:
            return None, f"Invalid timestamp `{part}` — expected numbers in ms.\n{_TAP_USAGE}"
    return metronome_tap_call(timestamps_ms=timestamps), None


def _build_tuner_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, _TUNER_USAGE
    if rest.strip().lower() == "presets":
        return tuner_presets_call(), None

    head, opts, err = _parse_head_and_kv(rest, _TUNER_USAGE)
    if err or head is None or opts is None:
        return None, err

    hz, err = _parse_positive_float(head, "Frequency (Hz)")
    if err or hz is None:
        return None, f"{err}\n{_TUNER_USAGE}"

    if err := _validate_allowed_opts(opts, {"preset"}, "tuner", _TUNER_USAGE):
        return None, err

    return tuner_analyze_call(frequency_hz=hz, preset_name=opts.get("preset") or None), None


def _build_audio_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, f"{_AUDIO_ANALYZE_USAGE}\n{_AUDIO_TRANSCRIBE_USAGE}"
    sub, _, tail = rest.partition(" ")
    sub_l = sub.strip().lower()
    tail = tail.strip()

    if sub_l == "analyze":
        target, opts, err = _parse_head_and_kv(tail, _AUDIO_ANALYZE_USAGE, allow_equals_in_head=True)
        if err or target is None or opts is None:
            return None, err
        if err := _validate_allowed_opts(opts, {"note"}, "audio analyze", _AUDIO_ANALYZE_USAGE):
            return None, err
        wav_path, audio_b64 = _split_audio_source(target)
        return (
            audio_analyze_call(
                wav_path=wav_path,
                audio_base64=audio_b64,
                note_path=opts.get("note") or None,
            ),
            None,
        )

    if sub_l == "transcribe":
        target, opts, err = _parse_head_and_kv(tail, _AUDIO_TRANSCRIBE_USAGE, allow_equals_in_head=True)
        if err or target is None or opts is None:
            return None, err
        allowed = {"title", "instrument", "save", "note"}
        if err := _validate_allowed_opts(opts, allowed, "audio transcribe", _AUDIO_TRANSCRIBE_USAGE):
            return None, err
        save_as_idea = False
        if "save" in opts:
            parsed_save, err = _parse_bool(opts["save"], "Save")
            if err or parsed_save is None:
                return None, f"{err}\n{_AUDIO_TRANSCRIBE_USAGE}"
            save_as_idea = parsed_save
        wav_path, audio_b64 = _split_audio_source(target)
        return (
            audio_transcribe_call(
                wav_path=wav_path,
                audio_base64=audio_b64,
                save_as_idea=save_as_idea,
                idea_title=opts.get("title") or None,
                instrument=opts.get("instrument") or None,
                note_path=opts.get("note") or None,
            ),
            None,
        )

    return None, f"Unknown audio action `{sub_l}`.\n{_AUDIO_ANALYZE_USAGE}\n{_AUDIO_TRANSCRIBE_USAGE}"


def _build_daw_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, f"{_DAW_PARSE_USAGE}\n{_DAW_LINK_USAGE}"
    sub, _, tail = rest.partition(" ")
    sub_l = sub.strip().lower()
    tail = tail.strip()

    if sub_l == "parse":
        file_path, opts, err = _parse_head_and_kv(tail, _DAW_PARSE_USAGE)
        if err or file_path is None or opts is None:
            return None, err
        allowed = {"create", "instrument", "minutes", "daw", "title", "date"}
        if err := _validate_allowed_opts(opts, allowed, "daw parse", _DAW_PARSE_USAGE):
            return None, err
        create_type = opts.get("create")
        if create_type is not None and create_type not in {"idea", "practice"}:
            return None, f"`create` must be `idea` or `practice` (got `{create_type}`).\n{_DAW_PARSE_USAGE}"
        minutes = 30
        if "minutes" in opts:
            parsed_mins, err = _parse_positive_int(opts["minutes"], "Duration (minutes)")
            if err or parsed_mins is None:
                return None, f"{err}\n{_DAW_PARSE_USAGE}"
            minutes = parsed_mins
        date_val: str | None = None
        if "date" in opts:
            if err := _validate_iso_date(opts["date"]):
                return None, f"{err}\n{_DAW_PARSE_USAGE}"
            date_val = opts["date"]
        return (
            daw_parse_call(
                file_path=file_path,
                daw_type=opts.get("daw") or None,
                create_note_type=create_type,
                instrument=opts.get("instrument") or None,
                duration_minutes=minutes,
                date=date_val,
                title=opts.get("title") or None,
            ),
            None,
        )

    if sub_l == "link":
        segments = [s.strip() for s in tail.split("|")]
        if len(segments) < 2 or not segments[0] or not segments[1] or "=" in segments[1]:
            return None, _DAW_LINK_USAGE
        note_path = segments[0]
        project_path = segments[1]
        opts, err = _parse_kv_segments(segments[2:])
        if err or opts is None:
            return None, f"{err}\n{_DAW_LINK_USAGE}"
        if err := _validate_allowed_opts(opts, {"daw", "title", "bpm"}, "daw link", _DAW_LINK_USAGE):
            return None, err
        bpm: float | None = None
        if "bpm" in opts:
            bpm, err = _parse_positive_float(opts["bpm"], "BPM")
            if err:
                return None, f"{err}\n{_DAW_LINK_USAGE}"
        return (
            daw_link_call(
                note_path=note_path,
                project_path=project_path,
                daw_type=opts.get("daw") or None,
                title=opts.get("title") or None,
                bpm=bpm,
            ),
            None,
        )

    return None, f"Unknown daw action `{sub_l}`.\n{_DAW_PARSE_USAGE}\n{_DAW_LINK_USAGE}"


def _build_badges_call(_rest: str) -> tuple[MusicModuleCall | None, str | None]:
    return gamification_badges_call(), None


def _build_goals_list_call(_rest: str) -> tuple[MusicModuleCall | None, str | None]:
    return gamification_goals_list_call(), None


def _build_goal_call(rest: str) -> tuple[MusicModuleCall | None, str | None]:
    if not rest:
        return None, f"{_GOAL_SET_USAGE}\n{_GOAL_UPDATE_USAGE}"
    sub, _, tail = rest.partition(" ")
    sub_l = sub.strip().lower()
    tail = tail.strip()

    if sub_l == "set":
        segments = [s.strip() for s in tail.split("|")]
        if len(segments) < 2 or not segments[0] or not segments[1]:
            return None, _GOAL_SET_USAGE
        title = segments[0]
        metric_name, sep, target_raw = segments[1].partition("=")
        metric = metric_name.strip()
        if not sep or not metric:
            return None, _GOAL_SET_USAGE
        target_value, err = _parse_positive_float(target_raw.strip(), "Goal target")
        if err or target_value is None:
            return None, f"{err}\n{_GOAL_SET_USAGE}"
        opts, err = _parse_kv_segments(segments[2:])
        if err or opts is None:
            return None, f"{err}\n{_GOAL_SET_USAGE}"
        if err := _validate_allowed_opts(opts, {"piece", "instrument", "deadline"}, "goal set", _GOAL_SET_USAGE):
            return None, err
        deadline: str | None = None
        if "deadline" in opts:
            if err := _validate_iso_date(opts["deadline"]):
                return None, f"{err}\n{_GOAL_SET_USAGE}"
            deadline = opts["deadline"]
        return (
            gamification_goal_create_call(
                title=title,
                metric=metric,
                target_value=target_value,
                piece_slug=opts.get("piece") or None,
                instrument=opts.get("instrument") or None,
                deadline=deadline,
            ),
            None,
        )

    if sub_l == "update":
        segments = [s.strip() for s in tail.split("|")]
        if len(segments) < 2 or not segments[0]:
            return None, _GOAL_UPDATE_USAGE
        goal_id = segments[0]
        opts, err = _parse_kv_segments(segments[1:])
        if err or opts is None:
            return None, f"{err}\n{_GOAL_UPDATE_USAGE}"
        if err := _validate_allowed_opts(opts, {"status", "target", "title", "deadline"}, "goal update", _GOAL_UPDATE_USAGE):
            return None, err
        status = opts.get("status")
        if status is not None and status not in {"active", "completed", "paused", "archived"}:
            return None, f"Invalid status `{status}`.\n{_GOAL_UPDATE_USAGE}"
        target_value: float | None = None
        if "target" in opts:
            target_value, err = _parse_positive_float(opts["target"], "Goal target")
            if err:
                return None, f"{err}\n{_GOAL_UPDATE_USAGE}"
        deadline: str | None = None
        if "deadline" in opts:
            if err := _validate_iso_date(opts["deadline"]):
                return None, f"{err}\n{_GOAL_UPDATE_USAGE}"
            deadline = opts["deadline"]
        return (
            gamification_goal_update_call(
                goal_id=goal_id,
                status=status,
                target_value=target_value,
                title=opts.get("title") or None,
                deadline=deadline,
            ),
            None,
        )

    return None, f"Unknown goal action `{sub_l}`.\n{_GOAL_SET_USAGE}\n{_GOAL_UPDATE_USAGE}"


# ---------------------------------------------------------------------------
# Formatters
# ---------------------------------------------------------------------------


def _format_status(data: dict, _call: MusicModuleCall) -> str:
    status = data.get("status", "unknown") if isinstance(data, dict) else "unknown"
    return f"Music module status: `{status}`"


def _format_practice(data: dict, call: MusicModuleCall) -> str:
    path = data.get("path", "?")
    instrument = data.get("instrument", call.payload.get("instrument", "?"))
    minutes = data.get("duration_minutes", call.payload.get("duration_minutes", "?"))
    return f"Logged practice: **{instrument}** ({minutes}m) → `{path}`"


def _format_lesson(data: dict, call: MusicModuleCall) -> str:
    path = data.get("path", "?")
    instructor = data.get("instructor", call.payload.get("instructor", "Self"))
    date_s = data.get("date", "?")
    return f"Logged lesson ({date_s}, {instructor}) → `{path}`"


def _format_idea(data: dict, call: MusicModuleCall) -> str:
    path = data.get("path", "?")
    title = data.get("title", call.payload.get("title", "?"))
    return f"Captured idea **{title}** → `{path}`"


def _format_breakdown(label: str, counts: object) -> str | None:
    if not isinstance(counts, dict) or not counts:
        return None
    items = sorted(counts.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))
    parts = [f"{name} ({minutes}m)" for name, minutes in items]
    return f"{label}: {', '.join(parts)}"


def _format_piece_history(data: dict) -> str:
    slug = data.get("piece_slug", "?")
    total_minutes = data.get("total_minutes", 0)
    session_count = data.get("session_count", 0)
    last_practiced = data.get("last_practiced") or "—"
    lines = [
        f"**Piece History: {slug}**",
        f"Sessions: **{session_count}** | Total: **{total_minutes}m** | Last practiced: `{last_practiced}`",
    ]
    progression = data.get("bpm_progression") or []
    if progression:
        lines.append("**BPM Progression:**")
        shown = progression[:10]
        for entry in shown:
            date_s = entry.get("date", "?")
            bpm = entry.get("bpm")
            target_bpm = entry.get("target_bpm")
            if bpm is not None and target_bpm is not None:
                lines.append(f"- `{date_s}`: {bpm} / {target_bpm} BPM")
            elif bpm is not None:
                lines.append(f"- `{date_s}`: {bpm} BPM")
            elif target_bpm is not None:
                lines.append(f"- `{date_s}`: target {target_bpm} BPM")
            else:
                lines.append(f"- `{date_s}`: (no BPM recorded)")
        if len(progression) > len(shown):
            lines.append(f"... and {len(progression) - len(shown)} more")
    return "\n".join(lines)


def _format_window_history(data: dict) -> str:
    start_date = data.get("start_date", "?")
    end_date = data.get("end_date", "?")
    total_minutes = data.get("total_minutes", 0)
    session_count = data.get("session_count", 0)
    lines = [
        f"**Practice History ({start_date} .. {end_date})**",
        f"Sessions: **{session_count}** | Total: **{total_minutes}m**",
    ]
    if by_instrument := _format_breakdown("By instrument", data.get("minutes_by_instrument")):
        lines.append(by_instrument)
    if by_piece := _format_breakdown("By piece", data.get("minutes_by_piece")):
        lines.append(by_piece)

    sessions = data.get("sessions") or []
    if sessions:
        lines.append("**Sessions:**")
        shown = sessions[:10]
        for session in shown:
            date_s = session.get("date", "?")
            instrument = session.get("instrument", "?")
            minutes = session.get("duration_minutes", session.get("minutes", "?"))
            focus = session.get("focus_area") or session.get("focus")
            suffix = f" [{focus}]" if focus else ""
            lines.append(f"- `{date_s}` — **{instrument}** ({minutes}m){suffix}")
        if len(sessions) > len(shown):
            lines.append(f"... and {len(sessions) - len(shown)} more")
    elif session_count == 0:
        lines.append("No practice sessions in this window.")
    return "\n".join(lines)


def _format_history(data: dict, call: MusicModuleCall) -> str:
    if call.route.endswith("history/piece"):
        return _format_piece_history(data)
    return _format_window_history(data)


def _format_summary_history(data: dict, *, streak_focus: bool = False) -> str:
    current_streak = data.get("current_streak_days", 0)
    longest_streak = data.get("longest_streak_days", 0)
    total_minutes = data.get("total_minutes", 0)
    total_sessions = data.get("total_sessions", 0)
    header = "**Music Practice Streak**" if streak_focus else "**Music Practice Stats**"
    lines = [
        header,
        f"Current streak: **{current_streak}d** | Longest streak: **{longest_streak}d**",
        f"Total: **{total_sessions}** sessions (**{total_minutes}m**)",
    ]
    if by_instrument := _format_breakdown("By instrument", data.get("minutes_by_instrument")):
        lines.append(by_instrument)
    if by_focus := _format_breakdown("By focus", data.get("minutes_by_focus")):
        lines.append(by_focus)
    return "\n".join(lines)


def _format_routine_build(data: dict, payload: dict[str, object]) -> str:
    routine = data.get("routine") if isinstance(data.get("routine"), dict) else {}
    instrument = routine.get("instrument", payload.get("instrument", "?"))
    duration = routine.get("duration_minutes", routine.get("total_minutes", payload.get("duration_minutes", "?")))
    level = routine.get("skill_level", payload.get("skill_level", "?"))
    title = routine.get("title") or routine.get("name") or routine.get("slug") or f"{instrument} ({duration}m)"
    lines = [
        f"**Practice Routine: {title}**",
        f"Instrument: **{instrument}** | Duration: **{duration}m** | Level: `{level}`",
    ]
    blocks = routine.get("blocks") or routine.get("sections") or routine.get("steps") or []
    if isinstance(blocks, list) and blocks:
        lines.append("**Blocks:**")
        for block in blocks:
            if not isinstance(block, dict):
                continue
            b_name = block.get("title") or block.get("name") or block.get("focus") or "Block"
            b_mins = block.get("duration_minutes", block.get("minutes"))
            mins_str = f" ({b_mins}m)" if b_mins is not None else ""
            b_desc = block.get("description") or block.get("notes") or ""
            desc_str = f" — {b_desc}" if b_desc else ""
            lines.append(f"- **{b_name}**{mins_str}{desc_str}")
    if slug := routine.get("slug"):
        lines.append(f"Slug: `{slug}`")
    if saved_path := data.get("saved_path"):
        lines.append(f"Saved → `{saved_path}`")
    return "\n".join(lines)


def _format_routine_plan(data: dict, payload: dict[str, object]) -> str:
    plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
    instrument = plan.get("instrument", payload.get("instrument", "?"))
    weeks_val = plan.get("weeks", payload.get("weeks", "?"))
    sessions_val = plan.get("sessions_per_week", payload.get("sessions_per_week", "?"))
    mins_val = plan.get("session_duration_minutes", payload.get("session_duration_minutes", "?"))
    title = plan.get("title") or f"{instrument} {weeks_val}-Week Plan"
    lines = [
        f"**Multi-Week Plan: {title}**",
        f"Schedule: **{weeks_val}w** × **{sessions_val} sessions/wk** (**{mins_val}m** each)",
    ]
    week_entries = plan.get("weekly_plans") or plan.get("weeks_detail") or []
    if isinstance(week_entries, list) and week_entries:
        for wk in week_entries[:6]:
            if not isinstance(wk, dict):
                continue
            wk_num = wk.get("week_number", wk.get("week", "?"))
            wk_focus = wk.get("theme") or wk.get("focus") or ""
            suffix = f" — {wk_focus}" if wk_focus else ""
            lines.append(f"- Week {wk_num}{suffix}")
    if saved_path := data.get("saved_path"):
        lines.append(f"Saved → `{saved_path}`")
    return "\n".join(lines)


def _format_routine(data: dict, call: MusicModuleCall) -> str:
    if call.route.endswith("routine/feedback"):
        slug = data.get("routine_slug", call.payload.get("routine_slug", "?"))
        path = data.get("path", "?")
        rating = call.payload.get("rating")
        rating_str = f" (rating: {rating}/5)" if rating is not None else ""
        return f"Recorded routine feedback for `{slug}`{rating_str} → `{path}`"
    if call.route.endswith("routine/plan"):
        return _format_routine_plan(data, call.payload)
    return _format_routine_build(data, call.payload)


def _format_routine_list(data: dict, _call: MusicModuleCall) -> str:
    routines = data.get("routines") if isinstance(data, dict) else None
    if not isinstance(routines, list) or not routines:
        return "No saved practice routines found."
    lines = [f"**Saved Practice Routines ({len(routines)})**"]
    shown = routines[:15]
    for item in shown:
        if not isinstance(item, dict):
            continue
        slug = item.get("slug") or item.get("id") or "?"
        title = item.get("title") or item.get("name") or slug
        instrument = item.get("instrument")
        duration = item.get("duration_minutes", item.get("minutes"))
        level = item.get("skill_level")
        meta = [p for p in (instrument, f"{duration}m" if duration is not None else None, level) if p]
        meta_str = f" ({', '.join(str(p) for p in meta)})" if meta else ""
        lines.append(f"- `{slug}` — **{title}**{meta_str}")
    if len(routines) > len(shown):
        lines.append(f"... and {len(routines) - len(shown)} more")
    return "\n".join(lines)


def _format_mbid_rec(item: dict) -> str | None:
    mbid = item.get("recording_mbid")
    if not mbid:
        return None
    score = item.get("score")
    score_str = f" (score {float(score):.2f})" if isinstance(score, (int, float)) else ""
    return f"- [Recording `{str(mbid)[:8]}`](https://musicbrainz.org/recording/{mbid}){score_str}"


def _format_listens(data: dict, _call: MusicModuleCall) -> str:
    status = data.get("status", "ok")
    listens = data.get("listens") or []
    recs = data.get("recommendations") or []
    if not listens and not recs:
        err = data.get("error")
        return f"ListenBrainz ({status}): {err or 'no recent listens found.'}"
    lines = [f"**ListenBrainz Discovery** (`{status}`)"]
    if listens:
        lines.append("**Recent Listens:**")
        for item in listens[:8]:
            artist = item.get("artist_name") or item.get("artist") or "?"
            track = item.get("track_name") or item.get("track") or "?"
            lines.append(f"- **{track}** — {artist}")
    if recs:
        lines.append("**Recommendations:**")
        for item in recs[:5]:
            artist = item.get("artist_name") or item.get("artist")
            track = item.get("recording_name") or item.get("track_name") or item.get("title")
            if artist or track:
                lines.append(f"- **{track or '?'}** — {artist or '?'}")
            else:
                mbid_line = _format_mbid_rec(item)
                if mbid_line:
                    lines.append(mbid_line)
    return "\n".join(lines)


def _format_enrich(data: dict, call: MusicModuleCall) -> str:
    note_path = data.get("note_path", call.payload.get("note_path", "?"))
    count = data.get("listen_count", 0)
    status = data.get("status", "ok")
    return f"Enriched `{note_path}` with **{count}** ListenBrainz listen(s) (`{status}`)."


def _format_discogs(data: dict, _call: MusicModuleCall) -> str:
    status = data.get("status", "ok")
    results = (
        data.get("similar_releases")
        or data.get("results")
        or data.get("releases")
        or data.get("wantlist")
        or []
    )
    if not results:
        err = data.get("error")
        return f"Discogs ({status}): {err or 'no releases found.'}"
    lines = [f"**Discogs Discovery** (`{status}`)"]
    for item in results[:10]:
        if not isinstance(item, dict):
            continue
        rid = item.get("id") or item.get("release_id") or "?"
        title = item.get("title") or "?"
        artists = item.get("artists")
        artists_str = (
            ", ".join(str(a) for a in artists if a)
            if isinstance(artists, list)
            else ""
        )
        year = item.get("year")
        yr_str = f" ({year})" if year else ""
        if artists_str and artists_str.lower() not in str(title).lower():
            lines.append(f"- `{rid}` — **{title}** — {artists_str}{yr_str}")
        else:
            lines.append(f"- `{rid}` — **{title}**{yr_str}")
    return "\n".join(lines)


def _format_want(data: dict, call: MusicModuleCall) -> str:
    rid = call.payload.get("release_id", "?")
    added = data.get("added", True)
    verb = "Added" if added else "Updated"
    note_path = data.get("note_path")
    suffix = f" and linked to `{note_path}`" if note_path else ""
    return f"{verb} Discogs release `{rid}` in wantlist{suffix}."


def _format_recs(data: dict, _call: MusicModuleCall) -> str:
    status = data.get("status", "ok")
    recs = (
        data.get("paired_releases")
        or data.get("paired")
        or data.get("recommendations")
        or []
    )
    if not recs:
        err = data.get("error")
        return f"Paired Recommendations ({status}): {err or 'none found.'}"
    lines = [f"**Paired Recommendations** (`{status}`)"]
    for item in recs[:8]:
        if not isinstance(item, dict):
            continue
        title = item.get("title") or item.get("release_title") or item.get("track_name")
        artist = item.get("artist") or item.get("artist_name")
        rid = item.get("release_id") or item.get("discogs_id") or item.get("id")
        if title:
            if artist:
                rid_str = f" (`{rid}`)" if rid else ""
                lines.append(f"- **{title}** — {artist}{rid_str}")
            else:
                meta_parts = []
                if item.get("year"):
                    meta_parts.append(str(item["year"]))
                fmt = item.get("format")
                if isinstance(fmt, list) and fmt:
                    meta_parts.append(str(fmt[0]))
                meta_str = f" ({', '.join(meta_parts)})" if meta_parts else ""
                tag = item.get("matched_style") or item.get("matched_genre")
                paired_from = item.get("paired_from")
                if tag and paired_from:
                    from_str = f" *({tag} · from: {paired_from})*"
                elif tag:
                    from_str = f" *({tag})*"
                elif paired_from:
                    from_str = f" *(from: {paired_from})*"
                else:
                    from_str = ""
                prefix = f"`{rid}` — " if rid else ""
                lines.append(f"- {prefix}**{title}**{meta_str}{from_str}")
            continue
        mbid_line = _format_mbid_rec(item)
        if mbid_line:
            lines.append(mbid_line)
    return "\n".join(lines)


def _format_metronome(data: dict, _call: MusicModuleCall) -> str:
    bpm = data.get("bpm", "?")
    ts = data.get("time_signature", "4/4")
    bars = data.get("bars", "?")
    sub = data.get("subdivisions", 1)
    count_in = data.get("count_in_bars", 0)
    events = data.get("events") or []
    return (
        f"**Metronome Grid**: **{bpm} BPM** | `{ts}` | **{bars}** bars "
        f"(sub={sub}, count-in={count_in}) — **{len(events)}** beat events"
    )


def _format_tap(data: dict, _call: MusicModuleCall) -> str:
    bpm = data.get("bpm", "?")
    avg_ms = data.get("average_interval_ms", "?")
    taps = data.get("tap_count", "?")
    conf = data.get("confidence", "?")
    return f"**Tap Tempo**: **{bpm} BPM** (avg `{avg_ms}ms`, taps={taps}, confidence={conf})"


def _format_tuner(data: dict, call: MusicModuleCall) -> str:
    if call.route.endswith("tuner/presets"):
        presets = data.get("presets") or []
        if not presets:
            return "No tuner presets available."
        lines = [f"**Tuner Presets** (A4={data.get('a4_hz', 440.0)} Hz)"]
        for p in presets[:15]:
            strings = ", ".join(str(s) for s in (p.get("strings") or []))
            lines.append(f"- `{p.get('name', '?')}` ({p.get('instrument', '?')}): {strings}")
        return "\n".join(lines)

    if not data.get("detected", False):
        return "No clear pitch detected."
    note = data.get("full_name") or data.get("note_name") or "?"
    hz = data.get("frequency_hz", "?")
    cents = data.get("cents_offset")
    cents_str = f"{cents:+.1f} cents" if isinstance(cents, (int, float)) else "?"
    status = "in tune" if data.get("in_tune") else "off pitch"
    lines = [f"**Tuner**: **{note}** (`{hz} Hz`, {cents_str} — {status})"]
    if nearest := data.get("nearest_string"):
        if isinstance(nearest, dict):
            s_name = nearest.get("string") or nearest.get("note") or "?"
            s_cents = nearest.get("cents_offset")
            s_c_str = f" ({s_cents:+.1f}c)" if isinstance(s_cents, (int, float)) else ""
            lines.append(f"Nearest string: `{s_name}`{s_c_str}")
    return "\n".join(lines)


def _format_audio(data: dict, call: MusicModuleCall) -> str:
    if call.route.endswith("audio/transcribe"):
        key = data.get("estimated_key", "?")
        conf = data.get("key_confidence", "?")
        chords = " ".join(str(c) for c in (data.get("chord_grid") or [])[:12]) or "—"
        abc = (data.get("abc_notation") or "").strip().splitlines()
        abc_preview = abc[-1] if abc else "—"
        lines = [
            f"**Audio Transcription**: Key **{key}** (conf={conf})",
            f"Chords: `{chords}`",
            f"ABC: `{abc_preview}`",
        ]
        if idea_path := data.get("idea_path"):
            lines.append(f"Saved idea → `{idea_path}`")
        if note_path := data.get("note_path"):
            lines.append(f"Attached → `{note_path}`")
        return "\n".join(lines)

    dur = data.get("duration_seconds", "?")
    sr = data.get("sample_rate", "?")
    rms = data.get("rms_dbfs", "?")
    peak = data.get("peak_dbfs", "?")
    dom_note = data.get("dominant_note") or "—"
    dom_hz = data.get("dominant_frequency_hz")
    bpm = data.get("estimated_bpm")
    lines = [
        f"**Audio Analysis**: {dur}s @ {sr} Hz | RMS `{rms} dBFS` | Peak `{peak} dBFS`",
        f"Dominant pitch: **{dom_note}**" + (f" (`{dom_hz} Hz`)" if dom_hz else "")
        + (f" | Est. BPM: **{bpm}**" if bpm else ""),
    ]
    if data.get("clipping_detected"):
        lines.append(f"Warning: clipping detected ({data.get('clipped_samples', 0)} samples).")
    if note_path := data.get("note_path"):
        lines.append(f"Attached → `{note_path}`")
    return "\n".join(lines)


def _format_daw(data: dict, call: MusicModuleCall) -> str:
    if call.route.endswith("daw/link"):
        note_path = data.get("note_path", call.payload.get("note_path", "?"))
        daw_type = data.get("daw_type", "?")
        project = data.get("project", "?")
        return f"Linked `{project}` ({daw_type}) → `{note_path}`"

    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    title = meta.get("title") or "Untitled"
    daw_type = meta.get("daw_type") or "?"
    bpm = meta.get("bpm")
    key = meta.get("key")
    tracks = meta.get("track_count", 0)
    plugins = meta.get("plugin_count", 0)
    details = [p for p in (f"{bpm} BPM" if bpm else None, key, f"{tracks} tracks", f"{plugins} plugins") if p]
    lines = [f"**DAW Project: {title}** ({daw_type}) — {', '.join(details)}"]
    if note_path := data.get("note_path"):
        note_type = data.get("note_type", "note")
        lines.append(f"Created {note_type} → `{note_path}`")
    return "\n".join(lines)


def _format_badges(data: dict, _call: MusicModuleCall) -> str:
    earned = data.get("earned_badges") or []
    in_prog = data.get("in_progress_badges") or []
    total = data.get("total_badges", len(earned) + len(in_prog))
    lines = [f"**Practice Badges ({len(earned)}/{total} earned)**"]
    if earned:
        lines.append("**Earned:**")
        for b in earned[:10]:
            lines.append(f"- **{b.get('name', b.get('id', '?'))}** — {b.get('description', '')}")
    if in_prog:
        lines.append("**In Progress:**")
        for b in in_prog[:5]:
            lines.append(f"- {b.get('name', b.get('id', '?'))} ({b.get('progress_pct', 0):.0f}%)")
    return "\n".join(lines)


def _format_goals_list(data: dict, _call: MusicModuleCall) -> str:
    goals = data.get("goals") or []
    if not goals:
        return "No practice goals set. Use `:music goal set ...` to create one."
    lines = [f"**Practice Goals ({len(goals)})**"]
    for g in goals[:15]:
        gid = g.get("goal_id", "?")
        title = g.get("title", gid)
        cur = g.get("current_value", 0)
        tgt = g.get("target_value", "?")
        metric = g.get("metric", "")
        status = g.get("status", "active")
        lines.append(f"- `{gid}` — **{title}**: {cur}/{tgt} `{metric}` [{status}]")
    return "\n".join(lines)


def _format_goal_mutation(data: dict, call: MusicModuleCall) -> str:
    goal = data.get("goal") if isinstance(data.get("goal"), dict) else {}
    gid = goal.get("goal_id", call.payload.get("goal_id", "?"))
    title = goal.get("title", gid)
    status = goal.get("status", "active")
    path = data.get("path", "?")
    verb = "Updated" if call.route.endswith("goals/update") else "Saved"
    return f"{verb} goal `{gid}` (**{title}**, {status}) → `{path}`"


# ---------------------------------------------------------------------------
# Table-driven registry & single execution seam
# ---------------------------------------------------------------------------

BuilderFn = Callable[[str], tuple[MusicModuleCall | None, str | None]]
FormatterFn = Callable[[dict, MusicModuleCall], str]


@dataclass(frozen=True)
class _SubcommandSpec:
    build: BuilderFn
    format: FormatterFn


_SUBCOMMANDS: dict[str, _SubcommandSpec] = {
    "status": _SubcommandSpec(_build_status_call, _format_status),
    "practice": _SubcommandSpec(_build_practice_call, _format_practice),
    "log": _SubcommandSpec(_build_practice_call, _format_practice),
    "lesson": _SubcommandSpec(_build_lesson_call, _format_lesson),
    "idea": _SubcommandSpec(_build_idea_call, _format_idea),
    "history": _SubcommandSpec(_build_history_call, _format_history),
    "stats": _SubcommandSpec(
        _build_summary_call,
        lambda data, _call: _format_summary_history(data, streak_focus=False),
    ),
    "streak": _SubcommandSpec(
        _build_summary_call,
        lambda data, _call: _format_summary_history(data, streak_focus=True),
    ),
    "routines": _SubcommandSpec(_build_routines_list_call, _format_routine_list),
    "routine": _SubcommandSpec(_build_routine_call, _format_routine),
    "listens": _SubcommandSpec(_build_listens_call, _format_listens),
    "enrich": _SubcommandSpec(_build_enrich_call, _format_enrich),
    "discogs": _SubcommandSpec(_build_discogs_call, _format_discogs),
    "want": _SubcommandSpec(_build_want_call, _format_want),
    "recs": _SubcommandSpec(_build_recs_call, _format_recs),
    "metronome": _SubcommandSpec(_build_metronome_call, _format_metronome),
    "tap": _SubcommandSpec(_build_tap_call, _format_tap),
    "tuner": _SubcommandSpec(_build_tuner_call, _format_tuner),
    "audio": _SubcommandSpec(_build_audio_call, _format_audio),
    "daw": _SubcommandSpec(_build_daw_call, _format_daw),
    "badges": _SubcommandSpec(_build_badges_call, _format_badges),
    "goals": _SubcommandSpec(_build_goals_list_call, _format_goals_list),
    "goal": _SubcommandSpec(_build_goal_call, _format_goal_mutation),
}


def _extract_http_detail(exc: httpx.HTTPStatusError) -> str:
    try:
        data = exc.response.json()
        if isinstance(data, dict) and "detail" in data:
            return str(data["detail"])
    except Exception:
        pass
    return exc.response.text


async def _execute_call(
    call: MusicModuleCall,
    *,
    sentinel_client,
    http_client: httpx.AsyncClient,
    core_url: str,
    api_key: str,
) -> dict:
    if call.method == "GET":
        kwargs: dict[str, object] = {
            "headers": {"X-Sentinel-Key": api_key},
            "timeout": 15.0,
        }
        if call.payload:
            kwargs["params"] = call.payload
        resp = await http_client.get(
            f"{core_url.rstrip('/')}/{call.route.lstrip('/')}",
            **kwargs,
        )
        resp.raise_for_status()
        return resp.json()
    return await sentinel_client.post_to_module(call.route, call.payload, http_client)


async def dispatch_music(
    *,
    args: str,
    user_id: str,
    sentinel_client,
    http_client: httpx.AsyncClient,
    core_url: str,
    api_key: str,
    channel=None,
    author_display_name: str | None = None,
) -> str:
    """Parse and dispatch ``:music <subcommand> ...``."""
    _ = (user_id, channel, author_display_name)
    trimmed = (args or "").strip()
    if not trimmed:
        return MUSIC_HELP

    subcmd, _, rest = trimmed.partition(" ")
    subcmd_l = subcmd.lower()
    rest = rest.strip()

    if subcmd_l == "help":
        return MUSIC_HELP

    spec = _SUBCOMMANDS.get(subcmd_l)
    if spec is None:
        return f"Unknown music subcommand `{subcmd_l}`. Try `:music help`."

    call, err = spec.build(rest)
    if err or call is None:
        return err or MUSIC_HELP

    try:
        data = await _execute_call(
            call,
            sentinel_client=sentinel_client,
            http_client=http_client,
            core_url=core_url,
            api_key=api_key,
        )
    except httpx.HTTPStatusError as exc:
        detail = _extract_http_detail(exc)
        logger.warning("Music module HTTP %d on %s: %s", exc.response.status_code, call.route, detail)
        return f"Music module error (HTTP {exc.response.status_code}): {detail}"
    except httpx.ConnectError:
        logger.warning("Cannot reach music module at %s", call.route)
        return "Cannot reach the Music module. Is sentinel-core running?"
    except httpx.TimeoutException:
        logger.warning("Music module request timed out on %s", call.route)
        return "Music module request timed out. Try again."
    except Exception as exc:
        logger.warning("Music command failed on %s: %s", call.route, exc)
        return f"Music command failed: {exc}"

    return spec.format(data, call)
