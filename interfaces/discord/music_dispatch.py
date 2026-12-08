"""Discord ``:music`` command parser, dispatcher, and response formatter."""
from __future__ import annotations

import datetime
import logging

import httpx

from music_contract import (
    MusicModuleCall,
    healthz_call,
    history_piece_call,
    history_summary_call,
    history_window_call,
    idea_capture_call,
    lesson_log_call,
    practice_log_call,
)

logger = logging.getLogger(__name__)

MUSIC_HELP = """\
**Music Module Commands** (`:music ...`)
`:music help` — show this usage guide
`:music status` — check music module health
`:music practice <instrument> | <minutes> [| key=value ...]`
  Options: `pieces=Name@118/128,Other`, `focus=`, `mood=`, `energy=` (1-5), `goal=`, `reflection=`, `audio=`, `notes=`, `date=YYYY-MM-DD`
`:music lesson <topics comma-separated> [| key=value ...]`
  Options: `instructor=`, `instrument=`, `assignments=`, `pieces=`, `notes=`, `date=YYYY-MM-DD`
`:music idea <title> [| key=value ...]`
  Options: `key=`, `bpm=`, `time=`, `chords=`, `melody=`, `instrument=`, `pieces=`, `sessions=`, `notes=`
`:music history [piece | days=N | YYYY-MM-DD..YYYY-MM-DD]` — view piece or window practice history (default: last 7 days)
`:music stats` — view overall practice stats and streak
`:music streak` — view current and longest practice streaks"""

_PRACTICE_USAGE = (
    "Usage: `:music practice <instrument> | <minutes> "
    "[| pieces=Name@118/128,Other | focus=... | mood=... | energy=1..5 | "
    "goal=... | reflection=... | audio=... | notes=... | date=YYYY-MM-DD]`"
)
_LESSON_USAGE = (
    "Usage: `:music lesson <topics comma-separated> "
    "[| instructor=... | instrument=... | assignments=a,b | pieces=p1,p2 | "
    "notes=... | date=YYYY-MM-DD]`"
)
_IDEA_USAGE = (
    "Usage: `:music idea <title> "
    "[| key=... | bpm=... | time=4/4 | chords=a,b | melody=... | "
    "instrument=... | pieces=p1,p2 | sessions=s1,s2 | notes=...]`"
)
_HISTORY_USAGE = "Usage: `:music history [piece | days=N | YYYY-MM-DD..YYYY-MM-DD]`"


def _split_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_kv_segments(segments: list[str]) -> tuple[dict[str, str] | None, str | None]:
    """Parse ``key=value`` pipe segments; return ``(opts, error_msg)``."""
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


def _parse_positive_int(raw: str, label: str) -> tuple[int | None, str | None]:
    try:
        value = int(raw)
    except ValueError:
        return None, f"{label} must be a positive integer (got `{raw}`)."
    if value <= 0:
        return None, f"{label} must be greater than 0 (got `{raw}`)."
    return value, None


def _validate_iso_date(raw: str) -> str | None:
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return f"Invalid date `{raw}` — expected ISO `YYYY-MM-DD`."
    return None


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

    allowed = {"pieces", "focus", "mood", "energy", "goal", "reflection", "audio", "notes", "date"}
    unknown = sorted(set(opts) - allowed)
    if unknown:
        return None, f"Unknown practice option(s): {', '.join(unknown)}.\n{_PRACTICE_USAGE}"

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
    unknown = sorted(set(opts) - allowed)
    if unknown:
        return None, f"Unknown lesson option(s): {', '.join(unknown)}.\n{_LESSON_USAGE}"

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

    allowed = {"key", "bpm", "time", "chords", "melody", "instrument", "pieces", "sessions", "notes"}
    unknown = sorted(set(opts) - allowed)
    if unknown:
        return None, f"Unknown idea option(s): {', '.join(unknown)}.\n{_IDEA_USAGE}"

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
        err = _validate_iso_date(start_s)
        if err:
            return None, f"{err}\n{_HISTORY_USAGE}"
        err = _validate_iso_date(end_s)
        if err:
            return None, f"{err}\n{_HISTORY_USAGE}"
        if datetime.date.fromisoformat(start_s) > datetime.date.fromisoformat(end_s):
            return None, f"Start date `{start_s}` must not be after end date `{end_s}`.\n{_HISTORY_USAGE}"
        return history_window_call(start_date=start_s, end_date=end_s), None

    return history_piece_call(piece=rest), None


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
    by_instrument = _format_breakdown("By instrument", data.get("minutes_by_instrument"))
    if by_instrument:
        lines.append(by_instrument)
    by_piece = _format_breakdown("By piece", data.get("minutes_by_piece"))
    if by_piece:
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
    by_instrument = _format_breakdown("By instrument", data.get("minutes_by_instrument"))
    if by_instrument:
        lines.append(by_instrument)
    by_focus = _format_breakdown("By focus", data.get("minutes_by_focus"))
    if by_focus:
        lines.append(by_focus)
    return "\n".join(lines)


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
        resp = await http_client.get(
            f"{core_url.rstrip('/')}/{call.route.lstrip('/')}",
            headers={"X-Sentinel-Key": api_key},
            timeout=15.0,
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

    call: MusicModuleCall | None = None
    if subcmd_l == "status":
        call = healthz_call()
    elif subcmd_l == "practice":
        call, err = _build_practice_call(rest)
        if err:
            return err
    elif subcmd_l == "lesson":
        call, err = _build_lesson_call(rest)
        if err:
            return err
    elif subcmd_l == "idea":
        call, err = _build_idea_call(rest)
        if err:
            return err
    elif subcmd_l == "history":
        call, err = _build_history_call(rest)
        if err:
            return err
    elif subcmd_l in {"stats", "streak"}:
        call = history_summary_call()
    else:
        return f"Unknown music subcommand `{subcmd_l}`. Try `:music help`."

    assert call is not None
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

    if subcmd_l == "status":
        status = data.get("status", "unknown") if isinstance(data, dict) else "unknown"
        return f"Music module status: `{status}`"
    if subcmd_l == "practice":
        path = data.get("path", "?")
        instrument = data.get("instrument", call.payload.get("instrument", "?"))
        minutes = data.get("duration_minutes", call.payload.get("duration_minutes", "?"))
        return f"Logged practice: **{instrument}** ({minutes}m) → `{path}`"
    if subcmd_l == "lesson":
        path = data.get("path", "?")
        instructor = data.get("instructor", call.payload.get("instructor", "Self"))
        date_s = data.get("date", "?")
        return f"Logged lesson ({date_s}, {instructor}) → `{path}`"
    if subcmd_l == "history":
        if call.route.endswith("history/piece"):
            return _format_piece_history(data)
        return _format_window_history(data)
    if subcmd_l in {"stats", "streak"}:
        return _format_summary_history(data, streak_focus=(subcmd_l == "streak"))
    # idea
    path = data.get("path", "?")
    title = data.get("title", call.payload.get("title", "?"))
    return f"Captured idea **{title}** → `{path}`"
