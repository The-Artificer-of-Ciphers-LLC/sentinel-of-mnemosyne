# Sentinel of Mnemosyne — Release Audit & Roadmap (2026)

**Audit Date:** 2026-12-08  
**Auditor:** `auditor` (swarm release audit against actual source tree and `.planning/` records)  
**Scope:** Full verification of `v0.1` through `v0.5.x` + `v0.6.0` Phase 48, gap-resolution plan to close `v0.5.x`, and concrete delivery roadmap from `v0.6.0` through `v1.0.0`.

---

## 1. Executive Summary & Current Component Versions

Sentinel of Mnemosyne has progressed far beyond its root `ROADMAP.md` label ("Pre-v0.1"). The platform is an active, multi-container FastAPI + LiteLLM + Obsidian Local REST API system with:
- A hardened **Second-Brain Core** (`sentinel-core`) featuring the `Vault` Protocol seam (ADR-0002), Vault-sourced persona (ADR-0001), `Recall` module with `KeywordRecall` + `SemanticRecall` RRF hybrid search (ADR-0003/0004), typed `SessionSummary` + `RetentionPolicy` (ADR-0005), first-class `exo` + LM Studio + Claude provider routing, `ActiveModel` request-time discovery seam (ADR-0007), PARA taxonomy, `_schema`/wikilink graph analysis, 6 Rs background pipeline, and live flat-7 → PARA migration cutover.
- A production **Discord interface** (`interfaces/discord`) with `/sen` threads, second-brain verbs, admin-gated sweep/migrate commands, and `:pf <noun> <verb>` dispatch; plus a tier-2 **macOS iMessage bridge** (`interfaces/imessage`).
- A feature-rich **Pathfinder 2e module** (`modules/pathfinder`) with NPC CRUD/outputs/PDF/dialogue, monster harvesting, Remaster rules RAG/cache, session notes, Foundry VTT event bridge + `SentinelNpcImporter` + chat memory projection, and isolated per-player memory with multi-step Discord onboarding.
- A **Music Lesson Tracker** scaffold (`modules/music`, Phase 48 complete) backed by the newly extracted `shared/sentinel_shared` package (`ObsidianClientCore` + mixins + `graph_check`).
- A scheduled **Pentest Agent** (`security/pentest-agent`) with `ofelia` cron scheduling and a 41-case jailbreak baseline.

### Version Drift Reconciliation

Documentation across the repository has drifted behind `pyproject.toml` and `.planning/` state:

| Source | Recorded Version / Status | Drift Assessment |
|---|---|---|
| `ROADMAP.md` | "Pre-v0.1 — Architecture and documentation phase" | **Severely stale** (rewritten alongside this audit) |
| `CONTEXT.md` (Validation baseline) | `v0.50.1` (2026-05-11) | **Stale** (core is now `0.54.3`) |
| `docs/PRD-Sentinel-of-Mnemosyne.md` | Core `v0.51.1`, Discord `v0.2.1`, Pathfinder `v1.1.2` | **Stale on Core** |
| `docs/reference/features.md` | Core `v0.52.0`, Discord `v0.2.1`, Pathfinder `v1.1.2` | **Stale on Core** |
| `.planning/STATE.md` | `v0.6.0` Phase 48 complete → Phase 49 ready | **Accurate on phase**, minor checkbox drift in `.planning/ROADMAP.md` (`48-05` complete in `48-VERIFICATION.md`) |
| `sentinel-core/pyproject.toml` | **`0.54.3`** | **Authoritative** |
| `shared/pyproject.toml` | **`0.1.0`** (`sentinel-shared`) | **Authoritative** |
| `interfaces/discord/pyproject.toml` | **`0.2.1`** (`sentinel-discord`) | **Authoritative** |
| `modules/pathfinder/pyproject.toml` | **`1.1.2`** (`pf2e-module`) | **Authoritative** |
| `modules/music/pyproject.toml` | **`0.1.0`** (`music-module`) | **Authoritative** |
| `modules/pathfinder/foundry-client/module.json` | **`1.1.0`** (`sentinel-connector`) | **Authoritative** |

### Pytest Suite Verification Status

