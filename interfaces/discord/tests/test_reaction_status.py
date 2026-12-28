"""Unit tests for Discord emoji reaction progress lifecycle."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from reaction_status import (
    ERROR_EMOJI,
    SEEN_EMOJI,
    THINKING_EMOJI,
    TYPING_EMOJI,
    MessageReactionLifecycle,
)


class _RecordingMessage:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    async def add_reaction(self, emoji: str) -> None:
        self.events.append(("add", emoji))

    async def remove_reaction(self, emoji: str, user: object) -> None:
        self.events.append(("remove", emoji))


@pytest.mark.asyncio
async def test_reaction_lifecycle_happy_path_transitions_and_clears():
    msg = _RecordingMessage()
    bot_user = object()

    async with MessageReactionLifecycle(msg, bot_user=bot_user) as status:
        await status.mark_thinking()
        await status.mark_typing()

    assert msg.events == [
        ("add", SEEN_EMOJI),
        ("add", THINKING_EMOJI),
        ("remove", SEEN_EMOJI),
        ("add", TYPING_EMOJI),
        ("remove", THINKING_EMOJI),
        ("remove", TYPING_EMOJI),
    ]


@pytest.mark.asyncio
async def test_reaction_lifecycle_error_path_leaves_error_emoji_and_reraises():
    msg = _RecordingMessage()
    bot_user = object()

    with pytest.raises(RuntimeError, match="boom"):
        async with MessageReactionLifecycle(msg, bot_user=bot_user) as status:
            await status.mark_thinking()
            raise RuntimeError("boom")

    assert msg.events == [
        ("add", SEEN_EMOJI),
        ("add", THINKING_EMOJI),
        ("remove", SEEN_EMOJI),
        ("remove", THINKING_EMOJI),
        ("add", ERROR_EMOJI),
    ]


@pytest.mark.asyncio
async def test_reaction_lifecycle_is_fail_soft_on_discord_errors():
    msg = _RecordingMessage()
    msg.add_reaction = AsyncMock(side_effect=RuntimeError("Missing Permissions"))
    msg.remove_reaction = AsyncMock(side_effect=RuntimeError("Missing Permissions"))

    async with MessageReactionLifecycle(msg, bot_user=object()) as status:
        await status.mark_thinking()
        await status.mark_typing()
