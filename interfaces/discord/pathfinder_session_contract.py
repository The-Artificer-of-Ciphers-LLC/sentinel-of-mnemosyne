"""Route-shaped contract for Discord ``:pf session`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route name and payload dictionaries sent to the
Pathfinder module so route contract changes do not spread across every
session command class.
"""
from __future__ import annotations

from pathfinder_types import PathfinderModuleCall

_SESSION_ROUTE = "modules/pathfinder/session"


def start_call(
    *,
    args: str = "",
    force: bool = False,
    recap: bool = False,
    retry_recap: bool = False,
    user_id: str = "",
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_SESSION_ROUTE,
        payload={
            "verb": "start",
            "args": args,
            "flags": {
                "force": force,
                "recap": recap,
                "retry_recap": retry_recap,
            },
            "user_id": user_id,
        },
    )


def show_call() -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_SESSION_ROUTE,
        payload={"verb": "show"},
    )


def end_call(
    *,
    args: str = "",
    force: bool = False,
    user_id: str = "",
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_SESSION_ROUTE,
        payload={
            "verb": "end",
            "args": args,
            "flags": {"force": force},
            "user_id": user_id,
        },
    )
