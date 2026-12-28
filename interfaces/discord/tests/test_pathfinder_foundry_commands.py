"""Tests for Discord :pf foundry search and summarize commands & contracts (P2)."""
from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

import pathfinder_foundry_adapter
from pathfinder_foundry_contract import (
    search_foundry_call,
    stats_foundry_call,
    summarize_foundry_call,
)
from pathfinder_types import PathfinderModuleCall, PathfinderRequest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
FOUNDRY_ROUTE_FILE = REPO_ROOT / "modules" / "pathfinder" / "app" / "routes" / "foundry.py"


def _extract_model_fields(model_name: str) -> dict[str, bool]:
    tree = ast.parse(FOUNDRY_ROUTE_FILE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == model_name:
            fields: dict[str, bool] = {}
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    fields[stmt.target.id] = stmt.value is None
            return fields
    raise AssertionError(f"{model_name} not found")


def test_foundry_search_and_summarize_contracts_parity():
    s_call = search_foundry_call(query="goblin", limit=5)
    assert s_call == PathfinderModuleCall(
        route="modules/pathfinder/foundry/search",
        payload={
            "query": "goblin",
            "date_from": None,
            "date_to": None,
            "limit": 5,
        },
    )
    sum_call = summarize_foundry_call(
        date_from="2026-05-01", date_to="2026-05-07", limit=15
    )
    assert sum_call == PathfinderModuleCall(
        route="modules/pathfinder/foundry/summarize",
        payload={
            "query": "",
            "date_from": "2026-05-01",
            "date_to": "2026-05-07",
            "limit": 15,
        },
    )

    search_fields = _extract_model_fields("FoundrySearchRequest")
    assert set(s_call.payload.keys()) <= set(search_fields.keys())
    summarize_fields = _extract_model_fields("FoundrySummarizeRequest")
    assert set(sum_call.payload.keys()) <= set(summarize_fields.keys())


async def test_foundry_search_command_builds_payload_and_renders_hits():
    cmd = pathfinder_foundry_adapter.FoundrySearchCommand()
    client = AsyncMock()
    client.post_to_module = AsyncMock(
        return_value={
            "total_matches": 1,
            "results": [
                {
                    "path": "mnemosyne/pf2e/sessions/foundry-chat/2026-05-06/chat-import-20-00-00.md",
                    "snippet": "[ic] Seoni: Goblin ambush ahead!",
                }
            ],
        }
    )

    req = PathfinderRequest(
        noun="foundry",
        verb="search",
        rest="goblin ambush --limit 5",
        user_id="u1",
        sentinel_client=client,
    )
    resp = await cmd.handle(req)
    route, payload, _ = client.post_to_module.call_args[0]
    assert route == "modules/pathfinder/foundry/search"
    assert payload == {
        "query": "goblin ambush",
        "date_from": None,
        "date_to": None,
        "limit": 5,
    }
    assert "Foundry chat search (1 match(es)):" in resp.content
    assert "2026-05-06/chat-import-20-00-00.md" in resp.content


async def test_foundry_search_command_validation_and_empty():
    cmd = pathfinder_foundry_adapter.FoundrySearchCommand()
    resp_empty_args = await cmd.handle(
        PathfinderRequest(noun="foundry", verb="search", rest="", user_id="u1")
    )
    assert "Usage:" in resp_empty_args.content

    resp_bad_limit = await cmd.handle(
        PathfinderRequest(
            noun="foundry", verb="search", rest="goblin --limit abc", user_id="u1"
        )
    )
    assert "--limit N" in resp_bad_limit.content


async def test_foundry_summarize_command_supports_date_range_and_query():
    cmd = pathfinder_foundry_adapter.FoundrySummarizeCommand()
    client = AsyncMock()
    client.post_to_module = AsyncMock(
        return_value={
            "summary_text": "Foundry Timeline Summary: 2 note(s), 5 row(s).",
            "sources": [
                "mnemosyne/pf2e/sessions/foundry-chat/2026-05-01/chat-import-19-00-00.md",
            ],
        }
    )

    req_range = PathfinderRequest(
        noun="foundry",
        verb="summarize",
        rest="2026-05-01..2026-05-06",
        user_id="u1",
        sentinel_client=client,
    )
    resp_range = await cmd.handle(req_range)
    route, payload, _ = client.post_to_module.call_args[0]
    assert route == "modules/pathfinder/foundry/summarize"
    assert payload["date_from"] == "2026-05-01"
    assert payload["date_to"] == "2026-05-06"
    assert payload["query"] == ""
    assert "Foundry Timeline Summary" in resp_range.content
    assert "Sources:" in resp_range.content

    req_query = PathfinderRequest(
        noun="foundry",
        verb="summarize",
        rest="goblin ambush --limit 10",
        user_id="u1",
        sentinel_client=client,
    )
    await cmd.handle(req_query)
    _, payload2, _ = client.post_to_module.call_args[0]
    assert payload2["query"] == "goblin ambush"
    assert payload2["limit"] == 10


async def test_foundry_stats_contract_and_command():
    stats_fields = _extract_model_fields("FoundryStatsRequest")
    call = stats_foundry_call(player="Valeros", narrative=True)
    assert call.route == "modules/pathfinder/foundry/stats"
    assert set(call.payload.keys()).issubset(stats_fields.keys())

    cmd = pathfinder_foundry_adapter.FoundryStatsCommand()
    client = AsyncMock()
    client.post_to_module = AsyncMock(
        return_value={
            "status": "ok",
            "ruleset_id": "pf2e",
            "player": {
                "display_name": "Valeros",
                "d20_count": 40,
                "avg_d20": 11.5,
                "nat20": 3,
                "nat1": 1,
                "outcomes": {"criticalSuccess": 5, "success": 20, "failure": 10, "criticalFailure": 1},
                "damage_rolled": 350,
                "max_damage_rolled": 42,
                "damage_taken": 90,
                "healing_received": 60,
                "xp_earned": 1200,
                "dying_count": 1,
                "dying_recovery_checks": 1,
                "top_items": [{"slug": "longsword", "count": 18}],
            },
            "narrative": "Valeros swung his longsword 18 times!",
        }
    )

    resp = await cmd.handle(
        PathfinderRequest(
            noun="stats",
            verb="*",
            rest="Valeros --bard",
            user_id="u1",
            sentinel_client=client,
        )
    )
    route, payload, _ = client.post_to_module.call_args[0]
    assert route == "modules/pathfinder/foundry/stats"
    assert payload == {"player": "Valeros", "narrative": True}
    assert "**Stats for Valeros**" in resp.content
    assert "**Bard's Tally:**" in resp.content
    assert "Valeros swung his longsword 18 times!" in resp.content
