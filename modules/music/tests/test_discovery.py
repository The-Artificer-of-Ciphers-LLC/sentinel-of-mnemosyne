"""Unit tests for ListenBrainz (LBZ-01..03) and Discogs (DSC-01..03) discovery."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from httpx import ASGITransport, AsyncClient

from app.integrations import DiscogsClient, ListenBrainzClient


# ---------------------------------------------------------------------------
# ListenBrainzClient tests
# ---------------------------------------------------------------------------


async def test_listenbrainz_unconfigured_returns_empty_without_http(monkeypatch):
    """Unconfigured ListenBrainzClient returns unconfigured status and makes no requests."""
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)

    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(http_client=http_client)
        result = await client.get_discovery()

    assert not called
    assert result["status"] == "unconfigured"
    assert result["configured"] is False
    assert result["username"] is None
    assert result["listens"] == []
    assert result["recommendations"] == []
    assert result["error"]


async def test_listenbrainz_configured_fetches_listens_and_recommendations(monkeypatch, tmp_path: Path):
    """Configured ListenBrainzClient reads token secret and normalizes listens + recs."""
    token_file = tmp_path / "listenbrainz_token"
    token_file.write_text("lbz-secret-token\n", encoding="utf-8")
    monkeypatch.setenv("LISTENBRAINZ_USER", "alice")
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    monkeypatch.setenv("LISTENBRAINZ_TOKEN_FILE", str(token_file))

    seen_auth: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers.get("Authorization"))
        if request.url.path == "/1/user/alice/listens":
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "listens": [
                            {
                                "listened_at": 1700000000,
                                "track_metadata": {
                                    "artist_name": "Miles Davis",
                                    "track_name": "So What",
                                    "release_name": "Kind of Blue",
                                    "additional_info": {"recording_mbid": "rec-1"},
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == "/1/cf/recommendation/user/alice/recording":
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "mbids": [
                            {"recording_mbid": "rec-99", "score": 0.91, "latest_listened_at": None}
                        ]
                    }
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(http_client=http_client)
        result = await client.get_discovery(count=10)

    assert result["status"] == "ok"
    assert result["configured"] is True
    assert result["username"] == "alice"
    assert result["error"] is None
    assert seen_auth == ["Token lbz-secret-token", "Token lbz-secret-token"]
    assert result["listens"] == [
        {
            "listened_at": 1700000000,
            "artist_name": "Miles Davis",
            "track_name": "So What",
            "release_name": "Kind of Blue",
            "recording_mbid": "rec-1",
        }
    ]
    assert result["recommendations"] == [
        {"recording_mbid": "rec-99", "score": 0.91, "latest_listened_at": None}
    ]


async def test_listenbrainz_204_recommendations_handled_cleanly():
    """HTTP 204 No Content from cf/recommendation degrades to empty list with ok status."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/listens"):
            return httpx.Response(200, json={"payload": {"listens": []}})
        return httpx.Response(204)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(username="alice", token="", http_client=http_client)
        result = await client.get_discovery()

    assert result["status"] == "ok"
    assert result["listens"] == []
    assert result["recommendations"] == []
    assert result["error"] is None


async def test_listenbrainz_partial_failure_degrades_softly():
    """If listens succeeds and recommendations fails, status is degraded and listens survive."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/listens"):
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "listens": [
                            {
                                "listened_at": 1700000001,
                                "track_metadata": {
                                    "artist_name": "Bill Evans",
                                    "track_name": "Waltz for Debby",
                                    "release_name": "Sunday at the Village Vanguard",
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(503, text="Service Unavailable")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(username="alice", token="", http_client=http_client)
        result = await client.get_discovery()

    assert result["status"] == "degraded"
    assert len(result["listens"]) == 1
    assert result["recommendations"] == []
    assert result["error"]


async def test_listenbrainz_network_error_fails_soft():
    """Network errors on ListenBrainz return unavailable status without raising."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(username="alice", token="", http_client=http_client)
        result = await client.get_discovery()

    assert result["status"] == "unavailable"
    assert result["configured"] is True
    assert result["listens"] == []
    assert result["recommendations"] == []
    assert "connection refused" in (result["error"] or "")


