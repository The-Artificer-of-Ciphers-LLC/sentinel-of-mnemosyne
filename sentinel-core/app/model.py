"""Compatibility facade over ``app.model_policy`` and ``app.model_runtime`` (ADR-0009).

``LMStudioModelSource``, ``LlamaCppModelSource``, and ``MlxServeModelSource``
have been replaced by the unified OpenAI-compatible ``HttpOpenAIWireAdapter``
and ``ModelRuntime`` in ``app/clients/openai_wire.py`` and
``app/model_runtime.py``.

``ActiveModel``, ``StaticModelSource``, ``ModelCandidates``, and ``ModelProfile``
remain exported here so existing callers and test fixtures continue to work
while migrating to ``ModelRuntime``.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, replace
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from app.errors import ModelSelectorError
from app.model_policy import (
    CAPABILITY_TOOL_USE,
    CAPABILITY_VISION,
    CONTEXT_SOURCE_DECLARED,
    CONTEXT_SOURCE_LOADED,
    CONTEXT_SOURCE_MAX,
    DECLARED_DEFAULT_CONTEXT_WINDOW,
    DECLARED_TOKENIZER_ENCODING,
    DEFAULT_TTL_SECONDS,
    EMBEDDING_TYPES,
    TASK_CAPABILITY_REQUIREMENTS,
    ModelProfile,
    normalize_openai_base_url as _normalize_openai_base_url,
    positive_int as _positive_int,
    prefix_openai_model,
    resolve_context_window,
    strip_provider_prefix as _unprefixed,
)
from app.model_runtime import lookup_stop_sequences

logger = logging.getLogger(__name__)


async def resolve_stop_sequences(family: str, model_id: str) -> tuple[str, ...]:
    """Resolve stop sequences for a model family or id."""
    return lookup_stop_sequences(family, model_id)


def _prefixed(model_id: str, provider_prefix: str) -> str:
    if not provider_prefix:
        return model_id
    if provider_prefix == "openai/":
        return prefix_openai_model(model_id)
    if model_id.startswith(provider_prefix):
        return model_id
    return f"{provider_prefix}{model_id}"


def _resolve_context_window(
    loaded_window: Any, max_window: Any, *, model_id: str
) -> tuple[int, str]:
    return resolve_context_window(loaded_window, max_window, model_id=model_id)


@dataclass(frozen=True)
class ModelCandidates:
    """Two-tier candidate list returned by a legacy ``ModelSource``."""

    loaded: tuple[ModelProfile, ...] = ()
    reported: tuple[ModelProfile, ...] = ()


class ModelSource(Protocol):
    """Legacy protocol for test sources."""

    async def candidates(self) -> ModelCandidates: ...


class StaticModelSource:
    """Config-derived candidates — no I/O."""

    def __init__(self, profiles: Sequence[ModelProfile]) -> None:
        self._profiles = tuple(profiles)

    async def candidates(self) -> ModelCandidates:
        return ModelCandidates(loaded=self._profiles, reported=self._profiles)


_PROVIDER_STATIC_SPEC: dict[str, tuple[str, str, str]] = {
    "lmstudio": ("model_name", "openai/", "lmstudio_base_url"),
    "claude": ("claude_model", "", ""),
    "ollama": ("ollama_model", "ollama/", "ollama_base_url"),
    "llamacpp": ("llamacpp_model", "openai/", "llamacpp_base_url"),
    "mlx-serve": ("mlx_serve_model", "openai/", "mlx_serve_base_url"),
}


async def build_static_profiles(
    settings: Any,
    *,
    provider: str | None = None,
    seed: Mapping[str, Any] | None = None,
) -> list[ModelProfile]:
    provider = provider or getattr(settings, "ai_provider", "lmstudio") or "lmstudio"
    model_attr, prefix, base_attr = _PROVIDER_STATIC_SPEC.get(
        provider, _PROVIDER_STATIC_SPEC["lmstudio"]
    )
    model_id = getattr(settings, model_attr, None) or getattr(settings, "model_name", "")
    if not model_id:
        return []

    if seed is None:
        from app.services.model_registry import _load_seed  # noqa: PLC0415

        seed = _load_seed()

    capabilities: set[str] = set()
    window = DECLARED_DEFAULT_CONTEXT_WINDOW
    window_source = CONTEXT_SOURCE_DECLARED
    seed_entry = seed.get(model_id) if seed else None
    if seed_entry is not None:
        seed_window = _positive_int(getattr(seed_entry, "context_window", None))
        if seed_window is not None:
            window = seed_window
            window_source = CONTEXT_SOURCE_MAX
        seed_capabilities = getattr(seed_entry, "capabilities", None) or {}
        if seed_capabilities.get("function_calling"):
            capabilities.add(CAPABILITY_TOOL_USE)
        if seed_capabilities.get("vision"):
            capabilities.add(CAPABILITY_VISION)

    api_base = getattr(settings, base_attr, None) if base_attr else None
    return [
        ModelProfile(
            model_id=model_id,
            litellm_model=_prefixed(model_id, prefix),
            api_base=api_base,
            context_window=window,
            stop_sequences=await resolve_stop_sequences("", model_id),
            capabilities=frozenset(capabilities),
            reasoning=None,
            family="",
            context_window_source=window_source,
            loaded=True,
            capabilities_observed=False,
        )
    ]


async def static_model_source(
    settings: Any,
    *,
    provider: str | None = None,
    seed: Mapping[str, Any] | None = None,
) -> StaticModelSource:
    return StaticModelSource(
        await build_static_profiles(settings, provider=provider, seed=seed)
    )


class ActiveModel:
    """Legacy TTL resolver preserved for test compatibility; production uses ``ModelRuntime``."""

    def __init__(
        self,
        sources: Sequence[ModelSource],
        settings: Any = None,
        *,
        clock: Callable[[], float] | None = None,
        ttl_seconds: float | None = None,
    ) -> None:
        self._sources = tuple(sources)
        self._settings = settings
        self._clock = clock or time.monotonic
        if ttl_seconds is None:
            ttl_seconds = getattr(settings, "model_ttl_seconds", None) or DEFAULT_TTL_SECONDS
        self._ttl = float(ttl_seconds)
        self._candidates: ModelCandidates | None = None
        self._fetched_at: float | None = None
        self._last_known_good: dict[str, ModelProfile] = {}

    def invalidate(self) -> None:
        self._fetched_at = None

    def cached_profile(self, kind: str) -> ModelProfile | None:
        return self._last_known_good.get(kind)

    async def for_task(self, kind: str) -> ModelProfile:
        now = self._clock()
        fresh = (
            self._candidates is not None
            and self._fetched_at is not None
            and (now - self._fetched_at) < self._ttl
        )
        if not fresh:
            candidates, served = await self._refresh(kind)
            if served is not None:
                return served
            self._candidates = candidates
            self._fetched_at = now

        profile = self._resolve(kind, self._candidates)
        profile = replace(profile, task_kind=kind)
        cap = _positive_int(getattr(self._settings, "model_context_cap", None))
        if cap is not None and profile.context_window > cap:
            profile = replace(profile, context_window=cap)
        self._last_known_good[kind] = profile
        return profile

    async def _refresh(self, kind: str) -> tuple[ModelCandidates, ModelProfile | None]:
        errors: list[Exception] = []
        for source in self._sources:
            try:
                candidates = await source.candidates()
            except Exception as exc:
                errors.append(exc)
                lkg = self._last_known_good.get(kind)
                if lkg is not None:
                    return ModelCandidates(), lkg
                continue
            return candidates, None
        if errors:
            raise ModelSelectorError(
                f"No model source could answer for task_kind={kind!r}: {errors[0]}"
            ) from errors[0]
        return ModelCandidates(), None

    def _resolve(self, kind: str, candidates: ModelCandidates | None) -> ModelProfile:
        if candidates is None or not candidates.reported:
            raise ModelSelectorError(f"No model candidates for task_kind={kind!r}")
        reported_ids = {_unprefixed(p.model_id) for p in candidates.reported}
        if candidates.loaded:
            winner = self._run_ladder(kind, candidates.loaded, reported_ids)
            if winner is None:
                raise ModelSelectorError(
                    f"{len(candidates.loaded)} model(s) loaded for task_kind={kind!r} and none disambiguated."
                )
            return winner
        winner = self._run_ladder(kind, candidates.reported, reported_ids)
        if winner is None:
            raise ModelSelectorError(
                f"Nothing is loaded and {len(candidates.reported)} model(s) could not be disambiguated."
            )
        return winner

    def _run_ladder(
        self, kind: str, tier: Sequence[ModelProfile], reported_ids: set[str]
    ) -> ModelProfile | None:
        required = TASK_CAPABILITY_REQUIREMENTS.get(kind, frozenset())
        filtered = [
            p for p in tier if required.issubset(p.capabilities) or not p.capabilities_observed
        ]
        filtered_ids = {p.model_id for p in filtered}
        by_id: dict[str, ModelProfile] = {}
        for p in tier:
            by_id.setdefault(p.model_id, p)
            by_id.setdefault(_unprefixed(p.model_id), p)
            by_id.setdefault(p.litellm_model, p)
        for setting_name in (f"model_task_{kind}", "model_preferred"):
            pinned = getattr(self._settings, setting_name, None) or None
            if pinned and pinned in by_id:
                return by_id[pinned]
        remembered = self._last_known_good.get(kind)
        if remembered is not None and remembered.model_id in filtered_ids:
            return by_id[remembered.model_id]
        configured = getattr(self._settings, "model_name", None) or None
        if configured and configured in by_id and by_id[configured].model_id in filtered_ids:
            return by_id[configured]
        if len(filtered) == 1:
            return filtered[0]
        return None
