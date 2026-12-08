"""Unit and route tests for Foundry timeline search and summarize (P2)."""
from __future__ import annotations

import os
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.foundry_search import (
    FOUNDRY_CHAT_PREFIX,
    search_foundry_chat,
    summarize_foundry_chat,
)
import app.main as app_main
import app.routes.foundry as foundry_routes


def _make_obsidian(notes: dict[str, str]) -> AsyncMock:
    obs = AsyncMock()

    async def _list_dir(prefix: str) -> list[str]:
        return [p for p in notes if p.startswith(prefix)]

    async def _get_note(path: str) -> str | None:
        return notes.get(path)

    obs.list_directory = AsyncMock(side_effect=_list_dir)
    obs.get_note = AsyncMock(side_effect=_get_note)
    return obs


_SAMPLE_NOTES = {
    f"{FOUNDRY_CHAT_PREFIX}2026-05-01/chat-import-19-00-00.md": "\n".join(
        [
            "---",
            "source: /vault/inbox/session1.db",
            "imported_at: 2026-05-01T19:00:00+00:00",
            "---",
            "",
            "| class | speaker | content |",
            "| --- | --- | --- |",
            "| ic | Valeros | We enter the dusty crypt. |",
            "| roll | Goblin Scout | Stealth check 17 |",
        ]
    ),
    f"{FOUNDRY_CHAT_PREFIX}2026-05-06/chat-import-20-00-00.md": "\n".join(
        [
            "---",
            "source: /vault/inbox/session2.db",
            "imported_at: 2026-05-06T20:00:00+00:00",
            "---",
            "",
            "| class | speaker | content |",
            "| --- | --- | --- |",
            "| ic | Seoni | Goblin ambush ahead! |",
            "| ic | Goblin Warchief | Surrender your gold, goblin-slayers! |",
            "| ooc | Player1 | ((brb grabbing water)) |",
        ]
    ),
    f"{FOUNDRY_CHAT_PREFIX}2026-05-10/chat-import-21-00-00.md": "\n".join(
        [
            "---",
            "source: /vault/inbox/session3.db",
            "imported_at: 2026-05-10T21:00:00+00:00",
            "---",
            "",
            "| class | speaker | content |",
            "| --- | --- | --- |",
            "| ic | Ezren | The arcane seal is broken. |",
        ]
    ),
}


async def test_search_filters_by_query_and_orders_deterministically():
    obs = _make_obsidian(_SAMPLE_NOTES)
    res = await search_foundry_chat(obs, query="goblin")

    assert res["total_matches"] == 2
    assert len(res["results"]) == 2
    # 2026-05-06 has 3 occurrences of "goblin" vs 1 on 2026-05-01
    assert res["results"][0]["path"].endswith("2026-05-06/chat-import-20-00-00.md")
    assert res["results"][1]["path"].endswith("2026-05-01/chat-import-19-00-00.md")
    assert "Goblin" in res["results"][0]["snippet"]


async def test_search_date_range_filtering_and_limit():
    obs = _make_obsidian(_SAMPLE_NOTES)
    res = await search_foundry_chat(
        obs,
        query="",
        date_from="2026-05-02",
        date_to="2026-05-10",
        limit=1,
    )

    assert res["total_matches"] == 2
    assert len(res["results"]) == 1
    # Newer date (2026-05-10) sorts first when scores tie at 0.0
    assert res["results"][0]["date"] == "2026-05-10"
    assert res["results"][0]["path"].endswith("2026-05-10/chat-import-21-00-00.md")


async def test_search_empty_results_and_zero_limit():
    obs = _make_obsidian(_SAMPLE_NOTES)
    miss = await search_foundry_chat(obs, query="tarrasque")
    assert miss["total_matches"] == 0
    assert miss["results"] == []

    zero = await search_foundry_chat(obs, query="goblin", limit=0)
    assert zero["total_matches"] == 0
    assert zero["results"] == []

    empty_obs = _make_obsidian({})
    empty = await search_foundry_chat(empty_obs, query="goblin")
    assert empty["total_matches"] == 0
    assert empty["results"] == []


async def test_search_rejects_invalid_date_range():
    obs = _make_obsidian(_SAMPLE_NOTES)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        await search_foundry_chat(obs, date_from="05-01-2026")
    with pytest.raises(ValueError, match="must be <="):
        await search_foundry_chat(obs, date_from="2026-05-10", date_to="2026-05-01")


async def test_summarize_foundry_chat_aggregates_counts_and_sources():
    obs = _make_obsidian(_SAMPLE_NOTES)
    summary = await summarize_foundry_chat(
        obs,
        date_from="2026-05-01",
        date_to="2026-05-06",
    )

    assert summary["notes_matched"] == 2
    assert summary["total_rows"] == 5
    assert summary["class_counts"] == {"ic": 3, "roll": 1, "ooc": 1, "system": 0}
    assert len(summary["sources"]) == 2
    assert "Foundry Timeline Summary" in summary["summary_text"]
    assert len(summary["highlights"]) >= 3


async def test_summarize_empty_results():
    obs = _make_obsidian(_SAMPLE_NOTES)
    summary = await summarize_foundry_chat(obs, query="nonexistent-dragon")
    assert summary["notes_matched"] == 0
    assert summary["total_rows"] == 0
    assert summary["sources"] == []
    assert "No matching Foundry chat notes found." in summary["summary_text"]


def test_foundry_search_and_summarize_routes(monkeypatch):
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")
    obs = _make_obsidian(_SAMPLE_NOTES)
    monkeypatch.setattr(foundry_routes, "obsidian", obs)

    client = TestClient(app_main.app)

    # 401 on wrong key
    r_unauth = client.post(
        "/foundry/search",
        json={"query": "goblin"},
        headers={"X-Sentinel-Key": "wrong"},
    )
    assert r_unauth.status_code == 401

    # 200 on search
    r_search = client.post(
        "/foundry/search",
        json={"query": "goblin", "limit": 5},
        headers={"X-Sentinel-Key": "test-key"},
    )
    assert r_search.status_code == 200
    body = r_search.json()
    assert body["total_matches"] == 2
    assert body["results"][0]["path"].endswith("2026-05-06/chat-import-20-00-00.md")

    # 422 on invalid date
    r_bad_date = client.post(
        "/foundry/summarize",
        json={"date_from": "bad-date"},
        headers={"X-Sentinel-Key": "test-key"},
    )
    assert r_bad_date.status_code == 422

    # 200 on summarize
    r_sum = client.post(
        "/foundry/summarize",
        json={"date_from": "2026-05-01", "date_to": "2026-05-06"},
        headers={"X-Sentinel-Key": "test-key"},
    )
    assert r_sum.status_code == 200
    sum_body = r_sum.json()
    assert sum_body["notes_matched"] == 2
    assert sum_body["total_rows"] == 5

    # 503 when obsidian is None
    monkeypatch.setattr(foundry_routes, "obsidian", None)
    r_503 = client.post(
        "/foundry/search",
        json={"query": "goblin"},
        headers={"X-Sentinel-Key": "test-key"},
    )
    assert r_503.status_code == 503
