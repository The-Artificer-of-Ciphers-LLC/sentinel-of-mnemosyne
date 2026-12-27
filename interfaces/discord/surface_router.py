"""Deep SurfaceRouter enforcing per-channel domain isolation across all action prefixes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from channel_admin_surface import ChannelAdminSurface
from core_port import ChannelBindingView, CorePort
from surface_model import (
    ActorContext,
    Card,
    Deferred,
    SurfaceResponse,
    TextSection,
)


class SurfaceRouter:
    """Resolves channel bindings and enforces per-channel domain boundaries."""

    def __init__(self, core: CorePort, *, channel_admin: ChannelAdminSurface) -> None:
        self._core = core
        self._channel_admin = channel_admin

    @staticmethod
    def _effective_channel_id(ctx: ActorContext) -> str:
        return ctx.channel_id or ctx.conversation_id

    @staticmethod
    def _prefix(action: str) -> str:
        return action.split(".", 1)[0] if "." in action else action

    async def _hint_for_domain(self, workspace_id: str | None, domain_id: str) -> str:
        if workspace_id is None:
            return ""
        bindings = await self._core.list_bindings(workspace_id=workspace_id, domain_id=domain_id)
        if not bindings:
            return ""
        mentions = ", ".join(f"<#{b.channel_id}>" for b in bindings[:3] if b.channel_id)
        return f" Try {mentions}." if mentions else ""

    def _redirect_card(self, title: str, message: str) -> Card:
        return Card(
            title=title,
            accent="warning",
            blocks=(TextSection(message),),
            ephemeral=True,
        )

    async def resolve_for_context(self, ctx: ActorContext) -> ChannelBindingView:
        return await self._core.resolve_binding(
            source="discord",
            channel_id=self._effective_channel_id(ctx),
            workspace_id=ctx.workspace_id,
            thread_id=ctx.thread_id,
            user_id=ctx.user_id,
        )

    async def check_domain(self, ctx: ActorContext, action: str) -> Card | None:
        """Return an ephemeral redirect Card if ``action`` is disallowed in this channel, else None."""
        prefix = self._prefix(action)
        if prefix in {"channel", "sen"}:
            return None

        binding = await self.resolve_for_context(ctx)

        if prefix == "vault":
            if binding.domain_id == "second_brain" or ctx.workspace_id is None:
                return None
            hint = await self._hint_for_domain(ctx.workspace_id, "second_brain")
            return self._redirect_card(
                "2nd-Brain Channel Required",
                (
                    f"2nd-brain (`vault.*`) commands only run in a `second_brain` channel or DM "
                    f"(this channel is `{binding.domain_id}`).{hint}"
                ),
            )

        if prefix == "pf":
            if binding.domain_id == "pathfinder":
                return None
            if ctx.workspace_id is None and not binding.is_bound:
                return None
            if binding.domain_id in {"second_brain", "music"}:
                hint = await self._hint_for_domain(ctx.workspace_id, "pathfinder")
                return self._redirect_card(
                    "Pathfinder Channel Required",
                    (
                        f"Pathfinder (`pf.*`) commands are blocked in `{binding.domain_id}` channels."
                        f"{hint}"
                    ),
                )
            # Unbound guild general channel: allow only if no pathfinder channel is bound yet
            if ctx.workspace_id is not None:
                bound_pf = await self._core.list_bindings(
                    workspace_id=ctx.workspace_id,
                    domain_id="pathfinder",
                )
                if bound_pf:
                    mentions = ", ".join(f"<#{b.channel_id}>" for b in bound_pf[:3] if b.channel_id)
                    return self._redirect_card(
                        "Pathfinder Channel Required",
                        f"Pathfinder commands belong in {mentions} (this channel is unbound `general`).",
                    )
            return None

        if prefix == "music":
            if binding.domain_id == "music":
                return None
            if ctx.workspace_id is None and not binding.is_bound:
                return None
            if binding.domain_id in {"second_brain", "pathfinder"}:
                hint = await self._hint_for_domain(ctx.workspace_id, "music")
                return self._redirect_card(
                    "Music Channel Required",
                    (
                        f"Music (`music.*`) commands are blocked in `{binding.domain_id}` channels."
                        f"{hint}"
                    ),
                )
            if ctx.workspace_id is not None:
                bound_music = await self._core.list_bindings(
                    workspace_id=ctx.workspace_id,
                    domain_id="music",
                )
                if bound_music:
                    mentions = ", ".join(f"<#{b.channel_id}>" for b in bound_music[:3] if b.channel_id)
                    return self._redirect_card(
                        "Music Channel Required",
                        f"Music commands belong in {mentions} (this channel is unbound `general`).",
                    )
            return None

        return None

    def wrap_deferred(self, ctx: ActorContext, action: str, response: Deferred) -> Deferred:
        """Enforce domain check at the start of a Deferred work unit."""
        prefix = self._prefix(action)
        if prefix in {"channel", "sen"}:
            return response

        orig_work = response.work

        async def _guarded_work() -> Any:
            blocked = await self.check_domain(ctx, action)
            if blocked is not None:
                return blocked
            return await orig_work()

        return Deferred(
            work=_guarded_work,
            ephemeral=response.ephemeral,
            open_thread_title=response.open_thread_title,
        )

    async def route_async(
        self,
        ctx: ActorContext,
        action: str,
        build_response: Callable[[], SurfaceResponse],
    ) -> SurfaceResponse:
        """Enforce domain isolation before synchronous OpenForm/Card or Deferred execution."""
        blocked = await self.check_domain(ctx, action)
        if blocked is not None:
            return blocked
        return build_response()
