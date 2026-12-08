"""Route-shaped contract for Discord ``:pf npc`` commands.

The Discord adapters (basic and rich) parse command text and render
user-facing responses. This module owns the route names and payload
dictionaries sent to the Pathfinder module so route contract changes do not
spread across every NPC command class.
"""
from __future__ import annotations

from typing import Any

from pathfinder_types import PathfinderModuleCall


def _route(verb: str) -> str:
    return f"modules/pathfinder/npc/{verb}"


def create_call(
    *,
    name: str,
    description: str = "",
    user_id: str,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("create"),
        payload={
            "name": name,
            "description": description,
            "user_id": user_id,
        },
    )


def update_call(
    *,
    name: str,
    correction: str,
    user_id: str,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("update"),
        payload={
            "name": name,
            "correction": correction,
            "user_id": user_id,
        },
    )


def show_call(*, name: str, user_id: str = "") -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("show"),
        payload={"name": name, "user_id": user_id},
    )


def relate_call(
    *,
    name: str,
    relation: str,
    target: str,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("relate"),
        payload={
            "name": name,
            "relation": relation,
            "target": target,
        },
    )


def import_call(*, actors_json: str, user_id: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("import"),
        payload={"actors_json": actors_json, "user_id": user_id},
    )


def export_foundry_call(*, name: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("export-foundry"),
        payload={"name": name},
    )


def token_call(*, name: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("token"),
        payload={"name": name},
    )


def token_image_call(*, name: str, image_b64: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("token-image"),
        payload={"name": name, "image_b64": image_b64},
    )


def stat_call(*, name: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("stat"),
        payload={"name": name},
    )


def pdf_call(*, name: str) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("pdf"),
        payload={"name": name},
    )


def say_call(
    *,
    names: list[str],
    party_line: str = "",
    user_id: str,
    history: list[Any] | None = None,
) -> PathfinderModuleCall:
    return PathfinderModuleCall(
        route=_route("say"),
        payload={
            "names": names,
            "party_line": party_line,
            "user_id": user_id,
            "history": history if history is not None else [],
        },
    )
