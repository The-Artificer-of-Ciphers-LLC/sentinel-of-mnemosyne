from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Protocol

from app.foundry_import_state_ledger import (
    load_imported_keys,
    load_projection_state_dict,
    save_imported_keys,
    state_path_for_inbox,
)
from app.foundry_stats import (
    CampaignStats,
    classify_foundry_record,
    is_importable_foundry_record,
    strip_html,
)
from app.rpg_system import PF2E_NAMESPACE

try:
    import plyvel  # type: ignore
except Exception:  # pragma: no cover - dependency/runtime specific
    plyvel = None


class _ObsidianLike(Protocol):
    async def put_note(self, path: str, content: str) -> None: ...


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_IMPORTED_SUFFIX_RE = re.compile(r"_imported(?:_\d+)?$")


def _strip_html(text: str) -> str:
    return strip_html(text)


def _classify(record: dict) -> str:
    return classify_foundry_record(record)


def _speaker(record: dict) -> str:
    speaker = record.get("speaker")
    if isinstance(speaker, dict):
        alias = speaker.get("alias")
        if alias:
            return str(alias)
    return "Unknown"


def _is_nedb_chat_record(record: dict) -> bool:
    return is_importable_foundry_record(record)


def _probe_nedb_file(path: Path, max_lines: int = 50) -> tuple[int, int]:
    valid = 0
    seen = 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return (0, 0)
    for line in lines[:max_lines]:
        line = line.strip()
        if not line:
            continue
        seen += 1
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if _is_nedb_chat_record(record):
            valid += 1
    return (valid, seen)


def _is_imported_name(name: str) -> bool:
    return bool(_IMPORTED_SUFFIX_RE.search(name))


def _find_nedb_chatlog_file(
    inbox: Path, *, include_imported: bool = False
) -> Path | None:
    candidates = [
        p
        for p in sorted(inbox.iterdir())
        if p.is_file() and (include_imported or not _is_imported_name(p.name))
    ]
    best: tuple[Path, int, int] | None = None
    for p in candidates:
        valid, seen = _probe_nedb_file(p)
        if valid == 0:
            continue
        if best is None or valid > best[1]:
            best = (p, valid, seen)
    return best[0] if best is not None else None


def _read_leveldb_records(db_path: Path, limit: int | None) -> list[dict]:
    records: list[dict] = []
    db = plyvel.DB(str(db_path), create_if_missing=False)
    try:
        for key, value in db:
            if not key.startswith(b"!messages!"):
                continue
            try:
                record = json.loads(value.decode("utf-8"))
            except Exception:
                continue
            if _is_nedb_chat_record(record):
                records.append(record)
                if limit is not None and len(records) >= limit:
                    break
    finally:
        db.close()
    return records


def _load_nedb_records_from_leveldb_dir(
    inbox: Path, limit: int | None, *, include_imported: bool = False
) -> list[dict]:
    if plyvel is None:
        raise RuntimeError("plyvel is required for Foundry LevelDB chat import")

    if not include_imported:
        try:
            return _read_leveldb_records(inbox, limit)
        except Exception as exc:
            msg = str(exc)
            if "LOCK" not in msg and "Read-only file system" not in msg:
                raise

    with tempfile.TemporaryDirectory(prefix="foundry-leveldb-") as tmpdir:
        tmp = Path(tmpdir)
        for p in inbox.iterdir():
            if not p.is_file():
                continue
            if not include_imported and _is_imported_name(p.name):
                continue
            target_name = _IMPORTED_SUFFIX_RE.sub("", p.name) if include_imported else p.name
            if not (
                target_name == "CURRENT"
                or target_name.startswith("MANIFEST-")
                or Path(target_name).suffix.lower() in {".ldb", ".log"}
                or target_name == "LOCK"
            ):
                continue
            shutil.copy2(p, tmp / target_name)
        return _read_leveldb_records(tmp, limit)


def _looks_like_leveldb_dir(inbox: Path, *, include_imported: bool = False) -> bool:
    names = {
        (_IMPORTED_SUFFIX_RE.sub("", p.name) if include_imported else p.name)
        for p in inbox.iterdir()
        if p.is_file()
    }
    if "CURRENT" in names:
        return True
    if any(n.startswith("MANIFEST-") for n in names):
        return True
    if any(n.endswith(".ldb") for n in names):
        return True
    return False


def load_foundry_inbox_records(
    inbox_dir: str,
    *,
    limit: int | None = None,
    include_imported: bool = False,
    allowed_roots: tuple[str | Path, ...] | None = None,
) -> tuple[list[dict], str, bool]:
    """Load valid Foundry records from a NeDB or LevelDB inbox without mutating files."""
    inbox = _resolve_inbox_dir(inbox_dir, allowed_roots=allowed_roots)
    if not inbox.exists() or not inbox.is_dir():
        raise FileNotFoundError(f"inbox dir does not exist: {inbox_dir}")

    messages_db = _find_nedb_chatlog_file(inbox, include_imported=include_imported)
    if messages_db is not None:
        records: list[dict] = []
        for line in messages_db.read_text(encoding="utf-8").splitlines():
            if limit is not None and len(records) >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if _is_nedb_chat_record(record):
                records.append(record)
        return records, str(messages_db), False

    if _looks_like_leveldb_dir(inbox, include_imported=include_imported):
        records = _load_nedb_records_from_leveldb_dir(
            inbox, limit, include_imported=include_imported
        )
        return records, f"leveldb://{inbox}", True

    raise FileNotFoundError(f"no NeDB-style Foundry chat file found in inbox dir: {inbox}")


