"""Route-shaped contract for Discord ``:pf foundry`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route name and payload dictionary sent to the
Pathfinder module.
"""
from __future__ import annotations

from pathfinder_types import PathfinderModuleCall

_FOUNDRY_IMPORT_MESSAGES_ROUTE = "modules/pathfinder/foundry/messages/import"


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