# ---------------------------------------------------------------------------
# DiscogsClient tests
# ---------------------------------------------------------------------------


async def test_discogs_unconfigured_returns_empty_without_http(monkeypatch):
    """Unconfigured DiscogsClient returns unconfigured status without HTTP calls."""
    monkeypatch.delenv("DISCOGS_USERNAME", raising=False)
    monkeypatch.delenv("DISCOGS_TOKEN", raising=False)
    monkeypatch.setenv("DISCOGS_TOKEN_FILE", "/nonexistent/discogs_token")

    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = DiscogsClient(http_client=http_client)
        result = await client.get_discovery(query="jazz")

    assert not called
    assert result["status"] == "unconfigured"
    assert result["configured"] is False
    assert result["wantlist"] == []
    assert result["similar_releases"] == []


async def test_discogs_wantlist_and_release_similarity(monkeypatch, tmp_path: Path):
    """Configured DiscogsClient fetches wantlist and similar releases by release_id."""
    secret_file = tmp_path / "discogs_token"
    secret_file.write_text("pat-discogs-123\n", encoding="utf-8")
    monkeypatch.setenv("DISCOGS_USERNAME", "collector")
    monkeypatch.delenv("DISCOGS_TOKEN", raising=False)
    monkeypatch.setenv("DISCOGS_TOKEN_FILE", str(secret_file))

    seen_headers: list[tuple[str | None, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(
            (request.headers.get("Authorization"), request.headers.get("User-Agent"))
        )
        if request.url.path == "/users/collector/wants":
            return httpx.Response(
                200,
                json={
                    "wants": [
                        {
                            "id": 101,
                            "notes": "First pressing",
                            "basic_information": {
                                "id": 101,
                                "title": "Blue Train",
                                "year": 1957,
                                "artists": [{"name": "John Coltrane"}],
                                "genres": ["Jazz"],
                                "styles": ["Hard Bop"],
                            },
                        }
                    ]
                },
            )
        if request.url.path == "/releases/101":
            return httpx.Response(
                200,
                json={
                    "id": 101,
                    "title": "Blue Train",
                    "genres": ["Jazz"],
                    "styles": ["Hard Bop"],
                    "artists": [{"name": "John Coltrane"}],
                },
            )
        if request.url.path == "/database/search":
            assert request.url.params.get("style") == "Hard Bop"
            assert request.url.params.get("genre") == "Jazz"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"id": 101, "title": "Blue Train"},
                        {
                            "id": 202,
                            "title": "Art Blakey - Moanin'",
                            "year": "1958",
                            "genre": ["Jazz"],
                            "style": ["Hard Bop"],
                            "format": ["Vinyl", "LP"],
                            "resource_url": "https://api.discogs.com/releases/202",
                        },
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = DiscogsClient(http_client=http_client)
        result = await client.get_discovery(release_id=101, limit=10)

    assert result["status"] == "ok"
    assert result["configured"] is True
    assert result["username"] == "collector"
    assert result["error"] is None
    assert all(
        auth == "Discogs token=pat-discogs-123" and ua == "SentinelOfMnemosyneMusic/0.4.0"
        for auth, ua in seen_headers
    )
    assert result["wantlist"] == [
        {
            "id": 101,
            "title": "Blue Train",
            "artists": ["John Coltrane"],
            "year": 1957,
            "genres": ["Jazz"],
            "styles": ["Hard Bop"],
            "notes": "First pressing",
        }
    ]
    assert result["similar_releases"] == [
        {
            "id": 202,
            "title": "Art Blakey - Moanin'",
            "year": "1958",
            "genre": ["Jazz"],
            "style": ["Hard Bop"],
            "format": ["Vinyl", "LP"],
            "resource_url": "https://api.discogs.com/releases/202",
        }
    ]


async def test_discogs_network_error_fails_soft():
    """Network errors on Discogs return unavailable status without raising."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = DiscogsClient(
            username="collector",
            token="pat-123",
            http_client=http_client,
        )
        result = await client.get_discovery(query="bossa nova")

    assert result["status"] == "unavailable"
    assert result["configured"] is True
    assert result["wantlist"] == []
    assert result["similar_releases"] == []
    assert "timed out" in (result["error"] or "")


# ---------------------------------------------------------------------------
# FastAPI /discovery/* route tests
# ---------------------------------------------------------------------------


async def test_discovery_routes_unconfigured_return_200_fail_soft(monkeypatch):
    """GET /discovery/listenbrainz and /discovery/discogs return 200 when unconfigured."""
    monkeypatch.delenv("LISTENBRAINZ_USER", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    monkeypatch.delenv("DISCOGS_USERNAME", raising=False)
    monkeypatch.delenv("DISCOGS_TOKEN", raising=False)
    monkeypatch.setenv("DISCOGS_TOKEN_FILE", "/nonexistent/discogs_token")

    with patch("app.main._register_with_retry", new=AsyncMock(return_value=None)):
        from app.main import app

        app.state.listenbrainz_client = None
        app.state.discogs_client = None
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            lbz_resp = await client.get("/discovery/listenbrainz")
            dsc_resp = await client.get("/discovery/discogs")

    assert lbz_resp.status_code == 200
    assert lbz_resp.json()["status"] == "unconfigured"
    assert lbz_resp.json()["listens"] == []

    assert dsc_resp.status_code == 200
    assert dsc_resp.json()["status"] == "unconfigured"
    assert dsc_resp.json()["wantlist"] == []


async def test_discovery_routes_with_mock_transports():
    """GET /discovery/* routes return mock data and degrade cleanly on transport errors."""
    def lbz_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/listens"):
            return httpx.Response(
                200,
                content=json.dumps(
                    {
                        "payload": {
                            "listens": [
                                {
                                    "listened_at": 1700000100,
                                    "track_metadata": {
                                        "artist_name": "Jaco Pastorius",
                                        "track_name": "Portrait of Tracy",
                                        "release_name": "Jaco Pastorius",
                                    },
                                }
                            ]
                        }
                    }
                ),
            )
        return httpx.Response(200, json={"payload": {"mbids": []}})

    def dsc_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("discogs down", request=request)

    with patch("app.main._register_with_retry", new=AsyncMock(return_value=None)):
        from app.main import app

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(lbz_handler)) as lbz_http,
            httpx.AsyncClient(transport=httpx.MockTransport(dsc_handler)) as dsc_http,
        ):
            app.state.listenbrainz_client = ListenBrainzClient(
                username="bassist",
                token="",
                http_client=lbz_http,
            )
            app.state.discogs_client = DiscogsClient(
                username="bassist",
                token="pat-123",
                http_client=dsc_http,
            )
            try:
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://test",
                ) as client:
                    lbz_resp = await client.get("/discovery/listenbrainz")
                    dsc_resp = await client.get("/discovery/discogs?query=fretless+bass")
            finally:
                app.state.listenbrainz_client = None
                app.state.discogs_client = None

    assert lbz_resp.status_code == 200
    lbz_data = lbz_resp.json()
    assert lbz_data["status"] == "ok"
    assert lbz_data["listens"][0]["track_name"] == "Portrait of Tracy"

    assert dsc_resp.status_code == 200
    dsc_data = dsc_resp.json()
    assert dsc_data["status"] == "unavailable"
    assert dsc_data["wantlist"] == []
    assert dsc_data["similar_releases"] == []
    assert "discogs down" in dsc_data["error"]
