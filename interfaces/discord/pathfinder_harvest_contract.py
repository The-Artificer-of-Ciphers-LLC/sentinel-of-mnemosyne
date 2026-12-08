"""Route-shaped contract for Discord ``:pf harvest`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route name and payload dictionary sent to the
Pathfinder module.
"""
from __future__ import annotations

from pathfinder_types import PathfinderModuleCall

_HARVEST_ROUTE = "modules/pathfinder/harvest"


def harvest_call(*, names: list[str], user_id: str = "") -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_HARVEST_ROUTE,
        payload={"names": names, "user_id": user_id},
    )
