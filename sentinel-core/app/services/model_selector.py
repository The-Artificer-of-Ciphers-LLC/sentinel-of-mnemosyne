"""LiteLLM prefix helpers and vendor-agnostic OpenAI readiness probes (ADR-0009)."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

from app.model_policy import PolicyConfig, prefix_openai_model, strip_provider_prefix

if TYPE_CHECKING:
    from app.model_runtime import ModelRuntime

logger = logging.getLogger(__name__)

_LITELLM_PROVIDER_PREFIXES: tuple[str, ...] = (
    "openai/",
    "ollama/",
    "anthropic/",
    "azure/",
    "bedrock/",
    "cohere/",
    "gemini/",
    "groq/",
    "huggingface/",
    "mistral/",
    "perplexity/",
    "replicate/",
    "together_ai/",
    "vertex_ai/",
)

_ORIGINAL_PREFIXES: tuple[str, ...] = ("openai/", "ollama/", "anthropic/")


def strip_litellm_prefix(
    model_str: str,
    *,
    prefixes: tuple[str, ...] = _LITELLM_PROVIDER_PREFIXES,
) -> str:
    """Strip a leading litellm provider tag while preserving HF namespaces."""
    for prefix in prefixes:
        if model_str.startswith(prefix):
            return model_str[len(prefix):]
    return model_str


def ensure_litellm_prefix(model_str: str, default_provider: str = "openai/") -> str:
    """Return ``model_str`` with a litellm provider tag, prepending ``default_provider`` if missing."""
    if model_str.startswith(_LITELLM_PROVIDER_PREFIXES):
        return model_str
    if default_provider == "openai/":
        return prefix_openai_model(model_str)
    return f"{default_provider}{model_str}"


async def probe_classifier_model_ready(
    http_client: httpx.AsyncClient,
    base_url: str,
    *,
    model_name: str = "",
    model_preferred: str | None = None,
    active_model: "ModelRuntime | None" = None,
    provider: str = "",
    api_key: str = "",
) -> bool:
    """Fail-closed live check that the structured classifier model is ready."""
    try:
        if active_model is not None and hasattr(active_model, "is_ready"):
            verdict = await active_model.is_ready("structured")
            return verdict.ready

        from app.clients.openai_wire import HttpOpenAIWireAdapter  # noqa: PLC0415
        from app.model_runtime import ModelRuntime  # noqa: PLC0415

        wire = HttpOpenAIWireAdapter(http_client, base_url=base_url or None, api_key=api_key)
        runtime = ModelRuntime(
            wire,
            PolicyConfig(
                preferred_model=model_preferred,
                offline_fallback_model=model_name or None,
            ),
        )
        verdict = await runtime.is_ready("structured")
        return verdict.ready
    except Exception as exc:
        logger.debug("Classifier readiness probe failed closed: %s", exc)
        return False


async def probe_embedding_model_loaded(
    http_client: httpx.AsyncClient | None,
    base_url: str,
    configured_embedding_model: str = "",
    *,
    api_key: str = "",
    active_model: "ModelRuntime | None" = None,
) -> bool:
    """Fail-closed live check that a compatible embedding model is available."""
    try:
        if active_model is not None and hasattr(active_model, "is_ready"):
            verdict = await active_model.is_ready("embedding")
            return verdict.ready

        if http_client is None:
            return False

        from app.clients.openai_wire import HttpOpenAIWireAdapter  # noqa: PLC0415
        from app.model_runtime import ModelRuntime  # noqa: PLC0415

        bare_id = strip_provider_prefix(configured_embedding_model) if configured_embedding_model else None
        wire = HttpOpenAIWireAdapter(http_client, base_url=base_url or None, api_key=api_key)
        runtime = ModelRuntime(
            wire,
            PolicyConfig(embedding_pin=bare_id),
        )
        verdict = await runtime.is_ready("embedding")
        return verdict.ready
    except Exception:
        return False
