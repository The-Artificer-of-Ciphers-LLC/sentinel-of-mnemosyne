# Milestones

## v0.6.0 Music Lesson Tracker (In Progress)

**Phase 48 complete (2026-08-01):**

- Consolidated duplicated per-module `ObsidianClient` into `shared/sentinel_shared/obsidian.py` (`ObsidianClientCore`, `ObsidianHeadingMixin`, `ObsidianBinaryMixin`) and vendored `sentinel_shared.graph_check` for zero-Core-import module self-checks (`XMOD-01`, `MUS-05`).
- Cut over `modules/pathfinder/app/obsidian.py` to a 16-line pure composition subclass of `sentinel_shared` with zero behavioral regressions (405/405 pf2e tests).
- Shipped standalone `music-module` Docker service (`modules/music/`, `profiles: [music]`, `0.1.0`) registering with Core via `POST /modules/register` with retry + heartbeat (`MUS-01`), core-only `ObsidianClient` (`MUS-02`), zero-orphan `music/` hub-mesh seed (`seed_music_hub`), and generated sweeper protection (`gen_sweep_protection_env.py` + Core drift guard).
- Verified via `48-VERIFICATION.md` (4/4 ROADMAP success criteria PASS; 606/12 core, 405 pf2e, 49 shared, 10 music tests + live-Docker smoke).

## v0.5 The Dungeon — Archived Phases Note

- **Phases 30 (NPC Outputs), 34 (Session Notes), and 36 (Foundry NPC Pull Import):** Shipped and verified at the plan and source layer (`modules/pathfinder/`, `interfaces/discord/`); archived in the v0.5 milestone record alongside Phases 28–35 and Phases 37–38 (`pathfinder-v1.1.0..1.1.2`).

## v0.4.1 Restore the Second-Brain Core (Shipped: 2026-07-07)

> **Version note (relabeled 2026-07-07):** originally tagged v0.6.0, but this milestone was a regression fix / hardening pass on the v0.4.0 refactor, not a feature milestone. Relabeled v0.4.1 to free v0.6.0 for the Music Lesson Tracker module.

**Phases completed:** 4 phases, 25 plans, 48 tasks

**Key accomplishments:**

