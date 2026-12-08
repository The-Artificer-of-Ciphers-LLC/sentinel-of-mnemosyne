"""Route-shaped contract for Discord ``:pf ingest`` and ``:pf cartosia`` commands.

The Discord adapter parses command text and renders user-facing responses.
This module owns the route name and payload dictionary sent to the
Pathfinder module.
"""
from __future__ import annotations

from pathfinder_types import PathfinderModuleCall

_INGEST_ROUTE = "modules/pathfinder/ingest"


def ingest_call(
    *,
    archive_root: str,
    subfolder: str = "archive/cartosia",
    dry_run: bool = True,
    limit: int | None = None,
    force: bool = False,
    confirm_large: bool = False,
    user_id: str = "",
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_INGEST_ROUTE,
        payload={
            "archive_root": archive_root,
            "subfolder": subfolder,
            "dry_run": dry_run,
            "limit": limit,
            "force": force,
            "confirm_large": confirm_large,
            "user_id": user_id,
        },
    )
