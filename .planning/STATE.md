---
gsd_state_version: 1.0
milestone: v0.6.0
milestone_name: Music Lesson Tracker
current_phase: 49
current_phase_name: Core Practice + Lesson Logging
status: planning
stopped_at: Completed Phase 48 (48-05-PLAN.md); Phase 49 ready
last_updated: "2026-12-08T13:25:00Z"
last_activity: 2026-12-08
last_activity_desc: Phase 48 complete -> Phase 49 ready; Wave 1 PRs in flight
progress:
  total_phases: 10
  completed_phases: 1
  total_plans: 5
  completed_plans: 5
  percent: 10
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-21)

**Core value:** A message goes in, an AI response that knows your history comes back -- and what mattered gets written to Obsidian so the next conversation starts smarter.
**Current focus:** Phase 49 — Core Practice + Lesson Logging (Phase 48 complete; Wave 1 PRs in flight)

## Current Position

Phase: 49 — Core Practice + Lesson Logging
Plan: Not started
Status: Ready to plan (Wave 1 PRs in flight)
Last activity: 2026-12-08 — Phase 48 complete -> Phase 49 ready; Wave 1 PRs in flight

## Milestone Progress

| Milestone | Name | Phases | Status |
|-----------|------|--------|--------|
| v0.1 | The Spark | 01 | ✅ COMPLETE |
| v0.2 | The Memory | 02 | ✅ COMPLETE |
| v0.3 | The Voice | 03 | ✅ COMPLETE |
| v0.4 | Functional Alpha | 04–10 | ✅ COMPLETE |
| v0.40 | Pre-Beta Refactoring | 21–26 | ✅ COMPLETE |
| v0.5 | The Dungeon | 28–36 | 🔜 IN PROGRESS |
| v0.5.1 | The Second Brain | 39–41 | ✅ COMPLETE |
| v0.5.2 | Provider Independence | 42–43 | 🔜 IN PROGRESS |
| v0.4.1 | Restore the Second-Brain Core (was mislabeled v0.6.0) | 44–47 | ✅ COMPLETE |
| v0.6.0 | Music Lesson Tracker | 48+ | 🔜 IN PROGRESS |
| v0.7 | The Workshop | TBD | — |
| v0.8 | The Ledger | TBD | — |
| v0.9 | The Trader (paper) | TBD | — |
| v0.10 | The Trader Goes Live | TBD | — |
| v1.0 | Community Release | TBD | — |

Progress (v0.5): [███████   ] 78% (7/9 phases — 28, 29, 30, 31, 32, 33, 34 complete)

## v0.5 Phase Map

| Phase | Name | Requirements | Depends on | Status |
|-------|------|--------------|------------|--------|
| 28 | pf2e-module Skeleton + CORS | MOD-01, MOD-02 | Phase 26 | ✅ COMPLETE (2026-04-22) |
| 29 | NPC CRUD + Obsidian Persistence | NPC-01..05 | Phase 28 | ✅ COMPLETE (2026-04-22) |
| 30 | NPC Outputs | OUT-01..04 | Phase 29 | ✅ COMPLETE (2026-04-23) |
| 31 | Dialogue Engine | DLG-01..03 | Phase 29 | ✅ COMPLETE (2026-04-23) |
| 32 | Monster Harvesting | HRV-01..06 | Phase 28 | ✅ COMPLETE (2026-04-24) |
| 33 | Rules Engine | RUL-01..04 | Phase 28 | ✅ COMPLETE (2026-04-25) |
| 34 | Session Notes | SES-01..03 | Phase 29 | ✅ COMPLETE (2026-04-25) |
| 35 | Foundry VTT Event Ingest | FVT-01..03 | Phase 28 | ✅ COMPLETE (2026-04-25) |
| 36 | Foundry NPC Pull Import | FVT-04 | Phase 30, Phase 35 | ○ Ready to execute (3 plans) |

## v0.5.1 Phase Map

| Phase | Name | Requirements | Depends on | Status |
|-------|------|--------------|------------|--------|
| 39 | Extract the Recall Module | MEM-01, MEM-02 | Phase 38 | ✅ Complete |
| 40 | Semantic Recall | MEM-03, MEM-04, MEM-05 | Phase 39 | ✅ Complete |
| 41 | Typed SessionSummary + Retention | MEM-06, MEM-07, MEM-08 | Phase 39, Phase 40 | ✅ Complete |

## v0.4.1 Phase Map (originally mislabeled v0.6.0)

| Phase | Name | Requirements | Depends on | Status |
|-------|------|--------------|------------|--------|
| 44 | Vault Namespace + Taxonomy Foundation | VAULT-01..05 | Phase 43 | ✅ Complete |
| 45 | Note-Quality Schema + Graph Analysis | NOTE-01..03 | Phase 44 | ✅ Complete |
| 46 | 6 Rs Pipeline Orchestrator | PIPE-01..07 | Phase 44, Phase 45 | ✅ Complete |
| 47 | Migration Cutover + Hardening | MIG-01..04 | Phase 44, Phase 45, Phase 46 | ✅ Complete |

## v0.6.0 Phase Map

