"""Admin surface for /channel binding, status, listing, and unbinding."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from action_token import ActionToken
from core_port import CoreError, CorePort
from surface_model import (
    ActorContext,
    Card,
    Deferred,
    FieldGrid,
    FormSpec,
    ModalField,
    OpenForm,
    SelectOptionSpec,
    SurfaceResponse,
    TextSection,
)

_DOMAIN_OPTIONS: tuple[SelectOptionSpec, ...] = (
    SelectOptionSpec("Second Brain (Private)", "second_brain"),
    SelectOptionSpec("Pathfinder 2e", "pathfinder"),
    SelectOptionSpec("Music", "music"),
    SelectOptionSpec("General", "general"),
)

_WARMTH_OPTIONS: tuple[SelectOptionSpec, ...] = (
    SelectOptionSpec("Low", "low"),
    SelectOptionSpec("Medium", "medium", default=True),
    SelectOptionSpec("High", "high"),
)

_FORMALITY_OPTIONS: tuple[SelectOptionSpec, ...] = (
    SelectOptionSpec("Casual", "casual"),
    SelectOptionSpec("Conversational", "conversational", default=True),
    SelectOptionSpec("Formal", "formal"),
)

_DEFAULT_PERSONA_BY_DOMAIN: dict[str, str] = {
    "second_brain": "sentinel-default",
    "pathfinder": "pf-chronicler",
    "music": "music-coach",
    "general": "general-assistant",
}


class ChannelAdminSurface:
    """Handles channel.* actions with fail-closed admin authorization."""

    def __init__(
        self,
        core: CorePort,
        *,
        policy: Any,
        error_mapper: Callable[[CoreError], Card] | None = None,
    ) -> None:
        self._core = core
        self._policy = policy
        self._error_mapper = error_mapper

    def _admin_denied(self) -> Card:
        return Card(
            title="Admin Only",
            accent="danger",
            blocks=(TextSection("Set `SENTINEL_ADMIN_USER_IDS` to authorize this command."),),
            ephemeral=True,
        )

    def _guard_deferred(self, fn: Callable[[], Any], *, ephemeral: bool = True) -> Deferred:
        async def _run() -> Card:
            try:
                return await fn()
            except CoreError as exc:
                if self._error_mapper is not None:
                    return self._error_mapper(exc)
                return Card(
                    title="Channel Request Failed",
                    accent="danger",
                    blocks=(TextSection(str(exc)),),
                    ephemeral=True,
                )

        return Deferred(work=_run, ephemeral=ephemeral)

    @staticmethod
    def _channel_id(ctx: ActorContext) -> str:
        return ctx.channel_id or ctx.conversation_id

    def handle(
        self,
        ctx: ActorContext,
        action: str,
        params: Mapping[str, Any] | None = None,
    ) -> SurfaceResponse:
        p = dict(params or {})

        if action == "channel.bind_open":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            return OpenForm(
                FormSpec(
                    action=ActionToken("channel.bind_submit", actor_id=ctx.user_id),
                    title="Bind Channel Domain & Persona",
                    fields=(
                        ModalField(
                            name="domain_id",
                            label="Domain",
                            kind="select",
                            options=_DOMAIN_OPTIONS,
                            required=True,
                        ),
                        ModalField(
                            name="persona_id",
                            label="Persona ID / Preset",
                            kind="short_text",
                            placeholder="sentinel-default, pf-chronicler, music-coach",
                            required=False,
                        ),
                        ModalField(
                            name="display_name",
                            label="Display Name",
                            kind="short_text",
                            placeholder="Sentinel, Amiri, Luthier",
                            required=False,
                        ),
                        ModalField(
                            name="warmth",
                            label="Warmth",
                            kind="select",
                            options=_WARMTH_OPTIONS,
                            required=False,
                        ),
                        ModalField(
                            name="formality",
                            label="Formality",
                            kind="select",
                            options=_FORMALITY_OPTIONS,
                            required=False,
                        ),
                    ),
                )
            )

        if action == "channel.bind_submit":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()
            domain_id = str(p.get("domain_id") or "general").strip()
            persona_id = str(p.get("persona_id") or "").strip() or _DEFAULT_PERSONA_BY_DOMAIN.get(
                domain_id, "general-assistant"
            )
            display_name = str(p.get("display_name") or "").strip() or None
            dimensions: dict[str, str] = {}
            for key in ("warmth", "formality", "opinionatedness", "emotional_awareness"):
                val = str(p.get(key) or "").strip()
                if val:
                    dimensions[key] = val

            async def _bind() -> Card:
                binding = await self._core.bind_channel(
                    source="discord",
                    channel_id=self._channel_id(ctx),
                    workspace_id=ctx.workspace_id,
                    thread_id=ctx.thread_id,
                    domain_id=domain_id,
                    persona_id=persona_id,
                    display_name=display_name,
                    dimensions=dimensions or None,
                    actor_id=ctx.user_id,
                )
                items: list[tuple[str, str]] = [
                    ("Channel", f"<#{binding.channel_id}>" if binding.channel_id else "(unknown)"),
                    ("Domain", binding.domain_id),
                    ("Persona", f"{binding.display_name} (`{binding.persona_id}`)"),
                    ("Access Mode", binding.access_mode),
                ]
                if binding.dimensions:
                    dims_str = ", ".join(f"{k}={v}" for k, v in sorted(binding.dimensions.items()))
                    items.append(("Dimensions", dims_str))
                return Card(
                    title="Channel Bound",
                    accent="success",
                    blocks=(FieldGrid(tuple(items)),),
                    ephemeral=True,
                )

            return self._guard_deferred(_bind, ephemeral=True)

        if action == "channel.status":
            async def _status() -> Card:
                binding = await self._core.resolve_binding(
                    source="discord",
                    channel_id=self._channel_id(ctx),
                    workspace_id=ctx.workspace_id,
                    thread_id=ctx.thread_id,
                    user_id=ctx.user_id,
                )
                items: list[tuple[str, str]] = [
                    ("Domain", binding.domain_id),
                    ("Persona", f"{binding.display_name} (`{binding.persona_id}`)"),
                    ("Bound", "yes" if binding.is_bound else "no (default)"),
                    ("Owner Only", "yes" if binding.owner_only else "no"),
                    ("Access Mode", binding.access_mode),
                ]
                if binding.dimensions:
                    dims_str = ", ".join(f"{k}={v}" for k, v in sorted(binding.dimensions.items()))
                    items.append(("Dimensions", dims_str))
                return Card(
                    title="Channel Binding Status",
                    accent="info",
                    blocks=(FieldGrid(tuple(items)),),
                    ephemeral=True,
                )

            return self._guard_deferred(_status, ephemeral=True)

        if action == "channel.unbind":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()

            async def _unbind() -> Card:
                removed = await self._core.unbind_channel(
                    source="discord",
                    channel_id=self._channel_id(ctx),
                    workspace_id=ctx.workspace_id,
                    thread_id=ctx.thread_id,
                    actor_id=ctx.user_id,
                )
                msg = (
                    "Channel binding removed; reverted to default routing."
                    if removed
                    else "This channel had no explicit binding."
                )
                return Card(
                    title="Channel Unbound" if removed else "No Binding Found",
                    accent="info",
                    blocks=(TextSection(msg),),
                    ephemeral=True,
                )

            return self._guard_deferred(_unbind, ephemeral=True)

        if action == "channel.list":
            if not self._policy.is_admin(ctx.user_id):
                return self._admin_denied()

            async def _list() -> Card:
                bindings = await self._core.list_bindings(workspace_id=ctx.workspace_id)
                if not bindings:
                    return Card(
                        title="Channel Bindings",
                        accent="info",
                        blocks=(TextSection("No explicit channel bindings configured."),),
                        ephemeral=True,
                    )
                lines = [
                    f"- <#{b.channel_id}> -> **{b.domain_id}** (`{b.persona_id}` / {b.display_name})"
                    for b in bindings
                ]
                return Card(
                    title="Channel Bindings",
                    accent="info",
                    blocks=(TextSection("\n".join(lines)),),
                    ephemeral=True,
                )

            return self._guard_deferred(_list, ephemeral=True)

        return Card(
            title="Unknown Channel Action",
            accent="warning",
            blocks=(TextSection(f"Unsupported channel action `{action}`."),),
            ephemeral=True,
        )
