"""Fail-soft Discord message emoji reaction lifecycle for response progress."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

SEEN_EMOJI = "👀"
THINKING_EMOJI = "🧠"
TYPING_EMOJI = "✍️"
ERROR_EMOJI = "❌"


class MessageReactionLifecycle:
    """Transitions a user message through seen → thinking → typing → clear (or error)."""

    def __init__(self, message: Any, *, bot_user: Any | None = None) -> None:
        self._message = message
        self._bot_user = bot_user
        self._active: list[str] = []

    async def _add(self, emoji: str) -> None:
        add_fn = getattr(self._message, "add_reaction", None)
        if not callable(add_fn):
            return
        try:
            await add_fn(emoji)
            if emoji not in self._active:
                self._active.append(emoji)
        except Exception as exc:
            logger.debug("Reaction add_reaction(%s) failed (non-fatal): %s", emoji, exc)

    async def _remove(self, emoji: str) -> None:
        remove_fn = getattr(self._message, "remove_reaction", None)
        if not callable(remove_fn) or self._bot_user is None:
            return
        try:
            await remove_fn(emoji, self._bot_user)
        except Exception as exc:
            logger.debug("Reaction remove_reaction(%s) failed (non-fatal): %s", emoji, exc)

    async def _transition(self, next_emoji: str) -> None:
        previous = [e for e in self._active if e != next_emoji]
        await self._add(next_emoji)
        for old_emoji in previous:
            await self._remove(old_emoji)
        self._active = [next_emoji] if next_emoji in self._active else []

    async def mark_seen(self) -> None:
        await self._transition(SEEN_EMOJI)

    async def mark_thinking(self) -> None:
        await self._transition(THINKING_EMOJI)

    async def mark_typing(self) -> None:
        await self._transition(TYPING_EMOJI)

    async def clear(self) -> None:
        for emoji in list(self._active):
            await self._remove(emoji)
        self._active.clear()

    async def mark_error(self) -> None:
        for emoji in list(self._active):
            await self._remove(emoji)
        self._active.clear()
        await self._add(ERROR_EMOJI)

    async def __aenter__(self) -> "MessageReactionLifecycle":
        await self.mark_seen()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if exc_type is not None:
            await self.mark_error()
        else:
            await self.clear()
        return False
