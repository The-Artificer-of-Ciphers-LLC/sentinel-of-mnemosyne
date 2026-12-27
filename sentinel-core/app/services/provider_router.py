"""ProviderRouter — primary/fallback routing without vendor SDK coupling (ADR-0009)."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import httpx

from app.errors import (
    BackendTimeoutError,
    BackendUnreachableError,
    ContextLengthError,
    ModelNotServedError,
    ProviderUnavailableError,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.model_policy import ModelProfile

_FALLBACK_TRIGGERS = (
    httpx.ConnectError,
    httpx.TimeoutException,
    BackendUnreachableError,
    BackendTimeoutError,
    ModelNotServedError,
)

logger = logging.getLogger(__name__)

_DEFAULT_TASK_KIND = "chat"


def _is_not_served_error(exc: BaseException) -> bool:
    return isinstance(exc, ModelNotServedError) or type(exc).__name__ == "NotFoundError"


def _is_fallback_trigger(exc: BaseException) -> bool:
    return isinstance(exc, _FALLBACK_TRIGGERS) or _is_not_served_error(exc)


class ProviderRouter:
    """Routes completion calls to the primary backend with optional fallback."""

    def __init__(
        self,
        primary_provider: Any,
        fallback_provider: Any = None,
        *,
        active_model: Any = None,
        fallback_model: Any = None,
    ) -> None:
        self._primary = primary_provider
        self._fallback = fallback_provider
        self._active_model = active_model
        self._fallback_model = fallback_model

    async def _call_primary(
        self,
        messages: list[dict],
        profile: "ModelProfile | None",
        *,
        stop: list[str] | None,
        temperature: float | None,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        if response_format is not None:
            return await self._primary.complete(
                messages,
                profile=profile,
                stop=stop,
                temperature=temperature,
                response_format=response_format,
            )
        if hasattr(self._primary, "resolve") and not hasattr(self._primary, "_provider"):
            # ModelRuntime expects keyword arguments when called directly
            return await self._primary.complete(
                messages,
                profile=profile,
                stop=stop,
                temperature=temperature,
            )
        return await self._primary.complete(
            messages, profile, stop=stop, temperature=temperature
        )

    async def complete(
        self,
        messages: list[dict],
        profile: "ModelProfile | None" = None,
        stop: list[str] | None = None,
        temperature: float | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        """Try primary provider; on 404 retry once with fresh discovery, then fallback."""
        try:
            return await self._call_primary(
                messages,
                profile,
                stop=stop,
                temperature=temperature,
                response_format=response_format,
            )
        except Exception as primary_exc:
            if not _is_fallback_trigger(primary_exc):
                raise

            logger.error(
                "Primary provider failed (%s: %s)",
                type(primary_exc).__name__,
                primary_exc,
            )

            if _is_not_served_error(primary_exc) and self._active_model is not None:
                fresh = await self._reresolve(profile)
                if fresh is not None:
                    logger.warning(
                        "Primary reported model not served — re-resolved %r and retrying ONCE",
                        fresh.model_id,
                    )
                    try:
                        return await self._call_primary(
                            messages,
                            fresh,
                            stop=stop,
                            temperature=temperature,
                            response_format=response_format,
                        )
                    except Exception as retry_exc:
                        if not _is_fallback_trigger(retry_exc):
                            raise
                        primary_exc = retry_exc

            if self._fallback is None:
                raise ProviderUnavailableError(
                    f"Primary provider unavailable ({type(primary_exc).__name__}) and no fallback configured."
                ) from primary_exc

            logger.warning("Attempting fallback provider...")
            try:
                if hasattr(self._fallback, "complete"):
                    import inspect  # noqa: PLC0415

                    params = inspect.signature(self._fallback.complete).parameters
                    if (
                        self._fallback_model is None
                        and "temperature" in params
                        and sum(
                            1
                            for p in params.values()
                            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
                        )
                        == 1
                    ):
                        return await self._fallback.complete(
                            messages, temperature=temperature
                        )
                    fallback_profile = await self._resolve_fallback_profile(profile)
                    return await self._fallback.complete(
                        messages, fallback_profile, temperature=temperature
                    )
                raise ProviderUnavailableError("Configured fallback has no complete() method")
            except Exception as fallback_exc:
                logger.error(
                    "Fallback provider also failed: %s: %s",
                    type(fallback_exc).__name__,
                    fallback_exc,
                )
                raise ProviderUnavailableError(
                    f"Both providers failed. "
                    f"Primary: {type(primary_exc).__name__}: {primary_exc}. "
                    f"Fallback: {type(fallback_exc).__name__}: {fallback_exc}."
                ) from fallback_exc

    @staticmethod
    def _task_kind(profile: "ModelProfile | None") -> str:
        if profile is not None and profile.task_kind:
            return profile.task_kind
        return _DEFAULT_TASK_KIND

    async def _reresolve(self, profile: "ModelProfile | None") -> "ModelProfile | None":
        if self._active_model is None:
            return None
        kind = self._task_kind(profile)
        try:
            if hasattr(self._active_model, "resolve"):
                return await self._active_model.resolve(kind, refresh=True)
            self._active_model.invalidate()
            return await self._active_model.for_task(kind)
        except Exception as exc:
            logger.warning(
                "Could not re-resolve active model for task=%r (%s: %s) — falling back",
                kind,
                type(exc).__name__,
                exc,
            )
            return None

    async def _resolve_fallback_profile(
        self, profile: "ModelProfile | None"
    ) -> "ModelProfile | None":
        if self._fallback_model is None:
            return None
        kind = self._task_kind(profile)
        resolved = await self._fallback_model.for_task(kind)
        if hasattr(resolved, "stop_sequences") and resolved.stop_sequences:
            from dataclasses import replace

            resolved = replace(resolved, stop_sequences=())
        return resolved
