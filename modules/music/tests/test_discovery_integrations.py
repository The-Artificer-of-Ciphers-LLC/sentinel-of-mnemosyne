"""Comprehensive tests for LBZ-01..02, DSC-01..03, poller, enrichment, and POST routes."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import yaml
from httpx import ASGITransport, AsyncClient

from app.integrations import (
    DiscogsClient,
    ListenBrainzClient,
    ListenBrainzPoller,
    enrich_idea_with_discogs,
    enrich_note_with_listens,
    find_paired_recommendations,
)


# ---------------------------------------------------------------------------
# Feature flags (MUSIC_LISTENBRAINZ_ENABLED / MUSIC_DISCOGS_ENABLED)
# ---------------------------------------------------------------------------


async def test_listenbrainz_feature_flag_disabled_returns_disabled(monkeypatch):
    monkeypatch.setenv("MUSIC_LISTENBRAINZ_ENABLED", "false")
    monkeypatch.setenv("LISTENBRAINZ_USER", "alice")

    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(http_client=http_client)
        listens_res = await client.get_recent_listens()
        recs_res = await client.get_cf_recommendations()
        disc_res = await client.get_discovery()

    assert not called
    assert listens_res["status"] == "disabled"
    assert recs_res["status"] == "disabled"
    assert disc_res["status"] == "disabled"


async def test_discogs_feature_flag_disabled_returns_disabled(monkeypatch):
    monkeypatch.setenv("MUSIC_DISCOGS_ENABLED", "0")
    monkeypatch.setenv("DISCOGS_USERNAME", "collector")
    monkeypatch.setenv("DISCOGS_TOKEN", "pat-123")

    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = DiscogsClient(http_client=http_client)
        want_res = await client.get_wantlist()
        put_res = await client.add_to_wantlist(101)
        sim_res = await client.find_similar_releases(query="jazz")
        disc_res = await client.get_discovery(query="jazz")

    assert not called
    assert want_res["status"] == "disabled"
    assert put_res["status"] == "disabled"
    assert put_res["added"] is False
    assert sim_res["status"] == "disabled"
    assert disc_res["status"] == "disabled"


# ---------------------------------------------------------------------------
# LBZ-01: Rate limits, backoff, min_ts, and ListenBrainzPoller
# ---------------------------------------------------------------------------


async def test_listenbrainz_rate_limit_headers_and_429_backoff():
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                429,
                headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset-In": "0.01"},
                text="Too Many Requests",
            )
        return httpx.Response(
            200,
            headers={"X-RateLimit-Remaining": "49", "X-RateLimit-Reset-In": "60"},
            json={
                "payload": {
                    "listens": [
                        {
                            "listened_at": 1700000500,
                            "track_metadata": {
                                "artist_name": "Herbie Hancock",
                                "track_name": "Maiden Voyage",
                                "release_name": "Maiden Voyage",
                                "additional_info": {"recording_mbid": "mbid-hv"},
                            },
                        }
                    ]
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(
            username="alice",
            token="",
            http_client=http_client,
            max_rate_limit_wait=0.05,
        )
        res = await client.get_recent_listens(count=5, min_ts=1700000100)

    assert attempts == 2
    assert res["status"] == "ok"
    assert len(res["listens"]) == 1
    assert client.rate_limit_remaining == 49
    assert client.rate_limit_reset_in == 60.0


async def test_listenbrainz_min_ts_forwarded_and_poller_tracks_hwm():
    seen_params: list[dict[str, str]] = []
    call_num = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_num
        call_num += 1
        seen_params.append(dict(request.url.params))
        if call_num == 1:
            listens = [
                {
                    "listened_at": 1000,
                    "track_metadata": {"artist_name": "A", "track_name": "T1"},
                },
                {
                    "listened_at": 1050,
                    "track_metadata": {"artist_name": "B", "track_name": "T2"},
                },
            ]
        else:
            listens = [
                # Duplicate <= hwm should be ignored
                {
                    "listened_at": 1050,
                    "track_metadata": {"artist_name": "B", "track_name": "T2"},
                },
                {
                    "listened_at": 1100,
                    "track_metadata": {"artist_name": "C", "track_name": "T3"},
                },
            ]
        return httpx.Response(200, json={"payload": {"listens": listens}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(username="alice", token="", http_client=http_client)
        poller = ListenBrainzPoller(client, poll_interval=0.01, cache_limit=2)

        first = await poller.poll_once()
        second = await poller.poll_once()

    assert seen_params[0] == {"count": "25"}
    assert seen_params[1] == {"count": "25", "min_ts": "1050"}
    assert first["high_water_mark"] == 1050
    assert len(first["new_listens"]) == 2
    assert second["high_water_mark"] == 1100
    assert [x["track_name"] for x in second["new_listens"]] == ["T3"]
    # Cache capped at 2, newest first
    assert [x["track_name"] for x in poller.recent_listens] == ["T3", "T2"]


async def test_listenbrainz_poller_run_forever_fail_soft():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = ListenBrainzClient(username="alice", token="", http_client=http_client)
        poller = ListenBrainzPoller(client, poll_interval=0.001, high_water_mark=500)
        stop_event = asyncio.Event()
        await poller.run_forever(stop_event=stop_event, max_iterations=2)

    assert poller.last_status == "unavailable"
    assert poller.high_water_mark == 500
    assert poller.recent_listens == []


# ---------------------------------------------------------------------------
# LBZ-02 & DSC-01: Note enrichment preserving prose, wikilinks, and _schema
# ---------------------------------------------------------------------------


def test_enrich_note_with_listens_preserves_prose_wikilinks_and_schema():
    note = (
        "---\n"
        "type: practice-log\n"
        "title: Giant Steps Practice\n"
        "listenbrainz_recording_mbid: null\n"
        "listenbrainz_context: null\n"
        "---\n\n"
        "# Giant Steps Practice\n\n"
        "Worked on ii-V-I voice leading referencing [[giant-steps]] and [[index]].\n\n"
        "```_schema\n"
        "title: Giant Steps Practice\n"
        "wikilinks:\n"
        "- giant-steps\n"
        "- index\n"
        "listenbrainz_context: null\n"
        "discogs_context: null\n"
        "```\n"
    )
    listens = [
        {
            "listened_at": 1700000900,
            "artist_name": "John Coltrane",
            "track_name": "Giant Steps",
            "release_name": "Giant Steps",
            "recording_mbid": "mbid-gs-1",
        }
    ]

    updated = enrich_note_with_listens(note, listens)

    assert "[[giant-steps]]" in updated
    assert "[[index]]" in updated
    assert "Worked on ii-V-I voice leading" in updated

    fm_part = updated.split("---\n", 2)[1]
    fm = yaml.safe_load(fm_part)
    assert fm["listenbrainz_recording_mbid"] == "mbid-gs-1"
    assert fm["listenbrainz_context"]["listen_count"] == 1
    assert fm["listenbrainz_context"]["recent_listens"][0]["track_name"] == "Giant Steps"

    schema_part = updated.split("```_schema\n", 1)[1].split("\n```", 1)[0]
    schema = yaml.safe_load(schema_part)
    assert schema["wikilinks"] == ["giant-steps", "index"]
    assert schema["listenbrainz_context"]["listen_count"] == 1
    assert schema["discogs_context"] is None


def test_enrich_note_with_listens_does_not_add_mbid_if_absent():
    note = "---\ntitle: Simple Note\nlistenbrainz_context: null\n---\n\nBody [[index]].\n"
    updated = enrich_note_with_listens(
        note,
        [{"artist_name": "Miles", "track_name": "Blue in Green", "recording_mbid": "mbid-1"}],
    )
    fm = yaml.safe_load(updated.split("---\n", 2)[1])
    assert "listenbrainz_recording_mbid" not in fm
    assert fm["listenbrainz_context"]["listen_count"] == 1


def test_enrich_idea_with_discogs_updates_frontmatter_and_schema():
    note = (
        "---\n"
        "type: idea\n"
        "title: Modal Bass Riff\n"
        "discogs_context: null\n"
        "---\n\n"
        "# Modal Bass Riff\n\n"
        "Inspired by [[kind-of-blue]].\n\n"
        "```_schema\n"
        "title: Modal Bass Riff\n"
        "wikilinks:\n"
        "- kind-of-blue\n"
        "discogs_context: null\n"
        "```\n"
    )
    updated = enrich_idea_with_discogs(note, release_id=4242, wantlist=True, notes="180g LP")
    assert "Inspired by [[kind-of-blue]]." in updated

    fm = yaml.safe_load(updated.split("---\n", 2)[1])
    assert fm["discogs_context"] == {
        "release_id": 4242,
        "wantlist": True,
        "notes": "180g LP",
    }
    schema = yaml.safe_load(updated.split("```_schema\n", 1)[1].split("\n```", 1)[0])
    assert schema["discogs_context"] == fm["discogs_context"]


# ---------------------------------------------------------------------------
# DSC-01 & DSC-03: Wantlist PUT & Paired Recommendations
# ---------------------------------------------------------------------------


async def test_discogs_add_to_wantlist_put_and_fail_soft(monkeypatch):
    monkeypatch.setenv("DISCOGS_USERNAME", "collector")
    monkeypatch.setenv("DISCOGS_TOKEN", "pat-xyz")

    seen_requests: list[tuple[str, str, str | None, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(
            (
                request.method,
                request.url.path,
                request.headers.get("Authorization"),
                request.content,
            )
        )
        return httpx.Response(201, json={"id": 777, "notes": "Mint vinyl", "rating": 5})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = DiscogsClient(http_client=http_client)
        res = await client.add_to_wantlist(777, notes="Mint vinyl", rating=5)

    assert res["status"] == "ok"
    assert res["added"] is True
    assert res["release_id"] == 777
    assert seen_requests[0][0] == "PUT"
    assert seen_requests[0][1] == "/users/collector/wants/777"
    assert seen_requests[0][2] == "Discogs token=pat-xyz"
    assert b"Mint vinyl" in seen_requests[0][3]

    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("discogs unreachable", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)) as http_client:
        client = DiscogsClient(username="collector", token="pat-xyz", http_client=http_client)
        fail_res = await client.add_to_wantlist(777)

    assert fail_res["status"] == "unavailable"
    assert fail_res["added"] is False
    assert "discogs unreachable" in fail_res["error"]


async def test_find_paired_recommendations_pairs_listens_with_discogs():
    def lbz_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/listens"):
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "listens": [
                            {
                                "listened_at": 1700000200,
                                "track_metadata": {
                                    "artist_name": "Wayne Shorter",
                                    "track_name": "Speak No Evil",
                                    "release_name": "Speak No Evil",
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(200, json={"payload": {"mbids": [{"recording_mbid": "rec-1", "score": 0.9}]}})

    def dsc_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/database/search":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 9001,
                            "title": "Wayne Shorter - Speak No Evil",
                            "year": "1966",
                            "genre": ["Jazz"],
                            "style": ["Post Bop"],
                            "format": ["Vinyl", "LP"],
                            "resource_url": "https://api.discogs.com/releases/9001",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(lbz_handler)) as lbz_http,
        httpx.AsyncClient(transport=httpx.MockTransport(dsc_handler)) as dsc_http,
    ):
        lbz = ListenBrainzClient(username="alice", token="", http_client=lbz_http)
        dsc = DiscogsClient(username="collector", token="pat-123", http_client=dsc_http)
        paired = await find_paired_recommendations(lbz, dsc, count=5, limit=5)

    assert paired["status"] == "ok"
    assert len(paired["paired_releases"]) == 1
    assert paired["paired_releases"][0]["id"] == 9001
    assert paired["paired_releases"][0]["paired_from"] == "Wayne Shorter Speak No Evil"


# ---------------------------------------------------------------------------
# FastAPI POST /discovery/* route tests
# ---------------------------------------------------------------------------


async def test_discovery_post_routes_and_enrichment():
    def lbz_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/listens"):
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "listens": [
                            {
                                "listened_at": 1700001000,
                                "track_metadata": {
                                    "artist_name": "Grant Green",
                                    "track_name": "Idle Moments",
                                    "release_name": "Idle Moments",
                                    "additional_info": {"recording_mbid": "mbid-im"},
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(200, json={"payload": {"mbids": []}})

    def dsc_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT" and request.url.path == "/users/collector/wants/555":
            return httpx.Response(201, json={"id": 555})
        if request.url.path == "/users/collector/wants":
            return httpx.Response(200, json={"wants": []})
        if request.url.path == "/database/search":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 888,
                            "title": "Grant Green - Idle Moments",
                            "format": ["Vinyl", "LP"],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    stored_notes = {
        "music/ideas/idle-moments.md": (
            "---\n"
            "type: idea\n"
            "title: Idle Moments\n"
            "listenbrainz_recording_mbid: null\n"
            "listenbrainz_context: null\n"
            "discogs_context: null\n"
            "---\n\n"
            "# Idle Moments\n\n"
            "Guitar comping [[index]].\n\n"
            "```_schema\n"
            "title: Idle Moments\n"
            "wikilinks:\n"
            "- index\n"
            "listenbrainz_context: null\n"
            "discogs_context: null\n"
            "```\n"
        )
    }

    mock_obsidian = MagicMock()

    async def fake_get_note(path: str):
        return stored_notes.get(path)

    async def fake_put_note(path: str, content: str):
        stored_notes[path] = content

    mock_obsidian.get_note = AsyncMock(side_effect=fake_get_note)
    mock_obsidian.put_note = AsyncMock(side_effect=fake_put_note)

    with patch("app.main._register_with_retry", new=AsyncMock(return_value=None)):
        from app.main import app

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(lbz_handler)) as lbz_http,
            httpx.AsyncClient(transport=httpx.MockTransport(dsc_handler)) as dsc_http,
        ):
            app.state.listenbrainz_client = ListenBrainzClient(
                username="alice", token="", http_client=lbz_http
            )
            app.state.discogs_client = DiscogsClient(
                username="collector", token="pat-123", http_client=dsc_http
            )
            app.state.obsidian_client = mock_obsidian
            try:
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://test",
                ) as client:
                    lbz_post = await client.post("/discovery/listenbrainz", json={"count": 5})
                    enrich_post = await client.post(
                        "/discovery/listenbrainz/enrich",
                        json={"note_path": "music/ideas/idle-moments.md", "count": 5},
                    )
                    dsc_post = await client.post(
                        "/discovery/discogs",
                        json={"query": "Grant Green", "limit": 5},
                    )
                    want_post = await client.post(
                        "/discovery/discogs/wantlist",
                        json={
                            "release_id": 555,
                            "notes": "Blue Note LP",
                            "note_path": "music/ideas/idle-moments.md",
                        },
                    )
                    rec_post = await client.post(
                        "/discovery/recommendations",
                        json={"count": 5, "limit": 5},
                    )
                    bad_path = await client.post(
                        "/discovery/listenbrainz/enrich",
                        json={"note_path": "../secret.md"},
                    )
                    missing_note = await client.post(
                        "/discovery/listenbrainz/enrich",
                        json={"note_path": "music/ideas/missing.md"},
                    )
            finally:
                app.state.listenbrainz_client = None
                app.state.discogs_client = None
                app.state.obsidian_client = None

    assert lbz_post.status_code == 200
    assert lbz_post.json()["listens"][0]["track_name"] == "Idle Moments"

    assert enrich_post.status_code == 200
    assert enrich_post.json()["listen_count"] == 1

    assert dsc_post.status_code == 200
    assert dsc_post.json()["similar_releases"][0]["id"] == 888

    assert want_post.status_code == 200
    assert want_post.json()["added"] is True
    assert want_post.json()["note_path"] == "music/ideas/idle-moments.md"

    assert rec_post.status_code == 200
    assert rec_post.json()["paired_releases"][0]["id"] == 888

    assert bad_path.status_code == 400
    assert missing_note.status_code == 404

    final_note = stored_notes["music/ideas/idle-moments.md"]
    assert "Guitar comping [[index]]." in final_note
    fm = yaml.safe_load(final_note.split("---\n", 2)[1])
    assert fm["listenbrainz_recording_mbid"] == "mbid-im"
    assert fm["listenbrainz_context"]["listen_count"] == 1
    assert fm["discogs_context"] == {"release_id": 555, "wantlist": True, "notes": "Blue Note LP"}
