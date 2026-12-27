"""Reply delivery port and adapters for persona-styled Webhook or LayoutView output."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any, Protocol

logger = logging.getLogger(__name__)

WEBHOOK_NAME = "Sentinel Persona Relay"


class ReplyDeliveryPort(Protocol):
    """Port for delivering rendered Components V2 cards to a Discord channel."""

    async def send_card(
        self,
        channel: Any,
        view: Any,
        files: Sequence[Any] = (),
        *,
        persona_name: str | None = None,
        persona_avatar_url: str | None = None,
    ) -> None:
        ...


class DiscordWebhookDeliveryAdapter:
    """Delivers guild channel cards via a cached Webhook when persona_name is set."""

    def __init__(self, *, webhook_name: str = WEBHOOK_NAME) -> None:
        self._webhook_name = webhook_name
        self._webhooks: dict[int, Any] = {}

    async def _get_or_create_webhook(self, channel: Any) -> Any | None:
        channel_id = getattr(channel, "id", None)
        if channel_id is not None and channel_id in self._webhooks:
            return self._webhooks[channel_id]

        webhooks_fn = getattr(channel, "webhooks", None)
        create_fn = getattr(channel, "create_webhook", None)
        if not callable(webhooks_fn) or not callable(create_fn):
            return None

        existing = await webhooks_fn()
        for hook in existing:
            if getattr(hook, "name", None) == self._webhook_name:
                if channel_id is not None:
                    self._webhooks[channel_id] = hook
                return hook

        hook = await create_fn(name=self._webhook_name)
        if channel_id is not None:
            self._webhooks[channel_id] = hook
        return hook

    async def send_card(
        self,
        channel: Any,
        view: Any,
        files: Sequence[Any] = (),
        *,
        persona_name: str | None = None,
        persona_avatar_url: str | None = None,
    ) -> None:
        file_list = list(files)
        if persona_name and getattr(channel, "guild", None) is not None:
            try:
                webhook = await self._get_or_create_webhook(channel)
                if webhook is not None:
                    kwargs: dict[str, Any] = {
                        "view": view,
                        "files": file_list,
                        "username": persona_name[:80],
                    }
                    if persona_avatar_url:
                        kwargs["avatar_url"] = persona_avatar_url
                    await webhook.send(**kwargs)
                    return
            except Exception as exc:
                channel_id = getattr(channel, "id", None)
                if channel_id is not None:
                    self._webhooks.pop(channel_id, None)
                logger.warning("Webhook delivery failed; falling back to channel.send: %s", exc)

        await channel.send(view=view, files=file_list)


class FakeReplyDeliveryAdapter:
    """In-memory ReplyDeliveryPort for deterministic tests."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_card(
        self,
        channel: Any,
        view: Any,
        files: Sequence[Any] = (),
        *,
        persona_name: str | None = None,
        persona_avatar_url: str | None = None,
    ) -> None:
        self.sent.append(
            {
                "channel": channel,
                "view": view,
                "files": list(files),
                "persona_name": persona_name,
                "persona_avatar_url": persona_avatar_url,
            }
        )