> [!NOTE]
> **Workspace Environment Constraint:** This audit ran in an isolated `share` workspace (`swarm-auditor-5294afff`) with no pre-built `.venv` directories and with network access disabled in the sandbox. Running `cd shared && uv run --offline pytest -q` failed because `pygments==2.20.0` (a `pytest` dependency) was not present in the offline `uv` cache. Consequently, **live pytest execution could not be performed inside the share workspace**.
>
> The counts below are the **latest recorded `.planning/` gate baselines** from [`48-VERIFICATION.md`](../../.planning/phases/48-module-scaffold-shared-vault-client/48-VERIFICATION.md) (2026-08-01) and [`v0.6.0-REGRESSION-LEDGER.md`](../../.planning/v0.6.0-REGRESSION-LEDGER.md) (2026-07-07), and should be re-run in the main workspace `.venv`s before tagging any release:

| Component | Recorded Pass / Skip / Fail | Baseline Source & Date |
|---|---|---|
| `sentinel-core` | **606 passed, 12 skipped, 0 failed** | `48-VERIFICATION.md` (2026-08-01) |
| `modules/pathfinder` | **405 passed, 0 failed** | `48-VERIFICATION.md` (2026-08-01) |
| `shared` | **49 passed, 0 failed** | `48-VERIFICATION.md` (2026-08-01) |
| `modules/music` | **10 passed, 0 failed** | `48-VERIFICATION.md` (2026-08-01) |
| `interfaces/discord` | **286 passed, 50 skipped, 0 failed** | `v0.6.0-REGRESSION-LEDGER.md` Phase 47-07 (2026-07-07) |

---

## 2. Verified Feature Audit Matrix (`v0.1` → `v0.5.x` + `v0.6.0` Phase 48)

Statuses:
- **`BUILT & VERIFIED`**: Confirmed present in source code and covered by automated tests / `.planning/` verification.
- **`PARTIAL`**: Core implementation exists, but a specific seam, cutover, migration, or verification artifact is incomplete.
- **`MISSING`**: Planned in PRD, ADR, `.planning/`, or `docs/plans/`, not yet implemented in source.
- **`SUPERSEDED/RETIRED`**: Replaced by a newer architecture decision and removed/retired cleanly.

### 2.1 Core Platform, ADRs & Cross-Cutting Infrastructure

