"""Behavioral tests for VaultJobs across sweep, pipeline, and migration lifecycles."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.errors import SweepInProgressError
from app.services.note_classifier import ClassificationResult
from app.services.task_runner import ManualTaskRunner
from app.services.vault_jobs import VaultJobs
from app.state import RouteContext
from tests.fakes.vault import FakeVault


async def _ok_classifier(_text: str) -> ClassificationResult:
    return ClassificationResult(
        topic="reference", confidence=0.9, title_slug="x", reasoning="r"
    )


async def _ok_embedder(texts: list[str]) -> list[list[float]]:
    return [[1.0, 0.0, 0.0]] * len(texts)


async def _always_true() -> bool:
    return True


async def _always_false() -> bool:
    return False


# --- Idle shapes, instance isolation, and defensive copies ---


def test_idle_status_shapes_and_instance_isolation():
    a = VaultJobs(FakeVault())
    b = VaultJobs(FakeVault())

    sweep = a.sweep_status()
    assert set(sweep.keys()) == {
        "sweep_id",
        "status",
        "files_processed",
        "files_total",
        "duplicates_moved",
        "noise_moved",
        "topic_moves",
        "report_path",
    }
    assert sweep["status"] == "idle"
    assert sweep["sweep_id"] is None

    pipe = a.pipeline_status()
    assert set(pipe.keys()) == {
        "pipeline_id",
        "status",
        "mode",
        "entries_total",
        "entries_processed",
        "reduced",
        "hubs_touched",
        "reweave_edits",
        "verify_failed",
        "verify_requeued",
        "discarded_not_durable",
        "absorbed_standalone",
        "errors",
    }
    assert pipe["status"] == "idle"
    assert pipe["mode"] is None

    mig = a.migration_status()
    assert set(mig.keys()) == {
        "migration_id",
        "status",
        "mode",
        "dry_run",
        "planned_moves",
        "ops_moved",
        "notes_backfilled",
        "verify_failed",
        "new_orphans",
        "rolled_back",
        "errors",
    }
    assert mig["status"] == "idle"
    assert mig["mode"] is None

    # Mutating returned snapshots never leaks into internal state or sibling instances
    pipe["errors"].append("mutated")
    mig["planned_moves"].append({"src": "a", "dst": "b"})
    mig["ops_moved"].append({"src": "c", "dst": "d"})
    mig["errors"].append("mutated")

    assert a.pipeline_status()["errors"] == []
    assert b.pipeline_status()["errors"] == []
    assert a.migration_status()["planned_moves"] == []
    assert a.migration_status()["ops_moved"] == []
    assert a.migration_status()["errors"] == []


@pytest.mark.asyncio
async def test_two_instances_never_share_running_state():
    vault_a = FakeVault()
    vault_b = FakeVault()
    runner_a = ManualTaskRunner()
    jobs_a = VaultJobs(
        vault_a,
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=runner_a,
        safe_to_mutate=_always_true,
    )
    jobs_b = VaultJobs(
        vault_b,
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=ManualTaskRunner(),
        safe_to_mutate=_always_true,
    )

    await jobs_a.start_sweep(dry_run=False)
    assert jobs_a.sweep_status()["status"] == "running"
    assert jobs_b.sweep_status()["status"] == "idle"


# --- Live sweep ---


@pytest.mark.asyncio
async def test_start_sweep_requires_classifier_and_embedder():
    runner = ManualTaskRunner()
    jobs = VaultJobs(FakeVault(), task_runner=runner)

    with pytest.raises(RuntimeError, match="classifier and embedder"):
        await jobs.start_sweep()

    assert runner.pending_count == 0
    assert jobs.sweep_status()["status"] == "idle"


@pytest.mark.asyncio
async def test_live_sweep_always_forwards_non_none_probe_and_probe_false_makes_zero_moves():
    vault = FakeVault()
    vault.dirs[""] = ["random-folder/"]
    vault.dirs["random-folder"] = ["misplaced.md"]
    vault.notes["random-folder/misplaced.md"] = "A classifiable note body."

    async def _misplaced_classifier(_text: str) -> ClassificationResult:
        return ClassificationResult(
            topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r"
        )

    runner = ManualTaskRunner()
    jobs = VaultJobs(
        vault,
        classifier=_misplaced_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
        safe_to_mutate=_always_false,
    )

    ack = await jobs.start_sweep(force_reclassify=True, dry_run=False)
    assert set(ack.keys()) == {"sweep_id", "status"}
    assert ack["status"] == "running"
    assert jobs.sweep_status()["sweep_id"] == ack["sweep_id"]
    assert jobs.sweep_status()["status"] == "running"

    await runner.drain()
    final = jobs.sweep_status()
    assert final["status"] == "complete"
    assert final["topic_moves"] == 0
    assert "random-folder/misplaced.md" in vault.notes


@pytest.mark.asyncio
async def test_default_readiness_probe_fails_closed_and_routes_providers():
    runner = ManualTaskRunner()
    jobs_no_http = VaultJobs(
        FakeVault(),
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
    )

    captured_probes: list[object] = []

    async def _fake_run_sweep(*_args, **kwargs):
        captured_probes.append(kwargs.get("safe_to_mutate"))
        from app.services.vault_sweeper import SweepReport

        return SweepReport(sweep_id="s1", status="complete")

    with patch("app.services.vault_jobs.run_sweep", side_effect=_fake_run_sweep):
        await jobs_no_http.start_sweep(dry_run=False)
        await runner.drain()

    assert len(captured_probes) == 1
    probe = captured_probes[0]
    assert callable(probe)
    assert await probe() is False  # fail-closed when http_client/settings absent

    # Verify provider routing for lmstudio, mlx-serve, llamacpp + exception fail-closed
    for provider, url_attr, model_attr, key_attr, expected_url, expected_model, expected_key in [
        ("lmstudio", "lmstudio_base_url", "model_name", "lmstudio_api_key", "http://lm", "fallback-m", "k-lm"),
        ("mlx-serve", "mlx_serve_base_url", "mlx_serve_model", "mlx_serve_api_key", "http://mlx", "mlx-m", "k-mlx"),
        ("llamacpp", "llamacpp_base_url", "llamacpp_model", "llamacpp_api_key", "http://llama", "llama-m", "k-llama"),
    ]:
        settings = SimpleNamespace(
            embedding_base_url="http://emb",
            embedding_model="nomic",
            embedding_api_key="ek",
            ai_provider=provider,
            model_name="fallback-m",
            model_preferred="pref-m",
            lmstudio_base_url="http://lm",
            lmstudio_api_key="k-lm",
            mlx_serve_base_url="http://mlx",
            mlx_serve_model="mlx-m",
            mlx_serve_api_key="k-mlx",
            llamacpp_base_url="http://llama",
            llamacpp_model="llama-m",
            llamacpp_api_key="k-llama",
        )
        jobs = VaultJobs(
            FakeVault(),
            classifier=_ok_classifier,
            embedder=_ok_embedder,
            settings=settings,
            http_client=object(),
            task_runner=runner,
        )
        captured_probes.clear()
        with patch("app.services.vault_jobs.run_sweep", side_effect=_fake_run_sweep):
            await jobs.start_sweep(dry_run=False)
            await runner.drain()

        with (
            patch("app.services.vault_jobs.probe_embedding_model_loaded", new=AsyncMock(return_value=True)),
            patch("app.services.vault_jobs.probe_classifier_model_ready", new=AsyncMock(return_value=True)) as clf_probe,
        ):
            assert await captured_probes[0]() is True
            clf_probe.assert_awaited_once()
            args, kwargs = clf_probe.await_args
            assert args[1] == expected_url
            assert kwargs["model_name"] == expected_model
            assert kwargs["provider"] == provider
            assert kwargs["api_key"] == expected_key

        with patch("app.services.vault_jobs.probe_embedding_model_loaded", new=AsyncMock(side_effect=RuntimeError("down"))):
            assert await captured_probes[0]() is False


@pytest.mark.asyncio
async def test_live_sweep_blocked_and_crash_error(caplog):
    vault = FakeVault()
    await vault.acquire_sweep_lock()
    runner = ManualTaskRunner()
    jobs = VaultJobs(
        vault,
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
        safe_to_mutate=_always_true,
    )

    await jobs.start_sweep(dry_run=False)
    await runner.drain()
    assert jobs.sweep_status()["status"] == "blocked"

    # Generic crash logs and sets status="error"
    with (
        caplog.at_level(logging.ERROR, logger="app.services.vault_jobs"),
        patch("app.services.vault_jobs.run_sweep", side_effect=RuntimeError("boom")),
    ):
        await jobs.start_sweep(dry_run=False)
        await runner.drain()

    assert jobs.sweep_status()["status"] == "error"
    assert any("vault sweep crashed" in r.message for r in caplog.records)


# --- Dry-run sweep & cross-run stale-state reset ---


@pytest.mark.asyncio
async def test_dry_run_sweep_mid_run_status_protected_refusal_and_subsequent_live_reset():
    vault = FakeVault()
    vault.dirs[""] = ["sentinel/", "inbox/"]
    vault.dirs["sentinel"] = ["persona.md"]
    vault.dirs["inbox"] = ["_pending-classification.md"]
    vault.notes["sentinel/persona.md"] = "Persona content — boot-critical"
    vault.notes["inbox/_pending-classification.md"] = "queued unsure captures"

    async def _noise_classifier(_text: str) -> ClassificationResult:
        return ClassificationResult(
            topic="noise", confidence=1.0, title_slug="n", reasoning="cheap-filter:noise"
        )

    runner = ManualTaskRunner()
    jobs = VaultJobs(
        vault,
        classifier=_noise_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
        safe_to_mutate=_always_true,
    )

    dry_ack = await jobs.start_sweep(force_reclassify=True, dry_run=True)
    assert dry_ack["status"] == "dry-running"
    assert dry_ack["report_path"].startswith("ops/sweeps/dry-run-")
    assert jobs.sweep_status()["status"] == "dry-running"
    assert jobs.sweep_status()["report_path"] is None

    await runner.drain()

    dry_status = jobs.sweep_status()
    assert dry_status["status"] == "dry-run-complete"
    assert dry_status["report_path"] == dry_ack["report_path"]
    assert dry_ack["report_path"] in vault.notes

    report_body = vault.notes[dry_ack["report_path"]]
    lines = report_body.splitlines()
    persona_lines = [ln for ln in lines if "sentinel/persona.md" in ln]
    assert persona_lines
    assert all("REFUSED" in ln for ln in persona_lines)
    assert "## Refused (protected namespace)" in report_body
    pending_lines = [ln for ln in lines if "inbox/_pending-classification.md" in ln]
    assert pending_lines
    assert all("REFUSED" not in ln for ln in pending_lines)
    assert "## Trash moves" in report_body

    # Subsequent live sweep must reset report_path=None and topic_moves=0 immediately
    live_ack = await jobs.start_sweep(dry_run=False)
    assert "report_path" not in live_ack
    assert jobs.sweep_status()["report_path"] is None
    assert jobs.sweep_status()["topic_moves"] == 0
    await runner.drain()


@pytest.mark.asyncio
async def test_dry_run_sweep_keeps_dry_running_on_progress_and_marks_error_on_write_failure():
    vault = FakeVault()
    runner = ManualTaskRunner()
    jobs = VaultJobs(
        vault,
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
    )

    seen_during_progress: list[dict] = []

    async def _fake_run_sweep(*_args, **kwargs):
        assert kwargs.get("safe_to_mutate") is None
        cb = kwargs["status_callback"]
        from app.services.vault_sweeper import SweepReport

        cb(SweepReport(sweep_id="wrong-id", status="running", files_processed=1, files_total=2))
        seen_during_progress.append(jobs.sweep_status())
        return SweepReport(sweep_id="wrong-id", status="complete", files_processed=2, files_total=2)

    orig_write = vault.write_note

    async def _failing_write(_path: str, _body: str) -> None:
        raise OSError("disk full")

    vault.write_note = _failing_write  # type: ignore[method-assign]
    with patch("app.services.vault_jobs.run_sweep", side_effect=_fake_run_sweep):
        ack = await jobs.start_sweep(dry_run=True)
        await runner.drain()

    vault.write_note = orig_write  # type: ignore[method-assign]
    assert len(seen_during_progress) == 1
    assert seen_during_progress[0]["sweep_id"] == ack["sweep_id"]
    assert seen_during_progress[0]["status"] == "dry-running"
    assert seen_during_progress[0]["report_path"] is None
    assert seen_during_progress[0]["files_processed"] == 1
    assert jobs.sweep_status()["status"] == "error"


# --- Pipeline lifecycle ---


@pytest.mark.asyncio
async def test_pipeline_invalid_mode_raises_before_scheduling():
    runner = ManualTaskRunner()
    jobs = VaultJobs(FakeVault(), embedder=_ok_embedder, task_runner=runner)

    with pytest.raises(ValueError, match="invalid mode"):
        await jobs.start_pipeline(mode="not-a-mode")

    assert runner.pending_count == 0
    assert jobs.pipeline_status()["status"] == "idle"


@pytest.mark.asyncio
async def test_pipeline_lifecycle_progress_blocked_and_crash():
    vault = FakeVault()
    runner = ManualTaskRunner()
    jobs = VaultJobs(vault, embedder=_ok_embedder, task_runner=runner)

    from app.services.pipeline_orchestrator import PipelineReport

    mid_snapshots: list[dict] = []

    async def _fake_pipeline_run(*_args, **kwargs):
        cb = kwargs["status_callback"]
        cb(
            PipelineReport(
                pipeline_id="ignored",
                status="running",
                mode="ralph",
                entries_total=3,
                entries_processed=1,
                reduced=1,
            )
        )
        mid_snapshots.append(jobs.pipeline_status())
        return PipelineReport(
            pipeline_id="ignored",
            status="complete",
            mode="ralph",
            entries_total=3,
            entries_processed=3,
            reduced=2,
            errors=["warn1"],
        )

    with patch("app.services.vault_jobs.pipeline_orchestrator.run", side_effect=_fake_pipeline_run):
        ack = await jobs.start_pipeline(mode="ralph")
        assert ack["status"] == "running"
        assert ack["mode"] == "ralph"
        await runner.drain()

    assert mid_snapshots[0]["pipeline_id"] == ack["pipeline_id"]
    assert mid_snapshots[0]["entries_processed"] == 1
    final = jobs.pipeline_status()
    assert final["pipeline_id"] == ack["pipeline_id"]
    assert final["status"] == "complete"
    assert final["reduced"] == 2
    assert final["errors"] == ["warn1"]

    # Real FakeVault lock contention -> "blocked"
    await vault.acquire_sweep_lock()
    await jobs.start_pipeline(mode="pipeline")
    await runner.drain()
    assert jobs.pipeline_status()["status"] == "blocked"

    # Crash -> "error"
    with patch("app.services.vault_jobs.pipeline_orchestrator.run", side_effect=RuntimeError("boom")):
        await jobs.start_pipeline(mode="reweave")
        await runner.drain()
    assert jobs.pipeline_status()["status"] == "error"


# --- Migration lifecycle & Track B lock invariant ---


@pytest.mark.asyncio
async def test_migration_preserves_mode_handles_track_b_lock_and_blocks():
    vault = FakeVault()
    runner = ManualTaskRunner()
    jobs = VaultJobs(vault, embedder=_ok_embedder, task_runner=runner)

    # Dry-run migration over empty FakeVault
    dry_ack = await jobs.start_migration(dry_run=True)
    assert dry_ack["status"] == "running"
    assert dry_ack["mode"] == "dry_run"
    await runner.drain()
    dry_status = jobs.migration_status()
    assert dry_status["migration_id"] == dry_ack["migration_id"]
    assert dry_status["status"] == "complete"
    assert dry_status["mode"] == "dry_run"
    assert dry_status["dry_run"] is True

    # Live migration exercises Track B lock release/re-acquire without self-deadlock
    live_ack = await jobs.start_migration(dry_run=False)
    assert live_ack["mode"] == "live"
    await runner.drain()
    live_status = jobs.migration_status()
    assert live_status["status"] == "complete"
    assert live_status["mode"] == "live"
    assert live_status["dry_run"] is False

    # Contended lock -> "blocked"
    await vault.acquire_sweep_lock()
    await jobs.start_migration(dry_run=False)
    await runner.drain()
    assert jobs.migration_status()["status"] == "blocked"

    # Crash -> "error"
    with patch("app.services.vault_jobs.migration_orchestrator.run", side_effect=RuntimeError("boom")):
        await jobs.start_migration(dry_run=False)
        await runner.drain()
    assert jobs.migration_status()["status"] == "error"


# --- Generation guard against superseded callbacks ---


@pytest.mark.asyncio
async def test_generation_guard_ignores_superseded_run_callbacks():
    runner = ManualTaskRunner()
    jobs = VaultJobs(
        FakeVault(),
        classifier=_ok_classifier,
        embedder=_ok_embedder,
        task_runner=runner,
        safe_to_mutate=_always_true,
    )

    captured_callbacks: list[object] = []

    async def _fake_run_sweep(*_args, **kwargs):
        captured_callbacks.append(kwargs["status_callback"])
        from app.services.vault_sweeper import SweepReport

        return SweepReport(sweep_id="r", status="complete", files_processed=5, files_total=5)

    with patch("app.services.vault_jobs.run_sweep", side_effect=_fake_run_sweep):
        await jobs.start_sweep(dry_run=False)
        await runner.run_next()  # run 1 finishes, captured_callbacks[0] belongs to gen 1

        ack2 = await jobs.start_sweep(dry_run=False)
        # Simulate a late progress tick from run 1 after run 2 has started
        from app.services.vault_sweeper import SweepReport

        captured_callbacks[0](SweepReport(sweep_id="old", status="complete", files_processed=99, files_total=99))
        current = jobs.sweep_status()
        assert current["sweep_id"] == ack2["sweep_id"]
        assert current["status"] == "running"
        assert current["files_processed"] == 0


# --- Composition & RouteContext integration ---


@pytest.mark.asyncio
async def test_composition_and_route_context_wire_vault_jobs(monkeypatch):
    import httpx
    from app.composition import build_application, initialize_startup
    from app.config import Settings

    fake_vault = FakeVault()
    fake_vault.notes["sentinel/persona.md"] = "Persona"
    settings = Settings(
        sentinel_api_key="test",
        obsidian_api_key="test",
        ai_provider="lmstudio",
        lmstudio_base_url="http://localhost:1234/v1",
        embedding_base_url="http://localhost:1234/v1",
    )

    async with httpx.AsyncClient() as http_client:
        graph = await build_application(
            settings,
            http_client,
            vault=fake_vault,
            embedding_model_loaded=True,
            ai_provider=AsyncMock(),
        )
        assert isinstance(graph.vault_jobs, VaultJobs)

        async def _fake_build(_s, _c):
            return graph

        monkeypatch.setattr("app.composition.build_application", _fake_build)
        app = SimpleNamespace(state=SimpleNamespace())
        await initialize_startup(app, settings, http_client)
        assert app.state.route_ctx.vault_jobs is graph.vault_jobs

    # Minimal RouteContext(vault=FakeVault()) auto-wires an isolated VaultJobs
    ctx1 = RouteContext(vault=FakeVault())
    ctx2 = RouteContext(vault=FakeVault())
    assert isinstance(ctx1.vault_jobs, VaultJobs)
    assert ctx1.vault_jobs is not ctx2.vault_jobs
