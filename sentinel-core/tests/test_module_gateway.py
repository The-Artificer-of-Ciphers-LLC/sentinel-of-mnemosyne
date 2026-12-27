"""Tests for sentinel-core module gateway forwarding and query-param propagation."""
from __future__ import annotations

import os

os.environ.setdefault("SENTINEL_API_KEY", "test-key-for-pytest")

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.routes.modules import ModuleRegistration
from app.services.module_gateway import forward_get, forward_post, target_url_for
from app.state import RouteContext

AUTH_HEADERS = {"X-Sentinel-Key": "test-key-for-pytest"}


@pytest.fixture
def mock_http_client():
    client = AsyncMock()
    resp = MagicMock()
    resp.status_code = 200
    resp.json = MagicMock(return_value={"ok": True})
    client.get = AsyncMock(return_value=resp)
    client.post = AsyncMock(return_value=resp)
    return client


@pytest.fixture(autouse=True)
def setup_app_state(mock_http_client):
    app.state.module_registry = {
        "music": ModuleRegistration(
            name="music",
            base_url="http://music-module:8000",
            routes=[],
        )
    }
    app.state.http_client = mock_http_client
    app.state.vault = MagicMock()
    app.state.ai_provider_name = "lmstudio"
    app.state.settings = MagicMock()
    app.state.route_ctx = RouteContext(
        vault=app.state.vault,
        settings=app.state.settings,
        http_client=app.state.http_client,
        module_registry=app.state.module_registry,
        ai_provider_name=app.state.ai_provider_name,
    )


async def test_forward_get_passes_params_and_sentinel_key():
    """forward_get forwards query params and X-Sentinel-Key to httpx.AsyncClient.get."""
    seen: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            (
                str(request.url),
                dict(request.url.params),
                dict(request.headers),
            )
        )
        return httpx.Response(200, json={"status": "ok"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await forward_get(
            client,
            "http://music-module:8000/discovery/discogs",
            "secret-key",
            params={"query": "miles davis", "limit": "5"},
        )

    assert result.status_code == 200
    assert result.content == {"status": "ok"}
    assert len(seen) == 1
    _, params, headers = seen[0]
    assert params == {"query": "miles davis", "limit": "5"}
    assert headers["x-sentinel-key"] == "secret-key"


async def test_forward_get_omits_params_when_none():
    """forward_get works cleanly when params is None."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert dict(request.url.params) == {}
        return httpx.Response(200, text="plain-text")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await forward_get(
            client,
            "http://music-module:8000/healthz",
            "secret-key",
        )

    assert result.status_code == 200
    assert result.content == {"body": "plain-text"}


async def test_get_proxy_module_forwards_query_params():
    """GET /modules/{name}/{path}?... forwards query_params to forward_get."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/modules/music/discovery/discogs?query=coltrane&limit=10",
            headers=AUTH_HEADERS,
        )

    assert resp.status_code == 200
    call_kwargs = app.state.http_client.get.call_args.kwargs
    assert call_kwargs["params"] == {"query": "coltrane", "limit": "10"}
    assert call_kwargs["headers"]["X-Sentinel-Key"] == AUTH_HEADERS["X-Sentinel-Key"]


async def test_get_proxy_module_without_query_params_passes_none():
    """GET /modules/{name}/{path} without query string passes params=None."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/modules/music/healthz",
            headers=AUTH_HEADERS,
        )

    assert resp.status_code == 200
    call_kwargs = app.state.http_client.get.call_args.kwargs
    assert call_kwargs["params"] is None


async def test_target_url_for_strips_trailing_slash():
    module = ModuleRegistration(name="music", base_url="http://music-module:8000/", routes=[])
    assert target_url_for(module, "discovery/listenbrainz") == "http://music-module:8000/discovery/listenbrainz"


async def test_forward_post_passes_body_and_headers():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.content == b'{"a":1}'
        assert request.headers["x-sentinel-key"] == "secret-key"
        return httpx.Response(201, json={"created": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await forward_post(
            client,
            "http://music-module:8000/discovery/discogs/wantlist",
            b'{"a":1}',
            "secret-key",
        )

    assert result.status_code == 201
    assert result.content == {"created": True}
