"""Compose root for Sentinel Core.

Constructs the application graph from a flat ``AppGraph`` dataclass. Lifespan
delegates wiring here so the construction logic is independently testable.

This module is introduced incrementally:

- Task 1: defines ``AppGraph``.
- Task 2: adds ``build_provider_router``.
- Task 5 (this commit): adds ``build_application``.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from app.state import RouteContext
from app.vault import VaultUnreachableError

from app.clients.embeddings import Embeddings
from app.clients.openai_wire import (
    HttpOpenAIWireAdapter,
    LiteLLMCloudAdapter,
    OpenAICloudAdapter,
    StaticOpenAIWireAdapter,
)
from app.model_policy import DECLARED_DEFAULT_CONTEXT_WINDOW, ModelProfile
from app.judge_runtime import JudgeRuntime
from app.model_runtime import ModelRuntime, VaultEmbeddingLock
from sentinel_shared.judge_contract import DisabledJudgeAdapter, JudgePort
from app.services.channel_binding import ChannelBindingRegistry, JsonFileBindingStore
from app.services.channel_gateway import ChannelGateway
from app.services.injection_filter import InjectionFilter
from app.services.message_processing import MessageProcessor
from app.services.personality_engine import PersonalityEngine
from app.services.recall import Recall, RecallConfig, RetentionPolicy, SemanticRecall
from app.services.model_registry import build_model_registry
from app.services.model_selector import ensure_litellm_prefix
from app.services.note_classifier import classify_note
from app.services.output_scanner import OutputScanner
from app.services.provider_router import ProviderRouter
from app.services.self_profile import profile_status
from app.services.structured_model import set_structured_active_model
from app.services.vault_jobs import VaultJobs
from app.vault import ObsidianVault
if TYPE_CHECKING:
    import httpx

    from fastapi import FastAPI

    from app.clients.embeddings import Embeddings
    from app.config import Settings
    from app.services.channel_binding import ChannelBindingRegistry
    from app.services.channel_gateway import ChannelGateway
    from app.services.injection_filter import InjectionFilter
    from app.services.message_processing import MessageProcessor
    from app.services.model_registry import ModelInfo
    from app.services.output_scanner import OutputScanner
    from app.services.personality_engine import PersonalityEngine
    from app.services.recall import Recall
    from app.services.task_runner import TaskRunner
    from app.vault import Vault


logger = logging.getLogger(__name__)

#: Every provider composition can actually build an entry for. Kept beside the
#: provider_map below so the two cannot drift apart silently.
_KNOWN_PROVIDERS = frozenset({"lmstudio", "claude", "ollama", "llamacpp", "mlx-serve"})


@dataclass(frozen=True)
class StartupResult:
    """Result of startup initialization.

    warnings contains non-fatal startup degradations to surface in logs.
    """

    graph: "AppGraph"
    warnings: list[str]


@dataclass(frozen=True)
class AppGraph:
    """Frozen application graph constructed by ``build_application``.

    Tests construct fakes via explicit kwargs (W1) and assert on observable
    graph state. Lifespan pins each field onto ``app.state`` for back-compat
    with existing routes/tests (Q4(a)).
    """

    settings: "Settings"
    http_client: "httpx.AsyncClient"
    model_registry: "dict[str, ModelInfo]"
    ai_provider: "ProviderRouter"
    ai_provider_name: str
    vault: "Vault"
    embedding_model_loaded: bool
    injection_filter: "InjectionFilter"
    output_scanner: "OutputScanner"
    message_processor: "MessageProcessor"
    recall: "Recall"
    module_registry: dict[str, Any]
    embeddings: "Embeddings"
    note_classifier_fn: Callable[[str], Awaitable[Any]]
    active_model: "Any | None" = None
    primary_model: "Any | None" = None
    vault_jobs: "VaultJobs | None" = None
    judge: "JudgePort | None" = None
    channel_registry: "ChannelBindingRegistry | None" = None
    personality_engine: "PersonalityEngine | None" = None
    channel_gateway: "ChannelGateway | None" = None


@dataclass(frozen=True)
class ProviderGraph:
    """What :func:`build_provider_router` hands back."""

    router: ProviderRouter
    model_registry: "dict[str, ModelInfo]"
    active_model: Any
    primary_model: Any


async def build_model_runtime(
    settings: "Settings",
    http_client: "httpx.AsyncClient",
    *,
    vault: "Vault | None" = None,
) -> ModelRuntime:
    """Compose the single deep ``ModelRuntime`` (ADR-0009)."""
    resolved = (
        settings.resolve_runtime_endpoints()
        if hasattr(settings, "resolve_runtime_endpoints")
        else {
            "ai_base_url": getattr(settings, "ai_base_url", None),
            "ai_api_key": getattr(settings, "ai_api_key", ""),
            "ai_model": getattr(settings, "ai_model", None),
            "embedding_base_url": getattr(settings, "embedding_base_url", None) or None,
            "embedding_api_key": getattr(settings, "embedding_api_key", ""),
            "embedding_model": getattr(settings, "embedding_model", None) or None,
            "cloud_only": False,
            "cloud_fallback_active": bool(getattr(settings, "anthropic_api_key", "")),
        }
    )
    policy = settings.to_policy_config() if hasattr(settings, "to_policy_config") else None

    if getattr(settings, "model_auto_discover", True) and not resolved["cloud_only"]:
        wire: Any = HttpOpenAIWireAdapter(
            http_client,
            base_url=resolved["ai_base_url"],
            api_key=resolved["ai_api_key"],
        )
    else:
        static_ids = [
            x
            for x in (
                resolved["ai_model"],
                getattr(settings, "model_name", None),
                resolved["embedding_model"],
            )
            if x
        ]
        wire = StaticOpenAIWireAdapter(
            static_ids,
            base_url=resolved["ai_base_url"],
            live=False,
        )

    embedding_wire = wire
    if resolved["embedding_base_url"] and resolved["embedding_base_url"] != resolved["ai_base_url"]:
        embedding_wire = HttpOpenAIWireAdapter(
            http_client,
            base_url=resolved["embedding_base_url"],
            api_key=resolved["embedding_api_key"],
        )

    lock = VaultEmbeddingLock(vault) if vault is not None else None
    sidecar_wire = None
    sidecar_url = (getattr(settings, "embeddings_sidecar_url", "") or "").strip()
    if (
        embedding_wire is wire
        and sidecar_url
        and getattr(settings, "model_auto_discover", True)
    ):
        sidecar_wire = HttpOpenAIWireAdapter(
            http_client,
            base_url=sidecar_url,
            api_key="",
        )
    return ModelRuntime(
        wire,
        policy,
        embedding_wire=embedding_wire,
        sidecar_wire=sidecar_wire,
        embedding_lock=lock,
        cloud_configured=resolved["cloud_fallback_active"],
        cloud_only=resolved["cloud_only"],
    )


async def build_active_model(
    settings: "Settings", http_client: "httpx.AsyncClient"
) -> ModelRuntime:
    """Back-compat alias returning ``ModelRuntime``."""
    return await build_model_runtime(settings, http_client)


def _build_cloud_fallback(settings: "Settings", http_client: "httpx.AsyncClient") -> Any | None:
    resolved = (
        settings.resolve_runtime_endpoints()
        if hasattr(settings, "resolve_runtime_endpoints")
        else {}
    )
    if not resolved.get("cloud_fallback_active", False):
        return None
    fb_url = getattr(settings, "ai_fallback_base_url", None)
    if fb_url:
        fb_wire = HttpOpenAIWireAdapter(
            http_client,
            base_url=fb_url,
            api_key=getattr(settings, "ai_fallback_api_key", ""),
        )
        fb_model = getattr(settings, "ai_fallback_model", None) or getattr(settings, "claude_model", "")
        return OpenAICloudAdapter(fb_wire, fb_model)
    if getattr(settings, "anthropic_api_key", ""):
        return LiteLLMCloudAdapter(
            model_string=settings.claude_model,
            api_key=settings.anthropic_api_key,
        )
    return None


async def build_provider_router(
    settings: "Settings",
    http_client: "httpx.AsyncClient",
    *,
    vault: "Vault | None" = None,
) -> ProviderGraph:
    """Construct ``ProviderRouter``, ``model_registry``, and ``ModelRuntime``."""
    runtime = await build_model_runtime(settings, http_client, vault=vault)
    try:
        await runtime.resolve("chat")
    except Exception:
        pass
    try:
        await runtime.resolve("embedding")
    except Exception:
        pass
    report = await runtime.setup_report(refresh=True)
    for issue in report.issues:
        logger.warning("[%s] %s — %s", issue.code, issue.summary, issue.next_step)

    primary_model_id = report.chat.active_model
    primary_context_window = report.chat.context_window
    model_registry = await build_model_registry(
        settings,
        http_client,
        lmstudio_model=primary_model_id,
        lmstudio_context_window=primary_context_window,
        primary_model=primary_model_id,
        primary_context_window=primary_context_window,
    )

    fallback = _build_cloud_fallback(settings, http_client)
    router = ProviderRouter(
        runtime,
        fallback_provider=fallback,
        active_model=runtime,
    )
    return ProviderGraph(
        router=router,
        model_registry=model_registry,
        active_model=runtime,
        primary_model=runtime,
    )


async def build_judge_runtime(
    settings: "Settings",
    http_client: "httpx.AsyncClient",
    *,
    primary_wire: Any | None = None,
) -> JudgePort:
    """Construct the optional ``JudgeRuntime`` (ADR-0010)."""
    judge_url = (getattr(settings, "judge_base_url", None) or "").strip()
    if judge_url:
        wire = HttpOpenAIWireAdapter(
            http_client,
            base_url=judge_url,
            api_key=getattr(settings, "judge_api_key", ""),
        )
        return JudgeRuntime(
            wire,
            dedicated=True,
            model_pin=getattr(settings, "judge_model", None),
            negative_ttl=getattr(settings, "judge_negative_ttl_seconds", 15.0),
            max_auto_escalations=getattr(settings, "judge_max_auto_escalations", 1),
        )
    if primary_wire is not None and getattr(settings, "model_auto_discover", True):
        return JudgeRuntime(
            primary_wire,
            dedicated=False,
            model_pin=getattr(settings, "judge_model", None),
            negative_ttl=getattr(settings, "judge_negative_ttl_seconds", 15.0),
            max_auto_escalations=getattr(settings, "judge_max_auto_escalations", 1),
        )
    return DisabledJudgeAdapter()


async def build_application(
    settings: "Settings",
    http_client: "httpx.AsyncClient",
    *,
    vault: "Vault | None" = None,
    ai_provider: "ProviderRouter | None" = None,
    provider_graph: "ProviderGraph | None" = None,
    injection_filter: "InjectionFilter | None" = None,
    output_scanner: "OutputScanner | None" = None,
    recall: "Recall | None" = None,
    embeddings: "Embeddings | None" = None,
    message_processor: "MessageProcessor | None" = None,
    module_registry: "dict[str, Any] | None" = None,
    note_classifier_fn: "Callable[[str], Awaitable[Any]] | None" = None,
    embedding_model_loaded: bool | None = None,
    vault_jobs: "VaultJobs | None" = None,
    task_runner: "TaskRunner | None" = None,
    judge: "JudgePort | None" = None,
) -> AppGraph:
    """Build the full application graph.

    For each keyword-only dependency: if ``None`` (default), construct the
    production implementation; otherwise use the supplied fake. This is the
    test seam — call sites pass explicit kwargs (e.g.
    ``build_application(settings, http_client, vault=FakeVault())``).

    The signature intentionally avoids a ``**fakes`` bag so that typos like
    ``build_application(..., vualt=...)`` are caught at type-check / runtime
    rather than silently swallowed (W1).

    Note: the persona probe is NOT performed here. ADR-0001 startup contract
    (vault-up + 404 → RuntimeError; vault-unreachable → graceful degrade) is
    a startup-failure decision and stays in lifespan(); ``build_application``
    only constructs the graph.
    """
    if vault is None:
        vault = ObsidianVault(
            http_client,
            settings.obsidian_api_url,
            settings.obsidian_api_key,
        )

    if provider_graph is None and ai_provider is None:
        provider_graph = await build_provider_router(settings, http_client, vault=vault)
    ai_provider_name = settings.ai_provider
    if provider_graph is not None:
        ai_provider = ai_provider or provider_graph.router
        model_registry = provider_graph.model_registry
        active_model = provider_graph.active_model
        primary_model = provider_graph.primary_model
    else:
        model_registry = {}
        active_model = None
        primary_model = None

    if injection_filter is None:
        injection_filter = InjectionFilter()

    if output_scanner is None:
        output_scanner = OutputScanner(ai_provider=ai_provider)

    if embeddings is None:
        if primary_model is not None and hasattr(primary_model, "embed"):
            embeddings = Embeddings(runtime=primary_model)
        else:
            embeddings = Embeddings(
                http_client,
                settings.embedding_base_url or DEFAULT_LMSTUDIO_BASE_URL,
                settings.embedding_model,
                api_key=settings.embedding_api_key,
            )

    if recall is None:
        _config = RecallConfig.from_settings(settings)
        _policy = RetentionPolicy(
            hot_limit=settings.retention_hot_limit,
            hot_window_days=settings.retention_hot_window_days,
        )
        active_emb_model = (
            primary_model.active_embedding_model_id()
            if primary_model is not None and hasattr(primary_model, "active_embedding_model_id")
            else None
        ) or settings.embedding_model
        _semantic = SemanticRecall(
            vault,
            embed_fn=embeddings.embed,
            active_model=active_emb_model,
            config=_config,
        )
        recall = Recall(vault=vault, config=_config, semantic_strategy=_semantic, policy=_policy)

    if message_processor is None:
        message_processor = MessageProcessor(
            vault=vault,
            ai_provider=ai_provider,
            injection_filter=injection_filter,
            output_scanner=output_scanner,
            recall=recall,
            active_model=primary_model,
        )

    if module_registry is None:
        module_registry = {}

    if note_classifier_fn is None:
        note_classifier_fn = classify_note

    if embedding_model_loaded is None:
        if primary_model is not None and hasattr(primary_model, "is_ready"):
            verdict = await primary_model.is_ready("embedding")
            embedding_model_loaded = verdict.ready
        else:
            embedding_model_loaded = False
        if embedding_model_loaded:
            logger.info("Embedding model ready ✓")
        else:
            logger.warning(
                "No compatible embedding model available — load an embedding model "
                "(e.g. nomic-embed-text-v1.5) to enable semantic recall."
            )

    if vault_jobs is None:
        vault_jobs = VaultJobs(
            vault=vault,
            classifier=note_classifier_fn,
            embedder=embeddings.embed,
            settings=settings,
            http_client=http_client,
            task_runner=task_runner,
            model_runtime=primary_model,
        )

    if judge is None:
        primary_wire = (
            getattr(getattr(primary_model, "_chat_slot", None), "wire", None)
            if primary_model is not None
            else None
        )
        judge = await build_judge_runtime(settings, http_client, primary_wire=primary_wire)

    channel_registry = ChannelBindingRegistry(
        store=JsonFileBindingStore(getattr(settings, "channel_bindings_path", "data/channel_bindings.json"))
    )
    personality_engine = PersonalityEngine()
    channel_gateway = ChannelGateway(
        registry=channel_registry,
        personality_engine=personality_engine,
        processor=message_processor,
    )

    return AppGraph(
        settings=settings,
        http_client=http_client,
        model_registry=model_registry,
        ai_provider=ai_provider,
        ai_provider_name=ai_provider_name,
        vault=vault,
        embedding_model_loaded=embedding_model_loaded,
        injection_filter=injection_filter,
        output_scanner=output_scanner,
        message_processor=message_processor,
        recall=recall,
        module_registry=module_registry,
        embeddings=embeddings,
        note_classifier_fn=note_classifier_fn,
        active_model=active_model,
        primary_model=primary_model,
        vault_jobs=vault_jobs,
        judge=judge,
        channel_registry=channel_registry,
        personality_engine=personality_engine,
        channel_gateway=channel_gateway,
    )


async def initialize_startup(
    app: "FastAPI", settings: "Settings", http_client: "httpx.AsyncClient"
) -> StartupResult:
    """Build graph, pin runtime state, and enforce startup policy."""
    graph = await build_application(settings, http_client)

    # ADR-0007 step 4. The five structured-completion call sites are module-level
    # coroutines with no graph reference, so the seam is registered for them here
    # rather than threaded through. Registering the SAME object the chat path uses
    # is what makes "at most one model-list fetch per TTL window" true across a
    # whole 6 Rs run instead of once per stage.
    active_seam = getattr(graph, "primary_model", None) or getattr(
        graph, "active_model", None
    )
    set_structured_active_model(active_seam)

    app.state.route_ctx = RouteContext(
        vault=graph.vault,
        processor=graph.message_processor,
        settings=graph.settings,
        http_client=graph.http_client,
        classify=graph.note_classifier_fn,
        embedder=graph.embeddings.embed,
        module_registry=graph.module_registry,
        ai_provider_name=graph.ai_provider_name,
        recall=graph.recall,
        ai_provider=graph.ai_provider,
        # getattr, not attribute access: several test fakes are SimpleNamespace
        # graphs built before this field existed, and startup must not break on
        # one of them.
        active_model=active_seam,
        vault_jobs=getattr(graph, "vault_jobs", None),
        judge=getattr(graph, "judge", None),
        channel_registry=getattr(graph, "channel_registry", None),
        personality_engine=getattr(graph, "personality_engine", None),
        channel_gateway=getattr(graph, "channel_gateway", None),
    )
    app.state.settings = graph.settings
    app.state.vault = graph.vault

    warnings: list[str] = []
    try:
        persona = await graph.vault.read_persona()
    except VaultUnreachableError as exc:
        warnings.append(
            "Obsidian REST API unavailable at startup — memory features degraded. "
            "Ensure Obsidian is running with Local REST API plugin enabled "
            f"(HTTP mode port 27123). {exc}"
        )
    else:
        if persona is None:
            raise RuntimeError(
                "sentinel/persona.md missing from Vault — operator setup required (see README)"
            )
        logger.info("Persona loaded from vault (%d chars)", len(persona))

    # D-06: non-blocking startup INDEX REBUILD so a cold start (no prior
    # embedding-index.json) becomes semantically searchable without operator
    # action.  Fires rebuild_embedding_index() — an INDEX-ONLY routine that
    # walks the vault, (re)embeds bodies, and writes ops/sweeps/embedding-index.json
    # WITHOUT ever classifying, relocating, or trashing a note.
    #
    # *** UAT INCIDENT POST-MORTEM ***
    # The original implementation called the FULL destructive run_sweep() here.
    # On first boot, models were not yet loaded, so classifications were degraded,
    # and the sweeper RELOCATED sentinel/persona.md → learning/persona/, crash-looping
    # every subsequent boot at composition.py:424 (persona missing).
    # This is fixed by using rebuild_embedding_index() which can NEVER relocate or
    # trash any vault file — it uses ONLY read/write/list primitives (T-40-13).
    #
    # On-demand rebuild trigger (D-06): the EXISTING admin-gated
    # POST /vault/sweep/start route (note.py) runs run_sweep() via start_sweep()
    # and therefore re-emits the embedding index with a mandatory fail-closed probe.
    # No new unauthenticated surface is introduced (T-40-09).
    from app.services.vault_sweeper import rebuild_embedding_index as _rebuild_embedding_index

    # Phase 45 (NOTE-03 / D-04): non-blocking startup rebuild of the links
    # sidecar (ops/graph/links-index.json), alongside the embedding-index
    # startup rebuild. rebuild_links_index() is INDEX-ONLY — it uses only
    # list_under/read_note/write_note and never relocates or trashes a note —
    # so a cold start becomes graph-queryable (:graph/:stats/:check) without
    # operator action. A failure here is logged and non-fatal, exactly like
    # the embedding-index rebuild.
    from app.services.links_sidecar_index import rebuild_links_index as _rebuild_links_index

    # Both rebuilds acquire the SAME vault sweep lock (ObsidianVault.
    # acquire_sweep_lock), which is serialized by a module-level asyncio.Lock
    # (becb590). Running them as two independent concurrent tasks meant the
    # loser was correctly denied the lock and raised SweepInProgressError —
    # a real functional loss (links-index silently skipped on every cold
    # start), not just a benign race. Fix: run both rebuilds SEQUENTIALLY
    # inside a single background task so each acquires-and-releases the lock
    # in turn and BOTH complete. Each keeps its own try/except so one
    # failing still leaves the other attempted and logged non-fatally.
    async def _startup_rebuild_sequential() -> None:
        try:
            _report = await _rebuild_embedding_index(
                graph.vault,
                graph.embeddings.embed,
                model_loaded=graph.embedding_model_loaded,
            )
            # Reflect the REPORT'S actual status — a "partial" rebuild (the
            # embedder raised mid-run) is a real semantic-recall degradation
            # and must be loud, not folded into the same INFO line a full
            # success gets. Never fatal to startup either way (D-06).
            if _report.status == "partial":
                logger.error(
                    "Startup embedding-index rebuild PARTIAL (%s) — semantic "
                    "recall will be degraded until the next successful rebuild",
                    "; ".join(_report.errors) or "no error detail",
                )
            elif _report.status == "skipped":
                logger.warning(
                    "Startup embedding-index rebuild skipped — embedding "
                    "model not loaded; semantic recall will be degraded "
                    "until the next successful rebuild"
                )
            else:
                logger.info("Startup embedding-index rebuild complete")
        except Exception as exc:
            logger.warning(
                "Startup embedding-index rebuild failed (non-fatal): %r", exc
            )

        try:
            await _rebuild_links_index(graph.vault)
            logger.info("Startup links-index rebuild complete")
        except Exception as exc:
            logger.warning(
                "Startup links-index rebuild failed (non-fatal): %r", exc
            )

    # WR-02: keep a strong reference to the task so it can't be GC-collected
    # before completion. Store on app.state and register a done-callback that
    # discards the reference once the task finishes. Both
    # startup_rebuild_task and startup_links_rebuild_task are retained (no
    # other code in the tree reads these attributes independently — grepped
    # sentinel-core/ — so both intentionally point at the SAME task now that
    # the two rebuilds share one sequential background task).
    _rebuild_task = asyncio.create_task(_startup_rebuild_sequential())
    app.state.startup_rebuild_task = _rebuild_task
    app.state.startup_links_rebuild_task = _rebuild_task

    def _clear_startup_rebuild_task(_task: asyncio.Task) -> None:
        app.state.startup_rebuild_task = None
        app.state.startup_links_rebuild_task = None

    _rebuild_task.add_done_callback(_clear_startup_rebuild_task)

    # Onboarding (GH #38): non-blocking startup self-profile completeness
    # check. Fires _startup_profile_check() in its own background task —
    # same posture as the index rebuilds above: never awaited inline (so it
    # cannot block boot), and internally wrapped so a vault failure can never
    # escape into startup. It does not need the vault sweep lock (read-only,
    # no write/relocate/trash), so it is scheduled independently rather than
    # folded into _startup_rebuild_sequential.
    _profile_check_task = asyncio.create_task(_startup_profile_check(graph.vault))
    app.state.startup_profile_check_task = _profile_check_task

    def _clear_startup_profile_check_task(_task: asyncio.Task) -> None:
        app.state.startup_profile_check_task = None

    _profile_check_task.add_done_callback(_clear_startup_profile_check_task)

    return StartupResult(graph=graph, warnings=warnings)


async def _startup_profile_check(vault: "Vault") -> None:
    """Log the self-profile completeness state at startup.

    WARNING when incomplete (names the unfilled paths), INFO when complete.
    Never raises: a ``profile_status`` failure (vault error) is caught and
    logged non-fatally — identical posture to the embedding-index /
    links-index startup rebuilds, which must never block or fail boot.
    """
    try:
        status = await profile_status(vault)
    except Exception as exc:
        logger.warning("Startup self-profile check failed (non-fatal): %r", exc)
        return

    total = len(status.paths)
    if status.complete:
        logger.info("Self-profile complete (%d/%d files filled)", total, total)
    else:
        n_unfilled = len(status.unfilled)
        logger.warning(
            "Self-profile incomplete: %d of %d files are unfilled stubs (%s) — "
            "the Sentinel has no personal context; run onboarding.",
            n_unfilled,
            total,
            ", ".join(status.unfilled),
        )
