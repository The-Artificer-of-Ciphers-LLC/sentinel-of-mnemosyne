"""Tests for app.clients.embeddings (ADR-0009)."""
from __future__ import annotations

import json

import httpx
import pytest


@pytest.mark.asyncio
async def test_embedding_model_uses_settings(monkeypatch):
    from app.clients import embeddings as embeddings_module
    from app.config import settings

    monkeypatch.setattr(settings, "embedding_model", "test-embed-model")

    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode())
        return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2, 0.3]}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await embeddings_module.embed_texts(
            ["hello"], api_base="http://localhost:1234/v1", http_client=client
        )

    assert captured["url"] == "http://localhost:1234/v1/embeddings"
    assert captured["body"] == {"model": "test-embed-model", "input": ["hello"]}
    assert result == [[0.1, 0.2, 0.3]]


@pytest.mark.asyncio
async def test_explicit_model_param_wins_over_settings(monkeypatch):
    from app.clients import embeddings as embeddings_module
    from app.config import settings

    monkeypatch.setattr(settings, "embedding_model", "test-embed-model")

    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode())
        return httpx.Response(200, json={"data": [{"embedding": [0.0]}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await embeddings_module.embed_texts(
            ["hi"], api_base="http://x", model="openai/explicit-override", http_client=client
        )

    assert captured["body"] == {"model": "explicit-override", "input": ["hi"]}


@pytest.mark.asyncio
async def test_no_models_loaded_raises_typed_error():
    from app.clients import embeddings as embeddings_module
    from app.clients.embeddings import EmbeddingModelUnavailable

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "No models loaded. Please load a model."})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(EmbeddingModelUnavailable) as excinfo:
            await embeddings_module.embed_texts(
                ["hello"],
                api_base="http://localhost:1234/v1",
                model="openai/some-model-id",
                http_client=client,
            )

    assert "some-model-id" in str(excinfo.value)


@pytest.mark.asyncio
async def test_embeddings_falls_back_to_default_base_url_when_falsy(monkeypatch):
    from app.clients import embeddings as embeddings_module

    captured: dict[str, object] = {}

    async def _fake_embed_texts(texts, *, api_base, model=None, api_key="", http_client=None):
        captured["api_base"] = api_base
        captured["texts"] = texts
        return [[1.0]]

    monkeypatch.setattr(embeddings_module, "embed_texts", _fake_embed_texts)

    emb = embeddings_module.Embeddings(object(), base_url="", model="nomic")
    out = await emb.embed(["hi"])
    assert out == [[1.0]]
    assert captured["api_base"] == f"{embeddings_module.DEFAULT_LMSTUDIO_BASE_URL}/v1"
