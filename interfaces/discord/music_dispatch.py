"""Discord ``:music`` command parser, dispatcher, and response formatter."""
from __future__ import annotations

import datetime
import logging

import httpx

from music_contract import (
    MusicModuleCall,
    healthz_call,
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
  Options: `key=`, `bpm=`, `time=`, `chords=`, `melody=`, `instrument=`, `pieces=`, `sessions=`, `notes=`"""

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
    # idea
    path = data.get("path", "?")
    title = data.get("title", call.payload.get("title", "?"))
    return f"Captured idea **{title}** → `{path}`"
