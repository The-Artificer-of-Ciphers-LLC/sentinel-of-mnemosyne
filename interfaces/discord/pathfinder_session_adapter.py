"""Pathfinder session noun adapter for Discord :pf commands.

Deepened into PathfinderCommand classes: one handle() method per sub-verb,
one request object, one response type.  HTTP plumbing stays in the bridge.

Sub-verbs: start (with --force/--recap/--retry-recap flags), show, end.
"""
from __future__ import annotations

from pathfinder_session_contract import end_call, show_call, start_call
from pathfinder_types import (
    PathfinderCommand,
    PathfinderModuleCall,
    PathfinderRequest,
    PathfinderResponse,
)


async def _post_session_call(request: PathfinderRequest, call: PathfinderModuleCall):
    """Post one route-shaped session module call through the injected client."""
    return await request.sentinel_client.post_to_module(
        call.route, call.payload, request.http_client
    )


class SessionStartCommand(PathfinderCommand):
    """Handle ``:pf session start [--force|--recap|--retry-recap]``."""

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        rest = request.rest
        force = "--force" in rest
        recap_flag = "--recap" in rest
        retry_recap = "--retry-recap" in rest

        event_text = rest
        for flag_token in ("--force", "--recap", "--retry-recap"):
            event_text = event_text.replace(flag_token, "").strip()

        result = await _post_session_call(
            request,
            start_call(
                args=event_text,
                force=force,
                recap=recap_flag,
                retry_recap=retry_recap,
                user_id=request.user_id,
            ),
        )

        # Start with recap text → send view + embed (suppressed)
        if result.get("recap_text") and not recap_flag:
            return PathfinderResponse(
                kind="embed",
                embed_data=result,
                embed_builder="build_session_embed",
                builders=request.builders,
            )

        return PathfinderResponse(
            kind="embed",
            embed_data=result,
            embed_builder="build_session_embed",
            builders=request.builders,
        )


class SessionShowCommand(PathfinderCommand):
    """Handle ``:pf session show``.

    Uses a placeholder UX: sends a "Retrieving session…" message immediately,
    calls the module, then edits the placeholder with the embed result.
    Returns ``kind="suppressed"`` so the bridge does not send a second message.
    """

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        placeholder = None
        if request.channel is not None:
            placeholder = await request.channel.send("⏳ Retrieving session…")

        result = await _post_session_call(request, show_call())

        if placeholder is not None:
            builders = request.builders or {}
            builder = builders.get("build_session_embed")
            embed = builder(result) if builder else None
            await placeholder.edit(content="", embed=embed)

        return PathfinderResponse(kind="suppressed")


class SessionEndCommand(PathfinderCommand):
    """Handle ``:pf session end [--force]``."""

    async def handle(self, request: PathfinderRequest) -> PathfinderResponse:
        rest = request.rest
        force = "--force" in rest
        event_text = rest.replace("--force", "").strip()

        result = await _post_session_call(
            request,
            end_call(
                args=event_text,
                force=force,
                user_id=request.user_id,
            ),
        )
        return PathfinderResponse(
            kind="embed",
            embed_data=result,
            embed_builder="build_session_embed",
            builders=request.builders,
        )
