"""Tests for vendor-agnostic embedding readiness probing (ADR-0009)."""
from __future__ import annotations

import httpx

from app.services.model_selector import probe_embedding_model_loaded


async def test_probe_embedding_loaded_true_for_standard_v1_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "text-embedding-nomic-embed-text-v1.5"}]},
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert (
            await probe_embedding_model_loaded(
                client,
                "http://127.0.0.1:11434/v1",
                "text-embedding-nomic-embed-text-v1.5",
            )
            is True
        )


async def test_probe_embedding_loaded_false_when_not_loaded_in_lmstudio_v0() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "text-embedding-nomic-embed-text-v1.5"}]},
            )
        if request.url.path == "/api/v0/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "text-embedding-nomic-embed-text-v1.5",
                            "type": "embeddings",
                            "state": "not-loaded",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert (
            await probe_embedding_model_loaded(
                client,
                "http://127.0.0.1:1234/v1",
                "text-embedding-nomic-embed-text-v1.5",
            )
            is False
        )


async def test_probe_embedding_loaded_false_when_only_chat_model_present() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen3-14b"}]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await probe_embedding_model_loaded(client, "http://127.0.0.1:8080/v1", "") is False
