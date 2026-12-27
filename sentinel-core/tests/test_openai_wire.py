"""Contract tests for HttpOpenAIWireAdapter using httpx.MockTransport."""
from __future__ import annotations

import json

import httpx
import pytest

from app.clients.openai_wire import HttpOpenAIWireAdapter
from app.errors import (
    BackendUnreachableError,
    ContextLengthError,
    ModelNotServedError,
)
from app.model_policy import CAPABILITY_TOOL_USE


def _mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_auto_probes_local_ports_and_picks_server_with_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("http://127.0.0.1:1234/"):
            raise httpx.ConnectError("refused")
        if url == "http://127.0.0.1:11434/v1/models":
            return httpx.Response(
                200,
                json={"object": "list", "data": [{"id": "qwen3:14b", "object": "model"}]},
            )
        if url == "http://127.0.0.1:11434/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3:14b", "context_length": 32768}]})
        return httpx.Response(404)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(
            client,
            probe_urls=("http://127.0.0.1:1234/v1", "http://127.0.0.1:11434/v1"),
        )
        cat = await adapter.list_models()
        assert cat.base_url == "http://127.0.0.1:11434/v1"
        assert cat.origin == "auto_discovered"
        assert [m.id for m in cat.models] == ["qwen3:14b"]
        assert cat.metadata["qwen3:14b"].loaded is True
        assert cat.metadata["qwen3:14b"].loaded_context_length == 32768


async def test_enriches_lmstudio_v1_and_falls_back_to_v0() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen/qwen3.8-27b"}]})
        if request.url.path == "/api/v1/models":
            return httpx.Response(404)
        if request.url.path == "/api/v0/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "qwen/qwen3.8-27b",
                            "type": "llm",
                            "arch": "qwen3_5",
                            "state": "loaded",
                            "loaded_context_length": 65536,
                            "max_context_length": 262144,
                            "capabilities": ["tool_use"],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, base_url="http://localhost:1234/v1")
        cat = await adapter.list_models()
        meta = cat.metadata["qwen/qwen3.8-27b"]
        assert meta.loaded is True
        assert meta.loaded_context_length == 65536
        assert CAPABILITY_TOOL_USE in meta.capabilities
        assert meta.capabilities_observed is True
        assert meta.family == "qwen3_5"

        # Second call remembers v0 dialect and skips /api/v1/models
        calls.clear()
        await adapter.list_models()
        assert "/api/v1/models" not in calls


async def test_enriches_llamacpp_props() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={"data": [{"id": "llama-3.1-8b.gguf", "meta": {"n_ctx_train": 131072}}]},
            )
        if request.url.path == "/props":
            return httpx.Response(200, json={"default_generation_settings": {"n_ctx": 16384}})
        return httpx.Response(404)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, base_url="http://localhost:8080")
        cat = await adapter.list_models()
        assert cat.base_url == "http://localhost:8080/v1"
        assert cat.metadata["llama-3.1-8b.gguf"].loaded_context_length == 16384


async def test_chat_complete_extracts_reasoning_content_and_translates_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        if body["model"] == "thinking-model":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": "", "reasoning_content": '{"topic": "learning"}'}}
                    ]
                },
            )
        if body["model"] == "missing-model":
            return httpx.Response(404, json={"error": "model_not_found"})
        if body["model"] == "overflow-model":
            return httpx.Response(400, json={"error": "maximum context length exceeded"})
        return httpx.Response(500)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, base_url="http://localhost:1234/v1")
        out = await adapter.chat_complete(
            model_id="thinking-model",
            messages=[{"role": "user", "content": "hi"}],
        )
        assert out == '{"topic": "learning"}'

        with pytest.raises(ModelNotServedError):
            await adapter.chat_complete(
                model_id="missing-model",
                messages=[{"role": "user", "content": "hi"}],
            )

        with pytest.raises(ContextLengthError):
            await adapter.chat_complete(
                model_id="overflow-model",
                messages=[{"role": "user", "content": "hi"}],
            )


async def test_create_embeddings_and_cached_canary_probe() -> None:
    canary_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal canary_calls
        if request.url.path == "/v1/embeddings":
            return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2, 0.3]}]})
        if request.url.path == "/v1/chat/completions":
            canary_calls += 1
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"ok": true}'}}]},
            )
        return httpx.Response(404)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, base_url="http://localhost:8080/v1")
        vecs = await adapter.create_embeddings(model_id="nomic", texts=["hello"])
        assert vecs == [[0.1, 0.2, 0.3]]

        assert await adapter.probe_structured_capable("qwen3-14b") is True
        assert await adapter.probe_structured_capable("qwen3-14b") is True
        assert canary_calls == 1


async def test_unreachable_probes_raise_backend_unreachable() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, probe_urls=("http://127.0.0.1:1234/v1",))
        with pytest.raises(BackendUnreachableError):
            await adapter.list_models()


async def test_llamacpp_props_total_slots_and_chat_complete_raw_logprobs() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "granite-guardian-4.1-8b"}]})
        if request.url.path == "/props":
            return httpx.Response(
                200,
                json={
                    "default_generation_settings": {"n_ctx": 8192},
                    "total_slots": 1,
                    "model_path": "/models/granite-guardian-4.1-8b-Q8_0.gguf",
                },
            )
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": "<score> yes </score>"},
                            "logprobs": {
                                "content": [
                                    {
                                        "token": " yes",
                                        "logprob": -0.001,
                                        "top_logprobs": [
                                            {"token": " yes", "logprob": -0.001},
                                            {"token": " no", "logprob": -7.0},
                                        ],
                                    }
                                ]
                            },
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with _mock_client(handler) as client:
        adapter = HttpOpenAIWireAdapter(client, base_url="http://plex2.nomorestars.com:8000/v1")
        catalog = await adapter.list_models()
        meta = catalog.metadata["granite-guardian-4.1-8b"]
        assert meta.loaded_context_length == 8192
        assert meta.concurrency_slots == 1
        assert "granite-guardian-4.1-8b" in meta.family

        raw = await adapter.chat_complete_raw(
            model_id="granite-guardian-4.1-8b",
            messages=[{"role": "user", "content": "check"}],
            max_tokens=24,
            logprobs=True,
            top_logprobs=5,
        )
        assert raw.content == "<score> yes </score>"
        assert raw.finish_reason == "stop"
        assert len(raw.logprobs) == 1
        assert raw.logprobs[0].token == " yes"
        assert raw.logprobs[0].top_logprobs[1] == (" no", -7.0)
