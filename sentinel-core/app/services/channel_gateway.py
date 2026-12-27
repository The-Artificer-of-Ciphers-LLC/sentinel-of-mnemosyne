"""ChannelGateway: deep seam for channel resolution, binding, and scoped dispatch."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable

from app.models import MessageEnvelope
from app.services.channel_binding import (
    ChannelAddress,
    ChannelBinding,
    ChannelBindingRegistry,
    OwnerPrivilegeError,
    PersonaSpec,
    SpaceScope,
)
from app.services.message_processing import MessageProcessor, MessageRequest, MessageResult
from app.services.personality_engine import PersonalityEngine

_UNSET: Any = object()


class ChannelGateway:
    """Single deep module governing channel binding, persona resolution, and dispatch."""

    def __init__(
        self,
        registry: ChannelBindingRegistry,
        personality_engine: PersonalityEngine,
        processor: MessageProcessor,
    ) -> None:
        self._registry = registry
        self._personality = personality_engine
        self._processor = processor

    def resolve_binding(
        self,
        address: ChannelAddress,
        *,
        actor_id: str,
        is_owner: bool,
    ) -> ChannelBinding:
        return self._registry.resolve(address, actor_id=actor_id, is_owner=is_owner)

    def bind_channel(
        self,
        binding: ChannelBinding,
        *,
        is_admin: bool,
        dimensions_override: Any = _UNSET,
    ) -> ChannelBinding:
        # Validate domain & methodology invariant before persisting.
        resolved_persona = self._personality.resolve_persona(
            binding.domain_id,
            binding.persona_id,
            display_name=(binding.display_name or "").strip() or None,
            avatar_url=binding.avatar_url,
            dimensions=(
                binding.dimensions
                if dimensions_override is _UNSET
                else dimensions_override
            ),
            custom_prose=binding.custom_prose,
        )
        normalized = replace(
            binding,
            display_name=resolved_persona.display_name,
            avatar_url=resolved_persona.avatar_url,
            dimensions=resolved_persona.dimensions,
            custom_prose=resolved_persona.custom_prose,
        )
        return self._registry.bind(normalized, is_admin=is_admin)

    def unbind_channel(
        self,
        address: ChannelAddress,
        *,
        is_admin: bool,
    ) -> bool:
        return self._registry.unbind(address, is_admin=is_admin)

    def list_bindings(
        self,
        *,
        workspace_id: str | None = None,
        domain_id: str | None = None,
    ) -> list[ChannelBinding]:
        return self._registry.list_bindings(workspace_id=workspace_id, domain_id=domain_id)

    def list_personas(self, domain_id: str | None = None) -> list[PersonaSpec]:
        return self._personality.list_personas(domain_id=domain_id)

    async def dispatch(
        self,
        envelope: MessageEnvelope,
        *,
        is_owner_fn: Callable[[str], bool],
        recorded_model_name: str,
    ) -> MessageResult:
        is_owner = is_owner_fn(envelope.user_id)
        address = ChannelAddress(
            source=envelope.source or "unknown",
            channel_id=envelope.channel_id or f"dm:{envelope.user_id}",
            workspace_id=envelope.workspace_id,
            thread_id=envelope.thread_id,
        )
        binding = self._registry.resolve(
            address,
            actor_id=envelope.user_id,
            is_owner=is_owner,
        )
        if (binding.owner_only or binding.access_mode == "owner_only") and not is_owner:
            raise OwnerPrivilegeError("Channel is restricted to the owner.")

        scope = SpaceScope.for_domain(binding.domain_id)
        persona = self._personality.resolve_persona(
            binding.domain_id,
            binding.persona_id,
            display_name=binding.display_name,
            avatar_url=binding.avatar_url,
            dimensions=binding.dimensions,
            custom_prose=binding.custom_prose,
        )
        persona_prompt = self._personality.compose_system_prompt(persona)

        req = MessageRequest(
            content=envelope.content,
            user_id=envelope.user_id,
            model_name=recorded_model_name,
            source=envelope.source,
            channel_id=envelope.channel_id,
            workspace_id=envelope.workspace_id,
            thread_id=envelope.thread_id,
            space_scope=scope,
            persona_prompt=persona_prompt,
        )
        result = await self._processor.process(req)
        return replace(
            result,
            domain_id=binding.domain_id,
            persona_id=persona.persona_id,
            display_name=persona.display_name,
            avatar_url=persona.avatar_url,
            enable_session_summary=scope.enable_session_summary,
            enable_chat_note_intake=scope.enable_chat_note_intake,
        )