| Phase | Name | Requirements | Depends on | Status |
|-------|------|--------------|------------|--------|
| 48 | Module Scaffold + Shared Vault Client | MUS-01, MUS-02, MUS-05, XMOD-01 | Phase 47 | ✅ Complete (2026-08-01) |
| 49 | Core Practice + Lesson Logging | MUS-03, MUS-04, LOG-01..07 | Phase 48 | ○ Not started |
| 50 | Idea Capture | IDEA-01..03 | Phase 49 | ○ Not started |
| 51 | Deterministic Practice-History Query + Ambient Recall | HIST-01..04, RCL-01 | Phase 49 | ○ Not started |
| 52 | Practice-Routine Builder | RTN-01..07 | Phase 49, Phase 51 | ○ Not started |
| 53 | ListenBrainz Integration (Stretch) | LBZ-01..03 | Phase 52 | ○ Not started |
| 54 | Discogs Integration (Stretch) | DSC-01..03 | Phase 50, Phase 53 | ○ Not started |
| 55 | Audio Tools | AUDIO-01..04 | Phase 52 | ○ Not started |
| 56 | DAW Project Integration | DAW-01..02 | Phase 55 | ○ Not started |
| 57 | Gamification | GAME-01..02 | Phase 56 | ○ Not started |

## Performance Metrics

**Velocity:**

- Total plans completed: 44
- Average duration: ~5 min
- Total execution time: 0.2 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01 (in progress) | 2/3 | ~10 min | ~5 min |
| 27 | 5 | - | - |
| 39 | 3 | - | - |
| 40 | 3 | - | - |
| 41 | 5 | - | - |
| 42 | 5 | - | - |
| 44 | 4 | - | - |
| 45 | 7 | - | - |
| 47 | 7 | - | - |
| 48 | 5 | - | - |

**Recent Trend:**

- Last 5 plans: 01-01 ✓, 01-02 ✓
- Trend: on track

*Updated after each plan completion*
| Phase 02-memory-layer P02 | -244 | 2 tasks | 3 files |
| Phase 23-pi-harness-reset-route P01 | 3 | 2 tasks | 7 files |
| Phase 37-pf2e-per-player-memory P05 | 3min | 1 tasks | 1 files |
| Phase 37 P06 | 4 | 3 tasks | 5 files |
| Phase 37 P07 | 25m | 2 tasks | 5 files |
| Phase 37-pf2e-per-player-memory P08 | 10m | 2 tasks | 3 files |
| Phase 37-pf2e-per-player-memory P09 | 12m | 3 tasks | 4 files |
| Phase 37-pf2e-per-player-memory P10 | 12m | 1 tasks | 4 files |
| Phase 37 P11 | 4 | 1 tasks | 1 files |
| Phase 37 P12 | 6 | 2 tasks | 3 files |
| Phase 37 P13 | 10min | 2 tasks | 4 files |
| Phase 38 P02 | 117 | 1 tasks | 1 files |
| Phase 38 P03 | 25min | 3 tasks | 1 files |
| Phase 38 P06 | 599 | 2 tasks | 8 files |
| Phase 38 P08 | 8min | 2 tasks | 1 files |
| Phase 38-pf2e-multi-step-onboarding-dialog P09 | 18min | 3 tasks | 2 files |
| Phase 40-semantic-recall P01 | 466 | 3 tasks | 2 files |
| Phase 40-semantic-recall P02 | 25m | 3 tasks | 3 files |
| Phase 40-semantic-recall P03 | 900 | 3 tasks | 3 files |
| Phase 41-typed-sessionsummary-retention P01 | 3min | 3 tasks | 2 files |
| Phase 41-typed-sessionsummary-retention P02 | 6 | 2 tasks | 5 files |
| Phase 41-typed-sessionsummary-retention P03 | 102s | 2 tasks | 3 files |
| Phase 41-typed-sessionsummary-retention PP04 | 25min | 3 tasks | 4 files |
| Phase 41-typed-sessionsummary-retention P05 | 2min | 3 tasks | 4 files |
| Phase 42 P42-01 | 20min | 3 tasks | 8 files |
| Phase 42 P02 | 15min | 3 tasks | 6 files |
| Phase 42 P03 | 25min | 2 tasks | 5 files |
| Phase 42 P04 | 25min | 2 tasks | 8 files |
| Phase 42 P05 | 35min | 2 tasks | 11 files |
| Phase 43 P01 | 20min | 3 tasks | 5 files |
| Phase 43 P02 | 15min | 2 tasks | 3 files |
| Phase 43 P03 | 12min | 2 tasks | 4 files |
| Phase 43 P04 | 15min | 2 tasks | 4 files |
| Phase 44 P01 | 45min | 3 tasks | 11 files |
| Phase 44 P02 | 20min | 3 tasks | 5 files |
| Phase 44 P03 | 15min | 1 tasks | 3 files |
| Phase 44 P04 | 25min | 2 tasks | 4 files |
| Phase 45 P01 | 15min | 3 tasks | 1 files |
| Phase 45 P02 | 20min | 2 tasks | 2 files |
| Phase 45 P03 | 10min | 2 tasks | 2 files |
| Phase 45 P04 | 15min | 3 tasks | 4 files |
| Phase 45 P05 | 20min | 3 tasks | 2 files |
| Phase 45-note-quality-schema-graph-analysis P06 | 12min | 2 tasks | 3 files |
| Phase 45-note-quality-schema-graph-analysis P07 | 7min | 2 tasks | 6 files |
| Phase 47 P01 | 20min | 3 tasks | 4 files |
| Phase 47 P02 | 15min | 2 tasks | 2 files |
| Phase 47 P03 | 20min | 2 tasks | 2 files |
| Phase 47 P04 | 30min | 2 tasks | 3 files |
| Phase 47 P05 | 15min | 2 tasks | 7 files |
| Phase 47 P06 | 3min | 2 tasks | 0 files |
| Phase 48 P01 | 4min | 2 tasks | 4 files |
| Phase 48-module-scaffold-shared-vault-client P02 | 6min | 2 tasks | 1 files |
| Phase 48 P03 | 22min | 3 tasks | 12 files |
| Phase 48 P04 | 18min | 2 tasks | 6 files |

