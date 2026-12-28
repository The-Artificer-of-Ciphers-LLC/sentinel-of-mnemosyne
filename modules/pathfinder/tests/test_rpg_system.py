"""Tests for Phase 1 RPG system seam: VaultNamespace, RulesetAdapter, GameSystemRegistry."""
from __future__ import annotations

import pytest

from app.rpg_system import (
    PF2E_NAMESPACE,
    CapabilityUnsupportedError,
    GenericNarrativeAdapter,
    InvalidVaultPathError,
    Pf2eAdapter,
    UnknownRulesetError,
    VaultNamespace,
    default_registry,
)


def test_vault_namespace_pf2e_legacy_parity():
    ns = VaultNamespace.pf2e_legacy()
    assert ns == PF2E_NAMESPACE
    assert ns.npcs_dir() == "mnemosyne/pf2e/npcs/"
    assert ns.npc_note("valeros") == "mnemosyne/pf2e/npcs/valeros.md"
    assert ns.npc_dialogue_note("valeros") == "mnemosyne/pf2e/npcs/valeros/dialogue.md"
    assert ns.npc_orphan_dialogue_note("tavern") == "mnemosyne/pf2e/npcs/_orphan-dialogue/tavern.md"
    assert ns.npc_attribution_queue() == "mnemosyne/pf2e/npcs/_attribution_review_queue.md"
    assert ns.tokens_dir() == "mnemosyne/pf2e/tokens"
    assert ns.token_image("valeros") == "mnemosyne/pf2e/tokens/valeros.png"
    assert ns.location_note("otari") == "mnemosyne/pf2e/locations/otari.md"
    assert ns.sessions_dir() == "mnemosyne/pf2e/sessions/"
    assert ns.session_note("2026-05-01") == "mnemosyne/pf2e/sessions/2026-05-01.md"
    assert ns.foundry_chat_dir() == "mnemosyne/pf2e/sessions/foundry-chat/"
    assert (
        ns.foundry_chat_note("2026-05-01", "20-00-00")
        == "mnemosyne/pf2e/sessions/foundry-chat/2026-05-01/chat-import-20-00-00.md"
    )
    assert ns.players_dir() == "mnemosyne/pf2e/players/"
    assert ns.player_alias_map() == "mnemosyne/pf2e/players/_aliases.json"
    assert ns.rulings_dir("off-guard") == "mnemosyne/pf2e/rulings/off-guard/"
    assert ns.harvest_dir() == "mnemosyne/pf2e/harvest/"
    assert ns.stats_ledger_note() == "mnemosyne/pf2e/stats/campaign-ledger.md"


def test_vault_namespace_rejects_traversal_and_null_bytes():
    with pytest.raises(InvalidVaultPathError):
        VaultNamespace(root="../escape")
    with pytest.raises(InvalidVaultPathError):
        VaultNamespace(root="")
    with pytest.raises(InvalidVaultPathError):
        PF2E_NAMESPACE.path("npcs", "../secret.md")
    with pytest.raises(InvalidVaultPathError):
        PF2E_NAMESPACE.path("npcs", "bad\x00.md")


def test_registry_resolves_pf2e_and_generic_adapters():
    reg = default_registry()
    assert reg.available() == ("generic", "pf2e")

    pf2e = reg.resolve(None)
    assert isinstance(pf2e, Pf2eAdapter)
    assert pf2e.namespace().root == "mnemosyne/pf2e"
    assert pf2e.namespace("sample-campaign").root == "mnemosyne/rpg/sample-campaign"
    pf2e.require("harvest")
    pf2e.require("rules_rag")

    generic = reg.resolve("generic")
    assert isinstance(generic, GenericNarrativeAdapter)
    assert generic.namespace().root == "mnemosyne/rpg/generic"
    assert generic.namespace("homebrew-1").root == "mnemosyne/rpg/homebrew-1"
    generic.require("chat_stats")
    with pytest.raises(CapabilityUnsupportedError):
        generic.require("harvest")
    with pytest.raises(CapabilityUnsupportedError):
        generic.require("rules_rag")

    with pytest.raises(UnknownRulesetError):
        reg.resolve("nonexistent-system")