- PARA taxonomy reroute (learning/reference -> inbox/, journal/accomplishment -> ops/) landed atomically with its two hazard fixes (hardcoded journal literals, is_in_topic_dir family collapse) and the matching recall carrier-allowlist removal, closing VAULT-02 + VAULT-03 as one trap-and-fix unit.
- inbox/ dropped from the sweeper's skip-prefix denylist so staged captures get embedded (still excluded from warm recall), a path-based guard now protects the merged inbox/_pending-classification.md queue from topic-move relocation, and templates/ joins the protected-namespace set.
- Deleted the stale, inbox/-missing `_WARM_TIER_EXCLUDE_PREFIXES` duplicate from `recall.py` (and its dead re-export in `message_processing.py`), single-sourcing warm-tier exclusion on `RecallConfig.exclude_prefixes`; confirmed the D-06 chat-note redirect retirement (this plan's Task 2) was already fully and correctly landed by plan 44-01.
- Recall now self-heals the four canonical `self/` files (identity, methodology, goals, relationships) into minimal seeded stubs on first read-miss via a REST-only read-then-conditionally-write pattern, guaranteeing non-empty hot-tier self-context on every message.
- Three Wave 0 pytest invariants — one live characterizing test (D-02 no-notes/-write-path) plus two `importorskip` fixtures pinning the wikilink filename-stem resolution rule and the trailing `_schema`-block preservation invariant — landed ahead of any Phase 45 feature module, keeping the 473/12 baseline green with two new visible skips.
- `note_schema.py` — a pure content-parsing module that reads the trailing fenced `_schema` block from the end of a note body, splits it for safe hub-note mutation, and runs zero-LLM structural checks (claim-title, wikilink presence, per-note compliance) backing `:check`.
- links_sidecar_index.py — a structural clone of embedding_sidecar_index.py persisting ops/graph/links-index.json, with D-04a hybrid freshness (path-set diff, not full walk) and graceful degrade under a held sweep lock, wired into a non-fatal composition.py startup rebuild alongside the existing embedding-index rebuild
- `moc_maintenance.py` ships lazy MOC/hub machinery: embedding-first hub lookup reusing the shipped 0.50 cosine floor, an idempotent read-split-mutate-reappend hub writer that never corrupts the trailing `_schema` block, and a JSON-schema-constrained hub-naming fallback with an untrusted-input posture — unit-tested only, no pipeline caller wired yet.
- GET /vault/graph, /vault/stats, /vault/check expose the wikilink-graph and note-compliance machinery over HTTP with no admin gate and no model-readiness probe, closing SC-3/SC-4 on the API side.
- 15 named RED tests across 8 new files (plus the `six_rs/` package stub) pin every PIPE-02..07 observable behavior — including the Pitfall-6 malformed-completion draft-coercion and Pitfall-8 lock-before-inbox-read invariants — as the executable contract Waves 1-4 must turn GREEN.
- Promoted `note_classifier._resolve_model_for_classification`'s LM Studio model-resolution + profile-lookup logic into a new public `app/services/model_resolution.resolve_structured_model()` helper — the single implementation every six_rs stage will import, with note_classifier refactored to a thin delegating wrapper and zero behavior change.
- Extended the shipped `inbox.py` `PendingEntry` with a bounded `retry_count`/`needs_attention` pair (D-02b storage) and cloned `sweep_status_store.py` into `pipeline_status_store.py` (D-03a/D-04) -- flipping the Wave-0 `test_pipeline_status_store.py` RED test to GREEN while leaving the capture path (PIPE-01) and full 550-test baseline untouched.
- 1. [TDD completeness] Added 2 tests for `build_schema_block` not present in the Wave-0 RED scaffold.
- Reflect is the first caller of the Phase-45 `moc_maintenance.attach_to_hub`, doing an embedding-first hub match (reusing `find_hub_candidate` verbatim, no fresh cosine loop) with a `notes/`-prefix filter that structurally excludes `self/` before any scoring happens (T-46-03); Reweave appends a bounded, idempotent dated section ahead of the trailing `_schema` block via a pure append-mechanics write (D-01, zero LLM calls of its own); Rethink triages `ops/observations/` (+ optionally-empty `ops/tensions/`) into one of five dispositions per item via a single schema-constrained completion, coercing any malformed result to `KEEP` without aborting the batch.
- `POST /vault/pipeline/start`
- `:ralph`/`:pipeline`/`:reweave`/`:rethink`/`:refactor` now call the real Wave-3 `/vault/pipeline/start` and `/vault/pipeline/status` endpoints via two new `core_gateway.py` functions and an explicit admin-gated `command_router.py` branch, replacing the five dead fixed-prompt stubs in `bot.py` — the final rewire in the Phase-45-07 "drop dead prompts" lineage (graph/stats/check → sweep → now the full 6 Rs pipeline).
- RollbackLedger (atomic-rollback transaction primitive, T-47-02/T-47-03 mitigation) and scan_for_title_refs (vault-wide, ops/-inclusive backlink scan, Pattern 3 gap-filler) — both turning Plan 01's Wave 0 RED unit tests GREEN.
- `migration_orchestrator.run()`'s shared-lock/dry-run/background-task skeleton plus Track A (`journal/`→`ops/journal/{date}/`, `accomplishments/`→`ops/accomplishments/`) with an inline embedding-sidecar-key patch and rollback-ledger-recorded, backlink-scan-gated relocate — both target RED tests turning GREEN.
- Notes-bound `learning/`/`reference(s)/` content now backfills into born-compliant `notes/{claim-slug}.md` by reusing `pipeline_orchestrator.run(mode="pipeline")` verbatim, gated by a locked rollback-trigger predicate (hard exception OR new `:graph` orphan OR unrepaired ops-bound backlink shortfall) that atomically replays the ledger — while a designed pipeline dead-letter is reported, never rolled back.
- Admin-gated `POST /vault/migrate/start` + `GET /vault/migrate/status` routes in sentinel-core, and a Discord `:migrate [status|dry-run|live]` command wired end-to-end through `core_gateway` — every primitive a verbatim mirror of the existing `:vault-sweep` surface (T-47-01/T-47-02 mitigations).
- Pre-cutover boundary gate proven green on the first run: sentinel-core (592 passed) + discord (286 passed) suites hold with zero shrink, all 9 MEM-0x characterization contracts pass, the 27-command surface (including `:migrate`) still dispatches, and no D-05a compensating shim was reintroduced — Plan 07's live cutover is unblocked.
- The second-brain data cutover is executed against the live vault: all 14 flat-7 items are physically migrated (7 journal entries → `ops/journal/2026-07-06/`, 7 learning/reference sources → 8 born-compliant `notes/{claim}.md` via reused Reduce), zero grandfathered, zero new orphans, no rollback — closing the D-05/D-05a accepted transient. A journal date-subdir scan gap surfaced by the live dry-run was fixed inline, regression-tested, and redeployed before any write.

---