| Item / Phase / ADR | Capability | Status | Code Path Evidence | Test / Verification Evidence |
|---|---|---|---|---|
| **v0.1 (Ph 01)** | Core Loop & Compose `include` | **`BUILT & VERIFIED`** | `docker-compose.yml`, `sentinel-core/app/main.py`, `sentinel-core/app/routes/message.py` | Core suite (606/12 baseline) |
| **v0.1 / v0.4 (Pi)** | Pi harness in-path layer | **`SUPERSEDED/RETIRED`** | Replaced by LiteLLM-direct (`litellm_provider.py`); Pi reserved for v0.7 `--pi` | `PROJECT.md` Out of Scope |
| **v0.2 (Ph 02)** | Obsidian Vault integration & session summaries | **`BUILT & VERIFIED`** | `sentinel-core/app/vault.py`, `sentinel-core/app/services/message_processing.py` | `sentinel-core/tests/` |
| **v0.3 (Ph 03)** | Discord Interface (`/sen`, threads, envelope) | **`BUILT & VERIFIED`** | `interfaces/discord/bot.py`, `command_router.py`, `core_gateway.py` | `interfaces/discord/tests/` (286/50 baseline) |
| **v0.3 (iMessage)** | Tier-2 Apple Messages bridge (Mac-native) | **`BUILT & VERIFIED`** | `interfaces/imessage/bridge.py`, `launch.sh`, `README.md` | `interfaces/imessage/tests/test_bridge.py` |
| **v0.4 (Ph 04–10)** | Multi-provider LiteLLM, retries, timeouts, self-profile | **`BUILT & VERIFIED`** | `sentinel-core/app/clients/litellm_provider.py`, `services/provider_router.py`, `routes/self_profile.py` | Core suite |
| **Ph 05 / Security** | InjectionFilter, OutputScanner, OWASP checklist, Pentest Agent | **`BUILT & VERIFIED`** | `sentinel-core/app/services/injection_filter.py`, `output_scanner.py`, `security/pentest-agent/compose.yml`, `pentest.py` | `security/pentest/jailbreak_baseline.py` (41/41), `docker-compose.yml` include |
| **ADR-0001** | Sentinel persona sourced from `sentinel/persona.md` | **`BUILT & VERIFIED`** | `sentinel-core/app/vault.py` (`read_persona`), `composition.py` | Core startup/persona tests |
| **ADR-0002** | `Vault` Protocol seam at `app/vault.py` | **`BUILT & VERIFIED`** | `sentinel-core/app/vault.py` (`Vault`, `ObsidianVault`) | Core `FakeVault` suite |
| **ADR-0003 (Ph 39)** | `Recall` module (`Recall.assemble`, `RecallConfig`, `/context`) | **`BUILT & VERIFIED`** | `sentinel-core/app/services/recall.py`, `routes/status.py` | `39-VERIFICATION.md`, `test_recall.py` |
| **ADR-0004 (Ph 40)** | `SemanticRecall` + `ops/sweeps/embedding-index.json` sidecar + RRF | **`BUILT & VERIFIED`** | `sentinel-core/app/services/recall.py`, `embedding_sidecar_index.py`, `vault_sweeper.py` | `40-VERIFICATION.md` |
| **ADR-0005 (Ph 41)** | Typed `SessionSummary` + `RetentionPolicy` + recency weighting | **`BUILT & VERIFIED`** | `sentinel-core/app/services/recall.py`, `vault.py`, `config.py` | `41-VERIFICATION.md` |
| **v0.5.2 (Ph 42)** | First-class `exo` provider, bidirectional fallback, `POST /provider/complete` | **`BUILT & VERIFIED`** | `sentinel-core/app/config.py`, `composition.py`, `routes/provider.py`, `shared/sentinel_client.py` | `42-VERIFICATION.md` (6/6 SC) |
| **v0.5.2 (Ph 43)** | Embeddings through Sentinel (`POST /embeddings`, dim guard) | **`PARTIAL`** | `sentinel-core/app/routes/embeddings.py`, `shared/sentinel_client.py`, `modules/pathfinder/app/embeddings.py` | `43-05-SUMMARY.md`: offline suites green, **paused at operator checkpoint** for live LM Studio cutover; `43-VERIFICATION.md` missing |
| **ADR-0007** | `ActiveModel` request-time seam (`app/model.py`), delete `model_selector.py`/`resolve_model.py` | **`BUILT & VERIFIED`** | `sentinel-core/app/model.py` (`ActiveModel`, `LMStudioModelSource`, `StaticModelSource`); `modules/pathfinder/app/model_selector.py` & `resolve_model.py` confirmed deleted | Core suite |
| **v0.4.1 (Ph 44)** | Three-space vault (`self/ notes/ ops/ inbox/ templates/`) + PARA taxonomy | **`BUILT & VERIFIED`** | `sentinel-core/app/services/note_classifier.py`, `recall.py`, `vault_sweeper.py` | `44-VERIFICATION.md` |
| **v0.4.1 (Ph 45)** | `_schema` blocks, `links-index.json`, `moc_maintenance.py`, `/vault/graph|stats|check` | **`BUILT & VERIFIED`** | `sentinel-core/app/services/note_schema.py`, `links_sidecar_index.py`, `graph_analysis.py`, `moc_maintenance.py`, `routes/graph.py` | `45-VERIFICATION.md` |
| **v0.4.1 (Ph 46)** | 6 Rs Pipeline (`Record→Reduce→Reflect→Reweave→Verify→Rethink`) | **`BUILT & VERIFIED`** | `sentinel-core/app/services/pipeline_orchestrator.py`, `six_rs/*.py`, `routes/pipeline.py` | `46-VERIFICATION.md` |
| **v0.4.1 (Ph 47)** | Live flat-7 → PARA migration cutover + `RollbackLedger` + `:migrate` | **`BUILT & VERIFIED`** | `sentinel-core/app/services/migration_orchestrator.py`, `migration_rollback_ledger.py`, `ops_backlink_scan.py`, `routes/migration.py` | `47-VERIFICATION.md`, `v0.6.0-REGRESSION-LEDGER.md` |
| **v0.4.1 (Sweeper)** | Vault sweeper dry-run duplicate preview | **`PARTIAL`** | `sentinel-core/app/services/vault_sweeper.py`, `note_sweep_runner.py` | `48-VERIFICATION.md` finding #2: dry-run predicts 0 dupes when embeddings aren't written |

### 2.2 Pathfinder 2e Module (`v0.5` Phases 28–38 & `docs/plans/`)

