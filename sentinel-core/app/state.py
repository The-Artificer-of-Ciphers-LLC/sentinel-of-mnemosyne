"""Application state for route handlers.

This module defines ``RouteContext``, a single dataclass that bundles every
dependency a route handler needs. Lifespan pins one ``RouteContext`` onto
``app.state.route_ctx`` instead of scattering 15+ individual attributes on
``app.state`` (Q4(a)).

Before this change: every route handler reached into ``request.app.state.X``
for 15+ different fields (vault, settings, context_window, etc.). Adding a
new capability required updating ``composition.py`` AND every route handler.

After this change: routes go through one object (`route_ctx`) — adding a
capability = update RouteContext + pin once.

Backward compatibility: the old ``app.state.X`` fields are still pinned for
existing integration tests that read them directly (see lifespan in ``main.py``
— they pin both old fields AND the new RouteContext).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from fastapi import Request

if TYPE_CHECKING:
    import httpx

    from app.config import Settings
    from app.model import ActiveModel
    from app.services.channel_binding import ChannelBindingRegistry
    from app.services.channel_gateway import ChannelGateway
    from app.services.message_processing import MessageProcessor
    from app.services.personality_engine import PersonalityEngine
    from app.services.provider_router import ProviderRouter
    from app.services.recall import Recall
    from app.services.vault_jobs import VaultJobs
    from app.vault import Vault
    from sentinel_shared.judge_contract import JudgePort

logger = logging.getLogger(__name__)


async def _missing_classifier(*_args: Any, **_kwargs: Any) -> Any:
    raise RuntimeError("note classifier not configured on app state")


async def _missing_embedder(*_args: Any, **_kwargs: Any) -> list[float]:
    raise RuntimeError("note embedder not configured on app state")


@dataclass(frozen=True)
class RouteContext:
    """Single object route handlers use instead of scattered app.state fields."""

    vault: "Vault"
    processor: "MessageProcessor | None" = None
    settings: "Settings | None" = None
    http_client: "httpx.AsyncClient | None" = None
    classify: Callable[[str], Awaitable[Any]] = _missing_classifier
    embedder: Callable[[list[str]], Awaitable[list[float]]] = _missing_embedder
    module_registry: dict[str, Any] = field(default_factory=dict)
    ai_provider_name: str | None = None
    # Always populated by build_application / initialize_startup via Recall(vault=vault).
    # None only in test fixtures that don't exercise recall-dependent routes.
    # Code that calls ctx.recall.assemble() must guard with _require_recall() below.
    recall: "Recall | None" = None
    # The ProviderRouter instance itself (distinct from ai_provider_name, which is
    # just the configured provider name string). Exposes primary+fallback routing
    # to narrow completion routes (e.g. the pf2e chat-handoff endpoint, D-09
    # prerequisite). Pinned in initialize_startup() from graph.ai_provider.
    ai_provider: "ProviderRouter | None" = None
    # The Active model seam (ADR-0007). It REPLACED ``context_window`` and
    # ``lmstudio_stop_sequences``, which used to sit on this dataclass as
    # scalars resolved once by ``build_provider_router`` and pinned for the
    # process lifetime — the exact staleness the ADR opens with. The request
    # path asks this object which model is loaded right now instead. None only
    # in test fixtures that never resolve a model.
    active_model: "ActiveModel | None" = None
    vault_jobs: "VaultJobs | None" = None
    judge: "JudgePort | None" = None
    channel_registry: "ChannelBindingRegistry | None" = None
    personality_engine: "PersonalityEngine | None" = None
    channel_gateway: "ChannelGateway | None" = None

    def __post_init__(self) -> None:
        if self.vault_jobs is None:
            from app.services.vault_jobs import VaultJobs

            object.__setattr__(
                self,
                "vault_jobs",
                VaultJobs(
                    vault=self.vault,
                    classifier=None if self.classify is _missing_classifier else self.classify,
                    embedder=None if self.embedder is _missing_embedder else self.embedder,
                    settings=self.settings,
                    http_client=self.http_client,
                ),
            )


def get_route_context(request: Request) -> RouteContext:
    """Get route context from request.

    Route handlers require ``app.state.route_ctx`` to be pinned by lifespan
    (or explicitly seeded by tests).
    """
    ctx = getattr(request.app.state, "route_ctx", None)
    if ctx is None:
        raise RuntimeError("route_ctx not configured on app state")
    return ctx
