"""Route-shaped contract for Discord ``:pf foundry`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route name and payload dictionary sent to the
Pathfinder module.
"""
from __future__ import annotations

from pathfinder_types import PathfinderModuleCall

_FOUNDRY_IMPORT_MESSAGES_ROUTE = "modules/pathfinder/foundry/messages/import"
_FOUNDRY_SEARCH_ROUTE = "modules/pathfinder/foundry/search"
_FOUNDRY_SUMMARIZE_ROUTE = "modules/pathfinder/foundry/summarize"
_FOUNDRY_STATS_ROUTE = "modules/pathfinder/foundry/stats"
_FOUNDRY_STATS_REBUILD_ROUTE = "modules/pathfinder/foundry/stats/rebuild"


def import_messages_call(
    *,
    inbox_dir: str,
    dry_run: bool = True,
    limit: int | None = None,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_FOUNDRY_IMPORT_MESSAGES_ROUTE,
        payload={
            "inbox_dir": inbox_dir,
            "dry_run": dry_run,
            "limit": limit,
        },
    )


def search_foundry_call(
    *,
    query: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_FOUNDRY_SEARCH_ROUTE,
        payload={
            "query": query,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        },
    )


def summarize_foundry_call(
    *,
    query: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 20,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_FOUNDRY_SUMMARIZE_ROUTE,
        payload={
            "query": query,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        },
    )


def stats_foundry_call(
    *,
    player: str | None = None,
    narrative: bool = False,
    ruleset_id: str | None = None,
) -> PathfinderModuleCall:
    payload: dict[str, object] = {"narrative": narrative}
    if player is not None and player.strip():
        payload["player"] = player.strip()
    if ruleset_id is not None and ruleset_id.strip():
        payload["ruleset_id"] = ruleset_id.strip()
    return PathfinderModuleCall(route=_FOUNDRY_STATS_ROUTE, payload=payload)


def rebuild_foundry_stats_call(
    *,
    inbox_dir: str = "/vault/inbox",
    include_imported: bool = True,
    ruleset_id: str | None = None,
) -> PathfinderModuleCall:
    payload: dict[str, object] = {
        "inbox_dir": inbox_dir,
        "include_imported": include_imported,
    }
    if ruleset_id is not None and ruleset_id.strip():
        payload["ruleset_id"] = ruleset_id.strip()
    return PathfinderModuleCall(route=_FOUNDRY_STATS_REBUILD_ROUTE, payload=payload)
