"""Process-wide handle on the active model runtime for structured callers (ADR-0007 / ADR-0009)."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Mapping, Sequence

if TYPE_CHECKING:  # pragma: no cover - typing only
    import httpx

    from app.model_policy import ModelProfile

logger = logging.getLogger(__name__)

_active_model: Any = None
_lazy_client: "httpx.AsyncClient | None" = None


def set_structured_active_model(active_model: Any) -> None:
    """Register the seam the structured call sites resolve through."""
    global _active_model
    _active_model = active_model


def reset_structured_active_model() -> None:
    """Drop the registered seam so the next call resolves afresh."""
    global _active_model
    _active_model = None


async def _lazily_composed_seam() -> Any:
    global _active_model, _lazy_client

    import httpx  # noqa: PLC0415

    from app.composition import build_model_runtime  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    if _lazy_client is None:
        _lazy_client = httpx.AsyncClient()
    _active_model = await build_model_runtime(settings, _lazy_client)
    logger.info(
        "Structured model runtime composed lazily — no composition root registered one."
    )
    return _active_model


async def structured_profile() -> "ModelProfile":
    """Return the resolved ``ModelProfile`` for ``structured`` tasks."""
    seam = _active_model
    if seam is None:
        seam = await _lazily_composed_seam()
    if hasattr(seam, "resolve"):
        return await seam.resolve("structured")
    return await seam.for_task("structured")


async def structured_complete(
    messages: Sequence[Mapping[str, Any]],
    *,
    response_format: Mapping[str, Any] | None = None,
    temperature: float | None = None,
    timeout: float = 60.0,
) -> str:
    """Execute a structured completion through ``ModelRuntime`` (or legacy fallback)."""
    seam = _active_model
    if seam is None:
        seam = await _lazily_composed_seam()

    if hasattr(seam, "complete"):
        return await seam.complete(
            messages,
            role="structured",
            response_format=response_format,
            temperature=temperature,
            timeout=timeout,
        )

    # Legacy test fallback when a test registers an ActiveModel without .complete
    from sentinel_shared.llm_call import acompletion_with_profile, extract_completion_text

    profile = await seam.for_task("structured")
    kwargs: dict[str, Any] = {
        "model": profile.litellm_model,
        "messages": list(messages),
        "profile": profile,
        "api_base": profile.api_base,
        "api_key": "local",
        "timeout": timeout,
    }
    if response_format is not None:
        kwargs["response_format"] = dict(response_format)
    if temperature is not None:
        kwargs["temperature"] = temperature
    resp = await acompletion_with_profile(**kwargs)
    return extract_completion_text(resp)