## Accumulated Context

### Roadmap Evolution

- Phase 25 added: V0.40 pre-beta refactoring — eliminate duplicates (DUP-01–05), complete stubs (STUB-01–08), fix architecture contradictions (CONTRA-01–04), implement RD-01 through RD-10
- v0.5 Phases 28–36 added: 9-phase Pathfinder 2e module roadmap (31 requirements)
- v0.5.1 Phases 39–41 added: 3-phase Second Brain roadmap (8 requirements: MEM-01..08; ADRs 0003/0004/0005)
- v0.6.0 Phases 44–47 added: 4-phase Restore-the-Second-Brain-Core roadmap (19 requirements: VAULT-01..05, NOTE-01..03, PIPE-01..07, MIG-01..04); derived from research/ARCHITECTURE.md's convergent Phase A→B→C→D build order (taxonomy foundation → schema/graph → 6 Rs orchestrator → migration cutover). Milestone later relabeled v0.4.1 to free v0.6.0 for the Music Lesson Tracker.
- v0.6.0 Phases 48–57 added: 10-phase Music Lesson Tracker roadmap (42 requirements: MUS-01..05, LOG-01..07, IDEA-01..03, HIST-01..04, RTN-01..07, LBZ-01..03, DSC-01..03, AUDIO-01..04, GAME-01..02, DAW-01..02, RCL-01, XMOD-01); derived from research/ARCHITECTURE.md's convergent dependency-ordered build sequence (module scaffold+shared-client → core logging → idea capture → deterministic history query+ambient recall → routine builder → stretch integrations (ListenBrainz, Discogs) → heavy audio/DAW/gamification phases sequenced last per PITFALLS.md Pitfall 7)

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Roadmap]: 11-phase structure derived from requirement categories
- [Phase 01]: docker-compose include directive pattern locked (never -f flag stacking)
- [Phase 01]: depends_on uses condition: service_started (not service_healthy)
- [Phase 01]: LMSTUDIO_BASE_URL uses host.docker.internal per single local host topology
- [Phase 01]: Pi harness uses Fastify bridge + pi-adapter.ts, node:22-alpine, pinned @mariozechner/pi-coding-agent@0.66.1
- [Phase 02-memory-layer]: 25% context budget enforced before token guard — prevents large Obsidian profiles from causing systematic 422s
- [Phase 02-memory-layer]: BackgroundTasks (not asyncio.create_task) for session write — FastAPI-idiomatic, response sent before write begins
- [Phase 23-pi-harness-reset-route]: buildApp() factory pattern for Fastify bridge — separates construction from startup, enables vitest app.inject() testing without port binding
- [Phase 23-pi-harness-reset-route]: vitest.config.ts passWithNoTests: true added — vitest 2.x exits code 1 with no test files (plan assumption was incorrect)
- [v0.5 ADR]: Midjourney bot-to-bot DM is architecturally impossible (Discord API hard block). OUT-02 implements prompt-text-only output (Option A). No Midjourney automation code will be written.
- [v0.5 ADR]: CORS must use explicit allow_origins (Foundry LAN IP + localhost:30000); allow_origins=["*"] breaks X-Sentinel-Key credential header delivery.
- [v0.5 ADR]: PF2e NPC JSON schema must be derived from a live Foundry export on Phase 30 day one — documentation lags PF2e system releases; system.details.alignment removed in 2023 Remaster.
- [Phase 32-03]: lookup_seed uses fuzz.ratio + head-noun anchor, NOT fuzz.token_set_ratio as RESEARCH prescribed — token_set_ratio scores 'wolf lord' vs 'wolf' at 100 because 'wolf' is a token subset, which breaks the Pitfall 2 boundary test. The two-tier policy (exact match → head-noun anchor → fuzz.ratio at cutoff 85) satisfies all three boundary tests simultaneously.
- [Phase 32-03]: DC_BY_LEVEL imported at function-scope inside generate_harvest_fallback to break the app.llm → app.harvest → app.routes.npc → app.llm import cycle (app.routes.npc imports extract_npc_fields / build_mj_prompt from app.llm at module load).
- [Phase 32-04]: POST /harvest handler uses per-name cache-aside with an explicit LLM-failure anti-pattern guard — cache-miss LLM exception raises 500 AND skips cache write (next call retries). Cache PUT failure degrades gracefully (WARNING logged, 200 still returned). This is the operating contract for D-03b.
- [Phase 32-04]: Module-level singletons `obsidian` and `harvest_tables` in app/routes/harvest.py are set by main.py lifespan (PATTERNS.md §3 Analog D). Tests patch them directly via `patch('app.routes.harvest.{obsidian,harvest_tables,generate_harvest_fallback}')` — same pattern as the NPC routes.
- [Phase 32-05]: Harvest dispatch branch re-parses `args` (not parts[2]/rest) so multi-word monster names survive — space-splitter would drop the second word (Pitfall 5: `:pf harvest Giant Rat` → names=['Giant Rat']). Splits only on commas, trims whitespace per name. Defensive leading-whitespace strip before the explicit-length slice (lstrip('harvest') is unsafe because it'd strip any character in {h,a,r,v,e,s,t}).
- [Phase 32-05]: Consolidated per-file discord stubs (test_subcommands.py / test_live_integration.py / test_thread_persistence.py) into interfaces/discord/tests/conftest.py. Reason: pre-existing `sys.modules.setdefault('discord', ...)` pattern meant the first-collected file's stub won, and later files' added attributes (e.g. Embed/Color) were silently discarded. Centralising in conftest makes the stub deterministic across collection order — required for `test_pf_harvest_returns_embed_dict` to reliably pass in the full suite.
- [Phase 33-01]: Wave 0 RED stubs use function-scope symbol imports (inside each test body) so pytest collection succeeds before Waves 1-3 land app.rules / app.llm / app.routes.rule. Pattern reused from Phase 32-01. Two smoke tests (test_numpy_importable + test_bs4_importable) are the Phase 32 G-1 Dockerfile-dep-dual-ship regression guard — they must pass inside the pf2e-module container after Wave 1's pyproject.toml + Dockerfile update.
- [Phase 33-01]: StatefulMockVault extended with list_directory(prefix) — enables D-05 reuse-match scan tests without live Obsidian. Phase 32's class had only get_note/put_note.
- [Phase 33-01]: Discord conftest Color shim extended centrally with red + blue classmethods (alongside pre-existing dark_green + dark_gold). L-5 prevention: never add per-file Color attribute assignments; collection-order races broke Phase 32 until consolidated.
- [Phase 33-01]: D-15 scope lock enforced at test layer — zero Monster Core / GM Core rules-prose references in test .py files. RESEARCH §Threshold Calibration fixture preserves one "GM Core — DCs by Level" expected_source entry in the calibration data; at Phase 33 runtime this query falls through to [GENERATED — verify] per D-15 (Player-Core-only MVP). Not a scope violation — fixture is Wave 1 calibration data.
- [Phase 33-01]: uat_phase33.sh adds a hard 14-route registration gate (Step 3) — fails fast on Phase 32 G-1 regression class (stale container images where REGISTRATION_PAYLOAD lags source changes). uat_rules.py adds an L-10 pre-check (POST LM Studio /v1/embeddings with text-embedding-nomic-embed-text-v1.5) so missing embeddings-model config is caught upfront with a clear error, not 15 cascading assertion failures.
- [Phase 34-05]: RecapView(discord.ui.View) timeout=180.0 (never None — persistent views require bot-restart re-registration). `view.message = msg` must be set AFTER `await channel.send(..., view=view)` returns so on_timeout can edit the message.
- [Phase 34-UAT Bug A]: recap_text was gated behind session_auto_recap — button never appeared even when prior ended session existed. Fix: always populate recap_text when recap_available=True; session_auto_recap only controls inline display.
- [Phase 34-UAT Bug B]: same-day --force start overwrote the ended note before the recap scan ran — recap lost. Fix: capture prior recap from existing_note frontmatter BEFORE the PUT overwrite into forced_prior_recap; use it ahead of the vault scan.
- [Phase ?]: Plan 37-05 locked alias map path to mnemosyne/pf2e/players/_aliases.json after MockTransport probe of ObsidianClient
- [Phase ?]: Wave 1 shared seam (37-06): identity resolver + vault store + projection store + npc matcher landed; 20 RED tests turned GREEN.
- [Phase ?]: 37-07: Pre-import app.main in pathfinder conftest so mock.patch resolves during __enter__
- [Phase ?]: 37-07: /player/note 503/409 gate surface ships in Wave 2; plan 37-08 widens to inbox.md write
- [Phase 37-09]: Recall engine v1 is keyword-count + recency-weight ONLY (no LLM, no embeddings — CONTEXT lock). Sessions/{YYYY-MM-DD}.md weighted max(0,1-days/365); non-session files fixed 0.1. Snippet ~80 chars around first matched token. Deterministic via _today_iso() module seam patched in tests.
- [Phase 37-09]: PVL-07 isolation enforced at three layers — list_directory called only with the slug-bound prefix, defensive engine-side prefix guard drops any path that escapes, and player_vault_store._SLUG_RE-shaped slug rejection happens before any I/O.
- [Phase ?]: Canonize provenance uses 'question:{id}' substring (not wikilink) since /player/ask stores questions as raw text without per-question files
- [Phase ?]: Plan 37-12: Projection wired into POST /foundry/messages/import via read-then-merge state file shared between importer and projector
- [Phase ?]: 37-13: PlayerStyleCommand defaults to action=list on empty rest
- [Phase ?]: D-15: PlayerStartCommand no-args opens dialog (38-06)
- [Phase ?]: D-17: PlayerCancel multi-draft archive-all symmetry (38-06)
- [Phase ?]: author_display_name plumbed end-to-end (38-06)
- [Phase ?]: Phase 38 closeout: dialog-first UX shipped with pipe-syntax as one-shot alternative; criterion 10 RED-before-production verified by git-log timestamp comparison
- [Phase ?]: .json-over-REST confirmed at Vault seam
- [Phase ?]: NOMIC_DOCUMENT_PREFIX triggers one-time full re-embed
- [Phase 40-02]: SemanticRecall reads embedding index via vault.read_note() + 60s TTL cache (REST-only, no mtime); sidecar index at ops/sweeps/embedding-index.json matching EMBEDDING_INDEX_PATH
- [Phase 40-02]: cosine_floor=0.50 default (UAT-tunable); body-read deferred to Recall post-RRF trim (A5: warm_top_n reads not semantic_top_k reads)
- [Phase 40-02]: ADR-0004 accepted: sidecar-index supersedes frontmatter-read approach; supersession note records D-01/D-02/D-08/D-09 REVISED decisions
- [Phase ?]: _hot_sessions bridged to RetentionPolicy from RecallConfig.recent_session_limit until Plan 04 lockstep removal (D-07)
- [Phase ?]: _parse_session_summary deferred runtime import avoids circular import at vault.py edge
- [Phase ?]: OQ1 RESOLVED: carrier namespace = (journal/, learning/, accomplishments/, references/) — positive allowlist for warm recency weighting (not journal-only)
- [Phase ?]: OQ2 RESOLVED: RecallConfig.recent_session_limit REMOVED; hot_limit lives only on RetentionPolicy — single source of truth
- [Phase ?]: OQ3 RESOLVED: RetentionPolicy injected as policy= kwarg into Recall.__init__, stored as self._policy; NOT threaded through RecallConfig
- [Phase ?]: D-06 inbox/ gap DOCUMENT-AND-ACCEPT: low-confidence turns quarantined in inbox/ (sweep_skip_prefixes) are excluded from warm recall; inbox/ added to RecallConfig.exclude_prefixes default; characterized by test_inbox_gap_not_recalled
- [Phase 42]: exo_model default is empty string (auto-discover via GET /state in 42-02); no hardcoded model id anywhere, per D-07/D-08 regression guard
- [Phase 42]: litellm.NotFoundError added to provider_router.py's _FALLBACK_TRIGGERS only, never to litellm_provider.py's _RETRYABLE tuple (404 is not transient)
- [Phase 42]: provider_router.py added to test_ai_agnostic_guardrail.py's excluded paths (mirrors existing model_selector.py precedent) since its litellm import is for the NotFoundError exception type only, not for making AI calls
- [Phase ?]: 42-02: exo resolved independently via GET /state so its provider_map entry is correct whether exo is primary or fallback (D-05)
- [Phase ?]: 42-02: table-driven active_model/base_url/provider_map/fallback resolution replaces three independently-drifted if/elif branch points in composition.py (Pitfalls 1-3)
- [Phase ?]: 42-02: ai_fallback_provider generalized to provider_map.get(settings.ai_fallback_provider) for any configured provider name, not just claude (D-05)
- [Phase ?]: 42-02: exo context-window registry branch skips the LM-Studio-only /api/v0/models/{id} endpoint entirely, using model_profiles family inference instead (Pitfall 4)
- [Phase 42]: Provider completion route caps messages list at 50 and per-message content at 32,000 chars (no prior codebase precedent for message-count cap; per-item cap mirrors MessageEnvelope.content exactly)
- [Phase 42]: SentinelCoreClient.complete() mirrors post_to_module()'s raise-on-error posture exactly, not send_message()'s swallow-to-string posture, so pf2e call sites get real exceptions to react to
- [Phase 42-04]: SentinelCoreClient imported bare as `from sentinel_client import SentinelCoreClient` in pf2e (not `shared.sentinel_client`) — matches pf2e's existing bare-import convention for shared/, since pf2e flattens shared/ contents into /app/ rather than preserving package structure
- [Phase 42-04]: Dockerfile fix — sentinel_client.py was never copied into the pf2e container (only sentinel_shared/ was); added targeted COPY line mirroring the sentinel_shared/ flattening precedent
- [Phase 42-04]: All 10 llm.py chat call sites use a short-lived httpx.AsyncClient per call (foundry.py convention) rather than a caller-owned injected client, since none of these functions had a client in scope and threading a new parameter through every route/caller was out of scope
- [Phase 42-05]: pf_npc_extract.py drops strict json_schema response_format (core's /provider/complete has no such param) — system prompt + _validate_payload become the primary schema-conformance gate
- [Phase 42-05]: app/resolve_model.py falls back to an inert placeholder model id (never forwarded to a real completion call) instead of raising, when discovery is empty — avoids breaking 4+ untouched route callers after removing the hardcoded litellm_model config default
- [Phase ?]: embedding_base_url defaults to LM Studio :1234/v1, independent of chat's lmstudio_base_url/exo_base_url (D-01/D-02/D-03/D-04); both composition.py embeddings call sites repointed onto embedding_*
- [Phase 43]: 43-02: per-text length cap implemented as pydantic field_validator (not manual handler check) so 422 fires before ctx.embedder is called
- [Phase ?]: 43-03: embed() sends ONLY {texts} in the request body — no model/api_base/base_url forwarded (D-04); core owns backend selection
- [Phase ?]: 43-03: embed_texts()'s model/api_base params remain accepted but vestigial so both call sites (main.py _rule_embed_fn, rule_query.py deps.embed_texts) need zero changes (Pattern 3)
- [Phase 43-04]: D-08 dimension guard extended with persisted embedding_dim fast path (skip-before-decode); backward compatible with pre-existing indexes lacking the field — catches same-embedding_model-string/different-dimension cutover case beyond the MEM-05 model-string check
- [Phase 43-04]: D-09 restart-is-cutover documented in rebuild_embedding_index docstring: existing non-blocking startup rebuild + container restart IS the cutover mechanism; no new trigger/route/CLI added
- [Phase ?]: [Phase 44-01]: PARA reroute + both journal literals + is_in_topic_dir family fix landed in same commit (D-03, Pitfall 1, Pitfall 2)
- [Phase ?]: [Phase 44-01]: Carrier-namespace recency allowlist removed from recall.py; recency weighting is Session-summary-only (D-01, MEM-09 end state)
- [Phase ?]: [Phase 44-01]: D-06 (_safe_file_chat_note redirect retirement) pulled forward from plan 44-03 to keep the full suite green at this plan's boundary
- [Phase ?]: [Phase 44-02]: inbox/ removed from both SWEEP_SKIP_PREFIXES and config.sweep_skip_prefixes (D-02) -- sweeper now walks/embeds inbox/ content; RecallConfig.exclude_prefixes (unchanged) keeps it out of warm recall
- [Phase ?]: [Phase 44-02]: D-07 relocation guard (_is_inbox_control_file) is path/pattern-based (inbox/ prefix + leading-underscore filename), not is_in_topic_dir dependent
- [Phase ?]: [Phase 44-02]: templates/ added to PROTECTED_NAMESPACES and config.protected_namespaces (dual-maintenance, additive, VAULT-01 partial)
- [Phase ?]: [Phase 44-03]: Deleted _WARM_TIER_EXCLUDE_PREFIXES entirely (preferred remediation) rather than aliasing -- zero remaining consumers of the bare symbol after 44-01's D-06 import removal
- [Phase ?]: [Phase 44-03]: Task 2 (D-06 redirect retirement) verified as already fully satisfied by plan 44-01's pulled-forward deviation -- not redone
- [Phase 44-04]: Stub-ensure composes read_note + conditional write_note directly at the Recall self-context call site, never inside read_self_context — keeps that method's read-only, graceful-404 contract stable for every other caller
- [Phase 44-04]: _ensure_self_stub guards with isinstance(body, str) rather than bare truthiness — fixes a silent unawaited-coroutine leak against non-str test doubles and correctly treats any non-str read as missing
- [Phase 44-04]: Only the four canonical self/ paths are stub-ensured via an explicit allowlist iterated in _hot_self — ops/reminders.md and self/learning-areas.md are never auto-created even though they are also in RecallConfig.self_paths
- [Phase ?]: [Phase 45-01]: Wave 0 trailing-block fixture matches inserted member wikilink loosely (regex on member-two substring) since attach_to_hub's slug-to-display-text transformation is Plan 45-05's implementation detail, not specified in CONTEXT.md/RESEARCH.md
- [Phase ?]: [Phase 45-02]: _find_trailing_block_match uses multi-match-then-position-check (finditer over non-\Z-anchored self-contained fence pattern, require last match to end at string-end) rather than RESEARCH's literal single \Z-anchored regex, which would misparse a note containing a stray earlier same-tag block
- [Phase ?]: [Phase 45-02]: check_note_compliance adds a has_type field beyond the plan's literal behavior spec, since D-01 defines the _schema block as carrying type + hub keys at minimum
- [Phase 45-03]: graph_analysis.resolve_wikilink matches by slugified filename stem (spaces/underscores folded to hyphens), so a display-text wikilink target like [[Member One]] resolves to notes/member-one.md
- [Phase ?]: [Phase 45-04]: rebuild_links_index_if_stale uses a single list_under(NOTES_ROOT) path-set diff (not a full walk) for D-04a staleness signal; a body edit with no path-set change is a documented, accepted approximation gap (Pitfall 5)
- [Phase ?]: [Phase 45-04]: rebuild_links_index propagates SweepInProgressError to direct callers (mirrors rebuild_embedding_index); only rebuild_links_index_if_stale catches it and degrades to the existing (stale) index for read-mostly :graph/:stats/:check callers (Pitfall 2)
- [Phase 45-05]: HUB_COSINE_FLOOR is a direct class-attribute alias of RecallConfig.semantic_cosine_floor (no instantiation), asserted equal by test — never redeclared as a new literal (D-03).
- [Phase 45-05]: attach_to_hub's trailing-block re-append always normalizes to exactly one trailing newline so a freshly-created hub and a subsequently re-attached hub converge to byte-identical content (idempotency requirement, D-03d).
- [Phase 45-06]: graph.py derives hub_paths and a synthetic notes map directly from the links-index sidecar entries (wikilinks + schema), avoiding extra vault reads for /vault/graph and /vault/stats
- [Phase 45-06]: /vault/check reads each note body individually via already-known sidecar paths (not a directory walk) since check_note_compliance's claim-title check requires raw text the sidecar does not store
- [Phase ?]: [Phase 45-07]: call_core_graph/stats/check formatters emit only bounded summary keys (counts/density) + up to 10 failing paths for check, never raw route internals -- T-45-KEY mitigation
- [Phase ?]: [Phase 45-07]: command_router graph/stats/check branches call the injected gateway callable positionally (call_core_graph(user_id)), matching call_core_sweep_status's convention; core_gateway's keyword surface is only used by bot.py's thin wrappers
- [Phase ?]: [Phase 47-01]: Wave 0 RED test-authoring pins RollbackLedger/ops_backlink_scan/migration_orchestrator/routes.migration contracts before implementation; ledger tests use a minimal local FakeVault (test_graph_analysis.py precedent), orchestrator tests reuse tests/fakes/vault.py's full-protocol FakeVault (test_pipeline_orchestrator.py precedent); record_inbox_write's inverse is delete-if-absent
- [Phase ?]: [Phase 47-02]: RollbackLedger inverse-op descriptors are frozen dataclasses dispatched via isinstance (not a runtime type-union alias) -- version-safe; record_ops_move's idempotency guard reads current vault state at dst before relocating back
- [Phase ?]: [Phase 47-02]: scan_for_title_refs kept to a single vault.find() call + len(), zero normalization -- RED tests assert exact literal query string and raw hit count, not a normalized/filtered count
- [Phase ?]: [Phase 47-03]: MigrationReport.planned_moves (not plan-text's 'planned') and ops-bound title extraction via H1 (not filename stem) both corrected to match the Plan 01 Wave 0 RED test contracts, which are authoritative over plan prose
- [Phase ?]: 47-04: release/reacquire migration's shared sweep lock around Track B (pipeline_orchestrator.run) and any graph-diff rebuild call, since both acquire the same lock internally -- holding it across either is a guaranteed nested-lock deadlock
- [Phase ?]: 47-04: run() never re-raises a live-run failure -- captures the exception, evaluates the locked rollback-trigger predicate, always returns a MigrationReport
- [Phase ?]: 47-04: RollbackLedger.record_ops_move gained optional original_body for byte-exact restore -- relocate() unconditionally overwrites original_path/topic_moved_at frontmatter, so a naive relocate-back inverse polluted restored notes
- [Phase ?]: T-47-02: :migrate defaults to dry_run=True (bare or 'dry-run' verb); only the explicit 'live' verb performs a live migration
- [Phase ?]: Wired interfaces/discord/bot.py to register call_core_migrate_start/status (not in plan's files_modified) — required for :migrate to be functional end-to-end, a prerequisite for Plan 07's live invocation
- [Phase ?]: Split pf2e's ObsidianClient into ObsidianClientCore + ObsidianHeadingMixin + ObsidianBinaryMixin in sentinel_shared (verbatim lift, D-04); vendored Core's pure orphan checker into sentinel_shared.graph_check (no hub_paths, no sentinel-core import) for module self-checks (MUS-05).
- [Phase ?]: Music module composes ObsidianClientCore only (core-only, D-03/MUS-02) — never Binary/Heading mixins — Enforces MUS-02 import boundary; verified via empty grep for Core Vault Protocol imports
- [Phase ?]: 48-04: hub-mesh uses 4 unique filename stems + bare-stem wikilinks (not RESEARCH Pattern 4's colliding index.md names) so it resolves zero-orphan under Core's real stem-match rule
- [Phase ?]: 48-04: sweeper-protection env override generated from sentinel-core Settings.model_fields defaults via a pure derive_override() helper shared by the generator and the Core-side drift test, never hand-copied
- [Phase ?]: 48-04: seed writer (app/seed.py) and sweeper protection (gen_sweep_protection_env.py) landed in ONE atomic commit e2ca9ef per D-13/Pitfall 1

### Pending Todos

(none)

### Blockers/Concerns

- Pi-mono releases breaking changes every 2-4 days -- adapter pattern in Phase 1 is the mitigation
- Phase 43 Plan 05 paused at operator checkpoint (Task 2/3) — awaiting LM Studio cutover (load nomic model, set EMBEDDING_BASE_URL, docker compose restart sentinel-core pathfinder, confirm /health embedding_model_loaded, :pf rule, and semantic recall live)

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260410-ort | github community health files: contributing/issues/pr templates, security disclosure, branch protection prep | 2026-04-10 | 3778e6f | [260410-ort-github-community-health-files-contributi](.planning/quick/260410-ort-github-community-health-files-contributi/) |
| 260410-p7o | verify and close PROV-03 gap — tenacity @retry confirmed on PiAdapterClient.send_messages(), 62 tests pass | 2026-04-10 | — | [260410-p7o-fix-prov-03-gap](.planning/quick/260410-p7o-fix-prov-03-gap/) |
| 260411-c70 | Replan milestones to match PRD: v0.4 Functional Alpha COMPLETE (phases 01–10), module milestones v0.5–v1.0 restored | 2026-04-11 | — | [260411-c70-replan-milestones-based-on-architecture-](.planning/quick/260411-c70-replan-milestones-based-on-architecture-/) |
| 260411-kdc | Remove duplicate reset_session() from pi_adapter.py — close Phase 23 SC-3 gap, 23-VERIFICATION.md 5/5 PASS | 2026-04-11 | 2e91e92 | [260411-kdc-restore-reset-session-to-pi-adapter-py-p](.planning/quick/260411-kdc-restore-reset-session-to-pi-adapter-py-p/) |
| 260411-q4h | convert from .env for secrets to docker secrets — 9 secrets migrated to /run/secrets/ files | 2026-04-11 | a1a8322 | [260411-q4h](.planning/quick/260411-q4h-convert-from-env-for-secrets-to-docker-s/) |
| 260420-xbc | Fix discord thread tracking restart bug and build bulletproof pytest integration and discord uat test suite | 2026-04-21 | 5326de5 | [260420-xbc-fix-discord-thread-tracking-restart-bug-](.planning/quick/260420-xbc-fix-discord-thread-tracking-restart-bug-/) |
| 260421-nm2 | update all documentation for 0.40 release — README Path B architecture, secrets setup, Discord subcommands, sentinel.sh flags, secrets/README.md full rewrite | 2026-04-21 | 49e40aa | [260421-nm2-update-all-documentation-for-0-40-releas](.planning/quick/260421-nm2-update-all-documentation-for-0-40-releas/) |
| 260421-nzr | update contributing.md to reflect current v0.40 design, it still references the pi interface | 2026-04-21 | 7d9a26e | [260421-nzr-update-contributing-md-to-reflect-curren](.planning/quick/260421-nzr-update-contributing-md-to-reflect-curren/) |
| 260423-mdl | registry-aware LLM model selector — query LM Studio /v1/models + litellm.get_model_info to pick best model per task kind (chat/structured/fast); pathfinder-only scope | 2026-04-23 | 0f80c42 | [260423-mdl-llm-model-selector-registry-aware](.planning/quick/260423-mdl-llm-model-selector-registry-aware/) |
| 260423-tki | npc token image upload (OUT-02 ext) + PDF embed — `:pf npc token-image <name>` stores PNG at mnemosyne/pf2e/tokens/<slug>.png and updates frontmatter; `:pf npc pdf` embeds it in header; 42/42 tests pass | 2026-04-23 | (this commit) | [260423-tki-npc-token-image-pdf-embed](.planning/quick/260423-tki-npc-token-image-pdf-embed/) |
| 260425-k9r | Foundry module connectivity design options — surfaces 5 options (Tailscale, Cloudflare Tunnel, nginx proxy, Discord webhook, WireGuard) to address Phase 35 internet-exposure gap; recommends Tailscale + webhook fallback mode | 2026-04-25 | — | [260425-k9r-foundry-connectivity-design-options](.planning/quick/260425-k9r-foundry-connectivity-design-options/) |
| 260426-lcl | model-agnostic LLM endpoint discovery — wire /v1/models discovery into sentinel-core startup; model_selector.py ported from pathfinder; config.py extended with model_auto_discover + model_preferred; 156 tests pass | 2026-04-26 | 88483d6 | [260426-lcl-model-agnostic-llm-endpoint-discovery](.planning/quick/260426-lcl-model-agnostic-llm-endpoint-discovery/) |
| 260426-pjv | Discord keep-alive research — both paths already correct; added try/except guard in /sen so "Bot is thinking..." always resolves even on exception | 2026-04-26 | f258ebb | [260426-pjv-discord-keep-alive-thinking-indicator](.planning/quick/260426-pjv-discord-keep-alive-thinking-indicator/) |
| 260426-2x1 | Model profile library — auto-discovers arch from LM Studio /api/v0/models/{id}, table of 7 family profiles (qwen2/llama3/mistral/etc), stop sequences wired into all 10 pathfinder acompletion sites + sentinel-core LLM provider | 2026-04-26 | ba0a680 | [260426-2x1-model-profile-library](.planning/quick/260426-2x1-model-profile-library/) |
| 260427-5kl | LiteLLM helpers consolidation refactor — DRY audit H-1/H-2/H-3/H-4: shared/sentinel_shared/model_profiles.py replaces dual copies, ResolvedModel + resolve() unifies pathfinder model resolution, acompletion_with_profile wrapper kills 11 boilerplate sites, strip_litellm_prefix consolidated | 2026-04-27 | 6f3e3f5 | [260427-5kl-litellm-helpers-consolidation](.planning/quick/260427-5kl-litellm-helpers-consolidation/) |
| 260427-vl1 | 2nd-brain note import + vault sweeper — :note/:inbox/:vault-sweep subcommands, classifier service with 7-topic taxonomy, embedding-similarity de-dup ≥0.92, fail-closed admin gate, acompletion_with_profile promoted to sentinel_shared, json_schema strict-mode classifier output | 2026-04-27 | (see SUMMARY) | [260427-vl1-note-import-vault-sweeper](.planning/quick/260427-vl1-note-import-vault-sweeper/) |
| 260513-pi4 | Import external Obsidian music/songwriting vault from <source-vault>/ into Sentinel vault under notes/music/ — 37/37 files via Obsidian REST API, skipped AppleDouble sidecars + empty files | 2026-05-13 | (this commit) | [260513-pi4-import-music-vault](.planning/quick/260513-pi4-import-music-vault/) |
| 260708-mz4 | OKF (Open Knowledge Format) incorporation assessment — recommend **do-not-incorporate-now**: OKF v0.1 draft is a markdown+frontmatter vault format ≈ Sentinel's existing model; single-user (no external consumer), and wikilink→mdlink conversion would degrade Obsidian UX. Convergence = design validation. Backlog: optional `sentinel_shared` export adapter | 2026-07-08 | (this commit) | [260708-mz4-okf-incorporation-assessment](.planning/quick/260708-mz4-okf-incorporation-assessment/) |

## Session Continuity

Last session: 2026-12-08T13:25:00Z
Stopped at: Completed Phase 48 (48-05-PLAN.md); Phase 49 ready
Resume file: None

## Operator Next Steps

- Land Wave 1 PRs and plan Phase 49 (`Core Practice + Lesson Logging`) with `/gsd-plan-phase 49`
