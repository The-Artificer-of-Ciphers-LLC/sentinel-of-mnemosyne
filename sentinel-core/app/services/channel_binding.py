"""Channel binding registry, space scopes, and persistence stores.

Provides the core isolation primitives for channel-scoped personalities and
private 2nd-brain separation:

- ``ChannelAddress``: transport-neutral channel/thread address.
- ``PersonalityDimensions``: the 4 Ars Contexta personality dimensions.
- ``PersonaSpec``: resolved persona specification.
- ``SpaceScope``: immutable memory/vault access policy per domain.
- ``ChannelBinding``: bound channel configuration.
- ``ChannelBindingStore`` / ``JsonFileBindingStore`` / ``InMemoryBindingStore``.
- ``ChannelBindingRegistry``: fail-closed resolution and admin-gated mutation.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.errors import DomainError

VALID_DOMAINS: frozenset[str] = frozenset(
    {"second_brain", "pathfinder", "music", "general"}
)


class OwnerPrivilegeError(DomainError):
    """Raised when a non-owner/non-admin attempts an owner-only action."""


class ChannelAccessDeniedError(DomainError):
    """Raised when an actor is denied access to a bound channel."""


class MethodologyConflictError(DomainError):
    """Raised when custom persona prose attempts to disable domain methodology."""


class InvalidDomainError(DomainError):
    """Raised when an unknown domain_id is referenced."""


@dataclass(frozen=True)
class ChannelAddress:
    """Transport-neutral channel address."""

    source: str
    channel_id: str
    workspace_id: str | None = None
    thread_id: str | None = None

    def key(self) -> tuple[str, str, str | None]:
        return (self.source, self.channel_id, self.thread_id)


@dataclass(frozen=True)
class PersonalityDimensions:
    """Machine-readable 4-dimension Ars Contexta personality configuration."""

    warmth: str = "medium"
    opinionatedness: str = "balanced"
    formality: str = "conversational"
    emotional_awareness: str = "medium"


@dataclass(frozen=True)
class PersonaSpec:
    """Resolved persona specification for a domain."""

    persona_id: str
    domain_id: str
    display_name: str
    avatar_url: str | None = None
    dimensions: PersonalityDimensions = field(default_factory=PersonalityDimensions)
    custom_prose: str | None = None


@dataclass(frozen=True)
class SpaceScope:
    """Memory and vault isolation policy for a resolved domain."""

    domain_id: str
    allow_owner_vault: bool
    read_namespaces: tuple[str, ...]
    enable_chat_note_intake: bool
    enable_session_summary: bool

    @classmethod
    def owner_private(cls) -> SpaceScope:
        return cls(
            domain_id="second_brain",
            allow_owner_vault=True,
            read_namespaces=(),
            enable_chat_note_intake=True,
            enable_session_summary=True,
        )

    @classmethod
    def pathfinder(cls) -> SpaceScope:
        return cls(
            domain_id="pathfinder",
            allow_owner_vault=False,
            read_namespaces=("mnemosyne/pf2e/",),
            enable_chat_note_intake=False,
            enable_session_summary=False,
        )

    @classmethod
    def music(cls) -> SpaceScope:
        return cls(
            domain_id="music",
            allow_owner_vault=False,
            read_namespaces=("music/",),
            enable_chat_note_intake=False,
            enable_session_summary=False,
        )

    @classmethod
    def general(cls) -> SpaceScope:
        return cls(
            domain_id="general",
            allow_owner_vault=False,
            read_namespaces=(),
            enable_chat_note_intake=False,
            enable_session_summary=False,
        )

    @classmethod
    def for_domain(cls, domain_id: str) -> SpaceScope:
        factories = {
            "second_brain": cls.owner_private,
            "pathfinder": cls.pathfinder,
            "music": cls.music,
            "general": cls.general,
        }
        factory = factories.get(domain_id)
        if factory is None:
            raise InvalidDomainError(f"Unknown domain_id: {domain_id!r}")
        return factory()


@dataclass(frozen=True)
class ChannelBinding:
    """Binding between a channel address and a domain + persona."""

    address: ChannelAddress
    domain_id: str
    persona_id: str
    display_name: str
    avatar_url: str | None = None
    access_mode: str = "channel_members"
    dimensions: PersonalityDimensions = field(default_factory=PersonalityDimensions)
    custom_prose: str | None = None
    is_bound: bool = True
    owner_only: bool = False


@runtime_checkable
class ChannelBindingStore(Protocol):
    """Persistence port for channel bindings."""

    def load_all(self) -> list[ChannelBinding]: ...

    def save_binding(self, binding: ChannelBinding) -> None: ...

    def delete_binding(self, address: ChannelAddress) -> bool: ...


def _binding_to_dict(binding: ChannelBinding) -> dict:
    return {
        "address": asdict(binding.address),
        "domain_id": binding.domain_id,
        "persona_id": binding.persona_id,
        "display_name": binding.display_name,
        "avatar_url": binding.avatar_url,
        "access_mode": binding.access_mode,
        "dimensions": asdict(binding.dimensions),
        "custom_prose": binding.custom_prose,
        "is_bound": binding.is_bound,
        "owner_only": binding.owner_only,
    }


def _binding_from_dict(raw: dict) -> ChannelBinding:
    addr_raw = raw["address"]
    dim_raw = raw.get("dimensions") or {}
    return ChannelBinding(
        address=ChannelAddress(
            source=addr_raw["source"],
            channel_id=addr_raw["channel_id"],
            workspace_id=addr_raw.get("workspace_id"),
            thread_id=addr_raw.get("thread_id"),
        ),
        domain_id=raw["domain_id"],
        persona_id=raw["persona_id"],
        display_name=raw["display_name"],
        avatar_url=raw.get("avatar_url"),
        access_mode=raw.get("access_mode", "channel_members"),
        dimensions=PersonalityDimensions(
            warmth=dim_raw.get("warmth", "medium"),
            opinionatedness=dim_raw.get("opinionatedness", "balanced"),
            formality=dim_raw.get("formality", "conversational"),
            emotional_awareness=dim_raw.get("emotional_awareness", "medium"),
        ),
        custom_prose=raw.get("custom_prose"),
        is_bound=raw.get("is_bound", True),
        owner_only=raw.get("owner_only", False),
    )


class InMemoryBindingStore:
    """In-memory ``ChannelBindingStore`` for tests and ephemeral runs."""

    def __init__(self, initial: list[ChannelBinding] | None = None) -> None:
        self._bindings: dict[tuple[str, str, str | None], ChannelBinding] = {}
        if initial:
            for b in initial:
                self._bindings[b.address.key()] = b

    def load_all(self) -> list[ChannelBinding]:
        return list(self._bindings.values())

    def save_binding(self, binding: ChannelBinding) -> None:
        self._bindings[binding.address.key()] = binding

    def delete_binding(self, address: ChannelAddress) -> bool:
        return self._bindings.pop(address.key(), None) is not None


class JsonFileBindingStore:
    """Atomic JSON-file-backed ``ChannelBindingStore``."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load_all(self) -> list[ChannelBinding]:
        if not self._path.exists():
            return []
        raw_text = self._path.read_text(encoding="utf-8")
        if not raw_text.strip():
            return []
        data = json.loads(raw_text)
        items = data.get("bindings", []) if isinstance(data, dict) else data
        return [_binding_from_dict(item) for item in items]

    def _write_all(self, bindings: list[ChannelBinding]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {"bindings": [_binding_to_dict(b) for b in bindings]},
            indent=2,
        )
        fd, tmp_path = tempfile.mkstemp(
            dir=str(self._path.parent),
            prefix=".channel_bindings_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp_path, self._path)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    def save_binding(self, binding: ChannelBinding) -> None:
        existing = {b.address.key(): b for b in self.load_all()}
        existing[binding.address.key()] = binding
        self._write_all(list(existing.values()))

    def delete_binding(self, address: ChannelAddress) -> bool:
        existing = {b.address.key(): b for b in self.load_all()}
        removed = existing.pop(address.key(), None)
        if removed is None:
            return False
        self._write_all(list(existing.values()))
        return True


class ChannelBindingRegistry:
    """Resolves and manages channel-to-domain bindings with fail-closed defaults."""

    def __init__(self, store: ChannelBindingStore | None = None) -> None:
        self._store: ChannelBindingStore = store or InMemoryBindingStore()
        self._bindings: dict[tuple[str, str, str | None], ChannelBinding] = {
            b.address.key(): b for b in self._store.load_all()
        }

    def resolve(
        self,
        address: ChannelAddress,
        *,
        actor_id: str,
        is_owner: bool,
    ) -> ChannelBinding:
        """Resolve a channel address to a binding or safe-by-default fallback."""
        del actor_id  # Reserved for per-user allowlist extensions.
        if address.thread_id is not None:
            exact = self._bindings.get((address.source, address.channel_id, address.thread_id))
            if exact is not None:
                return exact

        channel_level = self._bindings.get((address.source, address.channel_id, None))
        if channel_level is not None:
            return channel_level

        if address.workspace_id is None and is_owner:
            return ChannelBinding(
                address=address,
                domain_id="second_brain",
                persona_id="sentinel-default",
                display_name="Sentinel",
                access_mode="owner_only",
                is_bound=False,
                owner_only=True,
            )

        return ChannelBinding(
            address=address,
            domain_id="general",
            persona_id="general-assistant",
            display_name="Assistant",
            access_mode="channel_members",
            is_bound=False,
            owner_only=False,
        )

    def bind(self, binding: ChannelBinding, *, is_admin: bool) -> ChannelBinding:
        """Bind a channel to a domain and persona. Requires admin privilege."""
        if not is_admin:
            raise OwnerPrivilegeError("Admin/owner privileges required to bind channels.")
        if binding.domain_id not in VALID_DOMAINS:
            raise InvalidDomainError(f"Unknown domain_id: {binding.domain_id!r}")

        is_second_brain = binding.domain_id == "second_brain"
        normalized = ChannelBinding(
            address=binding.address,
            domain_id=binding.domain_id,
            persona_id=binding.persona_id,
            display_name=binding.display_name,
            avatar_url=binding.avatar_url,
            access_mode="owner_only" if is_second_brain else binding.access_mode,
            dimensions=binding.dimensions,
            custom_prose=binding.custom_prose,
            is_bound=True,
            owner_only=True if is_second_brain else binding.owner_only,
        )
        self._store.save_binding(normalized)
        self._bindings[normalized.address.key()] = normalized
        return normalized

    def unbind(self, address: ChannelAddress, *, is_admin: bool) -> bool:
        """Remove a channel binding. Requires admin privilege."""
        if not is_admin:
            raise OwnerPrivilegeError("Admin/owner privileges required to unbind channels.")
        removed = self._store.delete_binding(address)
        self._bindings.pop(address.key(), None)
        return removed

    def list_bindings(
        self,
        workspace_id: str | None = None,
        domain_id: str | None = None,
    ) -> list[ChannelBinding]:
        """List stored bindings, optionally filtered by workspace_id and/or domain_id."""
        results: list[ChannelBinding] = []
        for binding in self._bindings.values():
            if workspace_id is not None and binding.address.workspace_id != workspace_id:
                continue
            if domain_id is not None and binding.domain_id != domain_id:
                continue
            results.append(binding)
        return results
