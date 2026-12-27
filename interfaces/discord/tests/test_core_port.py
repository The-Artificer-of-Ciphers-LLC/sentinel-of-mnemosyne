"""Contract tests for HttpCoreAdapter over httpx.MockTransport."""

import json

import httpx
import pytest

from core_port import (
    CoreHttpError,
    CoreTimeoutError,
    CoreUnreachableError,
    HttpCoreAdapter,
)


@pytest.mark.asyncio
async def test_http_core_adapter_chat_get_post():
    seen: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.headers.get("X-Sentinel-Key")))
        if request.url.path == "/message":
            return httpx.Response(200, json={"content": "hello world"})
        if request.url.path == "/inbox":
            return httpx.Response(200, json={"entries": []})
        if request.url.path == "/note/classify":
            body = json.loads(request.content.decode())
            return httpx.Response(200, json={"action": "filed", "echo": body})
        return httpx.Response(404, json={"detail": "not found"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpCoreAdapter(base_url="http://core:8000", api_key="k123", client=client)
        assert await adapter.chat(user_id="42", content="hi") == "hello world"
        assert await adapter.get("inbox") == {"entries": []}
        res = await adapter.post("note/classify", {"content": "x"})
        assert res["action"] == "filed"

    assert all(key == "k123" for _m, _p, key in seen)


@pytest.mark.asyncio
async def test_http_core_adapter_maps_errors():
    def handler_409(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "already filled"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_409)) as client:
        adapter = HttpCoreAdapter(base_url="http://core:8000", api_key="k", client=client)
        with pytest.raises(CoreHttpError) as exc_info:
            await adapter.post("self/profile", {})
        assert exc_info.value.status_code == 409
        assert "already filled" in exc_info.value.detail

    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_timeout)) as client:
        adapter = HttpCoreAdapter(base_url="http://core:8000", api_key="k", client=client)
        with pytest.raises(CoreTimeoutError):
            await adapter.get("vault/stats")

    def handler_connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_connect)) as client:
        adapter = HttpCoreAdapter(base_url="http://core:8000", api_key="k", client=client)
        with pytest.raises(CoreUnreachableError):
            await adapter.get("vault/stats")
