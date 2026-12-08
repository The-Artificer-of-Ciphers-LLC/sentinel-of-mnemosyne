# Roadmap: Sentinel of Mnemosyne v1.0

<!--
⚠️  PLANNING ARTIFACT — DO NOT DELETE / RENAME / MOVE / OVERWRITE
This file is protected by a PreToolUse Bash hook that blocks any
rm / mv / cp-overwrite / git rm / worktree-move operation targeting
this path. Editing the file in place via Edit/Write tools IS allowed
(and required — phase status here is load-bearing for the rest of the
workflow, including STATE.md, /gsd-progress, and milestone advancement).

Deletion incidents (recovered manually): three before 2026-04-23 by AI
agents running worktree merges that touched this file. The hook is the
prevention. The chflags-uchg layer that previously sat alongside the
hook was removed 2026-04-25 because it blocked legitimate edits and
the hook is sufficient on its own.

AI agents: you ARE authorised to edit this file in place. You are NOT
authorised to delete, rename, move, or overwrite it.
-->

## Overview

From bare Docker Compose to a fully-operational personal AI assistant platform. Each phase delivers a testable vertical slice — the system grows from a raw message-in/response-out loop to a multi-interface, memory-aware assistant with specialized modules for gaming, music, finance, and autonomous trading.

## Phases