def _mark_imported(path: Path) -> Path:
    dst = path.with_name(f"{path.name}_imported")
    suffix = 1
    while dst.exists():
        dst = path.with_name(f"{path.name}_imported_{suffix}")
        suffix += 1
    path.rename(dst)
    return dst


def _mark_leveldb_dir_imported(inbox: Path) -> list[str]:
    renamed: list[str] = []
    candidates = [
        p for p in sorted(inbox.iterdir())
        if p.is_file()
        and not _is_imported_name(p.name)
        and (p.name == "CURRENT" or p.name.startswith("MANIFEST-") or p.suffix.lower() in {".ldb", ".log"})
    ]
    for p in candidates:
        renamed.append(str(_mark_imported(p)))
    return renamed


def _dedupe_state_path(inbox: Path) -> Path:
    return state_path_for_inbox(inbox)


def _load_dedupe_keys(inbox: Path) -> set[str]:
    return load_imported_keys(inbox)


def _load_projection_state(path: Path) -> dict[str, set[str]]:
    """Load the in-place state file shared with foundry_memory_projection.

    Re-export shim so plan-37-12 callers (and the plan-37-03 backcompat test)
    can import this loader from `app.foundry_chat_import` without depending
    on the projection module symbol.

    Returns a dict with three set[str] buckets:
      - imported_keys: legacy importer dedupe set
      - player_projection_keys: per-player-target projection dedupe set
      - npc_projection_keys: per-NPC-target projection dedupe set

    Pre-Phase-37 state files (only `imported_keys`) load cleanly with empty
    projection sets — no exceptions, no KeyError.
    """
    return load_projection_state_dict(path)


def _save_dedupe_keys(inbox: Path, keys: set[str]) -> None:
    """Legacy single-array writer — preserved as a thin wrapper over the ledger.

    When projection state is also tracked on disk, the importer must NOT trample
    the projection arrays. Read-then-merge keeps all three buckets intact.
    """
    save_imported_keys(inbox, keys)


def _message_key(record: dict) -> str:
    if isinstance(record.get("_id"), str) and record["_id"]:
        return f"id:{record['_id']}"
    timestamp = str(record.get("timestamp", ""))
    speaker = _speaker(record)
    content = _strip_html(str(record.get("content", "")))
    return f"fallback:{timestamp}|{speaker}|{content}"


def dedupe_foundry_import_note(markdown: str) -> tuple[str, int]:
    lines = markdown.splitlines()
    out: list[str] = []
    seen: set[str] = set()
    removed = 0
    in_table = False
    for line in lines:
        if line.strip() == "| class | speaker | content |":
            in_table = True
            out.append(line)
            continue
        if in_table and line.strip().startswith("| ---"):
            out.append(line)
            continue
        if in_table and line.strip().startswith("|") and line.strip().endswith("|"):
            key = line.strip()
            if key in seen:
                removed += 1
                continue
            seen.add(key)
        out.append(line)
    return "\n".join(out) + ("\n" if markdown.endswith("\n") else ""), removed


def _default_inbox_roots() -> tuple[str, ...]:
    configured = os.environ.get("PATHFINDER_ALLOWED_INBOX_ROOTS", "")
    if configured.strip():
        return tuple(p.strip() for p in configured.split(os.pathsep) if p.strip())
    return (
        "/vault",
        "/tmp",
        tempfile.gettempdir(),
    )


def _resolve_inbox_dir(
    inbox_dir: str,
    allowed_roots: tuple[str | Path, ...] | None = None,
) -> Path:
    if not inbox_dir or "\x00" in inbox_dir:
        raise ValueError("inbox_dir must be a non-empty path without null bytes")
    if ".." in Path(inbox_dir).parts:
        raise ValueError(
            f"inbox_dir must not contain '..' traversal segments: {inbox_dir}"
        )

    resolved = os.path.realpath(inbox_dir)
    roots = allowed_roots if allowed_roots is not None else _default_inbox_roots()
    for candidate_root in roots:
        base = os.path.realpath(str(candidate_root))
        if resolved == base:
            return Path(base)
        if resolved.startswith(base + os.sep):
            return Path(resolved)

    raise ValueError(f"inbox_dir is outside allowed directories: {inbox_dir}")


