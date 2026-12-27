"""Unified background-job lifecycle module for vault sweep, 6 Rs pipeline, and migration."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Generic, Literal, TypedDict, TypeVar

from app.errors import SweepInProgressError
from app.services import migration_orchestrator, pipeline_orchestrator
from app.services.model_selector import (
    probe_classifier_model_ready,
    probe_embedding_model_loaded,
)
from app.services.task_runner import AsyncioTaskRunner, TaskRunner
from app.services.vault_sweeper import run_sweep
from app.time_utils import _iso_utc

logger = logging.getLogger(__name__)

PipelineMode = Literal["ralph", "pipeline", "reweave", "rethink"]
VALID_PIPELINE_MODES: frozenset[str] = frozenset({"ralph", "pipeline", "reweave", "rethink"})
MigrationMode = Literal["live", "dry_run"]

ClassifierFn = Callable[[str], Awaitable[Any]]
EmbedderFn = Callable[[list[str]], Awaitable[list[list[float]]]]
SafeToMutateProbe = Callable[[], Awaitable[bool]]


class LiveSweepAck(TypedDict):
    sweep_id: str
    status: Literal["running"]


class DryRunSweepAck(TypedDict):
    sweep_id: str
    status: Literal["dry-running"]
    report_path: str


SweepAck = LiveSweepAck | DryRunSweepAck


class SweepStatus(TypedDict):
    sweep_id: str | None
    status: str
    files_processed: int
    files_total: int
    duplicates_moved: int
    noise_moved: int
    topic_moves: int
    report_path: str | None


class PipelineAck(TypedDict):
    pipeline_id: str
    status: Literal["running"]
    mode: PipelineMode


class PipelineStatus(TypedDict):
    pipeline_id: str | None
    status: str
    mode: PipelineMode | None
    entries_total: int
    entries_processed: int
    reduced: int
    hubs_touched: int
    reweave_edits: int
    verify_failed: int
    verify_requeued: int
    discarded_not_durable: int
    absorbed_standalone: int
    errors: list[str]


class MigrationAck(TypedDict):
    migration_id: str
    status: Literal["running"]
    mode: MigrationMode


class MigrationStatus(TypedDict):
    migration_id: str | None
    status: str
    mode: MigrationMode | None
    dry_run: bool
    planned_moves: list[dict[str, str]]
    ops_moved: list[dict[str, str]]
    notes_backfilled: int
    verify_failed: int
    new_orphans: int
    rolled_back: bool
    errors: list[str]


TStatus = TypeVar("TStatus", bound=dict[str, Any])


class _JobSlot(Generic[TStatus]):
    """Instance-scoped snapshot slot with generation-guarded wholesale replacement."""

    def __init__(self, initial: TStatus) -> None:
        self._snapshot: TStatus = initial
        self._generation: int = 0

    def start(self, initial: TStatus) -> int:
        self._generation += 1
        self._snapshot = initial
        return self._generation

    def update(self, generation: int, snapshot: TStatus) -> bool:
        if generation != self._generation:
            return False
        self._snapshot = snapshot
        return True

    def set_status(self, generation: int, status: str) -> bool:
        if generation != self._generation:
            return False
        updated: dict[str, Any] = dict(self._snapshot)
        updated["status"] = status
        self._snapshot = updated  # type: ignore[assignment]
        return True

    def read(self, copier: Callable[[TStatus], TStatus]) -> TStatus:
        return copier(self._snapshot)


def _idle_sweep_status() -> SweepStatus:
    return {
        "sweep_id": None,
        "status": "idle",
        "files_processed": 0,
        "files_total": 0,
        "duplicates_moved": 0,
        "noise_moved": 0,
        "topic_moves": 0,
        "report_path": None,
    }


def _copy_sweep_status(snap: SweepStatus) -> SweepStatus:
    return {
        "sweep_id": snap["sweep_id"],
        "status": snap["status"],
        "files_processed": snap["files_processed"],
        "files_total": snap["files_total"],
        "duplicates_moved": snap["duplicates_moved"],
        "noise_moved": snap["noise_moved"],
        "topic_moves": snap["topic_moves"],
        "report_path": snap["report_path"],
    }


def _idle_pipeline_status() -> PipelineStatus:
    return {
        "pipeline_id": None,
        "status": "idle",
        "mode": None,
        "entries_total": 0,
        "entries_processed": 0,
        "reduced": 0,
        "hubs_touched": 0,
        "reweave_edits": 0,
        "verify_failed": 0,
        "verify_requeued": 0,
        "discarded_not_durable": 0,
        "absorbed_standalone": 0,
        "errors": [],
    }


def _copy_pipeline_status(snap: PipelineStatus) -> PipelineStatus:
    return {
        "pipeline_id": snap["pipeline_id"],
        "status": snap["status"],
        "mode": snap["mode"],
        "entries_total": snap["entries_total"],
        "entries_processed": snap["entries_processed"],
        "reduced": snap["reduced"],
        "hubs_touched": snap["hubs_touched"],
        "reweave_edits": snap["reweave_edits"],
        "verify_failed": snap["verify_failed"],
        "verify_requeued": snap["verify_requeued"],
        "discarded_not_durable": snap["discarded_not_durable"],
        "absorbed_standalone": snap["absorbed_standalone"],
        "errors": list(snap["errors"]),
    }


def _idle_migration_status() -> MigrationStatus:
    return {
        "migration_id": None,
        "status": "idle",
        "mode": None,
        "dry_run": False,
        "planned_moves": [],
        "ops_moved": [],
        "notes_backfilled": 0,
        "verify_failed": 0,
        "new_orphans": 0,
        "rolled_back": False,
        "errors": [],
    }


def _copy_migration_status(snap: MigrationStatus) -> MigrationStatus:
    return {
        "migration_id": snap["migration_id"],
        "status": snap["status"],
        "mode": snap["mode"],
        "dry_run": snap["dry_run"],
        "planned_moves": [dict(item) for item in snap["planned_moves"]],
        "ops_moved": [dict(item) for item in snap["ops_moved"]],
        "notes_backfilled": snap["notes_backfilled"],
        "verify_failed": snap["verify_failed"],
        "new_orphans": snap["new_orphans"],
        "rolled_back": snap["rolled_back"],
        "errors": list(snap["errors"]),
    }


def _project_sweep_report(
    report: Any,
    *,
    sweep_id: str,
    status_override: str | None = None,
    report_path: str | None = None,
) -> SweepStatus:
    return {
        "sweep_id": sweep_id,
        "status": status_override if status_override is not None else report.status,
        "files_processed": report.files_processed,
        "files_total": report.files_total,
        "duplicates_moved": report.duplicates_moved,
        "noise_moved": report.noise_moved,
        "topic_moves": getattr(report, "topic_moves", 0),
        "report_path": report_path,
    }


def _project_pipeline_report(
    report: Any,
    *,
    pipeline_id: str,
    mode: PipelineMode,
) -> PipelineStatus:
    return {
        "pipeline_id": pipeline_id,
        "status": report.status,
        "mode": mode,
        "entries_total": report.entries_total,
        "entries_processed": report.entries_processed,
        "reduced": report.reduced,
        "hubs_touched": report.hubs_touched,
        "reweave_edits": report.reweave_edits,
        "verify_failed": report.verify_failed,
        "verify_requeued": report.verify_requeued,
        "discarded_not_durable": getattr(report, "discarded_not_durable", 0),
        "absorbed_standalone": getattr(report, "absorbed_standalone", 0),
        "errors": list(report.errors),
    }


def _project_migration_report(
    report: Any,
    *,
    migration_id: str,
    mode: MigrationMode,
) -> MigrationStatus:
    return {
        "migration_id": migration_id,
        "status": report.status,
        "mode": mode,
        "dry_run": report.dry_run,
        "planned_moves": [dict(item) for item in report.planned_moves],
        "ops_moved": [dict(item) for item in report.ops_moved],
        "notes_backfilled": report.notes_backfilled,
        "verify_failed": report.verify_failed,
        "new_orphans": report.new_orphans,
        "rolled_back": report.rolled_back,
        "errors": list(report.errors),
    }


def _build_default_safe_to_mutate_probe(
    http_client: Any,
    settings: Any,
    *,
    model_runtime: Any = None,
) -> SafeToMutateProbe:
    """Build the fail-closed live sweep readiness probe."""

    async def _probe() -> bool:
        try:
            if model_runtime is not None and hasattr(model_runtime, "is_ready"):
                emb = await model_runtime.is_ready("embedding")
                if not emb.ready:
                    return False
                clf = await model_runtime.is_ready("structured")
                return clf.ready

            if http_client is None or settings is None:
                return False
            if hasattr(settings, "resolve_runtime_endpoints"):
                resolved = settings.resolve_runtime_endpoints()
                emb_url = resolved.get("embedding_base_url") or resolved.get("ai_base_url") or getattr(settings, "embedding_base_url", "")
                emb_key = resolved.get("embedding_api_key", "")
                emb_model = resolved.get("embedding_model") or getattr(settings, "embedding_model", "")
                chat_url = resolved.get("ai_base_url") or getattr(settings, "lmstudio_base_url", "")
                chat_key = resolved.get("ai_api_key", "")
                chat_model = resolved.get("ai_model") or getattr(settings, "model_name", "")
            else:
                emb_url = getattr(settings, "embedding_base_url", "")
                emb_key = getattr(settings, "embedding_api_key", "")
                emb_model = getattr(settings, "embedding_model", "")
                provider = getattr(settings, "ai_provider", "lmstudio")
                if provider == "mlx-serve":
                    chat_url = getattr(settings, "mlx_serve_base_url", "")
                    chat_model = getattr(settings, "mlx_serve_model", getattr(settings, "model_name", ""))
                    chat_key = getattr(settings, "mlx_serve_api_key", "")
                elif provider == "llamacpp":
                    chat_url = getattr(settings, "llamacpp_base_url", "")
                    chat_model = getattr(settings, "llamacpp_model", getattr(settings, "model_name", ""))
                    chat_key = getattr(settings, "llamacpp_api_key", "")
                else:
                    chat_url = getattr(settings, "lmstudio_base_url", "")
                    chat_model = getattr(settings, "model_name", "")
                    chat_key = getattr(settings, "lmstudio_api_key", "")
            embedding_ready = await probe_embedding_model_loaded(
                http_client,
                emb_url,
                emb_model,
                api_key=emb_key,
            )
            if not embedding_ready:
                return False
            return await probe_classifier_model_ready(
                http_client,
                chat_url,
                model_name=chat_model,
                model_preferred=getattr(settings, "model_preferred", None),
                api_key=chat_key,
            )
        except Exception:
            return False

    return _probe


def _format_dry_run_sweep_report(sweep_id: str, report: Any) -> str:
    """Format the dry-run sweep preview Markdown report."""
    dedup_failed = any(
        "duplicate detection could not be previewed" in e
        or "embedding endpoint failed" in e
        for e in report.errors
    )
    dup_line = f"- Duplicates→trash proposed: {report.duplicates_moved}"
    if dedup_failed:
        dup_line += " (WARNING: duplicate detection skipped — embeddings unavailable)"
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
    return "\n".join(lines)


class VaultJobs:
    """Instance-scoped coordinator for background vault sweep, pipeline, and migration jobs."""

    def __init__(
        self,
        vault: Any,
        *,
        classifier: ClassifierFn | None = None,
        embedder: EmbedderFn | None = None,
        settings: Any = None,
        http_client: Any = None,
        task_runner: TaskRunner | None = None,
        safe_to_mutate: SafeToMutateProbe | None = None,
        model_runtime: Any = None,
    ) -> None:
        self._vault = vault
        self._classifier = classifier
        self._embedder = embedder
        self._settings = settings
        self._http_client = http_client
        self._task_runner: TaskRunner = task_runner or AsyncioTaskRunner()
        self._safe_to_mutate = safe_to_mutate
        self._model_runtime = model_runtime
        self._sweep: _JobSlot[SweepStatus] = _JobSlot(_idle_sweep_status())
        self._pipeline: _JobSlot[PipelineStatus] = _JobSlot(_idle_pipeline_status())
        self._migration: _JobSlot[MigrationStatus] = _JobSlot(_idle_migration_status())

    def _launch(
        self,
        slot: _JobSlot[TStatus],
        generation: int,
        job_label: str,
        work: Callable[[], Awaitable[None]],
    ) -> None:
        # Never acquire vault.acquire_sweep_lock() here: migration_orchestrator.run()
        # releases and re-acquires the shared lock around Track B, so an outer lock
        # would self-deadlock Track B. Mutual exclusion stays owned by Vault.
        async def _runner() -> None:
            try:
                await work()
            except SweepInProgressError:
                slot.set_status(generation, "blocked")
            except Exception as exc:
                logger.exception("%s crashed: %s", job_label, exc)
                slot.set_status(generation, "error")

        self._task_runner.schedule(_runner())

    async def start_sweep(
        self,
        *,
        force_reclassify: bool = False,
        dry_run: bool = False,
        source_folder: str = "",
    ) -> SweepAck:
        if self._classifier is None or self._embedder is None:
            raise RuntimeError("note classifier and embedder must be configured on VaultJobs")

        classifier = self._classifier
        embedder = self._embedder
        sweep_id = _iso_utc()

        if dry_run:
            report_path = f"ops/sweeps/dry-run-{sweep_id.replace(':', '-')}.md"
            initial: SweepStatus = {
                "sweep_id": sweep_id,
                "status": "dry-running",
                "files_processed": 0,
                "files_total": 0,
                "duplicates_moved": 0,
                "noise_moved": 0,
                "topic_moves": 0,
                "report_path": None,
            }
            generation = self._sweep.start(initial)

            def _on_dry_progress(report: Any) -> None:
                self._sweep.update(
                    generation,
                    _project_sweep_report(
                        report,
                        sweep_id=sweep_id,
                        status_override="dry-running",
                        report_path=None,
                    ),
                )

            async def _dry_work() -> None:
                report = await run_sweep(
                    self._vault,
                    classifier,
                    embedder,
                    force_reclassify=force_reclassify,
                    status_callback=_on_dry_progress,
                    dry_run=True,
                    source_folder=source_folder,
                )
                body = _format_dry_run_sweep_report(sweep_id, report)
                await self._vault.write_note(report_path, body)
                self._sweep.update(
                    generation,
                    _project_sweep_report(
                        report,
                        sweep_id=sweep_id,
                        status_override="dry-run-complete",
                        report_path=report_path,
                    ),
                )

            self._launch(self._sweep, generation, "dry-run sweep", _dry_work)
            return {"sweep_id": sweep_id, "status": "dry-running", "report_path": report_path}

        probe = self._safe_to_mutate or _build_default_safe_to_mutate_probe(
            self._http_client,
            self._settings,
            model_runtime=self._model_runtime,
        )
        initial_live: SweepStatus = {
            "sweep_id": sweep_id,
            "status": "running",
            "files_processed": 0,
            "files_total": 0,
            "duplicates_moved": 0,
            "noise_moved": 0,
            "topic_moves": 0,
            "report_path": None,
        }
        generation = self._sweep.start(initial_live)

        def _on_live_progress(report: Any) -> None:
            self._sweep.update(
                generation,
                _project_sweep_report(report, sweep_id=sweep_id, report_path=None),
            )

        async def _live_work() -> None:
            report = await run_sweep(
                self._vault,
                classifier,
                embedder,
                force_reclassify=force_reclassify,
                status_callback=_on_live_progress,
                source_folder=source_folder,
                safe_to_mutate=probe,
            )
            self._sweep.update(
                generation,
                _project_sweep_report(report, sweep_id=sweep_id, report_path=None),
            )

        self._launch(self._sweep, generation, "vault sweep", _live_work)
        return {"sweep_id": sweep_id, "status": "running"}

    def sweep_status(self) -> SweepStatus:
        return self._sweep.read(_copy_sweep_status)

    async def start_pipeline(self, *, mode: str) -> PipelineAck:
        if mode not in VALID_PIPELINE_MODES:
            raise ValueError(f"invalid mode: {mode!r}")

        typed_mode: PipelineMode = mode  # type: ignore[assignment]
        pipeline_id = _iso_utc()
        initial: PipelineStatus = {
            "pipeline_id": pipeline_id,
            "status": "running",
            "mode": typed_mode,
            "entries_total": 0,
            "entries_processed": 0,
            "reduced": 0,
            "hubs_touched": 0,
            "reweave_edits": 0,
            "verify_failed": 0,
            "verify_requeued": 0,
            "discarded_not_durable": 0,
            "absorbed_standalone": 0,
            "errors": [],
        }
        generation = self._pipeline.start(initial)

        def _on_progress(report: Any) -> None:
            self._pipeline.update(
                generation,
                _project_pipeline_report(
                    report, pipeline_id=pipeline_id, mode=typed_mode
                ),
            )

        async def _work() -> None:
            report = await pipeline_orchestrator.run(
                self._vault,
                mode=typed_mode,
                embedder=self._embedder,
                settings=self._settings,
                status_callback=_on_progress,
            )
            self._pipeline.update(
                generation,
                _project_pipeline_report(
                    report, pipeline_id=pipeline_id, mode=typed_mode
                ),
            )

        self._launch(self._pipeline, generation, "pipeline", _work)
        return {"pipeline_id": pipeline_id, "status": "running", "mode": typed_mode}

    def pipeline_status(self) -> PipelineStatus:
        return self._pipeline.read(_copy_pipeline_status)

    async def start_migration(self, *, dry_run: bool = False) -> MigrationAck:
        migration_id = _iso_utc()
        mode: MigrationMode = "dry_run" if dry_run else "live"
        initial: MigrationStatus = {
            "migration_id": migration_id,
            "status": "running",
            "mode": mode,
            "dry_run": dry_run,
            "planned_moves": [],
            "ops_moved": [],
            "notes_backfilled": 0,
            "verify_failed": 0,
            "new_orphans": 0,
            "rolled_back": False,
            "errors": [],
        }
        generation = self._migration.start(initial)

        def _on_progress(report: Any) -> None:
            self._migration.update(
                generation,
                _project_migration_report(
                    report, migration_id=migration_id, mode=mode
                ),
            )

        async def _work() -> None:
            report = await migration_orchestrator.run(
                self._vault,
                dry_run=dry_run,
                embedder=self._embedder,
                settings=self._settings,
                status_callback=_on_progress,
            )
            self._migration.update(
                generation,
                _project_migration_report(
                    report, migration_id=migration_id, mode=mode
                ),
            )

        self._launch(self._migration, generation, "migration", _work)
        return {"migration_id": migration_id, "status": "running", "mode": mode}

    def migration_status(self) -> MigrationStatus:
        return self._migration.read(_copy_migration_status)
