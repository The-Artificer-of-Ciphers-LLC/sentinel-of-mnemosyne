# Changelog

All notable changes to **Pathfinder 2e Module** (`modules/pathfinder`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `pathfinder-v<version>`.

## [Unreleased]

## [1.4.1] - 2026-12-28

### Fixed
- Fixed `SentinelCoreCompletionAdapter.complete` in `app/foundry_stats.py` to extract `content` from the `dict` returned by `SentinelCoreClient.complete()`, restoring Bard's Tally narrative synthesis (#175).

## [1.4.0] - 2026-12-28

### Added & Fixed
- Added Phase 1 multi-ruleset RPG seam (`app/rpg_system.py`: `VaultNamespace`, `RulesetAdapter`, `Pf2eAdapter`, `GenericNarrativeAdapter`, `GameSystemRegistry`) and migrated hardcoded `mnemosyne/pf2e/` runtime literals onto `PF2E_NAMESPACE` (#171).
- Fixed Foundry v12+ `type: "base"` / `style` + `rolls[]` classification and empty-content record retention in `foundry_chat_import.py` (#171).
- Added 3-layer `CampaignStats` ledger (`app/foundry_stats.py`) with WR-07 Bard's Tally narrative synthesis, `load_foundry_inbox_records(..., include_imported=True)` for rebuilding `*_imported` archives, and `POST /foundry/stats` + `POST /foundry/stats/rebuild` (#171).

## [1.3.5] - 2026-12-27

### Fixed
- Added GET-then-PUT fallback (`_append_row_under_heading`) in `memory_projection_store.py` when Obsidian `patch_heading` returns HTTP 400/404 on newly created `## Foundry Chat History` headings (#162).

## [1.3.4] - 2026-12-27

### Fixed
- Added lazy-init `rules_index` self-healing (`_ensure_rules_index` in `routes/rule.py`) so `POST /rule/query` recovers automatically if startup `/embeddings` returned a transient `503`.
- Retuned all `build_pf2e_criteria()` checks in `rule_adjudicator.py` to native `violation_is_yes` polarity.

## [1.3.3] - 2026-12-27

### Fixed
- Use `settings.sentinel_api_key` in `_register_with_retry`, `_heartbeat_loop`, and `routes/foundry.py` so Docker `/run/secrets/sentinel_api_key` authenticates against Sentinel Core without `401 Unauthorized`.

## [1.3.2] - 2026-12-27

### Fixed
- Added `/run/secrets/` Docker secret loading for `sentinel_api_key` and `obsidian_api_key` in `app/config.py` and mounted `obsidian_api_key` in `compose.yml`.

## [1.3.1] - 2026-12-27

### Changed
- Installed packaged `sentinel-shared` (`0.2.1`) wheel into `sentinel-pathfinder`, and included `pathfinder` in unified release `sentinel-v0.58.0`.

## [1.3.0] - 2026-12-27

### Added
- Multi-rule BYOC Decision Matrix (`app/rule_adjudicator.py`) with zero-LLM `plan_rule_query()`, cross-topic `retrieve_multi_facet()`, dynamic AoN trait criteria (`Flourish`, `Press`, `Open`, `Concentrate`, `Incapacitation`), bounded 1-pass auto-revision, `RULE_VERIFICATION_MODE`, and additive `RuleRulingOut.verification` (ADR-0010).

### Changed
- Propagated `purpose` and recorded Core's active embedding `model` returned by `POST /embeddings` instead of static `RULES_EMBEDDING_MODEL`.
- Upgraded `rapidfuzz` to `4.0.1` and updated `uvicorn[standard]` + minor/patch dependencies.

## [1.2.0] - 2026-12-13

### Added
- **Foundry Timeline Query (P2):** `app/foundry_search.py` and `POST /foundry/search`, `POST /foundry/summarize` over `mnemosyne/pf2e/sessions/foundry-chat/` with query, date-range, and limit filtering.
- **NPC Attribution Hardening (P3):** `app/npc_attribution.py` with speaker-to-NPC confidence scoring, alias collision detection, and explicit unresolved/ambiguous review queue capture.

## [1.1.3] - 2026-12-08

### Changed
- Removed duplicated model-resolution surface and migrated LLM calls to `core_client.complete()` / `SentinelCoreClient.embed()` (ADR-0007).
- Retired `exo` backend defaults in favor of LM Studio and `ObsidianClient` shared composition.

### Fixed
- Added path containment guards in `pf_archive_import_plan.py`, `foundry_chat_import.py`, and `foundry_import_state_ledger.py` resolving all 9 CodeQL `py/path-injection` alerts.

## [1.1.2] - 2026-06-15

### Changed
- Aligned Pathfinder module release with `v0.51.1`.

## [1.1.1] - 2026-05-30

### Fixed
- Bug fixes and stability improvements following `1.1.0`.

## [1.1.0] - 2026-05-08

### Added
- Initial tagged Pathfinder 2e module and Foundry VTT `sentinel-connector` companion release.
