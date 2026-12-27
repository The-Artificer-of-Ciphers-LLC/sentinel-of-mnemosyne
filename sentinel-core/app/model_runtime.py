"""Deep runtime module for OpenAI-compatible local model discovery, routing, and safety (ADR-0009)."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING, Any, Callable, Mapping, Protocol, Sequence

from app.errors import (
    EmbeddingModelDriftError,
    EmbeddingModelUnavailable,
    ModelNotServedError,
    ModelSelectorError,
    ModelSetupError,
)
from app.model_policy import (
    CURATED_CHAT_PATTERNS,
    EmbeddingPurpose,
    EmbeddingResult,
    ModelProfile,
    ModelRole,
    PolicyConfig,
    ReadinessVerdict,
    SetupIssue,
    SetupReport,
    WireCatalog,
    assign_role,
    build_inventory,
    build_setup_report,
    evaluate_readiness,
    format_embedding_inputs,
    prefix_openai_model,
    resolve_embedding_spec,
)
from app.services.embedding_sidecar_index import EMBEDDING_INDEX_PATH, decode_index_body
from sentinel_shared.model_profiles import FAMILY_PROFILES, _substring_match

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.clients.openai_wire import OpenAIWirePort

logger = logging.getLogger(__name__)


def lookup_stop_sequences(family: str, model_id: str) -> tuple[str, ...]:
    """Resolve stop sequences synchronously from ``FAMILY_PROFILES`` or ``model_id``."""
    if family:
        fp = FAMILY_PROFILES.get(family)
        if fp is not None:
            return tuple(fp.stop_sequences or ())
    fallback = _substring_match(model_id)
    if fallback is not None:
        return tuple(fallback.stop_sequences or ())
    return ()


class EmbeddingLockPort(Protocol):
    """Port for reading and recording the vault's locked embedding model."""

    async def read_locked_model(self) -> str | None: ...

    async def record_locked_model(self, model_id: str, dimensions: int) -> None: ...


class VaultEmbeddingLock:
    """Reads the active embedding model from ``ops/sweeps/embedding-index.json``."""

    def __init__(self, vault: Any) -> None:
        self._vault = vault
        self._cached_lock: str | None = None
        self._checked_vault = False

    def current_lock(self) -> str | None:
        return self._cached_lock

    async def read_locked_model(self) -> str | None:
        if self._cached_lock:
            return self._cached_lock
        if self._vault is None or self._checked_vault:
            return self._cached_lock
        try:
            raw = await self._vault.read_note(EMBEDDING_INDEX_PATH)
        except Exception:
            return None
        self._checked_vault = True
        if not raw:
            return None
        index = decode_index_body(raw, EMBEDDING_INDEX_PATH)
        for entry in index.values():
            if not isinstance(entry, Mapping):
                continue
            if entry.get("stale"):
                continue
            model = entry.get("embedding_model")
            if isinstance(model, str) and model.strip():
                self._cached_lock = model.strip()
                return self._cached_lock
        return None

    async def record_locked_model(self, model_id: str, dimensions: int) -> None:
        self._cached_lock = model_id
        self._checked_vault = True


class _WireSlot:
    """Per-endpoint TTL cache, single-flight lock, and LKG state."""

    def __init__(self, wire: "OpenAIWirePort", *, force_embedding: bool = False) -> None:
        self.wire = wire
        self.force_embedding = force_embedding
        self.lock = asyncio.Lock()
        self.catalog: WireCatalog | None = None
        self.inventory: tuple[ModelProfile, ...] = ()
        self.fetched_at: float | None = None

    def invalidate(self) -> None:
        self.fetched_at = None

    def is_fresh(self, now: float, ttl_seconds: float) -> bool:
        return (
            self.catalog is not None
            and self.fetched_at is not None
            and (now - self.fetched_at) < ttl_seconds
        )