| Item / Phase / Plan | Capability | Status | Code Path Evidence | Test / Verification Evidence |
|---|---|---|---|---|
| **Ph 28** | `pf2e-module` FastAPI skeleton, registration heartbeat, CORS/PNA | **`BUILT & VERIFIED`** | `modules/pathfinder/app/main.py`, `compose.yml` | `test_registration.py` (stale 16-route test `DEFER-002` resolved) |
| **Ph 29** | NPC CRUD + Obsidian persistence (`create/update/show/relate/import`) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/routes/npc.py`, `obsidian.py` | `modules/pathfinder/tests/` (0 stale `xfail` markers) |
| **Ph 30** | NPC Outputs (Foundry JSON, Midjourney prompt, token image, stat block, PDF) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/routes/npc.py`, `pf_npc_extract.py` | Tested in `modules/pathfinder/tests/` (note: no `30-VERIFICATION.md` in `.planning/phases/`) |
| **Ph 31** | Dialogue Engine (`:pf npc say`, multi-NPC scenes, `_extract_thread_history`) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/dialogue.py`, `interfaces/discord/bot.py:418,565` | `interfaces/discord/tests/test_subcommands.py` |
| **Ph 32** | Monster Harvesting (`:pf harvest`, Medicine/Crafting DCs, cache-aside) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/harvest.py`, `routes/harvest.py` | `modules/pathfinder/tests/` |
| **Ph 33** | Rules Engine (`:pf rule`, Remaster RAG, reuse cache, PF1 decline) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/rule_query.py`, `rule_cache_catalog.py`, `routes/rule.py` | `test_rules.py`, `test_rule_query.py` |
| **Ph 34** | Session Notes (`:pf session start/show/end`, recap) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/routes/session.py` | `test_session.py`, `test_session_integration.py` (no `34-VERIFICATION.md` in `.planning/phases/`) |
| **Ph 35** | Foundry VTT Event Ingest (`POST /foundry/event`, roll narration, webhook fallback) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/foundry.py`, `routes/foundry.py` | `test_foundry.py` (`DEFER-001` `get_profile` NameError resolved) |
| **Ph 36 (FVT-04)** | Foundry NPC Pull Import (`GET /npcs/`, `SentinelNpcImporter` ApplicationV2) | **`BUILT & VERIFIED`** | `modules/pathfinder/app/routes/npcs.py`, `foundry-client/sentinel-connector.js:28-329`, `module.json` (`1.1.0`) | Verified in source (no `36-VERIFICATION.md` in `.planning/phases/`) |
| **Ph 37 (`PF2E-Per-Player-Memory-Combined.md`)** | Per-player vault (`players/{slug}/`), Foundry chat memory projection, dedupe ledger | **`BUILT & VERIFIED`** | `modules/pathfinder/app/player_interaction_orchestrator.py`, `foundry_chat_import.py`, `foundry_import_state_ledger.py`, `routes/player.py` | `37-VERIFICATION.md` |
| **Ph 38** | Multi-step Discord onboarding dialog + draft store + pipe-syntax compat | **`BUILT & VERIFIED`** | `interfaces/discord/pathfinder_player_dialog.py`, `pathfinder_player_draft_store.py`, `pathfinder_player_dialog_outcome.py` | `38-UAT.md`, `test_phase38_integration.py` (`38-VERIFICATION.md` missing) |
| **ADR-0006** | Noun-specific Discord Pathfinder contracts (`PathfinderModuleCall`) | **`PARTIAL`** | **Migrated:** `pathfinder_player_contract.py`, `pathfinder_rule_contract.py`. **Not migrated:** `session`, `npc_basic`, `npc_rich`, `harvest`, `foundry`, `ingest` adapters | Player & Rule contract tests present; remaining 5 nouns unmigrated |
| **`PF2E-Future-Roadmap-Prioritized.md` (P2–P9)** | Foundry timeline search, NPC attribution hardening, Session Fusion, Player knowledge boundaries, Yellow→Green/Red auto-loop, Off-hours rules mining, Actor/Party inbox import, Import Ops dashboard | **`MISSING`** | Not implemented (Priority 1 = Phase 37–38 shipped; Priorities 2–9 are future PF2e backlog) | N/A |
| **`PF2E-Repo-Extraction-and-GitHub-Presentation-Plan.md`** | `docs/contracts/module-runtime-contract.md` + standalone `sentinel-module-pathfinder` repo | **`MISSING`** | `docs/contracts/` does not exist yet | Deferred to `v1.0.0` |

### 2.3 Music Lesson Tracker (`v0.6.0` Phase 48) & Shared SDK

| Item / Phase / Req | Capability | Status | Code Path Evidence | Test / Verification Evidence |
|---|---|---|---|---|
| **Ph 48 (`XMOD-01`)** | Shared `ObsidianClientCore` + `Heading`/`Binary` mixins + `graph_check` in `sentinel_shared` | **`BUILT & VERIFIED`** | `shared/sentinel_shared/obsidian.py`, `graph_check.py`; `modules/pathfinder/app/obsidian.py` (16 lines) | `48-VERIFICATION.md`, `shared/tests/` (49 passed) |
| **Ph 48 (`MUS-01`, `MUS-02`, `MUS-05`)** | `music-module` FastAPI scaffold, compose profile, core-only `ObsidianClient`, zero-orphan `_schema` hub-mesh seed | **`BUILT & VERIFIED`** | `modules/music/app/main.py`, `obsidian.py`, `seed.py`, `compose.yml`, `docker-compose.yml:10` | `48-VERIFICATION.md`, `modules/music/tests/` (10 passed) |
| **Ph 49 (`MUS-03`)** | `music/` in Core's `sweep_skip_prefixes` defaults | **`PARTIAL`** | `music/` is NOT in `sentinel-core/app/config.py:141` `sweep_skip_prefixes` or `vault_sweeper.py:73`; mitigated via `modules/music/scripts/gen_sweep_protection_env.py` | Drift test in `sentinel-core/tests/test_env_override_matches_core_defaults.py` |
| **Ph 49–57 (`MUS-04`, `LOG-*`, `IDEA-*`, `HIST-*`, `RCL-01`, `RTN-*`, `LBZ-*`, `DSC-*`, `AUDIO-*`, `DAW-*`, `GAME-*`)** | Practice/lesson logging, `:music` Discord commands, ideas, deterministic history, routines, ListenBrainz, Discogs, audio tools, DAW, gamification | **`MISSING`** | Pending Phases 49–57 | `.planning/REQUIREMENTS.md` (38/42 requirements pending) |

---

## 3. Gap-Resolution Plan (Complete `v0.5.x`)

Before advancing `v0.6.0` Phase 49+, close the remaining `v0.5.x` operational, contract, and verification gaps in priority order:

| Priority | Gap | Exact Files / Target | Effort | Dependencies | Verification Criteria |
|---|---|---|---|---|---|
| **P0** | **Complete Phase 43 Plan 05 Live Embeddings Cutover** | Live `.env` (`EMBEDDING_BASE_URL`), LM Studio (`text-embedding-nomic-embed-text-v1.5`), `.planning/phases/43-embeddings-through-sentinel/43-VERIFICATION.md` | 0.5 day (operator) | LM Studio host running | `GET /health` returns `embedding_model_loaded: true`; `LIVE_TEST=1 pytest scripts/uat_rules.py` passes; paraphrase `/message` returns semantic `RecalledContext.warm` hits; `43-VERIFICATION.md` recorded `PASS` |
| **P1** | **Close Missing Verification Artifacts** | `.planning/phases/38-pf2e-multi-step-onboarding-dialog/38-VERIFICATION.md` (and note archived Phases 30/34/36 status in `.planning/MILESTONES.md`) | 0.5 day | Main `.venv` pytest run | `38-VERIFICATION.md` written with full `interfaces/discord` + `modules/pathfinder` test pass evidence |
| **P1** | **Complete ADR-0006 Pathfinder Command Contracts** | Create `interfaces/discord/pathfinder_{session,npc,harvest,foundry,ingest}_contract.py`; update corresponding `pathfinder_*_adapter.py` files; add Pydantic route-model parity tests | 2 days | None | All 7 `:pf` nouns construct `PathfinderModuleCall` via noun-specific contracts; tests validate every generated payload against `modules/pathfinder/app/routes/*.py` Pydantic request models |
| **P2** | **Fix Vault Sweeper Dry-Run Duplicate Preview** | `sentinel-core/app/services/vault_sweeper.py`, `note_sweep_runner.py`, `sentinel-core/tests/test_vault_sweeper.py` | 1 day | None | Dry-run sweep computes read-only embeddings (without mutating vault/index) or clearly reports duplicate candidates matching live run behavior |
| **P2** | **Version & Documentation Synchronization** | `docs/PRD-Sentinel-of-Mnemosyne.md`, `docs/reference/features.md`, `modules/README.md`, `CONTEXT.md`, `.planning/ROADMAP.md` (`48-05` checkbox), `.planning/STATE.md` | 0.5 day | None | All docs cite `sentinel-core v0.54.3`, `sentinel-discord v0.2.1`, `pf2e-module v1.1.2`, `music-module v0.1.0`; `modules/README.md` lists `pathfinder` and `music` |
| **P3** | **Triage PF2e Backlog (`PF2E-Future-Roadmap-Prioritized.md` P2–P9)** | `docs/plans/PF2E-Future-Roadmap-Prioritized.md` | 0.5 day | None | Explicit decision to schedule Priorities 2–9 as `pf2e-v1.2+` independent module releases after `v0.6.0` core music loop |

---

## 4. Major Release Roadmap Plan (`v0.6.0` → `v1.0.0`)

### 4.1 `v0.6.0` — The Practice Room (Music Lesson Tracker)
Phases 49–57 are sequenced into five shippable sub-releases so the core practice loop delivers value early and heavy audio/ML work stays isolated at the end:

1. **`music-v0.2.0` — Core Logging & Idea Capture (Phases 49–50)**
   - **Scope:** `MUS-03` (add `music/` to `sentinel-core` `sweep_skip_prefixes` default), `MUS-04` (`:music` Discord dispatcher + contract module + E2E smoke), `LOG-01..07` (practice sessions, lessons, BPM, mood/energy, pre-goal/post-reflection, audio ref, deterministic piece slugs), `IDEA-01..03` (chord/melody YAML capture with reserved `discogs_*` fields and wikilinks).
   - **Gate:** Live `:vault-sweep` preserves `music/` notes; `:graph`/`:check` reports zero orphans.

2. **`music-v0.3.0` — Deterministic History, Ambient Recall & Routine Builder (Phases 51–52)**
   - **Scope:** `HIST-01..04` (deterministic `_schema`-footer query engine for piece totals, date windows, streaks, skill rollups), `RCL-01` (feature-flagged ambient Recall opt-in), `RTN-01..07` (pedagogy-grounded routine builder + `AI-SPEC.md` safety contract + multi-week periodization + routine ratings).
   - **Gate:** `AI-SPEC.md` ratified before routine LLM code; 100% deterministic math on `HIST-*` queries.

3. **`music-v0.4.0` — External Discovery Integrations (Phases 53–54)**
   - **Scope:** `LBZ-01..03` (async feature-flagged ListenBrainz poller + `cf/recommendation`), `DSC-01..03` (idempotent Discogs wantlist + similarity search via Docker secret PAT).
   - **Gate:** Both integrations fail-soft without blocking core logging.

4. **`music-v0.5.0` — Audio Tools & DAW Integration (Phases 55–56)**
   - **Scope:** `AUDIO-01..04` (metronome, tuner, DSP pitch/tempo/level analysis, audio-to-notation transcription), `DAW-01..02` (DAW project parsing for tempo/tracks/plugins + session linking).
   - **Gate:** Dedicated phase-specific research completed before planning Phase 55 and Phase 56.

5. **`music-v0.6.0` — Gamification & Milestone Closeout (Phase 57)**
   - **Scope:** `GAME-01..02` (badges/achievements, practice goals/challenges) + full `v0.6.0` milestone verification.

---

### 4.2 `v0.7.0` — The Workshop (Coder Interface)
- **Goal:** Isolated AI-assisted development environment for authoring and reviewing new Sentinel modules.
- **Deliverables:**
  - Separate coding-agent workspace/profile (`./sentinel.sh --pi`, isolated from production `sentinel-core` and production Vault).
  - Task-based routing to capable cloud models (Claude API) for heavy code generation while keeping lightweight tasks local.
  - Module scaffolding generator producing a compliant FastAPI + `compose.yml` + `sentinel_shared` + `_schema` hub-mesh starter.
  - Optional `coder/` vault namespace (`coder/projects/`, `coder/snippets/`).
- **Success Criteria:** Scaffold a working stub module end-to-end from the Workshop environment without touching production Sentinel state.

---

### 4.3 `v0.8.0` — The Ledger (Personal Finance Module)
- **Goal:** Local-first OFX transaction import, categorization, and spending intelligence in Obsidian (`finance/`).
- **Deliverables:**
  - `modules/finance/` FastAPI service (`profiles: ["finance"]`) registered via `POST /modules/register`.
  - OFX XML parser (`ofxtools`) accepting Discord/interface file attachments or watched inbox drops, with deterministic `(date, amount, merchant)` deduplication.
  - AI-assisted merchant categorization (via `POST /provider/complete`) with operator correction memory.
  - Budget tracking (`finance/budgets/current.md`), recurring charge detection, natural-language spending queries, and automated monthly summary reports (`finance/reports/{YYYY-MM}-summary.md`).
- **Constraints:** Zero bank credentials stored; `finance/` added to `sweep_skip_prefixes` and `protected_namespaces`.

---

### 4.4 `v0.9.0` — The Trader — Paper Mode
- **Goal:** Rule-constrained autonomous stock research and paper trading with a non-negotiable Obsidian audit trail (`trading/`).
- **Deliverables:**
  - `modules/trader/` service (`profiles: ["trader"]`) connected to Alpaca Paper Trading API (`alpaca-py`) using Docker secrets (`alpaca_paper_api_key`, `alpaca_paper_secret_key` — already declared in `docker-compose.yml`).
  - Plain-English rules engine (`trading/rules/my-rules.md`, `research-guidelines.md`) evaluated before every trade proposal.
  - Watchlist research loop (`trading/watchlist/{ticker}.md` using public price/EDGAR/news data).
  - Hard-coded safety invariants: cash-only (no margin), equities/ETFs only (no options/crypto/shorting), max single trade size, max portfolio allocation, minimum hold period, daily trade cap, and Pattern Day Trader (PDT) counter.
  - Pre-execution trade rationale written to `trading/trades/{YYYY-MM-DD}-{ticker}.md` + monthly P&L (`trading/performance/{YYYY-MM}.md`).
- **Success Criteria:** 30-day paper-trading soak test with 100% audit trail completeness and zero guardrail bypasses.

---

### 4.5 `v0.10.0` — The Trader Goes Live (Explicit Opt-In)
- **Goal:** Optional real-money execution via Alpaca Live API, gated behind explicit operator opt-in and human-in-the-loop controls.
- **Deliverables:**
  - Separate live API key secrets (`alpaca_live_api_key`, `alpaca_live_secret_key`) disabled by default; requires explicit mode flag.
  - Interactive human-approval flow via Discord (`YES` confirmation before order submission) as default live posture.
  - Immediate `STOP TRADING` emergency kill-switch command halting all scheduled research/execution loops.
  - Weekly P&L and rule-compliance digest delivered via active interface.

---

### 4.6 `v1.0.0` — Community Release
- **Goal:** Production stability, contributor readiness, and clean multi-repo ecosystem packaging.
- **Deliverables:**
  - **Contract Freeze & SDK:** Author `docs/contracts/module-runtime-contract.md` (`/modules/register`, `X-Sentinel-Key`, `/modules/{name}/{path}`, `/provider/complete`, `/embeddings`) with cross-service contract tests; formalize `sentinel_shared` SDK versioning.
  - **Repo Extraction (`docs/plans/PF2E-Repo-Extraction-and-GitHub-Presentation-Plan.md`):**
    1. Freeze contracts in monorepo (Phase 0).
    2. Extract `modules/pathfinder/**` into `sentinel-module-pathfinder` with preserved git history, standalone CI, and GHCR image publishing (`ghcr.io/<org>/sentinel-module-pathfinder:<tag>`).
    3. Update core deploy docs (`docs/deploy/docker-compose.ghcr.yml`) to pin external module image tags and publish a Core ↔ Module compatibility matrix.
    4. Launch GitHub Organization profile README, `Sentinel Ecosystem Roadmap` project board, and pinned topic taxonomy.
  - **Security & Contributor Polish:** Expand `security/JAILBREAK-BASELINE.md` (indirect vault injection, multi-turn injection, context overflow, additional languages), complete `CONTRIBUTING.md` module authoring guide, and verify clean-clone quickstart end-to-end.
