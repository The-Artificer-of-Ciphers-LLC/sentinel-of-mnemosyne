# Multi-Ruleset RPG Module & Foundry Chat Statistics Architecture

**Status:** Phase 1 Implemented (`rpg_system.py` + `foundry_stats.py`) / Phases 2–5 Planned  
**Vocabulary:** Deep-module terms (`module`, `interface`, `implementation`, `depth`, `seam`, `adapter`, `leverage`, `locality`) follow `codebase-design`; Vault/Sentinel terms follow `CONTEXT.md`.

---

## 1. Executive Summary

This plan evolves Sentinel's Pathfinder 2e module (`modules/pathfinder/`) into a **multi-ruleset RPG module** while delivering **Foundry Chat Statistics & "Bard's Tally" narrative summaries** immediately on top of existing campaign exports.

A coupling audit of `modules/pathfinder/app/` (~12,043 LOC) and `interfaces/discord/pathfinder_*` (~3,428 LOC) showed that **~61% of the backend Python and ~90% of the Discord transport/UI code is already system-agnostic RPG tooling** (session notes, per-player vaults, Foundry chat import/projection/search/attribution, NPC dialogue/relationships/tokens, archive routing), coupled to PF2e primarily by **69 hardcoded `mnemosyne/pf2e/` Vault path literals** across 21 files.

---

## 2. Design-It-Twice Synthesis

We evaluated three candidate **interfaces** for the Phase 1 RPG **seam** and Foundry Chat Stats **module**:

1. **Minimal Interface (`<= 3` entry points per module):**
   - `VaultNamespace.path(...)` + `RulesetAdapter` + `GameSystemRegistry` (`resolve`, `register`)
   - `CampaignStats.{ingest, rebuild, query}` hiding extraction, ledger folding, and Bard's Tally behind one **seam**.
2. **Flexible / Multi-Ruleset Extensibility:**
   - Explicit capability gating (`rules_rag`, `adjudicator`, `harvest`, `foundry_actor`, `chat_stats`), 3-layer chat fact extraction (`UniversalFoundryExtractor` → cross-system Foundry modules → `RulesetAdapter.extract_system_facts`), and future live Foundry event hooks.
3. **Ports & Adapters (`DEEPENING.md`):**
   - Narrow injectable ports (`VaultNotePort`, `CompletionPort`) so `ObsidianClient` and `SentinelCoreClient` are injected at the **seam** and full-pipeline tests run in-memory in milliseconds without monkeypatching internals.

### Selected Hybrid Design

The implemented hybrid combines all three strengths:
- **Small external interface:** `GameSystemRegistry` (`resolve`, `register`, `available`), `VaultNamespace` (validated path builder + canonical slot helpers), and `CampaignStats` (`ingest`, `rebuild`, `query`).
- **Two real adapters on day 1 (no hypothetical seam):** `Pf2eAdapter` (default, full capabilities) and `GenericNarrativeAdapter` (`ruleset_id="generic"`, universal `chat_stats` only, gracefully declining PF2e-only `harvest` and `rules_rag`).
- **Injectable ports (`VaultNotePort`, `CompletionPort`):** `ObsidianClient` satisfies `VaultNotePort` structurally with zero wrapper; `SentinelCoreCompletionAdapter` wraps `SentinelCoreClient.complete()` for Bard's Tally.

---

## 3. 3-Tier Ruleset Strategy (How Rulesets Are Bounded)

Supporting "all 200+ Foundry VTT systems" uniformly is infeasible due to proprietary/paid licenses, explicit anti-AI / restricted-VTT clauses (e.g., Draw Steel, Daggerheart DPCGL, Shadowdark 3PL), and divergent `actor.system.*` `TypeDataModel` schemas. Instead, Sentinel bounds rulesets in three clear tiers:

| Tier | Scope | Licensing & IP Posture | Capabilities |
|---|---|---|---|
| **Tier 1 — Built-in Open-SRD / ORC Packs** | Curated shortlist: `pf2e` (ORC, shipped), `sf2e` (ORC, shares PF2e engine), `dnd5e` (CC-BY-4.0 SRD 5.1/5.2) | Strict open-license gate (ORC / CC-BY only; no anti-AI or proprietary rules text) | Full rules RAG, adjudicator, typed NPC/actor schema, system-aware chat stats |
| **Tier 2 — BYO-Foundry-World** | Any Foundry system legally owned by the GM (`world.json` `system` auto-detected) | Zero shipped IP — ingests only the GM's own `data/{journals,actors,items,messages}` + GM Markdown/PDF house rules | Sessions, NPCs, player recall, universal Foundry chat stats, world-journal RAG |
| **Tier 3 — Generic Narrative Mode** | `ruleset_id="generic"` (theater-of-the-mind, homebrew, non-Foundry) | Open-ended, zero ruleset maintenance | Sessions, NPCs, player recall, recaps, universal Foundry dice/speech stats |

