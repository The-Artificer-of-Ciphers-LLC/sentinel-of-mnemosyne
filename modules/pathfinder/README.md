# Pathfinder 2e Module (`pf2e-module`)

Pathfinder 2e DM co-pilot and Phase 1 multi-ruleset RPG module (`v1.4.0`) for the Sentinel of Mnemosyne. Provides NPC management, dialogue, monster harvesting, PF2e Remaster rules lookup with BYOC verification, session notes, Foundry VTT event/chat ingest, deterministic campaign statistics (`CampaignStats` + `WR-07` Bard's Tally), and isolated per-player memory — all backed by your Obsidian vault.

> **For Discord users:** see [`docs/reference/discord-commands.md`](../../docs/reference/discord-commands.md). For Foundry VTT setup, see [`docs/tutorial/foundry-first-setup.md`](../../docs/tutorial/foundry-first-setup.md) and [`docs/how-to/import-foundry-world-export.md`](../../docs/how-to/import-foundry-world-export.md). For full route, vault layout, and environment variable tables, see [`docs/reference/api-and-contracts.md`](../../docs/reference/api-and-contracts.md), [`docs/reference/obsidian-vault.md`](../../docs/reference/obsidian-vault.md), and [`docs/reference/configuration.md`](../../docs/reference/configuration.md).

## Documentation (Diátaxis)

- **Tutorial (learning by doing):** [Set up Sentinel Connector for the first time](../../docs/tutorial/foundry-first-setup.md) · [Full Installation Walkthrough](../../docs/tutorial/full-install-walkthrough.md)
- **How-to guides (working to a goal):** [How to import a Foundry / Forge world export](../../docs/how-to/import-foundry-world-export.md) · [How to onboard a Pathfinder player](../../docs/how-to/onboard-a-player.md) · [How to troubleshoot the Foundry module](../../docs/how-to/troubleshoot-foundry.md)
- **Reference (facts while working):** [API and contracts reference](../../docs/reference/api-and-contracts.md) · [Discord Command Reference](../../docs/reference/discord-commands.md) (`/pf` & `:pf` commands) · [Obsidian vault reference](../../docs/reference/obsidian-vault.md) · [Configuration reference](../../docs/reference/configuration.md)
- **Explanation & Architecture:** [Architecture](../../docs/explanation/architecture.md) · [Multi-Ruleset RPG Module & Foundry Chat Statistics](../../docs/plans/RPG-MODULE-AND-CHAT-STATS.md)

## Highlights (`v1.4.0`)

- **Phase 1 RPG seam (`app/rpg_system.py`):** `VaultNamespace`, `RulesetAdapter` (`Pf2eAdapter` + `GenericNarrativeAdapter`), and `GameSystemRegistry` centralize all `mnemosyne/pf2e/` paths (`PF2E_NAMESPACE`) while preparing for multi-ruleset campaigns.
- **Foundry v12+ chat import & `CampaignStats` (`app/foundry_stats.py`):** Classifies Foundry v11 (`type`) and v12+ (`type="base"`, numeric `style`, `rolls[]`) messages, unifies actors via `speaker.actor`, filters reverted `appliedDamage`, normalizes XP awards, and persists `mnemosyne/pf2e/stats/campaign-ledger.md` with `WR-07` Bard's Tally narration (`/pf stats`, `POST /foundry/stats`, `POST /foundry/stats/rebuild`).
- **31 registered routes** (`35` FastAPI endpoints including `/foundry/search`, `/foundry/summarize`, and `/rule/*`) proxied under `/modules/pathfinder/...`.

## Quick Start

```bash
# From repo root (source checkout) — bring up Core + Discord + Pathfinder:
./sentinel.sh --discord --pf2e up -d

# Verify module registration:
curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" \
     http://localhost:8000/modules | jq '.[0].routes | length'
```

## Tests

```bash
# Run pf2e-module test suite:
(cd modules/pathfinder && uv run pytest -q)

# Run Discord /pf & :pf contract-parity suite:
(cd interfaces/discord && uv run pytest tests/test_pathfinder_foundry_commands.py tests/test_pathfinder_contracts_parity.py -q)
```
