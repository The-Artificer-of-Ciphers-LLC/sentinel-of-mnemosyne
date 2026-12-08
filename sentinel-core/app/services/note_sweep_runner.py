"""Orchestration module for vault sweep route flows."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Awaitable, Callable

from app.errors import SweepInProgressError
from app.services.sweep_status_store import patch_sweep_status
from app.services.task_runner import AsyncioTaskRunner, TaskRunner
from app.services.vault_sweeper import _set_status, run_sweep

logger = logging.getLogger(__name__)


def _new_status(sweep_id: str, status: str):
    return type(
        "S",
        (),
        {
            "sweep_id": sweep_id,
            "status": status,
            "files_processed": 0,
            "files_total": 0,
            "duplicates_moved": 0,
            "noise_moved": 0,
            "topic_moves": 0,
        },
    )()


async def start_sweep(
    *,
    vault,
    classifier: Callable[[str], Awaitable[object]],
    embedder: Callable[[list[str]], Awaitable[list[float]]],
    force_reclassify: bool,
    dry_run: bool,
    source_folder: str = "",
    task_runner: TaskRunner | None = None,
    safe_to_mutate: "Callable[[], Awaitable[bool]] | None" = None,
) -> dict:
    """Orchestrate a vault sweep as a background task.

    Args:
        vault: The Vault adapter.
        classifier: async fn(text) → ClassificationResult.
        embedder: async fn(list[str]) → list[list[float]].
        force_reclassify: Re-classify already-marked notes.
        dry_run: Preview mode — no vault mutations.
        source_folder: Restrict sweep to a specific vault folder.
        task_runner: Injectible task runner (for tests).
        safe_to_mutate: MANDATORY for the live (non-dry-run) path.
            Forwarded directly to run_sweep as the per-move fail-closed
            readiness probe. The dry-run path does NOT forward a probe
            (it performs no vault mutations regardless).
            Because run_sweep fails closed when no probe is supplied, the
            live path MUST supply this — a live admin sweep without a probe
            would result in zero moves (which is safe but unhelpful).
    """
    sweep_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    runner = task_runner or AsyncioTaskRunner()

    if dry_run:
        id_part = sweep_id.replace(":", "-")
        report_path = f"ops/sweeps/dry-run-{id_part}.md"
        _set_status(_new_status(sweep_id, "dry-running"))

        async def _dry_runner():
            try:
                report = await run_sweep(
                    vault,
                    classifier,
                    embedder,
                    force_reclassify=force_reclassify,
                    status_callback=_set_status,
                    dry_run=True,
                    source_folder=source_folder,
                )
                dedup_failed = any(
                    "duplicate detection could not be previewed" in e
                    or "embedding endpoint failed" in e
                    for e in report.errors
                )
                dup_line = f"- Duplicates→trash proposed: {report.duplicates_moved}"
                if dedup_failed:
                    dup_line += (
                        " (WARNING: duplicate detection skipped — embeddings unavailable)"
                    )
                lines = [
                    f"# Dry-run sweep report — {sweep_id}",
                    "",
                    f"- Files scanned: {report.files_processed}/{report.files_total}",
                    f"- Topic relocations proposed: {report.topic_moves}",
                    f"- Noise→trash proposed: {report.noise_moved}",
                    dup_line,
                    f"- Refused (protected namespace): {report.protected_refused}",
                    f"- Errors: {len(report.errors)}",
                    "",
                ]
                topic_moves = [m for m in report.proposed_moves if m.get("kind") == "topic"]
                trash_moves = [m for m in report.proposed_moves if m.get("kind") == "trash"]
                if topic_moves:
                    lines.append("## Topic relocations")
                    lines.append("")
                    for m in topic_moves:
                        lines.append(f"- `{m['src']}` → `{m['dst']}` — {m.get('reason', '')}")
                    lines.append("")
                if trash_moves:
                    lines.append("## Trash moves")
                    lines.append("")
                    for m in trash_moves:
                        lines.append(f"- `{m['src']}` → `{m['dst']}` — {m.get('reason', '')}")
                    lines.append("")
                if report.refused_moves:
                    # A live sweep would REFUSE these via the protected-namespace
                    # guard (app.vault.is_protected_path / ProtectedPathError) —
                    # never folded into "Topic relocations" / "Trash moves" above,
                    # so an operator sees the file was considered and protected,
                    # not that it will be moved.
                    lines.append("## Refused (protected namespace)")
                    lines.append("")
                    for m in report.refused_moves:
                        lines.append(
                            f"- `{m['src']}` → `{m['dst']}` — {m.get('reason', '')} — REFUSED (protected namespace)"
                        )
                    lines.append("")
                if report.errors:
                    lines.append("## Errors")
                    lines.append("")
                    for e in report.errors[:50]:
                        lines.append(f"- {e}")
                    lines.append("")
                await vault.write_note(report_path, "\n".join(lines))
                patch_sweep_status(
                    status="dry-run-complete",
                    report_path=report_path,
                    topic_moves=report.topic_moves,
                    noise_moved=report.noise_moved,
                    duplicates_moved=report.duplicates_moved,
                    files_processed=report.files_processed,
                    files_total=report.files_total,
                )
            except SweepInProgressError:
                patch_sweep_status(status="blocked")
            except Exception as exc:
                logger.exception("dry-run sweep crashed: %s", exc)
                patch_sweep_status(status="error")

        runner.schedule(_dry_runner())
        return {"sweep_id": sweep_id, "status": "dry-running", "report_path": report_path}

    _set_status(_new_status(sweep_id, "running"))

    async def _runner():
        try:
            report = await run_sweep(
                vault,
                classifier,
                embedder,
                force_reclassify=force_reclassify,
                status_callback=_set_status,
                source_folder=source_folder,
                safe_to_mutate=safe_to_mutate,  # forwarded: fail-closed if None
            )
            _set_status(report)
        except SweepInProgressError:
            patch_sweep_status(status="blocked")
        except Exception as exc:
            logger.exception("vault sweep crashed: %s", exc)
            patch_sweep_status(status="error")

    runner.schedule(_runner())
    return {"sweep_id": sweep_id, "status": "running"}
