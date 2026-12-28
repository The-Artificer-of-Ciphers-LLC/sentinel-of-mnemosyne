"""Phase 1 RPG system seam: VaultNamespace, RulesetAdapter, and GameSystemRegistry.

Provides a single source of truth for Vault path construction (replacing
hardcoded ``mnemosyne/pf2e/`` literals across ``modules/pathfinder/app/``)
and a capability-gated ``RulesetAdapter`` seam with two real day-1 adapters:

- ``Pf2eAdapter`` (default): full PF2e capabilities (``rules_rag``,
  ``adjudicator``, ``harvest``, ``foundry_actor``, ``chat_stats``).
- ``GenericNarrativeAdapter`` (``ruleset_id="generic"``): system-agnostic
  campaign and chat statistics (``chat_stats`` only).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal, Mapping, Protocol, runtime_checkable

Capability = Literal[
    "rules_rag",
    "adjudicator",
    "harvest",
    "foundry_actor",
    "chat_stats",
]

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TAKES_DAMAGE_RE = re.compile(r"\btakes\s+(\d+)\s+(?:\w+\s+)?damage\b", re.IGNORECASE)
_HEALED_FOR_RE = re.compile(r"\bis\s+healed\s+for\s+(\d+)\b", re.IGNORECASE)
_AWARD_EXP_RE = re.compile(r"\bhas\s+been\s+awarded\s+(\d+)\s+XP\b", re.IGNORECASE)
_LOOT_TRANSFER_RE = re.compile(r"\bmoves\s+.+?\s+from\s+.+?\s+to\s+the\s+party\s+stash\b", re.IGNORECASE)
_CRIT_DECK_RE = re.compile(r"@(?:Compendium|UUID)\[(?:Compendium\.)?pf2e\.criticaldeck\.", re.IGNORECASE)

_DEGREE_TO_OUTCOME = {
    0: "criticalFailure",
    1: "failure",
    2: "success",
    3: "criticalSuccess",
}


class RulesetError(Exception):
    """Base error for ruleset resolution and capability gating."""


class UnknownRulesetError(RulesetError, ValueError):
    """Raised when a caller requests an unregistered ``ruleset_id``."""

    def __init__(self, ruleset_id: str, available: tuple[str, ...]) -> None:
        self.ruleset_id = ruleset_id
        self.available = available
        super().__init__(
            f"Unknown ruleset {ruleset_id!r}; available: {', '.join(sorted(available))}"
        )


class CapabilityUnsupportedError(RulesetError, RuntimeError):
    """Raised when an active ruleset does not support a requested capability."""

    def __init__(
        self,
        ruleset_id: str,
        capability: Capability,
        supported: frozenset[Capability],
    ) -> None:
        self.ruleset_id = ruleset_id
        self.capability = capability
        self.supported = supported
        super().__init__(
            f"Ruleset {ruleset_id!r} does not support capability {capability!r} "
            f"(supported: {', '.join(sorted(supported))})"
        )


class InvalidVaultPathError(ValueError):
    """Raised when a VaultNamespace root or path segment is invalid or unsafe."""


@dataclass(frozen=True, slots=True)
class ChatFact:
    """Typed fact extracted from one raw Foundry ChatMessage before Markdown flattening."""

    kind: str
    message_key: str
    timestamp_ms: int
    actor_id: str | None
    actor_alias: str
    value: int | float | str | None = None
    tags: tuple[str, ...] = ()
    meta: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VaultNamespace:
    """Single source of truth for RPG Vault paths."""

    root: str = "mnemosyne/pf2e"
    ruleset_id: str = "pf2e"
    campaign_id: str | None = None

    def __post_init__(self) -> None:
        cleaned = self.root.strip().strip("/")
        if not cleaned or "\x00" in cleaned or ".." in PurePosixPath(cleaned).parts:
            raise InvalidVaultPathError(f"Invalid VaultNamespace root: {self.root!r}")
        object.__setattr__(self, "root", cleaned)

    @classmethod
    def pf2e_legacy(cls) -> VaultNamespace:
        """Exact backward-compatible namespace for existing ``mnemosyne/pf2e/`` vaults."""
        return cls(root="mnemosyne/pf2e", ruleset_id="pf2e", campaign_id=None)

    def path(self, *segments: str, is_dir: bool = False) -> str:
        """Join validated segments onto ``root``, rejecting traversal or null bytes."""
        parts: list[str] = [self.root]
        for seg in segments:
            cleaned = seg.strip().strip("/")
            if not cleaned or "\x00" in cleaned or ".." in PurePosixPath(cleaned).parts:
                raise InvalidVaultPathError(f"Invalid Vault path segment: {seg!r}")
            parts.append(cleaned)
        joined = "/".join(parts)
        return f"{joined}/" if is_dir else joined

    # Canonical RPG Vault slots
    def npcs_dir(self) -> str:
        return f"{self.root}/npcs/"

    def npc_note(self, slug: str) -> str:
        return self.path("npcs", f"{slug}.md")

    def npc_dialogue_note(self, slug: str) -> str:
        return self.path("npcs", slug, "dialogue.md")

    def npc_orphan_dialogue_note(self, slug: str) -> str:
        return self.path("npcs", "_orphan-dialogue", f"{slug}.md")

    def npc_attribution_queue(self) -> str:
        return self.path("npcs", "_attribution_review_queue.md")

    def tokens_dir(self) -> str:
        return f"{self.root}/tokens"

    def token_image(self, slug: str) -> str:
        return self.path("tokens", f"{slug}.png")

    def locations_dir(self) -> str:
        return f"{self.root}/locations/"

    def location_note(self, slug: str) -> str:
        return self.path("locations", f"{slug}.md")

    def sessions_dir(self) -> str:
        return f"{self.root}/sessions/"

    def session_note(self, date_or_slug: str) -> str:
        return self.path("sessions", f"{date_or_slug}.md")

    def foundry_chat_dir(self) -> str:
        return f"{self.root}/sessions/foundry-chat/"

    def foundry_chat_note(self, date_str: str, ts_str: str) -> str:
        return self.path("sessions", "foundry-chat", date_str, f"chat-import-{ts_str}.md")

    def players_dir(self) -> str:
        return f"{self.root}/players/"

    def player_dir(self, slug: str) -> str:
        return f"{self.path('players', slug)}/"

    def player_note(self, slug: str, filename: str) -> str:
        return self.path("players", slug, filename)

    def player_alias_map(self) -> str:
        return self.path("players", "_aliases.json")

    def rulings_dir(self, topic: str | None = None) -> str:
        if topic:
            return self.path("rulings", topic, is_dir=True)
        return f"{self.root}/rulings/"

    def ruling_note(self, topic: str, key: str) -> str:
        return self.path("rulings", topic, f"{key}.md")

    def harvest_dir(self) -> str:
        return f"{self.root}/harvest/"

    def harvest_note(self, slug: str) -> str:
        return self.path("harvest", f"{slug}.md")

    def lore_note(self, slug: str) -> str:
        return self.path("lore", f"{slug}.md")

    def homebrew_note(self, slug: str) -> str:
        return self.path("homebrew", f"{slug}.md")

    def stats_ledger_note(self) -> str:
        return self.path("stats", "campaign-ledger.md")


PF2E_NAMESPACE = VaultNamespace.pf2e_legacy()


@runtime_checkable
class RulesetAdapter(Protocol):
    """Seam between RPG orchestration and ruleset-specific mechanics/paths."""

    ruleset_id: str
    display_name: str
    capabilities: frozenset[Capability]

    def namespace(self, campaign_id: str | None = None) -> VaultNamespace: ...
    def require(self, capability: Capability) -> None: ...
    def extract_system_facts(
        self, record: Mapping[str, Any], *, message_key: str
    ) -> tuple[ChatFact, ...]: ...


def _strip_html(text: str) -> str:
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", text)).strip()


def _parse_roll_dicts(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw_rolls = record.get("rolls")
    if not isinstance(raw_rolls, list):
        return []
    parsed: list[dict[str, Any]] = []
    import json

    for item in raw_rolls:
        if isinstance(item, dict):
            parsed.append(item)
        elif isinstance(item, str) and item.strip().startswith("{"):
            try:
                loaded = json.loads(item)
                if isinstance(loaded, dict):
                    parsed.append(loaded)
            except Exception:
                continue
    return parsed


def _speaker_identity(record: Mapping[str, Any]) -> tuple[str | None, str]:
    speaker = record.get("speaker")
    if isinstance(speaker, Mapping):
        actor_raw = speaker.get("actor")
        actor_id = str(actor_raw).strip() if actor_raw else None
        alias_raw = speaker.get("alias")
        alias = str(alias_raw).strip() if alias_raw else "Unknown"
        return actor_id, alias
    return None, "Unknown"


def _validate_campaign_id(campaign_id: str) -> str:
    cleaned = campaign_id.strip().strip("/")
    if not cleaned or "\x00" in cleaned or ".." in PurePosixPath(cleaned).parts:
        raise InvalidVaultPathError(f"Invalid campaign_id: {campaign_id!r}")
    return cleaned


class Pf2eAdapter:
    """Pathfinder 2e Remaster ruleset adapter (default)."""

    ruleset_id: str = "pf2e"
    display_name: str = "Pathfinder 2e"
    capabilities: frozenset[Capability] = frozenset(
        {"rules_rag", "adjudicator", "harvest", "foundry_actor", "chat_stats"}
    )

    def namespace(self, campaign_id: str | None = None) -> VaultNamespace:
        if not campaign_id or not campaign_id.strip():
            return VaultNamespace.pf2e_legacy()
        cid = _validate_campaign_id(campaign_id)
        return VaultNamespace(
            root=f"mnemosyne/rpg/{cid}",
            ruleset_id=self.ruleset_id,
            campaign_id=cid,
        )

    def require(self, capability: Capability) -> None:
        if capability not in self.capabilities:
            raise CapabilityUnsupportedError(
                self.ruleset_id, capability, self.capabilities
            )

    def extract_system_facts(
        self, record: Mapping[str, Any], *, message_key: str
    ) -> tuple[ChatFact, ...]:
        ts_raw = record.get("timestamp")
        ts = int(ts_raw) if isinstance(ts_raw, (int, float)) else 0
        actor_id, actor_alias = _speaker_identity(record)
        facts: list[ChatFact] = []

        flags = record.get("flags")
        pf2e_flags = flags.get("pf2e") if isinstance(flags, Mapping) else None
        has_monks_tb = isinstance(flags, Mapping) and isinstance(
            flags.get("monks-tokenbar"), Mapping
        )

        rolls = _parse_roll_dicts(record)
        content_raw = str(record.get("content") or "")
        flavor_raw = str(record.get("flavor") or "")
        content_text = _strip_html(content_raw)
        combined_markup = f"{flavor_raw}\n{content_raw}"

        if isinstance(pf2e_flags, Mapping):
            ctx = pf2e_flags.get("context")
            if isinstance(ctx, Mapping):
                ctx_type = str(ctx.get("type") or "").strip()
                options_raw = ctx.get("options")
                options = (
                    [str(o) for o in options_raw if isinstance(o, str)]
                    if isinstance(options_raw, list)
                    else []
                )
                self_type = next(
                    (o.split(":", 2)[2] for o in options if o.startswith("self:type:")),
                    None,
                )
                item_slugs = tuple(
                    dict.fromkeys(
                        o.rsplit(":", 1)[-1]
                        for o in options
                        if o.startswith("item:slug:") or o.startswith("origin:item:slug:")
                    )
                )

                if self_type == "npc":
                    speaker = record.get("speaker")
                    token_id = (
                        str(speaker.get("token")).strip()
                        if isinstance(speaker, Mapping) and speaker.get("token")
                        else None
                    )
                    facts.append(
                        ChatFact(
                            kind="pf2e.npc_combatant",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=token_id or actor_id or actor_alias,
                            tags=(f"self:type:{self_type}",),
                            meta={"token_id": token_id},
                        )
                    )

                for slug in item_slugs:
                    facts.append(
                        ChatFact(
                            kind="pf2e.item_use",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=slug,
                            tags=(f"item:slug:{slug}",),
                        )
                    )

                outcome = ctx.get("outcome")
                if not outcome and rolls:
                    deg = (rolls[0].get("options") or {}).get("degreeOfSuccess")
                    if isinstance(deg, int) and deg in _DEGREE_TO_OUTCOME:
                        outcome = _DEGREE_TO_OUTCOME[deg]
                if isinstance(outcome, str) and outcome:
                    facts.append(
                        ChatFact(
                            kind="pf2e.outcome",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=outcome,
                            tags=tuple(
                                t for t in (ctx_type, f"outcome:{outcome}") if t
                            ),
                            meta={
                                "check_type": ctx_type,
                                "flavor": _strip_html(flavor_raw)[:140],
                            },
                        )
                    )

                if ctx_type == "damage-roll" and rolls:
                    total = rolls[0].get("total")
                    if isinstance(total, (int, float)):
                        facts.append(
                            ChatFact(
                                kind="pf2e.damage_rolled",
                                message_key=message_key,
                                timestamp_ms=ts,
                                actor_id=actor_id,
                                actor_alias=actor_alias,
                                value=int(round(total)),
                                tags=tuple(f"item:slug:{s}" for s in item_slugs),
                                meta={"flavor": _strip_html(flavor_raw)[:140]},
                            )
                        )

                if "self:condition:dying" in options:
                    facts.append(
                        ChatFact(
                            kind="pf2e.dying",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=1,
                            tags=("self:condition:dying",),
                        )
                    )
                if "self:condition:unconscious" in options:
                    facts.append(
                        ChatFact(
                            kind="pf2e.unconscious",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=1,
                            tags=("self:condition:unconscious",),
                        )
                    )
                if "check:statistic:dying-recovery" in options:
                    facts.append(
                        ChatFact(
                            kind="pf2e.dying_recovery",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=1,
                            tags=("check:statistic:dying-recovery",),
                        )
                    )

            applied = pf2e_flags.get("appliedDamage")
            if isinstance(applied, Mapping):
                if not applied.get("isReverted"):
                    updates = applied.get("updates") or []
                    amount = 0
                    if isinstance(updates, list):
                        for upd in updates:
                            if not isinstance(upd, Mapping):
                                continue
                            path = str(upd.get("path") or "")
                            val = upd.get("value")
                            if "hp.value" in path and isinstance(val, (int, float)):
                                amount += abs(int(round(val)))
                    if amount > 0:
                        is_healing = bool(applied.get("isHealing"))
                        facts.append(
                            ChatFact(
                                kind="pf2e.healing_applied"
                                if is_healing
                                else "pf2e.damage_applied",
                                message_key=message_key,
                                timestamp_ms=ts,
                                actor_id=actor_id,
                                actor_alias=actor_alias,
                                value=amount,
                            )
                        )
            else:
                # Pre-v6 PF2e fallback where appliedDamage wasn't persisted in flags
                dmg_m = _TAKES_DAMAGE_RE.search(content_text)
                if dmg_m:
                    facts.append(
                        ChatFact(
                            kind="pf2e.damage_applied",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=int(dmg_m.group(1)),
                            tags=("legacy_text",),
                        )
                    )
                heal_m = _HEALED_FOR_RE.search(content_text)
                if heal_m:
                    facts.append(
                        ChatFact(
                            kind="pf2e.healing_applied",
                            message_key=message_key,
                            timestamp_ms=ts,
                            actor_id=actor_id,
                            actor_alias=actor_alias,
                            value=int(heal_m.group(1)),
                            tags=("legacy_text",),
                        )
                    )

        # Native PF2e / PF2E Award Exp (per-PC XP; skip if monks-tokenbar handles it)
        if not has_monks_tb:
            xp_m = _AWARD_EXP_RE.search(content_text)
            if xp_m:
                facts.append(
                    ChatFact(
                        kind="pf2e.xp_award",
                        message_key=message_key,
                        timestamp_ms=ts,
                        actor_id=None,
                        actor_alias=actor_alias,
                        value=int(xp_m.group(1)),
                        tags=("mode:per_pc",),
                        meta={"text": content_text[:160]},
                    )
                )

        if _CRIT_DECK_RE.search(combined_markup):
            facts.append(
                ChatFact(
                    kind="pf2e.crit_deck",
                    message_key=message_key,
                    timestamp_ms=ts,
                    actor_id=actor_id,
                    actor_alias=actor_alias,
                    value=1,
                    meta={"text": _strip_html(combined_markup)[:160]},
                )
            )

        if _LOOT_TRANSFER_RE.search(content_text):
            facts.append(
                ChatFact(
                    kind="pf2e.loot_transfer",
                    message_key=message_key,
                    timestamp_ms=ts,
                    actor_id=actor_id,
                    actor_alias=actor_alias,
                    value=1,
                )
            )

        return tuple(facts)


class GenericNarrativeAdapter:
    """System-agnostic narrative adapter (Tier 3) for non-PF2e / homebrew RPGs."""

    ruleset_id: str = "generic"
    display_name: str = "Generic RPG (Narrative)"
    capabilities: frozenset[Capability] = frozenset({"chat_stats"})

    def namespace(self, campaign_id: str | None = None) -> VaultNamespace:
        if not campaign_id or not campaign_id.strip():
            return VaultNamespace(
                root="mnemosyne/rpg/generic",
                ruleset_id=self.ruleset_id,
                campaign_id=None,
            )
        cid = _validate_campaign_id(campaign_id)
        return VaultNamespace(
            root=f"mnemosyne/rpg/{cid}",
            ruleset_id=self.ruleset_id,
            campaign_id=cid,
        )

    def require(self, capability: Capability) -> None:
        if capability not in self.capabilities:
            raise CapabilityUnsupportedError(
                self.ruleset_id, capability, self.capabilities
            )

    def extract_system_facts(
        self, record: Mapping[str, Any], *, message_key: str
    ) -> tuple[ChatFact, ...]:
        return ()


class GameSystemRegistry:
    """Registry mapping ``ruleset_id`` to a concrete ``RulesetAdapter``."""

    def __init__(self, *, default_ruleset: str = "pf2e") -> None:
        self._default_ruleset = default_ruleset
        self._adapters: dict[str, RulesetAdapter] = {}

    def register(self, adapter: RulesetAdapter) -> None:
        key = adapter.ruleset_id.strip().lower()
        if not key:
            raise ValueError("RulesetAdapter.ruleset_id must be non-empty")
        self._adapters[key] = adapter

    def resolve(self, ruleset_id: str | None = None) -> RulesetAdapter:
        key = (ruleset_id or "").strip().lower() or self._default_ruleset
        adapter = self._adapters.get(key)
        if adapter is None:
            raise UnknownRulesetError(key, self.available())
        return adapter

    def available(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters.keys()))


def default_registry() -> GameSystemRegistry:
    """Return a GameSystemRegistry pre-populated with PF2e and Generic adapters."""
    registry = GameSystemRegistry(default_ruleset="pf2e")
    registry.register(Pf2eAdapter())
    registry.register(GenericNarrativeAdapter())
    return registry