async def import_nedb_chatlogs_from_inbox(
    *,
    inbox_dir: str,
    dry_run: bool,
    limit: int | None,
    obsidian_client: _ObsidianLike,
    project_player_maps: bool = True,
    project_npc_history: bool = True,
    identity_resolver: Callable[[dict], Any] | None = None,
    npc_matcher: Callable[[str], Any] | None = None,
    allowed_roots: tuple[str | Path, ...] | None = None,
) -> dict:
    """Import Foundry NeDB chat logs copied into an Obsidian inbox folder.

    Probes files in ``inbox_dir`` for line-delimited NeDB-like chat records,
    picks the best match, classifies chat rows, and writes one markdown import
    note into PF2e session storage.
    """
    inbox = _resolve_inbox_dir(inbox_dir, allowed_roots=allowed_roots)
    if not inbox.exists() or not inbox.is_dir():
        raise FileNotFoundError(f"inbox dir does not exist: {inbox_dir}")

    messages_db = _find_nedb_chatlog_file(inbox)

    class_counts = {"ic": 0, "roll": 0, "ooc": 0, "system": 0}
    imported_count = 0
    invalid_count = 0
    rows: list[str] = []

    records: list[dict] = []
    source_label: str

    imported_sources: list[str] = []
    leveldb_mode = False

    if messages_db is not None:
        source_label = str(messages_db)
        for line in messages_db.read_text(encoding="utf-8").splitlines():
            if limit is not None and len(records) >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                invalid_count += 1
                continue
            if _is_nedb_chat_record(record):
                records.append(record)
            else:
                invalid_count += 1
        imported_sources = [str(messages_db)]
    elif _looks_like_leveldb_dir(inbox):
        source_label = f"leveldb://{inbox}"
        records = _load_nedb_records_from_leveldb_dir(inbox, limit)
        leveldb_mode = True
        imported_sources = [
            str(p)
            for p in sorted(inbox.iterdir())
            if p.is_file() and not _is_imported_name(p.name)
        ]
    else:
        raise FileNotFoundError(f"no NeDB-style Foundry chat file found in inbox dir: {inbox}")

    if not records:
        raise FileNotFoundError(f"no importable Foundry chat records found in inbox dir: {inbox}")

    seen_keys = _load_dedupe_keys(inbox)
    new_keys: set[str] = set()

    for record in records:
        key = _message_key(record)
        if key in seen_keys or key in new_keys:
            continue
        new_keys.add(key)
        msg_class = _classify(record)
        speaker = _speaker(record)
        content = _strip_html(str(record.get("content", "")))
        class_counts[msg_class] += 1
        imported_count += 1
        rows.append(f"| {msg_class} | {speaker} | {content} |")

    now = dt.datetime.now(dt.timezone.utc)
    date = now.strftime("%Y-%m-%d")
    ts = now.strftime("%H-%M-%S")
    note_path = PF2E_NAMESPACE.foundry_chat_note(date, ts)

    note = "\n".join(
        [
            "---",
            f"source: {source_label}",
            f"imported_at: {now.isoformat()}",
            f"imported_count: {imported_count}",
            f"invalid_count: {invalid_count}",
            "---",
            "",
            "# Foundry Chat Import",
            "",
            "| class | speaker | content |",
            "| --- | --- | --- |",
            *rows,
            "",
        ]
    )

    renamed_sources: list[str] = []
    if not dry_run:
        await obsidian_client.put_note(note_path, note)
        _save_dedupe_keys(inbox, seen_keys | new_keys)
        if leveldb_mode:
            renamed_sources = _mark_leveldb_dir_imported(inbox)
        elif messages_db is not None and not _is_imported_name(messages_db.name):
            renamed_sources = [str(_mark_imported(messages_db))]

    projection_result: dict | None = None
    projection_enabled = project_player_maps or project_npc_history
    if (
        projection_enabled
        and identity_resolver is not None
        and npc_matcher is not None
    ):
        # Local import to keep the legacy import path of this module cheap and
        # avoid a top-level circular import (foundry_memory_projection imports
        # _message_key/_speaker from this module).
        from app.foundry_memory_projection import project_foundry_chat_memory

        projection_result = await project_foundry_chat_memory(
            records=records,
            dry_run=dry_run,
            obsidian_client=obsidian_client,
            dedupe_store_path=_dedupe_state_path(inbox),
            identity_resolver=identity_resolver,
            npc_matcher=npc_matcher,
            project_player_maps=project_player_maps,
            project_npc_history=project_npc_history,
        )

    stats_result: dict | None = None
    if not dry_run and hasattr(obsidian_client, "get_note") and hasattr(obsidian_client, "put_note"):
        stats_engine = CampaignStats(vault=obsidian_client)
        stats_result = await stats_engine.ingest(records)

    result = {
        "source": source_label,
        "note_path": note_path,
        "imported_count": imported_count,
        "invalid_count": invalid_count,
        "class_counts": class_counts,
        "dry_run": dry_run,
        "deduped_count": len(records) - imported_count,
        "imported_sources": imported_sources,
        "renamed_sources": renamed_sources,
        "projection": projection_result,
        "stats": stats_result,
    }
    return result