---

## 4. Phased Migration Roadmap

- **Phase 1 (Implemented Now — Zero External Break):**
  - `modules/pathfinder/app/rpg_system.py`: `VaultNamespace`, `RulesetAdapter`, `Pf2eAdapter`, `GenericNarrativeAdapter`, `GameSystemRegistry`, `ChatFact`.
  - Migrate all 69 hardcoded `mnemosyne/pf2e/` literals across 21 files onto `VaultNamespace.pf2e_legacy()`.
  - Fix Foundry v12+ `type: "base"` / `style` + `rolls[]` classification and empty-content record retention in `foundry_chat_import.py`.
  - `modules/pathfinder/app/foundry_stats.py`: 3-layer extractor, idempotent Markdown+JSON `CampaignStatsLedger`, `CampaignStats.{ingest, rebuild, query}`, and WR-07 Bard's Tally.
  - Endpoints `POST /foundry/stats` and `POST /foundry/stats/rebuild`, plus Discord `/pf stats` and `:pf stats`.
- **Phase 2 — Core Channel Binding & Module Aliasing (~2–3 days):**
  - Extend `ChannelBinding` / `SpaceScope` in `sentinel-core` with optional `ruleset_id` and `campaign_id` (`domain_id="rpg"` alongside backward-compatible `domain_id="pathfinder"` alias).
- **Phase 3 — Discord `/rpg` Root + `/pf` Alias (~2–3 days):**
  - Add `/rpg` slash group resolving `ruleset_id` from channel binding; keep `/pf` and `:pf` as PF2e aliases; move stat-table rows and license footers into `RulesetAdapter`.
- **Phase 4 — Multi-System Foundry Connector (~2 days):**
  - Remove the `pf2e`-only system lock in `foundry-client/module.json`, switch on `game.system.id`, and add `updateActor` (`hp <= 0`) / `updateCombatant` (`defeated: true`) / `deleteCombat` hooks for deterministic monster-kill & killing-blow tracking.
- **Phase 5 — Additional Tier-1 Open-SRD Adapters (~3–5 days each):**
  - Add `Sf2eAdapter` (ORC) and `Dnd5eAdapter` (CC-BY-4.0 SRD).

---

## 5. Foundry Chat Stats & "Bard's Tally" Design

### Foundry v12+ Schema Findings
- Modern Foundry (`v12+` / `v14`) stores `type: "base"` on all messages and distinguishes message kind via numeric `style` (`0=OTHER`, `1=OOC`, `2=IC`, `3=EMOTE`) plus `rolls[]`.
- Grouping by `speaker.actor` unifies multi-year character renames into one canonical player entry.
- `flags.pf2e.appliedDamage` includes `isReverted: true` undo records (~8% in real exports) which **must be excluded**; legacy pre-v6 messages use `"takes X damage"` / `"is healed for X"` text fallbacks.
- `flags["monks-tokenbar"]` logs *party pool* XP (per-PC XP lives in `actors[].xp`), whereas native `PF2E Award Exp` text logs *per-PC* XP; both must be normalized cleanly.

### Honest Handling of Kills vs. XP
Raw Foundry chat logs do **not** emit a reliable death/killing-blow event (`appliedDamage` records HP delta without remaining HP or attacker). Until Phase 4 live combat hooks (`updateActor` / `deleteCombat`) or `data/combats/` ingestion are added:
- Chat-only mode reports **exact** XP earned, encounter XP events, and distinct enemy combatants faced (`self:type:npc`), **without fabricating monster kill counts**.

### WR-07 Narrative Synthesis ("Bard's Tally")
An LLM must never count raw chat logs. Instead, `CampaignStats.query(narrative=True)` computes a compact deterministic ledger slice plus up to 8 verbatim highlight snippets wrapped in `<untrusted_chat_highlights>` tags, instructs the Active model (`SentinelCoreClient.complete(task="chat")`) to cite only numbers present in the JSON ledger, and degrades cleanly if the LLM is unavailable.