class ModelRuntime:
    """Single deep module owning model discovery, role assignment, and safety gates."""

    def __init__(
        self,
        wire: "OpenAIWirePort",
        policy: PolicyConfig | None = None,
        *,
        embedding_wire: "OpenAIWirePort | None" = None,
        sidecar_wire: "OpenAIWirePort | None" = None,
        sidecar_negative_ttl: float = 10.0,
        embedding_lock: EmbeddingLockPort | None = None,
        cloud_configured: bool = False,
        cloud_only: bool = False,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._policy = policy or PolicyConfig()
        self._clock = clock or time.monotonic
        self._embedding_lock = embedding_lock
        self._cloud_configured = cloud_configured
        self._cloud_only = cloud_only
        self._chat_slot = _WireSlot(wire, force_embedding=False)
        self._shared_wire = embedding_wire is None or embedding_wire is wire
        self._embed_slot = (
            self._chat_slot
            if self._shared_wire
            else _WireSlot(embedding_wire, force_embedding=True)
        )
        self._sidecar_slot: _WireSlot | None = (
            _WireSlot(sidecar_wire, force_embedding=True)
            if (sidecar_wire is not None and self._shared_wire)
            else None
        )
        self._sidecar_negative_ttl = sidecar_negative_ttl
        self._sidecar_failed_at: float | None = None
        self._last_known_good: dict[str, ModelProfile] = {}

    def _slot_for(self, role: ModelRole) -> _WireSlot:
        return self._embed_slot if role == "embedding" else self._chat_slot

    def invalidate(self) -> None:
        """Mark cached discovery snapshots stale so the next call refreshes."""
        self._chat_slot.invalidate()
        self._embed_slot.invalidate()
        if self._sidecar_slot is not None:
            self._sidecar_slot.invalidate()
        self._sidecar_failed_at = None

    def cached(self, role: ModelRole = "chat") -> ModelProfile | None:
        """Synchronously return the last resolved profile for ``role``, if any."""
        return self._last_known_good.get(role)

    def cached_profile(self, kind: str) -> ModelProfile | None:
        """Back-compat alias for ``cached(role)``."""
        return self._last_known_good.get(kind)

    def active_embedding_model_id(self) -> str | None:
        """Return the cached/locked/pinned embedding model ID if known synchronously."""
        cached = self._last_known_good.get("embedding")
        if cached is not None:
            return cached.model_id
        if self._embedding_lock is not None and hasattr(self._embedding_lock, "current_lock"):
            lock_val = self._embedding_lock.current_lock()
            if lock_val:
                return lock_val
        return self._policy.embedding_pin or None

    async def _refresh_slot(self, slot: _WireSlot, *, force: bool) -> tuple[WireCatalog, tuple[ModelProfile, ...]]:
        now = self._clock()
        if not force and slot.is_fresh(now, self._policy.ttl_seconds):
            assert slot.catalog is not None
            return slot.catalog, slot.inventory

        async with slot.lock:
            now = self._clock()
            if not force and slot.is_fresh(now, self._policy.ttl_seconds):
                assert slot.catalog is not None
                return slot.catalog, slot.inventory

            catalog = await slot.wire.list_models()
            inventory = build_inventory(
                catalog,
                stop_lookup=lookup_stop_sequences,
                force_embedding=slot.force_embedding,
            )
            slot.catalog = catalog
            slot.inventory = inventory
            slot.fetched_at = now
            return catalog, inventory

    async def _read_locked_embedding(self) -> str | None:
        if self._embedding_lock is None:
            return None
        try:
            return await self._embedding_lock.read_locked_model()
        except Exception as exc:
            logger.warning("Failed to read embedding lock (%s); treating as unlocked", exc)
            return None

    async def _try_refresh_sidecar(
        self, *, force: bool
    ) -> tuple[WireCatalog, tuple[ModelProfile, ...]] | None:
        """Probe the optional portable CPU embeddings sidecar with negative caching."""
        if self._sidecar_slot is None:
            return None
        if not force and self._sidecar_failed_at is not None:
            if (self._clock() - self._sidecar_failed_at) < self._sidecar_negative_ttl:
                return None
        try:
            res = await self._refresh_slot(self._sidecar_slot, force=force)
        except Exception as exc:
            logger.debug("Sidecar embedding probe failed (%s: %s)", type(exc).__name__, exc)
            self._sidecar_failed_at = self._clock()
            return None
        self._sidecar_failed_at = None
        return res

    async def _resolve_embedding_with_slot(
        self, *, refresh: bool
    ) -> tuple[ModelProfile, _WireSlot]:
        """Resolve the embedding profile and the exact wire slot that serves it."""
        locked_embedding = await self._read_locked_embedding()
        lkg = self._last_known_good.get("embedding")

        if not self._shared_wire:
            try:
                _cat, inv = await self._refresh_slot(self._embed_slot, force=refresh)
            except Exception as exc:
                if lkg is not None:
                    logger.warning(
                        "Embedding refresh failed (%s: %s) — serving last-known-good %r",
                        type(exc).__name__,
                        exc,
                        lkg.model_id,
                    )
                    return lkg, self._embed_slot
                raise EmbeddingModelUnavailable(
                    f"Embedding backend unreachable: {exc}"
                ) from exc
            profile = assign_role(
                inv,
                "embedding",
                self._policy,
                last_known_good=lkg,
                locked_embedding=locked_embedding,
            )
            self._last_known_good["embedding"] = profile
            return profile, self._embed_slot

        primary_policy_err: Exception | None = None
        primary_conn_err: Exception | None = None

        if not self._cloud_only:
            try:
                _chat_cat, chat_inv = await self._refresh_slot(
                    self._chat_slot, force=refresh
                )
            except Exception as exc:
                primary_conn_err = exc
            else:
                try:
                    profile = assign_role(
                        chat_inv,
                        "embedding",
                        self._policy,
                        last_known_good=lkg,
                        locked_embedding=locked_embedding,
                    )
                    self._last_known_good["embedding"] = profile
                    return profile, self._chat_slot
                except (EmbeddingModelDriftError, ModelSetupError) as exc:
                    primary_policy_err = exc

        sidecar_res = await self._try_refresh_sidecar(force=refresh)
        if sidecar_res is not None:
            _sc_cat, sc_inv = sidecar_res
            assert self._sidecar_slot is not None
            try:
                profile = assign_role(
                    sc_inv,
                    "embedding",
                    self._policy,
                    last_known_good=lkg,
                    locked_embedding=locked_embedding,
                )
                self._last_known_good["embedding"] = profile
                return profile, self._sidecar_slot
            except EmbeddingModelDriftError:
                raise
            except ModelSetupError:
                if primary_policy_err is not None:
                    raise primary_policy_err
                raise

        if primary_policy_err is not None:
            raise primary_policy_err
        if lkg is not None:
            logger.warning(
                "Embedding refresh failed (%s) — serving last-known-good %r",
                primary_conn_err,
                lkg.model_id,
            )
            return lkg, self._chat_slot
        raise EmbeddingModelUnavailable(
            f"Embedding backend unreachable: {primary_conn_err or 'sidecar unreachable'}"
        )

    async def resolve(self, role: ModelRole = "chat", *, refresh: bool = False) -> ModelProfile:
        """Resolve the active ``ModelProfile`` for ``role``."""
        if role == "embedding":
            profile, _slot = await self._resolve_embedding_with_slot(refresh=refresh)
            return profile
        if self._cloud_only and self._policy.offline_fallback_model:
            return ModelProfile(
                model_id=self._policy.offline_fallback_model,
                litellm_model=self._policy.offline_fallback_model,
                api_base=None,
                context_window=self._policy.context_cap or 200_000,
                task_kind=role,
                live=False,
            )

        slot = self._slot_for(role)
        locked_embedding = None

        try:
            _catalog, inventory = await self._refresh_slot(slot, force=refresh)
        except Exception as exc:
            lkg = self._last_known_good.get(role)
            if lkg is not None:
                logger.warning(
                    "Model refresh failed (%s: %s) — serving last-known-good %r for role=%r",
                    type(exc).__name__,
                    exc,
                    lkg.model_id,
                    role,
                )
                return lkg
            if self._policy.offline_fallback_model:
                model_id = self._policy.offline_fallback_model
                return ModelProfile(
                    model_id=model_id,
                    litellm_model=prefix_openai_model(model_id),
                    api_base=slot.catalog.base_url if slot.catalog else None,
                    stop_sequences=lookup_stop_sequences("", model_id),
                    task_kind=role,
                    live=False,
                )
            issue = SetupIssue(
                code="no_local_server",
                severity="error",
                summary="Could not reach a local OpenAI-compatible AI server.",
                recommended_models=CURATED_CHAT_PATTERNS,
                next_step=(
                    "Start LM Studio, Ollama, llama.cpp, or mlx-serve (or set AI_BASE_URL in .env)."
                ),
            )
            raise ModelSetupError(f"AI server unreachable: {exc}", issue=issue) from exc

        profile = assign_role(
            inventory,
            role,
            self._policy,
            last_known_good=self._last_known_good.get(role),
            locked_embedding=locked_embedding,
        )
        self._last_known_good[role] = profile
        return profile

    async def for_task(self, kind: str) -> ModelProfile:
        """Back-compat alias for ``resolve(role)``."""
        role: ModelRole = kind if kind in ("chat", "structured", "fast", "embedding") else "chat"  # type: ignore[assignment]
        return await self.resolve(role)

    async def is_ready(self, role: ModelRole) -> ReadinessVerdict:
        """Always-live, fail-closed readiness verdict; never raises."""
        if role == "embedding" and self._shared_wire:
            locked_embedding = await self._read_locked_embedding()
            primary_verdict: ReadinessVerdict | None = None
            primary_exc: Exception | None = None
            if not self._cloud_only:
                try:
                    _cat, chat_inv = await self._refresh_slot(self._chat_slot, force=True)
                    primary_verdict = evaluate_readiness(
                        chat_inv, "embedding", self._policy, locked_embedding=locked_embedding
                    )
                    if primary_verdict.ready:
                        return primary_verdict
                except Exception as exc:
                    primary_exc = exc

            if self._sidecar_slot is not None:
                sidecar_res = await self._try_refresh_sidecar(force=True)
                if sidecar_res is not None:
                    _sc_cat, sc_inv = sidecar_res
                    sc_verdict = evaluate_readiness(
                        sc_inv, "embedding", self._policy, locked_embedding=locked_embedding
                    )
                    if sc_verdict.ready or primary_exc is not None or self._cloud_only:
                        return sc_verdict

            if primary_verdict is not None:
                return primary_verdict
            return ReadinessVerdict(
                ready=False,
                role="embedding",
                reason=f"unreachable:{type(primary_exc).__name__}" if primary_exc else "unreachable:sidecar",
            )

        slot = self._slot_for(role)
        try:
            _catalog, inventory = await self._refresh_slot(slot, force=True)
        except Exception as exc:
            return ReadinessVerdict(
                ready=False,
                role=role,
                reason=f"unreachable:{type(exc).__name__}",
            )

        locked_embedding = await self._read_locked_embedding() if role == "embedding" else None
        canary_ok: bool | None = None
        if role == "structured":
            verdict = evaluate_readiness(
                inventory, role, self._policy, locked_embedding=locked_embedding
            )
            if verdict.profile is not None and not verdict.profile.capabilities_observed:
                canary_ok = await slot.wire.probe_structured_capable(verdict.profile.model_id)
                return evaluate_readiness(
                    inventory,
                    role,
                    self._policy,
                    locked_embedding=locked_embedding,
                    canary_ok=canary_ok,
                )
            return verdict

        return evaluate_readiness(
            inventory,
            role,
            self._policy,
            locked_embedding=locked_embedding,
            canary_ok=canary_ok,
        )

    async def setup_report(self, *, refresh: bool = False) -> SetupReport:
        """Return a complete diagnostic ``SetupReport``; never raises."""
        chat_catalog: WireCatalog | None = None
        chat_inventory: tuple[ModelProfile, ...] = ()
        embed_catalog: WireCatalog | None = None
        embed_inventory: tuple[ModelProfile, ...] = ()

        if not self._cloud_only:
            try:
                chat_catalog, chat_inventory = await self._refresh_slot(
                    self._chat_slot, force=refresh
                )
            except Exception as exc:
                logger.debug("setup_report chat discovery failed: %s", exc)

        locked_embedding = await self._read_locked_embedding()

        if self._shared_wire:
            embed_catalog, embed_inventory = chat_catalog, chat_inventory
            if self._sidecar_slot is not None:
                primary_embed_ready = (
                    not self._cloud_only
                    and evaluate_readiness(
                        chat_inventory,
                        "embedding",
                        self._policy,
                        locked_embedding=locked_embedding,
                    ).ready
                )
                if not primary_embed_ready:
                    sidecar_res = await self._try_refresh_sidecar(force=refresh)
                    if sidecar_res is not None:
                        embed_catalog, embed_inventory = sidecar_res
        else:
            try:
                embed_catalog, embed_inventory = await self._refresh_slot(
                    self._embed_slot, force=refresh
                )
            except Exception as exc:
                logger.debug("setup_report embedding discovery failed: %s", exc)

        sweep_verdict = (
            await self.is_ready("structured")
            if refresh and not self._cloud_only
            else evaluate_readiness(chat_inventory, "structured", self._policy)
        )

        return build_setup_report(
            chat_catalog=chat_catalog,
            chat_inventory=chat_inventory,
            embed_catalog=embed_catalog,
            embed_inventory=embed_inventory,
            policy=self._policy,
            locked_embedding=locked_embedding,
            cloud_configured=self._cloud_configured,
            cloud_only=self._cloud_only,
            sweep_verdict=sweep_verdict,
        )

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        role: ModelRole = "chat",
        profile: ModelProfile | None = None,
        stop: Sequence[str] | None = None,
        temperature: float | None = None,
        response_format: Mapping[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> str:
        """Resolve a live profile (if omitted) and execute ``chat_complete``."""
        resolved = profile or await self.resolve(role)
        effective_stop = tuple(stop) if stop else resolved.stop_sequences
        return await self._chat_slot.wire.chat_complete(
            model_id=resolved.model_id,
            messages=messages,
            stop=effective_stop,
            temperature=temperature,
            response_format=response_format,
            timeout=timeout,
        )

    async def embed_with_metadata(
        self,
        texts: Sequence[str],
        *,
        purpose: EmbeddingPurpose = "raw",
    ) -> EmbeddingResult:
        """Resolve the embedding model, apply family formatting, and return vectors + provenance."""
        profile, slot = await self._resolve_embedding_with_slot(refresh=False)
        spec = profile.embedding_spec or resolve_embedding_spec(
            profile.model_id, profile.family
        )
        formatted = format_embedding_inputs(texts, spec, purpose=purpose)
        try:
            vectors = await slot.wire.create_embeddings(
                model_id=profile.model_id,
                texts=formatted,
            )
        except ModelNotServedError:
            profile, slot = await self._resolve_embedding_with_slot(refresh=True)
            spec = profile.embedding_spec or resolve_embedding_spec(
                profile.model_id, profile.family
            )
            formatted = format_embedding_inputs(texts, spec, purpose=purpose)
            try:
                vectors = await slot.wire.create_embeddings(
                    model_id=profile.model_id,
                    texts=formatted,
                )
            except ModelNotServedError as exc:
                raise EmbeddingModelUnavailable(str(exc)) from exc

        dims = len(vectors[0]) if vectors else 0
        if vectors and self._embedding_lock is not None:
            try:
                await self._embedding_lock.record_locked_model(profile.model_id, dims)
            except Exception as exc:
                logger.debug("Non-fatal failure recording embedding lock: %s", exc)
        return EmbeddingResult(
            vectors=vectors,
            model_id=profile.model_id,
            dimensions=dims,
            family=spec.family,
            format_id=spec.format_id,
        )

    async def embed(
        self,
        texts: list[str],
        *,
        purpose: EmbeddingPurpose = "raw",
    ) -> list[list[float]]:
        """Resolve the embedding model, format for ``purpose``, and return vectors."""
        result = await self.embed_with_metadata(texts, purpose=purpose)
        return result.vectors