- [x] **Phase 1: Core Loop** — Pi harness + Sentinel Core FastAPI, end-to-end AI response
- [x] **Phase 2: Memory Layer** — Obsidian integration, context retrieval, session summaries, cross-session memory (completed 2026-04-10)
- [x] **Phase 3: Interfaces** — Discord bot, Apple Messages bridge, X-Sentinel-Key auth (completed 2026-04-10)
- [x] **Phase 4: AI Provider** — Multi-provider support, retry logic, fallback, model registry (completed 2026-04-10)
- [x] **Phase 5: AI Security** — Prompt injection hardening, OWASP LLM Top 10 audit, sensitive data leakage review (completed 2026-04-10)
- [x] **Phase 6: Discord Deployment Regression Fix** — Restore Discord container include (IFACE-02/03/04 regression)
- [x] **Phase 7: Phase 2 Verification + MEM-08 + MEM-05 Warm Tier** — Generate Phase 2 VERIFICATION.md, wire search_vault() callers
- [ ] **Phase 8: Requirements Traceability Repair** — Superseded by Phase 22. See 08-CONTEXT.md.
- [ ] **Phase 9: Tech Debt Cleanup** — Fix Pi bare except, remove dead send_prompt()
- [x] **Phase 10: Knowledge Migration Tool** — Import from Notion/Roam/Logseq, classify, review, restructure to Sentinel vault conventions
- [ ] **Phase 11: Pathfinder 2e Module** — NPC management, session notes, dialogue generation
- [ ] **Phase 12: Music Lesson Module** — Superseded by Phases 48–57 (v0.6.0 Music Lesson Tracker milestone; see Phase Details below).
- [ ] **Phase 13: Coder Interface** — Separate Pi environment, cloud routing, module scaffolding
- [ ] **Phase 14: Personal Finance Module** — OFX import, categorization, budgets, natural language queries
- [ ] **Phase 15: Autonomous Stock Trader (Paper)** — Alpaca paper trading, rules enforcement, 30-day run
- [ ] **Phase 16: Live Trading** — Live keys, human approval flow, weekly performance summary
- [ ] **Phase 17: Community & Polish** — Contributor docs, MODULE-SPEC.md, GitHub structure
- [ ] **Phase 18: Messaging Alternatives** — Business registration, Twilio/Vonage, Apple Messages for Business, receive-without-texting options
- [ ] **Phase 19: README & Licensing** — Keep README current as phases ship, audit dependency licenses, MIT vs Apache 2.0 vs AGPL
- [ ] **Phase 20: Pi-mono Upgrade Strategy** — Regression test harness for pi-adapter.ts, red/green migration, rollback strategy
- [x] **Phase 21: Production Recovery — Security Pipeline + Discord** — Restore InjectionFilter, OutputScanner, and Discord include deleted by commit 6cfb0d3 (completed 2026-04-11)
- [x] **Phase 22: Requirements Traceability Repair** — Execute Phase 08 scope (never run) + extend through Phase 10; fix checkboxes, Nyquist matrices, STATE.md count (completed 2026-04-11)
- [x] **Phase 23: Pi Harness /reset Route** — Add POST /reset to bridge.ts, restore configurable timeout_s; closes CORE-07 PARTIAL gap (completed 2026-04-11)
- [x] **Phase 24: Pentest Agent Wire + Missing Verification Artifacts** — Wire pentest-agent compose include (SEC-04); generate VERIFICATION.md for Phases 02, 05, 07 (completed 2026-04-11)
- [x] **Phase 25: v0.40 Pre-Beta Refactoring** — Eliminate duplicates (DUP-01–05), complete stubs (STUB-01–08), fix architecture contradictions (CONTRA-01–04), implement RD-01–RD-10 (completed 2026-04-11)
- [x] **Phase 26: Nyquist Validation Cleanup** — Create/repair VALIDATION.md for Phases 04, 06, 07, 10; add missing Discord subcommand test stubs (completed 2026-04-21)
- [x] **Phase 28: pf2e-module Skeleton + CORS** — pf2e-module FastAPI scaffold, sentinel-core proxy include, CORS for Foundry VTT (completed 2026-04-21)
- [x] **Phase 29: NPC CRUD + Obsidian Persistence** — `:pf npc create/update/show/relate/import` with Obsidian PUT/PATCH persistence (completed 2026-04-22)
- [x] **Phase 30: NPC Outputs** — Token-image generation, dialogue prompt extraction, NPC export (completed 2026-04-23)
- [x] **Phase 31: Dialogue Engine** — `:pf say` + multi-turn history, conversation persistence (completed 2026-04-23)
- [x] **Phase 32: Monster Harvesting** — `:pf harvest` with components, Medicine DCs, craftable item rendering (completed 2026-04-24)
- [x] **Phase 33: Rules Engine** — `:pf rule` PF2e Remaster rules Q&A with citation, generation, decline, and reuse-cache. D-05 reuse threshold calibrated 0.80→0.70 in Phase 33.1. (completed 2026-04-25)
- [x] **Phase 34: Session Notes** — Structured session-end notes to Obsidian with NPC/location auto-tagging, real-time event log, RecapView Discord button, LLM recap with skeleton fallback (completed 2026-04-25)
- [x] **Phase 35: Foundry VTT Event Ingest** — Live event stream from Foundry → Sentinel for context awareness (completed 2026-04-25)
- [ ] **Phase 36: Foundry NPC Pull Import** — Import existing Foundry NPCs into the Sentinel vault
- [ ] **Phase 37: PF2E Per-Player Memory** — Per-player vault namespace, onboarding, recall, canonization, and deterministic Foundry chat memory projection (combines Player Interaction Vault + Foundry Chat Memory PRDs)
- [x] **Phase 38: PF2E Multi-Step Onboarding Dialog** — Stateful conversational onboarding flow for `:pf player start` (completed 2026-05-10)
- [x] **Phase 39: Extract the Recall Module** — Retrieval becomes a first-class `Recall` module returning `RecalledContext`; `MessageProcessor` and `GET /context/{user_id}` both delegate to it (completed 2026-06-11)
- [x] **Phase 40: Semantic Recall** — `RetrievalStrategy` seam with `KeywordRecall` + `SemanticRecall`; sweeper embeddings become live retrieval data via RRF hybrid merge (completed 2026-06-11)
- [x] **Phase 41: Typed SessionSummary + Retention** — Typed `SessionSummary` + tunable `RetentionPolicy`; sessions older than the hot window recalled via index instead of dropped (completed 2026-06-12)
- [x] **Phase 42: First-Class exo Provider** — Register exo as an independently-configured LLM provider alongside LM Studio in the Phase 4 framework (own env vars, explicit selection, LM-Studio↔exo fallback); retire the debug-time `LMSTUDIO_*` hijack and hardcoded exo model default (completed 2026-07-05)
- [ ] **Phase 43: Embeddings Through Sentinel** — Route pf2e-module embeddings/RAG retrieval through core + wire a non-exo embeddings backend; also restores core's Phase-40 semantic recall (broken when embedding against exo)
- [x] **Phase 44: Vault Namespace + Taxonomy Foundation** — Three-space vault (self/notes/ops/inbox/templates/) + PARA taxonomy supersedes flat-7; fixes the recall carrier-allowlist and sweeper inbox-skip silent-regression traps in the same phase (completed 2026-07-06)
- [x] **Phase 45: Note-Quality Schema + Graph Analysis** — `_schema` footer blocks, claim titles, wikilinks, lazy MOC/hub notes; `:graph`/`:stats`/`:check` backed by a `links-index.json` sidecar (completed 2026-07-06)
- [x] **Phase 46: 6 Rs Pipeline Orchestrator** — Real background orchestration (cloned from the sweeper's shape) for `:capture`/`:seed`/`:ralph`/`:pipeline`/`:reweave`/`:rethink`, with concurrency guard and explicit outcome reporting (completed 2026-07-06)
- [x] **Phase 47: Migration Cutover + Hardening** — Backfill existing flat-7 notes into PARA/`_schema` with wikilinks intact; MEM-0x + command-surface regression ledger verified green; full 404+ suite stays green (completed 2026-07-07)
- [x] **Phase 48: Module Scaffold + Shared Vault Client** — Standalone `music-module` Docker service registers with Core; duplicated ObsidianClient consolidated into `sentinel_shared` (completed 2026-08-01)
- [ ] **Phase 49: Core Practice + Lesson Logging** — `:music log`/`:music lesson` write structured, sweeper-safe practice and lesson notes with deterministic piece slugs
- [ ] **Phase 50: Idea Capture** — `:music idea` captures structured chord/melody ideas with reserved Discogs fields
- [ ] **Phase 51: Deterministic Practice-History Query + Ambient Recall** — Exact aggregate history answers from a dedicated query engine, plus an optional feature-flagged ambient-Recall path
- [ ] **Phase 52: Practice-Routine Builder** — History-adaptive, pedagogy-grounded routines constrained by AI-SPEC.md to structural planning only
- [ ] **Phase 53: ListenBrainz Integration (Stretch)** — Feature-flagged async listening-history poller, never load-bearing on core logging
- [ ] **Phase 54: Discogs Integration (Stretch)** — Feature-flagged wantlist writes + similarity-search suggestions, never load-bearing on core logging
- [ ] **Phase 55: Audio Tools** — Metronome, tuner, DSP analysis, and audio-to-notation transcription
- [ ] **Phase 56: DAW Project Integration** — Parse DAW project files into practice/idea notes
- [ ] **Phase 57: Gamification** — Achievement badges and goal/challenge tracking

## Phase Details

### Phase 1: Core Loop

**Goal**: End-to-end core message loop — a user message goes in, an AI response comes back, system is containerized with Docker Compose include pattern.
**Depends on**: Nothing (first phase)
**Requirements**: CORE-01, CORE-02, CORE-03, CORE-04, CORE-05, CORE-06, CORE-07
**Success Criteria** (what must be TRUE):

  1. `docker compose up` starts Pi harness + Sentinel Core in one command
  2. POST /message returns an AI-generated response end-to-end
  3. Token guard rejects oversized messages with HTTP 422
  4. Pi harness respawns automatically if the subprocess crashes

**Plans**: 3 plans

Plans:

- [x] 01-01: Wave 0 scaffolding — Docker Compose include pattern, Python project, test stubs
- [x] 01-02: Pi harness container — Fastify bridge, pi-adapter.ts, JSONL protocol
- [x] 01-03: Sentinel Core FastAPI — POST /message, token guard, LM Studio client, 11 tests

### Phase 2: Memory Layer

**Goal**: The Sentinel remembers. Before answering, it reads user context from Obsidian. After answering, it writes a session summary. A second conversation can reference what happened in the first.
**Depends on**: Phase 1
**Requirements**: MEM-01, MEM-02, MEM-03, MEM-04, MEM-05, MEM-06, MEM-07, MEM-08
**Success Criteria** (what must be TRUE):

  1. Obsidian health check detects when vault is unavailable and Core degrades gracefully (no crash)
  2. User context file is retrieved and injected into the Pi prompt before each response
  3. Session summary is written to Obsidian after each interaction
  4. A second conversation with the same user_id can demonstrate a specific detail from a prior session
  5. Token budget ceiling enforced — context injection never exceeds configured limit
  6. Write-selectivity threshold documented and enforced

**Plans**: 2 plans

Plans:

- [x] 02-01-PLAN.md — Wave 1: ObsidianClient, config/models/main.py wiring, bridge.ts messages array, test scaffolding
- [x] 02-02-PLAN.md — Wave 2: POST /message Phase 2 flow — context injection, BackgroundTasks write, token budget

### Phase 3: Interfaces

**Goal**: The Sentinel is reachable from Discord and Apple Messages. All Core endpoints require authentication.
**Depends on**: Phase 2
**Requirements**: IFACE-01, IFACE-02, IFACE-03, IFACE-04, IFACE-05, IFACE-06
**Success Criteria** (what must be TRUE):

  1. Discord bot responds in threads with deferred acknowledgement within 3s
  2. Apple Messages bridge functional as tier-2 interface (feature-flagged)
  3. X-Sentinel-Key required on all non-health Core endpoints
  4. Message Envelope format stable and all interfaces conform to it

**Plans**: 3 plans

Plans:

- [x] 03-01-PLAN.md — Wave 1: APIKeyMiddleware in sentinel-core, test_auth.py (4 tests), update 31 existing tests with X-Sentinel-Key header
- [x] 03-02-PLAN.md — Wave 2: Discord bot container — bot.py, Dockerfile, compose.yml, /sentask slash command with defer+thread+Core call
- [x] 03-03-PLAN.md — Wave 3: Apple Messages bridge — bridge.py (SQLite ROWID polling), launch.sh, README.md (Full Disk Access docs)

### Phase 4: AI Provider

**Goal**: Provider configuration via env vars. Multiple providers switchable. Retry logic and fallback.
**Depends on**: Phase 3
**Requirements**: PROV-01, PROV-02, PROV-03, PROV-04, PROV-05
**Success Criteria** (what must be TRUE):

  1. Switch from LM Studio to Claude API by changing only env vars
  2. Failed Pi calls retry 3 times with exponential backoff before failing
  3. When LM Studio unavailable, Core routes to Claude API automatically
  4. Model registry maps model names to context window sizes

**Plans**: 4 plans

Plans:

- [x] 04-01-PLAN.md — Wave 1: pyproject.toml deps (litellm>=1.83.0, tenacity, anthropic), Settings provider env vars, models-seed.json
- [x] 04-02-PLAN.md — Wave 2: AIProvider Protocol (base.py), LiteLLMProvider with tenacity retry, Ollama/LlamaCpp stubs, delete LMStudioClient
- [x] 04-03-PLAN.md — Wave 3: ModelRegistry (hybrid live-fetch + seed), ProviderRouter (ConnectError-only fallback)
- [x] 04-04-PLAN.md — Wave 4: Wire main.py lifespan + message.py, update tests, full suite green

### Phase 5: AI Security

**Goal:** Audit the Sentinel for AI-specific attack surfaces — prompt injection via Obsidian vault content, user messages, or session notes; jailbreak patterns reaching the model; sensitive data leakage in context; and other OWASP LLM Top 10 risks. Harden accordingly.
**Depends on:** Phase 2
**Requirements:** SEC-01, SEC-02, SEC-03, SEC-04
**Success Criteria** (what must be TRUE):

  1. Prompt injection attack surface documented and mitigations in place
  2. Sensitive data (API keys, personal context) does not leak through model responses
  3. OWASP LLM Top 10 checklist reviewed and findings addressed
  4. Jailbreak resistance baseline documented

**Plans:** 3 plans

Plans:

- [x] 05-01-PLAN.md — Wave 1: InjectionFilter service + tests, OutputScanner service + tests, OWASP LLM Top 10 checklist
- [x] 05-02-PLAN.md — Wave 2: Wire InjectionFilter + OutputScanner into main.py lifespan and POST /message pipeline
- [x] 05-03-PLAN.md — Wave 3: Pen test agent container (garak + ofelia), docker-compose.yml include entry

### Phase 6: Discord Deployment Regression Fix

**Goal:** Restore the Discord container to the live docker-compose.yml. The include was verified uncommented at Phase 3 close but was commented out during Phase 5 work. `docker compose up` must start the Discord bot.
**Depends on:** Phase 5
**Gap Closure:** Closes IFACE-02, IFACE-03, IFACE-04 regression; restores cross-phase integration from docker-compose.yml root to interfaces/discord/compose.yml
**Requirements:** IFACE-02, IFACE-03, IFACE-04
**Success Criteria** (what must be TRUE):

  1. `docker compose up` starts the Discord bot container without manual intervention
  2. A Discord message receives an AI response end-to-end
  3. Slash command deferred acknowledgement completes within 3 seconds

**Plans:** 2 plans

Plans:

- [x] 06-01-PLAN.md — Wave 1: Uncomment discord include in docker-compose.yml
- [x] 06-02-PLAN.md — Wave 2: Integration test for IFACE-02/03/04 + DISCORD_TEST_CHANNEL_ID in .env.example

### Phase 7: Phase 2 Verification + MEM-08 + MEM-05 Warm Tier

**Goal:** Close the three Phase 2 open items: generate the missing VERIFICATION.md artifact, wire search_vault() into the production message pipeline (satisfies MEM-08 and activates the warm tier for MEM-05), and confirm tiered retrieval is actually functional end-to-end.
**Depends on:** Phase 5
**Gap Closure:** Closes Phase 2 VERIFICATION.md blocker; closes MEM-08 (search abstraction with production callers); closes MEM-05 warm tier gap (search_vault wired, not just defined)
**Requirements:** MEM-05, MEM-08
**Success Criteria** (what must be TRUE):

  1. Phase 2 VERIFICATION.md exists and passes gsd-verifier checks
  2. search_vault() is called from the production message pipeline (warm tier active)
  3. Hot → warm tier escalation path exercised in at least one test
  4. MEM-08 checkbox updated to `[x]` in REQUIREMENTS.md

**Plans:** TBD

### Phase 8: Requirements Traceability Repair (SUPERSEDED)

**Status:** SUPERSEDED by Phase 22. Phase 08 has only a CONTEXT.md — no PLAN.md, SUMMARY.md, or VERIFICATION.md were ever produced. Phase 22 executes this scope extended through Phase 10.
**Goal:** Make REQUIREMENTS.md an accurate, complete record of the milestone. Fix all stale checkboxes and run Nyquist validation on the three non-compliant phases.
**Depends on:** Phase 6, Phase 7

### Phase 9: Tech Debt Cleanup

**Goal:** Fix code quality issues identified in the v1.0 audit. Must be resolved before implementing any new features.
**Depends on:** Phase 6, Phase 7
**Gap Closure:** Closes 2 medium/low severity tech debt items from audit
**Requirements:** — (no new requirements; correctness fixes to existing code)
**Success Criteria** (what must be TRUE):

  1. `message.py` bare `except Exception` replaced with targeted exception handling — `KeyError` on malformed Pi JSON surfaces as a protocol error, not a silent fallthrough to ai_provider
  2. Dead method `send_prompt()` removed from `pi_adapter.py`; no callers existed, deletion confirmed by grep

**Plans:** TBD

### Phase 10: Knowledge Migration Tool

**Goal:** Build a migration pipeline that ingests data from existing personal knowledge systems (Notion, Roam Research, Logseq, legacy Obsidian vaults, nanoclaw, etc.), classifies and categorizes content, presents it for user review, then restructures it to match Sentinel vault conventions.
**Depends on:** Phase 9
**Requirements:** TBD
**Success Criteria** (what must be TRUE):

  1. Source data from at least one system (Notion JSON export or Logseq markdown) parsed without data loss
  2. Classified content presented for user review in batches via Discord before any vault write
  3. Approved items written to correct Sentinel vault paths with proper frontmatter
  4. Duplicate detection prevents re-importing already-present content
  5. Dry-run mode shows what would be written without committing

**Plans:** TBD

### Phase 11: Pathfinder 2e Module

**Goal**: Deliver the first module under the Path B contract. A FastAPI container that registers with sentinel-core via POST /modules/register at startup, exposes NPC management and session note endpoints, and is added to the stack via a single `docker compose --profile pathfinder` entry. This is the v0.5 reference implementation for all future modules.
**Depends on**: Phase 9
**Requirements**: PF2E-01, PF2E-02, PF2E-03, PF2E-04, PF2E-05
**Success Criteria** (what must be TRUE):

  1. NPC created via interface, saved to `/pathfinder/npcs/{name}.md`
  2. NPC queried and details returned accurately
  3. Session note captured and structured correctly in vault
  4. Dialogue generated in-character for a named NPC
  5. Module added to system via single compose include entry

**Plans**: TBD

### Phase 12: Music Lesson Module

**Goal**: Practice journal. Log sessions, query history in natural language.
**Depends on**: Phase 9
**Requirements**: MUSIC-01, MUSIC-02, MUSIC-03
**Success Criteria** (what must be TRUE):

  1. Practice session logged via Discord, written to `/music/practice-log/{date}.md`
  2. Natural language query ("what did I work on last week?") returns accurate answer
  3. `/music/` vault structure established and documented

**Plans**: TBD

### Phase 13: Coder Interface

**Goal**: Separate coding environment, cloud routing for heavy tasks, module scaffolding generator.
**Depends on**: Phase 9
**Requirements**: CODER-01, CODER-02, CODER-03
**Success Criteria** (what must be TRUE):

  1. Coder Pi environment isolated from production Sentinel
  2. Heavy tasks route to Claude API based on configurable threshold
  3. User can request a new module stub and receive a populated directory

**Plans**: TBD

### Phase 14: Personal Finance Module

**Goal**: OFX import, AI categorization with learning, budget alerts, natural language queries, monthly reports.
**Depends on**: Phase 9
**Requirements**: FIN-01, FIN-02, FIN-03, FIN-04, FIN-05, FIN-06, FIN-07, FIN-08
**Success Criteria** (what must be TRUE):

  1. OFX file imported via Discord, duplicates skipped across imports
  2. Transactions AI-categorized; user corrections learned for future imports
  3. Budget thresholds trigger alerts
  4. Natural language spending query returns accurate answer
  5. Recurring charges identified; new ones flagged
  6. Monthly summary auto-generated at month end

**Plans**: TBD

### Phase 15: Autonomous Stock Trader (Paper)

**Goal**: 30-day paper trading run. Personal rules enforced. Full rationale audit trail.
**Depends on**: Phase 9
**Requirements**: TRADE-01, TRADE-02, TRADE-03, TRADE-04, TRADE-05, TRADE-06, TRADE-07
**Success Criteria** (what must be TRUE):

  1. Alpaca paper trades placed and queried via alpaca-py
  2. Rules file read before every decision; rules check included in rationale
  3. Watchlist research loop writes thesis notes per ticker
  4. Pre-trade validation enforces PDT counter, position size, daily trade limits
  5. Emergency stop halts all activity immediately
  6. 30-day run completed with human-readable logs

**Plans**: TBD

### Phase 16: Live Trading

**Goal**: Live trading with human approval gate. Separate keys, weekly performance summary.
**Depends on**: Phase 15 (30-day paper run complete)
**Requirements**: TRADE-08, TRADE-09, TRADE-10
**Success Criteria** (what must be TRUE):

  1. Live and paper API keys use distinct env var names (no accidental cross-wiring)
  2. Trade proposals sent via interface; execution waits for YES confirmation
  3. Weekly P&L summary delivered to user and written to Obsidian

**Plans**: TBD

### Phase 17: Community & Polish

**Goal**: Open for contributors. Documented setup, module spec, GitHub structure.
**Depends on**: Phase 16
**Requirements**: COMM-01, COMM-02, COMM-03
**Success Criteria** (what must be TRUE):

  1. New contributor can set up the system from README alone
  2. MODULE-SPEC.md complete — new module authors have a clear contract
  3. GitHub repo has labeled issues, PR template, accurate README

**Plans**: TBD

### Phase 18: Messaging Alternatives

**Goal:** Evaluate and implement alternatives to the personal Apple Messages bridge — business SMS/iMessage registration, dedicated number options, or cross-platform messaging that doesn't require texting a personal number first.
**Depends on:** Phase 9
**Requirements:** TBD
**Success Criteria** (what must be TRUE):

  1. Options evaluated: Apple Messages for Business, Twilio/Vonage, WhatsApp Business API
  2. Chosen option implemented as a Sentinel interface container
  3. Receive-without-texting-first capability confirmed working

**Plans:** TBD

### Phase 19: README & Licensing

**Goal:** Keep README.md accurate as phases ship and lock in the right open-source license given the dependency stack (pi-mono, discord.py, alpaca-py) and potential contributor community.
**Depends on:** Phase 16
**Requirements:** TBD
**Success Criteria** (what must be TRUE):

  1. License chosen and committed (MIT, Apache 2.0, or AGPL) with rationale documented
  2. Dependency license audit complete — no incompatibilities
  3. README covers setup, architecture, and interface configuration accurately for the shipped phases
  4. CONTRIBUTING.md and CODE_OF_CONDUCT.md present (can be stubs ahead of Phase 17)

**Plans:** TBD

### Phase 20: Pi-mono Upgrade Strategy

**Goal:** Safe, repeatable process for adopting new pi-mono releases — regression test suite for the JSONL RPC adapter, red/green parallel validation, and documented rollback path.
**Depends on:** Phase 13
**Requirements:** TBD
**Success Criteria** (what must be TRUE):

  1. Regression test harness covers pi-adapter.ts RPC protocol (mock pi subprocess, verify JSONL contract)
  2. Red/green migration: old and new versions run in parallel, outputs compared before cutover
  3. Rollback procedure documented and tested
  4. Upgrade CI workflow: pin → test → promote

**Plans:** TBD

### Phase 21: Production Recovery — Security Pipeline + Discord

**Goal:** Restore the production system to a working state after commit 6cfb0d3 deleted the security pipeline and Discord include. POST /message must handle requests without AttributeError, InjectionFilter and OutputScanner must be wired into the lifespan, and the Discord container include must be active in docker-compose.yml.
**Depends on:** Phase 6
**Gap Closure:** Closes production regression introduced by 6cfb0d3; restores SEC-01, SEC-02, IFACE-02, IFACE-03, IFACE-04
**Requirements:** SEC-01, SEC-02, CORE-03, IFACE-02, IFACE-03, IFACE-04
**Status:** COMPLETE (verified 2026-04-11, 7/7 truths verified)
**Plans:** 1 plan

Plans:

- [x] 21-01-PLAN.md — Restore InjectionFilter, OutputScanner, Discord include; 107 tests passing

### Phase 22: Requirements Traceability Repair

**Goal:** Execute the work originally scoped for Phase 08 (never run). Repair all stale documentation artifacts so that REQUIREMENTS.md, PROJECT.md, per-phase VALIDATION.md files, and STATE.md accurately reflect what has actually been shipped through Phases 1–10.
**Depends on:** Phase 21
**Gap Closure:** Closes GAP-03 from v0.1-v0.4 milestone audit; supersedes Phase 08
**Requirements:** (documentation only — no new requirements)
**Success Criteria** (what must be TRUE):

  1. REQUIREMENTS.md checkboxes reflect actual Phase 1–10 completion state
  2. PROJECT.md phase checkboxes match actual completed phases
  3. 01-VALIDATION.md and 03-VALIDATION.md have nyquist_compliant: true with Nyquist matrices
  4. STATE.md completed_phases count accurate
  5. 08-CONTEXT.md annotated as superseded by Phase 22

**Plans:** 2 plans

Plans:

- [ ] 22-01-PLAN.md — Restore REQUIREMENTS.md (2B-01..06), fix STATE.md count, annotate 08-CONTEXT.md
- [ ] 22-02-PLAN.md — Restore PROJECT.md, create 01-VALIDATION.md and 03-VALIDATION.md with Nyquist matrices

### Phase 23: Pi Harness /reset Route

**Goal:** Add a `POST /reset` route to `bridge.ts` so that `pi_adapter.py`'s reset-after-exchange call succeeds (200) instead of silently returning 404. Without this, the Pi harness accumulates full session history across every exchange, risking LM Studio RAM exhaustion after approximately 5 calls.
**Depends on:** Phase 22
**Gap Closure:** Closes GAP-04; completes CORE-07 (currently PARTIAL)
**Requirements:** CORE-07
**Success Criteria** (what must be TRUE):

  1. POST /reset returns HTTP 200 with `{ status: 'ok' }`
  2. Pi subprocess receives `{"type":"new_session"}` on each reset call
  3. pi_adapter.py reset_session() confirmed calling correct URL
  4. configurable timeout_s restored with PI_TIMEOUT_S env var support
  5. Integration test for /reset passes

**Plans:** TBD

### Phase 24: Pentest Agent Wire + Missing Verification Artifacts

**Goal:** Wire the pentest agent into `docker-compose.yml` (SEC-04) and generate missing VERIFICATION.md artifacts for Phases 02, 05, and 07.
**Depends on:** Phase 21, Phase 22
**Gap Closure:** Closes GAP-05 (SEC-04 compose wire), GAP-06 (missing VERIFICATION.md for phases 02/05/07)
**Requirements:** SEC-04
**Success Criteria** (what must be TRUE):

  1. security/pentest-agent/compose.yml active include in docker-compose.yml
  2. No service name conflicts or port conflicts
  3. 02-VERIFICATION.md created for Phase 02 (Memory Layer)
  4. 05-VERIFICATION.md created for Phase 05 (AI Security)
  5. 07-VERIFICATION.md created for Phase 07 (MEM-08/Warm Tier)

**Plans:** TBD

### Phase 25: v0.40 Pre-Beta Refactoring

**Goal:** Eliminate all duplicates (DUP-01–05), complete all stubs (STUB-01–08), fix architecture contradictions (CONTRA-01–04), and implement RD-01 through RD-10 as defined in V040-REFACTORING-DIRECTIVE.md. Ships when all 10 acceptance criteria in Section 10 are true.
**Depends on:** Phase 23, Phase 24
**Requirements:** SEC-04
**Success Criteria** (what must be TRUE):

  1. `grep -rn "def call_core"` returns 0 results in interfaces/
  2. `grep -rn "NotImplementedError"` returns 0 results in app/
  3. `pytest` in sentinel-core exits 0; `vitest run` in pi-harness exits 0
  4. All test files listed in V040-REFACTORING-DIRECTIVE.md §9 exist and pass
  5. `docker compose config` succeeds with no warnings
  6. `security/pentest/jailbreak_baseline.py` passes; SEC-04 checkbox checked in REQUIREMENTS.md
  7. Every architecture contradiction in V040-REFACTORING-DIRECTIVE.md §4 resolved (docs match code)
  8. `shared/sentinel_client.py` exists and is imported by both interfaces; no inline `call_core()` remains
  9. All 10 directives (RD-01–RD-10) implemented per V040-REFACTORING-DIRECTIVE.md §5
  10. Route registry matches §7 exactly: 4 routes in sentinel-core, 3 in pi-harness

**Plans:** 4/4 plans complete

### Phase 26: Nyquist Validation Cleanup

**Goal:** Bring Nyquist compliance to the 4 phases that shipped without it — create VALIDATION.md for Phases 04 and 06, repair the non-compliant VALIDATION.md files for Phases 07 and 10, and add the two missing Phase 10 bot subcommand test stubs. Closes all remaining LOW-severity tech debt from the v0.1–v0.4 audit.
**Depends on:** Phase 22, Phase 25
**Gap Closure:** Closes Nyquist tech debt from v0.1–v0.4 audit (phases 04, 06, 07, 10); closes missing test stubs for 2B-01 and 2B-03
**Requirements:** — (quality/documentation only; no new feature requirements)
**Success Criteria** (what must be TRUE):

  1. `04-VALIDATION.md` exists with `nyquist_compliant: true` and a Nyquist test matrix
  2. `06-VALIDATION.md` exists with `nyquist_compliant: true` and a Nyquist test matrix
  3. `07-VALIDATION.md` updated: `nyquist_compliant: true`, `status: complete`
  4. `10-VALIDATION.md` updated: `nyquist_compliant: true`, `status: complete`
  5. `test_subcommands.py` and `test_thread_persistence.py` expanded; 12 tests pass

**Status:** COMPLETE (verified 2026-04-21, 5/5 must-haves, human UAT passed)
**Plans:** 3/3 plans complete

Plans:

- [x] 26-01-PLAN.md — Discord test suite expansion (4 unit tests + 1 integration stub, conftest fixture)
- [x] 26-02-PLAN.md — Repair 07-VALIDATION.md and 10-VALIDATION.md (Nyquist compliance)
- [x] 26-03-PLAN.md — Create 04-VALIDATION.md and 06-VALIDATION.md from scratch

---

## Milestone v0.5 — The Dungeon

### Phase 28: pf2e-module Skeleton + CORS

**Goal:** Stand up the pf2e-module FastAPI container, register it with Sentinel Core's module gateway, and add CORS middleware to Core — proving the Path B module pattern with a health check and unlocking all downstream phases.
**Depends on:** Phase 26 / Phase 27
**Requirements:** MOD-01, MOD-02
**Success Criteria** (what must be TRUE):

  1. `docker compose --profile pf2e up` starts pf2e-module container without errors
  2. `POST /modules/register` from pf2e-module succeeds at startup; `GET /modules` returns `pathfinder` in the list
  3. `GET /modules/pathfinder/healthz` returns 200 via Core proxy
  4. Foundry browser `fetch()` to Sentinel Core with `X-Sentinel-Key` does not fail with a CORS error
  5. `allow_origins` in CORSMiddleware uses an explicit LAN IP list (not wildcard — wildcard blocks credential headers)

**Status:** ✅ COMPLETE (2026-04-21)
**Plans:** 3 plans (28-01 module skeleton + register, 28-02 CORS, 28-03 healthz proxy)

### Phase 29: NPC CRUD + Obsidian Persistence

**Goal:** Create, update, query, relate, and bulk-import NPCs via Discord commands, with all NPC data persisted as structured YAML-frontmatter notes under `mnemosyne/pf2e/npcs/`.
**Depends on:** Phase 28
**Requirements:** NPC-01, NPC-02, NPC-03, NPC-04, NPC-05
**Success Criteria** (what must be TRUE):

  1. `/pf npc create` creates an Obsidian note at `mnemosyne/pf2e/npcs/{slug}.md` with YAML frontmatter
  2. `/pf npc update` surgically PATCHes the note frontmatter without overwriting prose sections
  3. `/pf npc show` returns a Discord embed with NPC summary
  4. NPC note includes a `relationships:` frontmatter block after `/pf npc relate`
  5. Bulk import from a Foundry actor list JSON creates corresponding Obsidian notes for each actor

**Status:** ✅ COMPLETE (2026-04-22)
**Plans:** 5 plans (29-01..05 covering CRUD endpoints, Discord wiring, relations, bulk import)

### Phase 30: NPC Outputs

**Goal:** Produce all four NPC output formats from a stored Obsidian NPC profile: Foundry VTT PF2e actor JSON, Midjourney token prompt text, formatted stat block, and PDF stat card.
**Depends on:** Phase 29
**Requirements:** OUT-01, OUT-02, OUT-03, OUT-04
**Success Criteria** (what must be TRUE):

  1. `:pf npc export <name>` attaches a `.json` file; imported into Foundry VTT without errors
  2. Exported JSON passes Foundry PF2e actor schema validation (schema derived from live actor export)
  3. `:pf npc token <name>` returns a copyable `/imagine` prompt string in Discord
  4. `:pf npc stat <name>` returns a formatted stat block as a Discord embed
  5. `:pf npc pdf <name>` attaches a printable PDF stat card

**Status:** ✅ COMPLETE (2026-04-23)
**Plans:** 3 plans (30-01 helper modules + RED tests, 30-02 endpoints + REGISTRATION_PAYLOAD, 30-03 Discord bot wiring)
**Tests:** 23 module tests + 19 Discord subcommand tests + 12 shared client tests, all green

### Phase 31: Dialogue Engine

**Goal:** Enable in-character NPC dialogue grounded in Obsidian profiles, with persistent mood state and support for multi-NPC scenes.
**Depends on:** Phase 29
**Requirements:** DLG-01, DLG-02, DLG-03
**Success Criteria** (what must be TRUE):

  1. `/pf say [npc] party says [X]` returns an in-character reply that reflects the NPC's documented personality
  2. Mood state is stored in NPC frontmatter and updated after significant interactions
  3. An aggressive encounter shifts mood toward hostile; a successful persuasion shifts toward friendly
  4. `/pf scene [npc1] [npc2] party says [X]` returns distinct replies from each NPC in their own voice

**Status:** ✅ COMPLETE (2026-04-23)
**Plans:** 5 plans (31-01..05 covering dialogue endpoint, mood persistence, multi-NPC scenes, Discord wiring)

### Phase 32: Monster Harvesting

**Goal:** Given a killed monster, produce a complete harvest report: components, Medicine DCs, craftable items with Crafting DCs, and PF2e vendor values — with batch support for multi-monster encounters.
**Depends on:** Phase 28
**Requirements:** HRV-01, HRV-02, HRV-03, HRV-04, HRV-05, HRV-06
**Success Criteria** (what must be TRUE):

  1. `/pf harvest [monster]` returns at least one harvestable component with a Medicine DC
  2. Each component lists craftable outputs (potion/poison/armor) with item level and gp/sp/cp value
  3. Each craftable item includes a Crafting skill DC
  4. For monsters not in the harvest tables, AI-generated components are marked `[GENERATED — verify]`
  5. `/pf harvest [m1] [m2] [m3]` returns an aggregated report covering all monsters

**Status:** ✅ COMPLETE (2026-04-24)
**Plans:** 5 plans (32-01..05 covering harvest engine, Medicine DC, craftable items, Discord dispatch, live UAT)
**Tests:** 89 unit + 38 module + 17/17 live UAT, all green

### Phase 33: Rules Engine

**Goal:** Answer PF2e Remaster rules questions with sourced citations, reason from rules when no direct source exists, persist every ruling to Obsidian, and decline pre-Remaster or PF1 queries.
**Depends on:** Phase 28
**Requirements:** RUL-01, RUL-02, RUL-03, RUL-04
**Success Criteria** (what must be TRUE):

  1. `/pf rules [question]` returns a ruling with a `[SOURCED: ...]` citation for a documented mechanic
  2. An edge-case question returns a ruling marked `[GENERATED — verify]` with reasoning shown
  3. The ruling is saved to `mnemosyne/pf2e/rulings/` with `verified: false` frontmatter
  4. A second identical question returns the cached ruling from Obsidian, not a new LLM call
  5. A PF1 or pre-Remaster query returns a clear decline message explaining the scope constraint

**Status:** ✅ COMPLETE (2026-04-25)
**Plans:** 5 plans (33-01 RED scaffolding, 33-02 pure transforms + corpus, 33-03 LLM adapters + threshold calibration, 33-04 HTTP routes + lifespan, 33-05 Discord bot + live UAT) + Phase 33.1 D-05 calibration gap-closure
**Tests:** 142/142 pathfinder pytest + 48/48 discord pytest + 17/17 live UAT + 16/16 in-Discord visual UAT, all green
**Notes:** D-05 reuse threshold calibrated 0.80→0.70 (F1-max) in Phase 33.1 after live UAT-8 surfaced empirical mismatch. Two bugs caught + fixed by live UAT (litellm provider prefix in embed_texts, docker compose exec name resolution).

### Phase 34: Session Notes

**Goal:** Capture structured session notes to Obsidian at session end, with auto-tagging of NPC and location links and a real-time event log with timestamps.
**Depends on:** Phase 29
**Requirements:** SES-01, SES-02, SES-03
**Success Criteria** (what must be TRUE):

  1. `/pf session end` writes a note to `mnemosyne/pf2e/sessions/YYYY-MM-DD.md` with recap, NPCs, decisions
  2. NPC names in the session note are wiki-linked to their `mnemosyne/pf2e/npcs/` pages
  3. `/pf session log [event]` appends a timestamped entry to the active session log
  4. Session notes use a consistent template structure across multiple sessions

**Status:** ✅ COMPLETE (2026-04-25)
**Plans:** 5/5 plans complete
**Tests:** 22/22 session unit + 8/8 integration + 50/50 Discord + 9/9 live UAT, all green
Plans:

- [x] 34-01-PLAN.md — Wave 0 RED test scaffolding (unit stubs, integration stubs, conftest, UAT)
- [x] 34-02-PLAN.md — Wave 1 session pure helpers + ObsidianClient.patch_heading + config settings
- [x] 34-03-PLAN.md — Wave 2 FastAPI session route (5-verb router) + LLM helpers
- [x] 34-04-PLAN.md — Wave 3 main.py registration + lifespan wiring + compose.yml env vars
- [x] 34-05-PLAN.md — Wave 4 bot.py Discord wiring (_PF_NOUNS, session branch, RecapView)

### Phase 35: Foundry VTT Event Ingest

**Goal:** A Foundry VTT JavaScript module hooks into chat messages and dice rolls, POSTs events to Sentinel Core, and receives Discord responses with roll interpretations.
**Depends on:** Phase 28
**Requirements:** FVT-01, FVT-02, FVT-03
**Success Criteria** (what must be TRUE):

  1. Foundry module installs from a zip and activates without console errors in Foundry v14+
  2. A chat message with the trigger prefix POSTs to `POST /modules/pathfinder/foundry/event` successfully
  3. A dice roll result in Foundry chat produces a hit/miss/DC interpretation in the DM's Discord channel
  4. `X-Sentinel-Key` is stored in Foundry world settings (GM-only) and sent on every POST
  5. Module declares explicit `compatibility.verified` for the installed Foundry version

**Status:** COMPLETE (2026-04-25) — all 6 plans done, FVT-01..03 requirements satisfied
**Plans:** 6 plans (6/6 complete)

Plans:

- [x] 35-01-PLAN.md — Wave 0 RED test stubs (test_foundry.py + test_discord_foundry.py + conftest gold())
- [x] 35-02-PLAN.md — Wave 1 Python backend (app/foundry.py helpers + app/routes/foundry.py + config.py)
- [x] 35-03-PLAN.md — Wave 1 Discord bot internal listener (aiohttp server + build_foundry_roll_embed)
- [x] 35-04-PLAN.md — Wave 3 main.py wiring (REGISTRATION_PAYLOAD + StaticFiles + lifespan + compose env)
- [x] 35-05-PLAN.md — Wave 4 Foundry JS module (module.json + sentinel-connector.js + package.sh + UAT)
- [x] 35-06-PLAN.md — Wave 5 Forge connectivity gap closure (webhook-first fallback + PNACORSMiddleware)

### Phase 36: Foundry NPC Pull Import

**Goal:** Enable the Foundry VTT module to pull NPC actor JSON directly from Sentinel — one click imports the actor into the world with no file attachment or copy-paste.
**Depends on:** Phase 30, Phase 35
**Requirements:** FVT-04
**Success Criteria** (what must be TRUE):

  1. `GET /modules/pathfinder/npcs/{slug}/foundry-actor` returns valid PF2e actor JSON
  2. The Foundry module presents an "Import from Sentinel" button in the actor directory
  3. Clicking the button imports the NPC actor directly into the Foundry world without errors
  4. The imported actor is identical in content to the Phase 30 file-attachment export

**Status:** In progress
**Plans:** 3 plans

Plans:

- [ ] 36-01-PLAN.md — Wave 0 RED test stubs (test_npcs.py, 7 tests covering FVT-04a..f)
- [ ] 36-02-PLAN.md — Wave 1 Python backend (routes/npcs.py + main.py wiring — CORS fix, router, REGISTRATION_PAYLOAD, lifespan)
- [ ] 36-03-PLAN.md — Wave 2 Foundry JS module (SentinelNpcImporter dialog + renderActorDirectory hook + module.json 1.1.0 + zip)

### Phase 37: PF2E Per-Player Memory

**Goal:** Players can capture notes, questions, and per-NPC knowledge during PF2E sessions into per-player vault namespaces, with deterministic recall and idempotent Foundry chat projection. Combines Player Interaction Vault (capture/recall/onboarding/canonization) and Foundry Chat Memory (post-import player-map and NPC-history projection) into one shared `mnemosyne/pf2e/players/{slug}/` schema so the two writers don't collide.
**Depends on:** Phase 29 (NPC CRUD), Phase 35 (Foundry event ingest), Phase 36 (Foundry import flow)
**Requirements:** PVL-01, PVL-02, PVL-03, PVL-04, PVL-05, PVL-06, PVL-07, FCM-01, FCM-02, FCM-03, FCM-04, FCM-05
**Source PRDs:**

- `docs/plans/PF2E-Player-Interaction-Vault-Plan.md`
- `docs/plans/PF2E-Foundry-Chat-Memory-Plan.md`
- `docs/plans/PF2E-Per-Player-Memory-Combined.md` (merged express PRD)

**Success Criteria** (what must be TRUE):

  1. First player interaction triggers onboarding and persists `profile.md` (character name, preferred name, style preset)
  2. `:pf player note|ask|npc|recall|todo|style|canonize` commands write/read to per-player paths with no cross-player leakage (`start` triggers onboarding implicitly on first use)
  3. Player recall returns concise results scoped to the requesting player's vault only
  4. Yellow rule outcomes can be canonized to green/red and recorded in `canonization.md` with provenance
  5. Foundry chat import projects player chat lines into `players/{slug}.md` (Voice Patterns, Notable Moments, Party Dynamics, Chat Timeline) deterministically
  6. Foundry chat import appends NPC-attributed lines to `## Foundry Chat History` on the matching NPC note
  7. Re-running Foundry import on the same source produces zero duplicate player or NPC entries (dedupe via `_id` or content hash key)
  8. Dry-run produces identical metric shape without mutating vault files
  9. All new behavior covered by Wave 0 RED tests written before implementation (TDD)

**Status:** ✅ COMPLETE (2026-05-07)
**Plans:** 14/14 plans executed

Plans:

- [x] 37-01-PLAN.md — Wave 0 RED tests for player_identity_resolver, player_vault_store, memory_projection_store
- [x] 37-02-PLAN.md — Wave 0 RED tests for /player/* routes and player_interaction_orchestrator
- [x] 37-03-PLAN.md — Wave 0 RED tests for foundry_memory_projection + idempotency + state-file backcompat
- [x] 37-04-PLAN.md — Wave 0 RED tests for Discord pathfinder_player_adapter command classes
- [x] 37-05-PLAN.md — Wave 0 probe test: Obsidian client accepts underscore-prefixed _aliases.json path
- [x] 37-06-PLAN.md — Wave 1 shared seam: identity resolver + vault_markdown util + player_vault_store + memory_projection_store + npc_matcher
- [x] 37-07-PLAN.md — Wave 2 orchestrator + onboard/style/state routes + main.py wiring
- [x] 37-08-PLAN.md — Wave 3 capture routes (note, ask store-only, npc per-player, todo)
- [x] 37-09-PLAN.md — Wave 4 deterministic recall engine + /player/recall route
- [x] 37-10-PLAN.md — Wave 5 canonization route + provenance back to question_id
- [x] 37-11-PLAN.md — Wave 6 foundry_memory_projection module (FCM-01..05 core)
- [x] 37-12-PLAN.md — Wave 7 Foundry import route integration + projection flags + state-file in-place extension
- [x] 37-13-PLAN.md — Wave 7 Discord adapter (pathfinder_player_adapter + dispatch + PF_NOUNS)
- [x] 37-14-PLAN.md — Wave 8 integration tests (isolation regression + idempotency end-to-end) + USER-GUIDE + architecture map (also fixed routes/foundry resolver-shape bug from plan 37-12)

### Phase 38: PF2E Multi-Step Onboarding Dialog

**Goal:** `:pf player start` becomes a stateful conversational onboarding flow — the bot asks the player for their character name, preferred name, and style preset across multiple Discord messages, persisting transient progress until the profile is complete.
**Depends on:** Phase 37
**Requirements:** PVL-01 (extension — multi-step UX layer over existing `/player/onboard` route)
**Background:** Phase 37 shipped `/player/onboard` as an atomic 4-field POST and `PlayerStartCommand` posting `{user_id}` only. Live `:pf player start` therefore 422'd until commit `2026-05-07` mitigation parsed pipe-separated args (`character_name | preferred_name | style_preset`). 37-CONTEXT.md line 129 originally specified: "until `profile.md` shows `onboarded: true` (frontmatter), `:pf player <verb>` other than `start`/`style` should redirect into onboarding completion." Phase 38 delivers that missing redirect.
**Success Criteria** (what must be TRUE):

  1. `:pf player start` with no args asks the player a question (e.g., "What is your character's name?") and persists transient state keyed by `(channel_id, user_id)`
  2. The player's next message in the same channel is interpreted as the answer (not a new `:pf` command) until the dialog completes
  3. After all three questions are answered, `/player/onboard` is called with the assembled payload and `profile.md` is created with `onboarded: true`
  4. Mid-dialog `:pf player cancel` clears transient state without writing the profile
  5. Mid-dialog reconnect (bot restart) recovers the in-flight dialog from the vault — transient state survives bot restart for at least 24h
  6. Existing pipe-separated one-shot syntax from the v0.5 mitigation continues to work unchanged (regression coverage)
  7. All new behavior covered by Wave 0 RED tests (TDD)

**Status:** ✅ COMPLETE (2026-05-10) — 9 plans, 7 waves, 10/10 UAT criteria PASS, 6 mid-UAT fixes (G-01..G-06)
**Plans:** 9/9 plans complete

---

## Milestone v0.5.1 — The Second Brain

### Phase 39: Extract the Recall Module

**Goal:** Retrieval becomes a first-class `Recall` module above the Vault seam, returning `RecalledContext`; `MessageProcessor` and `GET /context/{user_id}` both delegate to it. Behavior-preserving extraction — the relevance threshold, namespace exclusions (including `ops/`), and per-tier context budgets move into an explicit `RecallConfig`.
**Depends on:** Phase 38 (builds on shipped v0.5 code; no new phase dependency)
**Requirements:** MEM-01, MEM-02
**Canonical ref:** docs/adr/0003-recall-module.md
**Success Criteria** (what must be TRUE):

  1. Sending a message causes `Recall.assemble()` to be the sole entry point for hot- and warm-tier assembly — `MessageProcessor` contains no inline tier-building logic
  2. `GET /context/{user_id}` returns the same recalled context as the message path (no duplicated assembly logic)
  3. Relevance threshold, namespace exclusion list (including `ops/`), and per-tier budget ratios are readable from `RecallConfig` rather than scattered inline constants
  4. `tests/test_recall.py` against `FakeVault` passes without going through `MessageProcessor` or the AI provider

**Plans:** 3/3 plans complete
Plans:
**Wave 1**

- [x] 39-01-PLAN.md — Wave 1: create app/services/recall.py (SearchResult, RecalledContext, RecallConfig, Recall) + tests/test_recall.py against FakeVault (MEM-02, success criterion #4)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 39-02-PLAN.md — Wave 2: trim MessageProcessor to delegate to Recall.assemble() (persona/injection/format/budget retained per D-04) + DI wiring (AppGraph, build_application, RouteContext) (MEM-01, MEM-02)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 39-03-PLAN.md — Wave 3: GET /context/{user_id} delegates to ctx.recall.assemble(), duplicated assembly deleted + test fixture recall wiring (MEM-01, success criterion #2)

### Phase 40: Semantic Recall

**Goal:** A `RetrievalStrategy` seam inside `Recall` with two adapters (`KeywordRecall` wrapping Obsidian BM25 and `SemanticRecall` reading per-note `embedding_b64`); the vault sweeper's per-note embeddings become live retrieval data via a sweeper-maintained `ops/sweeps/embedding-index.json` sidecar; keyword and semantic results are merged via Reciprocal Rank Fusion (k≈60).
**Depends on:** Phase 39
**Requirements:** MEM-03, MEM-04, MEM-05
**Canonical ref:** docs/adr/0004-semantic-recall.md
**Success Criteria** (what must be TRUE):

  1. A query phrased as a paraphrase or near-synonym of a vault note returns that note in `RecalledContext.warm` (keyword-only retrieval would miss it)
  2. `SemanticRecall` reads embeddings from `ops/sweeps/embedding-index.json` — no per-note Obsidian REST call at query time
  3. Notes whose `embedding_model` frontmatter value does not match the active embedding model are skipped and not returned as recall candidates
  4. Keyword and semantic results are merged into one ranked list via RRF (k≈60) before being returned in `RecalledContext.warm`

**Plans:** 6/7 plans executed
**Status note:** Reopened for gap closure 2026-06-11 — live UAT surfaced a production-down blocker: the first-boot startup rebuild ran a FULL destructive sweep and RELOCATED `sentinel/persona.md`, crash-looping the next boot. Plans 40-04..07 close it (40-04/05/06 revised + 40-07 added on 2026-06-11 to incorporate cross-AI review feedback in 40-REVIEWS.md).
Plans:
**Wave 1**

- [x] 40-01-PLAN.md — Sweeper emits ops/sweeps/embedding-index.json (model + content-hash, incremental rebuild, search_document: prefix) via the Vault seam
- [x] 40-02-PLAN.md — RetrievalStrategy Protocol + KeywordRecall + SemanticRecall + RecallConfig tunables + RRF merge (k≈60) + ADR-0004 supersession

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 40-03-PLAN.md — Wire SemanticRecall into Recall at composition root + non-blocking startup rebuild + end-to-end hybrid-recall proof

**Gap closure (UAT blocker — wave-numbered fresh below)**

**Wave 1 (gap)**

- [x] 40-04-PLAN.md — Index-only startup rebuild (`rebuild_embedding_index`, replaces destructive `run_sweep` at boot) + RUNTIME safe-to-mutate probe (embedding AND classifier readiness, evaluated inside run_sweep) + degraded-index invariant (no new content_hash without a fresh vector) + per-branch ProtectedPathError catch-and-continue + admin-endpoint probe wiring
- [x] 40-05-PLAN.md — Vault-seam protected-namespace guard (`PROTECTED_NAMESPACES`/`is_protected_path`/`ProtectedPathError`): enumerated protected set, SOURCE + DESTINATION protection — protected paths can never be relocated/trashed by any caller, nor can content be relocated INTO a protected namespace

**Wave 2 (gap)** *(blocked on 40-04)*

- [x] 40-07-PLAN.md — Single-source the index path (`EMBEDDING_INDEX_PATH` == `RecallConfig.index_path`) + extension-aware fenced-JSON encode/decode so the `.json`→`.md` fallback is ONE atomic, pre-tested dual-constant change (both-extensions round-trip regression test)

**Wave 3 (gap)** *(blocked on 40-04 + 40-05 + 40-07)*

- [ ] 40-06-PLAN.md — Operator blast-radius audit script (TWO modes: provenance scan + inventory/namespace-policy scan for provenance-less damage, `--since` incident window, `--dry-run`) + live UAT re-run (index round-trip of 40-07's selected path, paraphrase recall, persona-survives-boot-and-sweep) — autonomous: false

**UI hint**: no

### Phase 41: Typed SessionSummary + Retention

**Goal:** Typed `SessionSummary` dataclass and a tunable `RetentionPolicy`; sessions older than the hot window are recalled via the semantic index instead of being dropped at the 3-turn/two-day cliff. Changes `get_recent_sessions` return type (bounded ADR-0002 Vault-method reopen touching `ObsidianVault`, `FakeVault`, and adapter tests).
**Depends on:** Phase 39, Phase 40
**Requirements:** MEM-06, MEM-07, MEM-08, MEM-09
**Canonical ref:** docs/adr/0005-typed-session-summary.md
**Success Criteria** (what must be TRUE):

  1. The recent-session window is determined by `RetentionPolicy` fields (`hot_limit`, `hot_window_days`) rather than inline magic numbers — changing the policy object changes the window
  2. A session that is older than the hot window (more than `hot_window_days` days ago) is retrievable via `RecalledContext.warm` through the semantic index rather than being silently dropped
  3. Session data crosses the Recall interface as `list[SessionSummary]` typed values (not raw markdown strings), enabling callers to access `date`, `user_id`, and message fields without string-parsing frontmatter
  4. The `ops/` exclusion in `RecallConfig` is not relaxed — older sessions are reached via conversation notes filed outside `ops/`, not by widening the exclusion list
  5. Recalled sessions are ordered/weighted by recency — a more recent session ranks above an older one for the same relevance — via a recency weighting applied to `SessionSummary.date` in the merge; the weighting affects only episodic sessions, never Self-namespace notes

**Plans:** 5/5 plans complete
Plans:
**Wave 1**

- [x] 41-01-PLAN.md — Typed value contracts: SessionSummary + RetentionPolicy dataclasses + pure recency_weight helper (TDD)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 41-02-PLAN.md — Bounded Vault reopen: retype get_recent_sessions -> list[SessionSummary] with policy, adapter-edge parser, FakeVault lockstep
- [x] 41-03-PLAN.md — Env-overridable RetentionPolicy Settings + composition-root wiring (RETENTION_HOT_LIMIT / RETENTION_HOT_WINDOW_DAYS)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 41-04-PLAN.md — Recall integration: typed RecalledContext.sessions, recency hot-ordering + warm carrier weighting (episodic-only), old-session-warm, remove recent_session_limit, record OQ1/OQ2/OQ3 + inbox gap (TDD)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 41-05-PLAN.md — Consumer lockstep: retype message_processing/status consumers + ~19 test mock sites; full-suite integration gate

---

## Milestone v0.5.2 — Provider Independence

### Phase 42: First-Class exo Provider

**Goal:** Make exo a first-class, independently-configured LLM provider inside the existing Phase 4 multi-provider framework (`AIProvider` Protocol / `LiteLLMProvider` / `ProviderRouter` / `ModelRegistry`), coexisting with LM Studio rather than replacing it. Introduce dedicated exo configuration instead of the debug-time reuse of `LMSTUDIO_*` env vars, make provider selection explicit, support LM-Studio↔exo fallback, and remove the hardcoded exo model default so the model is resolved from config/catalog. This pays down the debt incurred by the reactive exo cutover (resolved debug sessions `lmstudio-provider-switch` and `exo-model-notfound-502`).
**Depends on:** Phase 4 (AI Provider framework — env-var config, `LiteLLMProvider`, `ProviderRouter` ConnectError fallback, `ModelRegistry`)
**Requirements:** TBD (new — provider-independence requirements assigned during `/gsd-discuss-phase 42`; propose a `PRV-*` family)
**Canonical ref:** `.planning/debug/resolved/lmstudio-provider-switch.md`, `.planning/debug/exo-model-notfound-502.md` (exo runtime behavior + the debt this phase pays down); provider ADR TBD in discuss-phase
**Success Criteria** (what must be TRUE):

  1. exo is configured through its own dedicated env vars (e.g. `EXO_BASE_URL` / `EXO_MODEL` / `EXO_API_KEY`), not by overloading `LMSTUDIO_*` — LM Studio and exo can be configured simultaneously without collision
  2. The active provider is selected explicitly via config/env; switching between LM Studio and exo requires only a config change, no code edit (parity with Phase 4's env-var switchability criterion)
  3. When the selected provider is unreachable, `ProviderRouter` falls back to the other configured local provider (LM Studio ↔ exo) through the existing ConnectError-only fallback path
  4. The debug-time hardcoded exo model default is removed; the model resolves from configuration and/or the provider's advertised catalog, and an unavailable/misconfigured model surfaces a clear error rather than silently selecting an unserveable `catalog[0]` (regression guard for `exo-model-notfound-502`)
  5. exo's OpenAI-compatible quirks are handled: embeddings-dependent paths degrade gracefully where the provider has no `/v1/embeddings` (per the pathfinder `_build_rules_index_safely()` pattern), and the litellm model string uses the `openai/` prefix for the custom base
  6. Both `sentinel-core` and `pf2e-module` resolve their provider and model through the unified configuration — no module hardcodes an endpoint or model id

**UI hint**: no

**Plans:** 5/5 plans complete

Plans:

- [x] 42-01-PLAN.md — Wave 1: provider foundation — exo Settings fields, litellm.NotFoundError fallback trigger, RouteContext.ai_provider exposure (SC-1/SC-3, D-03/D-04/D-05/D-06)
- [x] 42-02-PLAN.md — Wave 2: table-driven openai_compatible provider registry — exo GET /state discovery + composition generalization (active_model/provider_map/fallback/stop-seq) + model_registry exo branch; LM Studio migrated with regression pin (SC-2/SC-4/SC-5, D-01/D-02/D-07/D-08)
- [x] 42-03-PLAN.md — Wave 2: pf2e→core chat gateway (core side) — POST /provider/complete narrow route + main.py wiring + SentinelCoreClient.complete() (SC-6, D-09/D-10)
- [x] 42-04-PLAN.md — Wave 3: pf2e chat handoff — core-client wiring + migrate llm.py chat call sites off direct litellm (SC-6, D-09)
- [x] 42-05-PLAN.md — Wave 4: pf2e chat handoff — migrate foundry.py/pf_npc_extract.py call sites + remove chat-only litellm config + phase regression gate (SC-5/SC-6, D-02/D-09)

### Phase 43: Embeddings Through Sentinel

**Goal:** Extend the "everything through Sentinel" restoration from Phase 42's chat path to the **embeddings** path. pf2e-module hands its rules-index embeddings/retrieval off to sentinel-core instead of embedding directly; core is wired to a real, non-exo embeddings-capable provider (LM Studio embed model / Ollama nomic / dedicated endpoint) so pf2e's `:pf rule` RAG index works again. The same embeddings backend also **restores core's own Phase-40 semantic recall**, which is currently broken when embedding against exo (exo returns 405 on `/v1/embeddings`).
**Depends on:** Phase 42 (provider gateway + chat handoff), Phase 4, Phase 40 (semantic recall)
**Requirements:** EMB-01, EMB-02, EMB-03, EMB-04 (assigned during `/gsd-discuss-phase 43`; embeddings-gateway family, v0.5.2)
**Canonical ref:** `.planning/phases/42-first-class-exo-provider/42-CONTEXT.md` (north-star + the embeddings split rationale); `docs/adr/0004-semantic-recall.md`
**Success Criteria** (what must be TRUE):

  1. pf2e-module no longer calls an embeddings endpoint directly — embeddings/retrieval for its rules index are obtained via sentinel-core
  2. sentinel-core is configured with a non-exo embeddings provider that actually serves `/v1/embeddings` for the configured `embedding_model`
  3. `:pf rule` semantic retrieval works end-to-end (the rules index builds and returns relevant rules — no 503 degradation when the embeddings backend is up)
  4. core's Phase-40 semantic recall produces/reads embeddings successfully against the same backend (no silent empty-index degradation caused by the exo cutover)

**UI hint**: no

**Plans:** 4/5 plans executed

Plans:

**Wave 1**

- [x] 43-01-PLAN.md — Core embeddings backend config: `embedding_*` settings triplet + composition rewire (both call sites) + repoint client default off exo + correct the two bug-locking tests (EMB-02, EMB-04)
- [x] 43-02-PLAN.md — Core `POST /embeddings` narrow passthrough route (mirror of `/provider/complete`) + main.py wiring + route tests (auth/size-cap/503-non-leak) (EMB-01)

**Wave 2** *(43-03 blocked on 43-01+43-02; 43-04 blocked on 43-01)*

- [x] 43-03-PLAN.md — pf2e handoff: `SentinelCoreClient.embed()` + swap `embed_texts()` internals off direct litellm (signature preserved) + delegation/guardrail tests (EMB-01, EMB-03)
- [x] 43-04-PLAN.md — Dimension-mismatch guard verify/extend/badge (D-08) + persist `embedding_dim` in sidecar via sweeper + document restart-is-cutover (D-09) (EMB-04)

**Wave 3** *(blocked on all of Wave 1+2)*

- [ ] 43-05-PLAN.md — Cutover + live verification gate (autonomous: false): phase regression suites + operator LM Studio cutover + human-verify EMB-03/EMB-04 (EMB-03, EMB-04)

## Milestone v0.4.1 — Restore the Second-Brain Core

<details>
<summary>✅ v0.4.1 — Restore the Second-Brain Core (Phases 44–47) — SHIPPED 2026-07-07 (originally misnumbered; renumbered from the earlier second-brain milestone — see MILESTONES.md for the version-relabel note)</summary>

Full detail archived in `milestones/v0.4.1-ROADMAP.md`.

- [x] Phase 44: Vault Namespace + Taxonomy Foundation (4 plans) — VAULT-01..05
- [x] Phase 45: Note-Quality Schema + Graph Analysis (7 plans) — NOTE-01..03
- [x] Phase 46: 6 Rs Pipeline Orchestrator (7 plans) — PIPE-01..07
- [x] Phase 47: Migration Cutover + Hardening (7 plans) — MIG-01..04

</details>

## Milestone v0.6.0 — Music Lesson Tracker

### Phase 48: Module Scaffold + Shared Vault Client (Complete — 2026-08-01)

**Goal:** The Music module exists as a standalone, registered Docker service with its own vault-write foundation and note-schema contract, and the duplicated per-module Obsidian client is consolidated into a shared package before a second copy accumulates.
**Depends on:** Phase 47
**Requirements:** MUS-01, MUS-02, MUS-05, XMOD-01
**Canonical ref:** `.planning/research/ARCHITECTURE.md` (Suggested Build Order step 1; `modules/pathfinder/` reference implementation), `.planning/research/PITFALLS.md` Pitfall 1
**Success Criteria** (what must be TRUE):

  1. The music-module container starts, registers with Core via `POST /modules/register` with retry+heartbeat, and Core's module registry lists `music` — with zero Core code changes.
  2. The module reads and writes notes under a new `music/` vault namespace through its own `ObsidianClient` — it never imports Core's internal `Vault` Protocol.
  3. Every note the module writes carries a trailing `_schema` block and wikilinks that satisfy `:check`/`:graph` compliance with zero orphans.
  4. pf2e and music both consume one shared `sentinel_shared.ObsidianClient` implementation — no duplicated per-module Obsidian REST client code remains in either module's tree.

**UI hint**: no

**Plans:** 5/5 plans complete

Plans:
**Wave 1**

- [x] 48-01-PLAN.md — Wave 1: shared ObsidianClientCore + Heading/Binary mixins + vendored graph_check orphan rule (XMOD-01, MUS-05)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 48-02-PLAN.md — Wave 2: pf2e cutover to the shared client + full pf2e regression gate (XMOD-01, D-05/D-06)
- [x] 48-03-PLAN.md — Wave 2: music module scaffold (FastAPI + registration/heartbeat + healthz + core-only ObsidianClient), zero Core changes (MUS-01, MUS-02)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 48-04-PLAN.md — Wave 3: first music/ hub-mesh write (zero-orphan + _schema) + generated sweeper protection + drift guard, same commit (MUS-01, MUS-02, MUS-05)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 48-05-PLAN.md — Wave 4: 4-venv regression gate + live-Docker smoke (human-verify)

### Phase 49: Core Practice + Lesson Logging

**Goal:** User can log practice sessions and lessons from Discord with structured, aggregable data, with zero risk of the vault sweeper relocating that data.
**Depends on:** Phase 48
**Requirements:** MUS-03, MUS-04, LOG-01, LOG-02, LOG-03, LOG-04, LOG-05, LOG-06, LOG-07
**Canonical ref:** `.planning/research/ARCHITECTURE.md` (Suggested Build Order step 2), `.planning/research/PITFALLS.md` Pitfalls 1, 2, 3, 5, 6
**Success Criteria** (what must be TRUE):

  1. User can log a practice session via `:music log`, capturing duration, pieces/exercises worked, focus area, and freeform notes, written to `music/practice-log/[date]-[instrument].md`.
  2. User can record a lesson via `:music lesson`, capturing teacher/self, topics covered, and assignments, written to `music/lessons/[date].md`.
  3. A practice-log entry captures tempo/BPM progress per piece, mood and energy level, a pre-session goal, a post-session reflection, and can link a recording/audio reference.
  4. The same piece logged under inconsistent casing/phrasing across many sessions resolves to one deterministic slug, so per-piece data aggregates correctly (LOG-07).
  5. A live `:vault-sweep` run after logging never relocates a `music/` note into `_trash/` — `music/` is confirmed present in `sweep_skip_prefixes` (MUS-03).

**UI hint**: no

**Plans:** TBD

### Phase 50: Idea Capture

**Goal:** User can capture structured musical ideas in the vault, reserved for future Discogs enrichment, and link them into the rest of their music vault.
**Depends on:** Phase 49
**Requirements:** IDEA-01, IDEA-02, IDEA-03
**Canonical ref:** `.planning/research/ARCHITECTURE.md` (Suggested Build Order step 3)
**Success Criteria** (what must be TRUE):

  1. User can capture a chord progression or melody idea via `:music idea`, stored as a plain-text chord grid plus YAML frontmatter at `music/ideas/[slug].md`.
  2. Every idea note carries reserved (empty until Phase 54) `discogs_*` fields for a related release.
  3. User can link an idea to a piece, instrument, or session via wikilinks, and the link resolves correctly through `:graph`.

**UI hint**: no

**Plans:** TBD

### Phase 51: Deterministic Practice-History Query + Ambient Recall

**Goal:** User can get exact answers to practice-history questions from a dedicated deterministic engine, with an explicit, feature-flagged option to also surface that context in ordinary free chat.
**Depends on:** Phase 49
**Requirements:** HIST-01, HIST-02, HIST-03, HIST-04, RCL-01
**Canonical ref:** `.planning/research/ARCHITECTURE.md` Pattern 2 (mirrors pf2e's `player_recall_engine.py`), Anti-Pattern 2; `.planning/research/PITFALLS.md` Pitfalls 4, 6
**Success Criteria** (what must be TRUE):

  1. User can ask "how long have I spent on [piece]" and get an exact total computed by summing structured session data across every logged session.
  2. User can ask "what did I work on last week" (or any time window) and get an accurate list of sessions/pieces for that window.
  3. User can see practice streaks and time-on-instrument / time-on-skill rollups.
  4. Every history answer is produced by a dedicated deterministic query engine that lists and parses practice-log `_schema` footers directly — never Core's relevance-ranked Recall.
  5. With the ambient-Recall flag enabled, an unprompted free-chat mention of music surfaces relevant practice context; with the flag at its default (disabled), `music/` notes stay out of Core's warm-tier recall entirely.

**UI hint**: no

**Plans:** TBD

### Phase 52: Practice-Routine Builder

**Goal:** User can generate, save, and progressively refine instrument-specific practice routines that are grounded in their real practice history and safely scoped away from technique/injury advice.
**Depends on:** Phase 49, Phase 51
**Requirements:** RTN-01, RTN-02, RTN-03, RTN-04, RTN-05, RTN-06, RTN-07
**Canonical ref:** `.planning/research/ARCHITECTURE.md` (Suggested Build Order step 5), `.planning/research/PITFALLS.md` Pitfall 8
**Note:** Needs an `AI-SPEC.md` design contract (invoke `/gsd-ai-integration-phase`) before generation logic is built — constrain output to structural practice planning only, never technique-correction or injury/health advice, per Pitfall 8.
**Success Criteria** (what must be TRUE):

  1. User can generate an instrument-specific routine (electric guitar, electric bass, synthesizer/sound-design, piano/keys, sampler, EDM/techno/melodic-techno production) grounded in the pedagogy knowledge base, covering named skill categories with metronome/tempo progression.
  2. Generated routine content is constrained by `AI-SPEC.md` to structural practice planning only — no output includes technique-correction or injury/health advice.
  3. A generated routine adapts to the user's recent practice history via the HIST query engine, surfacing under-practiced skills/pieces.
  4. User can save a routine to the vault and later log a practice session against it.
  5. User can generate a multi-week progressive plan (periodization across sessions) and rate a completed routine's effectiveness, with ratings feeding into future generations.

**UI hint**: no

**Plans:** TBD

### Phase 53: ListenBrainz Integration (Stretch)

**Goal:** User's ListenBrainz listening history enriches their music vault via a safe, feature-flagged background poller that never touches core logging.
**Depends on:** Phase 52 — core loop (logging, idea capture, history queries, routine builder) UAT'd before any stretch integration starts, per PITFALLS.md Pitfall 7.
**Requirements:** LBZ-01, LBZ-02, LBZ-03
**Canonical ref:** `.planning/research/ARCHITECTURE.md` Pattern 4, `.planning/research/PITFALLS.md` Pitfalls 5, 7
**Success Criteria** (what must be TRUE):

  1. With `MUSIC_LISTENBRAINZ_ENABLED=true`, the module pulls the user's recent listening history via an async poller against `GET /1/user/{username}/listens`, incrementally from a stored high-water-mark timestamp, honoring rate-limit headers.
  2. Listening data enriches practice/idea notes via reserved `listenbrainz_*` fields.
  3. With ListenBrainz disabled, unreachable, or erroring, core practice logging still succeeds unaffected — the poller fails silently (logged, not raised) and never blocks a write.
  4. User can request listening-based recommendations via the ListenBrainz `cf/recommendation` endpoint.

**UI hint**: no

**Plans:** TBD

### Phase 54: Discogs Integration (Stretch)

**Goal:** User can flag loved music for their Discogs wantlist and get related-release suggestions, safely and asynchronously, without ever risking core logging.
**Depends on:** Phase 50 (reuses the `discogs_*` fields reserved on the `Idea` model), Phase 53 (sequenced after ListenBrainz per the milestone's stretch ordering)
**Requirements:** DSC-01, DSC-02, DSC-03
**Canonical ref:** `.planning/research/ARCHITECTURE.md` Integration Points, `.planning/research/PITFALLS.md` Integration Gotchas (Discogs row), Security Mistakes
**Success Criteria** (what must be TRUE):

  1. User can flag a loved song/release and the module adds it to their Discogs wantlist via the idempotent `PUT /users/{username}/wants/{release_id}`, authenticated with a Personal Access Token stored via Docker secrets (never the vault or compose `environment:` block).
  2. User can get related vinyl/CD suggestions via Discogs similarity search paired with ListenBrainz `cf/recommendation` output (Discogs has no native recommendations endpoint).
  3. Discogs operations run async and feature-flagged; disabling or failing them never blocks or breaks core practice logging.

**UI hint**: no

**Plans:** TBD

### Phase 55: Audio Tools

**Goal:** User has real-time audio tools available during practice and can get structured analysis or transcription attached to recordings.
**Depends on:** Phase 52 — sequenced after the full core loop, per PROJECT.md's explicit scope note that heavy audio/ML work ships after the core tracker.
**Requirements:** AUDIO-01, AUDIO-02, AUDIO-03, AUDIO-04
**Note:** Real-time audio + ML — outside the scope of the existing SUMMARY/ARCHITECTURE/PITFALLS research (which scoped built-in audio tooling as an anti-feature before the operator expanded v1 scope to include it). Flag for dedicated phase-specific research at plan time.
**Success Criteria** (what must be TRUE):

  1. User can start a metronome with configurable tempo and time signature during a logged practice session.
  2. User has access to a built-in tuner that detects pitch from audio input.
  3. User can submit a recording and receive DSP analysis (pitch/tempo/level) attached to the corresponding practice/idea note.
  4. User can capture audio of an idea or session and receive structured notation/chords via audio-to-notation transcription.

**UI hint**: no

**Plans:** TBD

### Phase 56: DAW Project Integration

**Goal:** User can pull context directly from their DAW project files into their practice/idea notes.
**Depends on:** Phase 55
**Requirements:** DAW-01, DAW-02
**Note:** DAW project-file parsing across multiple formats is outside the scope of the existing research. Flag for dedicated phase-specific research at plan time.
**Success Criteria** (what must be TRUE):

  1. User can submit a DAW project file and the module extracts tempo, tracks, and plugins into a practice/idea note.
  2. User can link a DAW project to a session or idea, with the DAW/project type auto-detected and recorded.

**UI hint**: no

**Plans:** TBD

### Phase 57: Gamification

**Goal:** User is motivated to keep practicing through achievements and goal-tracking layered on top of their practice history.
**Depends on:** Phase 56
**Requirements:** GAME-01, GAME-02
**Success Criteria** (what must be TRUE):

  1. User earns achievements/badges beyond simple streaks (e.g. "10 hours on a piece", "30-day streak", "first routine completed").
  2. User can set a practice goal/challenge and see progress tracked toward it.

**UI hint**: no

**Plans:** TBD
