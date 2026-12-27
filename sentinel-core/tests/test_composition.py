"""Tests for app.composition wiring under ADR-0009."""
from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.composition import build_application, build_model_runtime, build_provider_router
from app.model_runtime import ModelRuntime
from tests.fakes.vault import FakeVault


def _settings(**overrides) -> Settings:
    defaults = {"sentinel_api_key": "test-key", "obsidian_api_url": "http://obsidian.test"}
    defaults.update(overrides)
    return Settings(**defaults)


async def test_build_provider_router_unifies_single_model_runtime() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "qwen3-14b"}, {"id": "nomic-embed-text-v1.5"}]},
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        s = _settings(ai_base_url="http://local.test:11434/v1")
        graph = await build_provider_router(s, client)

    assert isinstance(graph.active_model, ModelRuntime)
    assert graph.primary_model is graph.active_model
    assert graph.active_model.cached("chat").model_id == "qwen3-14b"
    assert graph.active_model.cached("embedding").model_id == "nomic-embed-text-v1.5"


async def test_build_model_runtime_honors_split_embedding_url() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        if request.url.host == "chat.test":
            return httpx.Response(200, json={"data": [{"id": "llama-3.1-8b"}]})
        if request.url.host == "embed.test":
            return httpx.Response(200, json={"data": [{"id": "nomic-embed-text"}]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        s = _settings(
            ai_base_url="http://chat.test:8080/v1",
            embedding_base_url="http://embed.test:8081/v1",
        )
        runtime = await build_model_runtime(s, client, vault=FakeVault())
        chat = await runtime.resolve("chat")
        emb = await runtime.resolve("embedding")

    assert chat.model_id == "llama-3.1-8b"
    assert emb.model_id == "nomic-embed-text"
    assert "http://chat.test:8080/v1/models" in seen_urls
    assert "http://embed.test:8081/v1/models" in seen_urls


async def test_build_application_wires_runtime_and_embeddings() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "qwen3-14b"}, {"id": "nomic-embed-text-v1.5"}]},
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        s = _settings(ai_base_url="http://127.0.0.1:1234/v1")
        graph = await build_application(s, client, vault=FakeVault())

    assert graph.embedding_model_loaded is True
    assert graph.active_model.cached("chat").model_id == "qwen3-14b"
