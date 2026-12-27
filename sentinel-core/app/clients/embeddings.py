"""OpenAI-compatible embedding client (ADR-0009).

Routes embedding requests through ``ModelRuntime`` (or ``HttpOpenAIWireAdapter``
for standalone/direct ``embed_texts`` callers) instead of hardcoded LM Studio
LiteLLM calls.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import httpx

from app.clients.openai_wire import HttpOpenAIWireAdapter
from app.errors import EmbeddingModelUnavailable
from app.model_policy import (
    EmbeddingPurpose,
    EmbeddingResult,
    format_embedding_inputs,
    normalize_openai_base_url,
    resolve_embedding_spec,
    strip_provider_prefix,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.model_runtime import ModelRuntime

DEFAULT_LMSTUDIO_BASE_URL = "http://host.docker.internal:1234"


async def embed_texts(
    texts: list[str],
    *,
    api_base: str,
    model: str | None = None,
    api_key: str = "",
    timeout: float = 60.0,
    http_client: httpx.AsyncClient | None = None,
) -> list[list[float]]:
    """Compute vector embeddings against an OpenAI-compatible ``/v1/embeddings`` endpoint."""
    resolved_model = strip_provider_prefix(model) if model else ""
    if not resolved_model:
        try:
            from app.config import settings

            resolved_model = strip_provider_prefix(settings.embedding_model)
        except Exception:
            resolved_model = ""
    if not resolved_model:
        resolved_model = "text-embedding-nomic-embed-text-v1.5"

    normalized_base = normalize_openai_base_url(api_base)
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient()
    try:
        adapter = HttpOpenAIWireAdapter(
            client,
            base_url=normalized_base,
            api_key=api_key,
        )
        return await adapter.create_embeddings(
            model_id=resolved_model,
            texts=texts,
            timeout=timeout,
        )
    finally:
        if owns_client:
            await client.aclose()


class Embeddings:
    """Thin adapter for compose-root injection (`await embeddings.embed(texts)`)."""

    def __init__(
        self,
        http_client: object | None = None,
        base_url: str = "",
        model: str = "",
        api_key: str = "",
        *,
        runtime: "ModelRuntime | None" = None,
    ) -> None:
        self._runtime = runtime
        self._http_client = http_client if isinstance(http_client, httpx.AsyncClient) else None
        self._api_base = normalize_openai_base_url(base_url) if base_url else ""
        self._model = strip_provider_prefix(model) if model else ""
        self._api_key = api_key

    async def embed_with_metadata(
        self,
        texts: list[str],
        *,
        purpose: EmbeddingPurpose = "raw",
    ) -> EmbeddingResult:
        """Compute vectors and return atomic model/dimension/family metadata."""
        if self._runtime is not None:
            return await self._runtime.embed_with_metadata(texts, purpose=purpose)
        spec = resolve_embedding_spec(self._model or "text-embedding-nomic-embed-text-v1.5")
        formatted = format_embedding_inputs(texts, spec, purpose=purpose)
        vectors = await embed_texts(
            formatted,
            api_base=self._api_base or f"{DEFAULT_LMSTUDIO_BASE_URL}/v1",
            model=self._model or None,
            api_key=self._api_key,
            http_client=self._http_client,
        )
        dims = len(vectors[0]) if vectors else 0
        return EmbeddingResult(
            vectors=vectors,
            model_id=self._model or "text-embedding-nomic-embed-text-v1.5",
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
        """Return one float-vector per input text."""
        if self._runtime is not None:
            return await self._runtime.embed(texts, purpose=purpose)
        result = await self.embed_with_metadata(texts, purpose=purpose)
        return result.vectors
