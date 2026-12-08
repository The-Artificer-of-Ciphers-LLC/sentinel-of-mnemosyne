# Sentinel of Mnemosyne — Domain Context

Domain glossary for Sentinel Core. Shared vocabulary for code, planning artifacts, and architecture
discussions. Architectural terms (module, seam, depth, adapter) live in
`improve-codebase-architecture/LANGUAGE.md` — this file is project-domain only.

## Language

**Sentinel**:
The AI assistant the user talks to. Single-process FastAPI service (`sentinel-core/`) that takes
a message in and returns an AI response that knows the user's history.
_Avoid_: bot, agent, assistant.

**Sentinel persona**:
The system-prompt content that defines how the Sentinel responds — tone, scope, what it should and
should not do. Sourced at request time from `sentinel/persona.md` in the **Vault**, with a
hardcoded fallback when the Vault is unreachable. Distinct from the user's identity, which the
Sentinel reads from the **Self namespace**.
_Avoid_: system prompt (use only when describing the LLM mechanism), personality, character.

**Active model**:
The model currently answering for the Sentinel, and what that model can do (ADR-0007). The code module lives at
`sentinel-core/app/model.py` — a single seam returning a `ModelProfile` value (model id, api base,
context window, stop sequences, capabilities) for a given task kind (`chat`, `structured`, `fast`).
Resolved from the backend at request time behind a short TTL and never pinned at startup, so an
operator can swap the model in LM Studio without restarting the container — the same posture the
**Sentinel persona** has (ADR-0001) and for the same reason. Backends answer through the
`ModelSource` seam: `LMStudioModelSource` discovers live from `GET /api/v0/models`;
`StaticModelSource` serves config-derived profiles for cloud and undiscoverable backends, and is
what tests substitute. Parallel to the **Sentinel persona**: the persona is who the Sentinel is,
the Active model is what it thinks with.
_Avoid_: LLM, the model, provider (that names the transport, not the model), model selector.

**Vault**:
The Obsidian vault that serves as the Sentinel's persistent memory. Both a domain concept
and a code module (`app/vault.py`) — the `Vault` Protocol is the single seam through which
Sentinel Core reads and writes persistent state. The current concrete adapter `ObsidianVault`
implements the Protocol over the Obsidian Local REST API; tests use `FakeVault`. Contains the
**Self**, **Sentinel**, **Ops**, and **Trash** namespaces.
_Avoid_: database, store, knowledge base, ObsidianClient (legacy name — superseded by `Vault`).

**Self namespace** (`self/`):
Vault path holding the **user's** identity, methodology, goals, and relationships. Read by the
Sentinel into the **Hot tier** on every message. Operator-curated, not Sentinel-written.
_Avoid_: user profile, user data.

**Sentinel namespace** (`sentinel/`):
Vault path holding the **Sentinel's** own self-definition. Currently holds `sentinel/persona.md`.
Parallel to **Self namespace** but for the Sentinel rather than the user. Operator-curated.
_Avoid_: prompts/, system/.

**Ops namespace** (`ops/`):
Vault path holding operational state the Sentinel writes to: **Session summaries**
(`ops/sessions/`), reminders (`ops/reminders.md`), sweeper output (`ops/sweeps/`).
_Avoid_: logs, history.

**Trash namespace** (`_trash/`):
Vault path holding files relocated by the **vault sweeper** rather than deleted. Sweep
operations are non-destructive: every relocation places the source under `_trash/{date}/`
so an operator can restore. Operator-curated cleanup; never read by the Sentinel during
message processing.
_Avoid_: deleted/, archive/.

**Hot tier**:
Context loaded into every message: the **Sentinel persona** (system role) plus the **recalled memory** —
**Self namespace** files (user role) and recent **Session summaries**. The persona is operator-curated
identity assembled during prompt construction, *not* recalled memory; the **Recall** module owns only the
memory part (Self namespace + Session summaries). Read in parallel via `asyncio.gather`.

**Warm tier**:
Context loaded conditionally: **Vault** search results scored above a relevance threshold. Owned by the
**Recall** module.

**Recall**:
The module that assembles the Sentinel's **recalled memory** for a single message — the **Hot tier** memory
(**Self namespace** + recent **Session summaries**) and the **Warm tier** (**Vault** search) — and returns it
as a `RecalledContext` value. Owns the retrieval policy: relevance thresholds, namespace exclusions, the
recent-session window, and the per-tier context budgets. Does *not* own prompt presentation — the **Sentinel
persona**, the prompt-injection wrapping, and the final token-ceiling check stay in message-prompt assembly.
Interface: `Recall.assemble(request, budget) -> RecalledContext`.
_Avoid_: retriever, context manager, memory service.

**Embedding sidecar index**:
The Vault note at `ops/sweeps/embedding-index.json` that records note embeddings for semantic **Recall**.
Written by the **vault sweeper** and read by SemanticRecall through the **Vault** seam; owns both the sidecar file format and entry eligibility semantics.
The code module lives at `sentinel-core/app/services/embedding_sidecar_index.py`.
Fail-soft behavior is required: missing/corrupt index data, stale entries, model mismatch, oversized embeddings, decode failure, and dimension mismatch degrade by skipping entries rather than raising into Recall or sweep execution.
Tests for sidecar format and eligibility belong primarily on the Embedding sidecar index module, with Recall and vault-sweeper tests retaining only integration coverage.
_Avoid_: vector store, embedding cache, frontmatter embeddings.

**Pathfinder command contract**:
The Discord-side contract for a `:pf <noun>` surface that maps command intent to Pathfinder module route names and payload shapes.
Contracts are noun-specific modules, not one global dispatcher contract; the shipped Player instance lives at
`interfaces/discord/pathfinder_player_contract.py`.
They own route strings like `modules/pathfinder/player/ask` and payload dictionaries like `{user_id, text}` so adapter commands do not duplicate route schema details.
Tests for each contract must validate generated payloads against the Pathfinder route request models, preventing adapter-to-route drift from reintroducing live `422` failures.
_Avoid_: player router, Discord player schema, PF player API wrapper, global PF command schema.

**Player Onboarding Draft Store**:
The Discord-side persistence module for in-flight `:pf player start` onboarding drafts: canonical
draft paths, Obsidian REST URL/auth headers, frontmatter round-trip, draft existence checks, delete
semantics, directory-listing parsing, and thread-id discovery for a user's open drafts. The code
module lives at `interfaces/discord/pathfinder_player_draft_store.py`. Discord dialog modules own
thread lifecycle and question policy; they must not rebuild draft URLs, auth headers, or filename
grammar.
_Avoid_: dialog draft helper, onboarding temp file, player draft route.

**Pathfinder Player Dialog Outcome**:
The Discord-side response vocabulary for the `:pf player start` onboarding dialog after lifecycle
side effects are complete. The code module lives at
`interfaces/discord/pathfinder_player_dialog_outcome.py`. It translates dialog results into
renderable text or an explicit suppressed response when the dialog already sent directly to preserve
send-before-archive ordering. Dialog routing and player adapters should use this outcome vocabulary
instead of treating empty strings as the architectural contract.
_Avoid_: onboarding blank response, dialog renderer sentinel, player dialog no-op.

**Pathfinder Player Interaction**:
The Pathfinder module behavior behind the `:pf player <verb>` surface after a route or Discord
adapter has validated request shape: player slug resolution, onboarding gate, style preset policy,
per-player capture writes, per-player recall handoff, per-player NPC knowledge, and canonization.
The code module lives at `modules/pathfinder/app/player_interaction_orchestrator.py`.
Routes in `modules/pathfinder/app/routes/player.py` are adapters for request validation, HTTP
exception mapping, and JSON serialization; they must not duplicate player interaction policy.
_Avoid_: player route implementation, player command helper, per-player route logic.

**Pathfinder Rule Query**:
The Pathfinder module behavior behind `POST /rule/query`: PF1 decline, topic classification,
exact ruling cache, query embedding, rules-corpus retrieval, similar-ruling reuse, LLM ruling
composition, and ruling cache write-through. The code module lives at
`modules/pathfinder/app/rule_query.py`. The HTTP route in `modules/pathfinder/app/routes/rule.py`
is only the adapter for request validation, dependency handoff, HTTP exception mapping, and JSON
serialization.
_Avoid_: rules route, rules engine route, rule API implementation.

**Rule Cache Catalog**:
The read-only Pathfinder module behavior behind cached ruling browse operations: listing rulings
for a topic, recent ruling history across topics, topic activity summaries, malformed-cache skip
policy, and cache ordering by `last_reused_at`. The code module lives at
`modules/pathfinder/app/rule_cache_catalog.py`. The HTTP routes in
`modules/pathfinder/app/routes/rule.py` only validate request shape, enforce initialization, and
serialize the catalog result.
_Avoid_: rule list route logic, cached ruling helper, rule history adapter.

**Foundry Import State Ledger**:
The Pathfinder module behavior behind the `.foundry_chat_import_state.json` file shared by Foundry
chat import dedupe and Foundry memory projection idempotency: state path naming, missing/malformed
file tolerance, legacy `imported_keys` compatibility, projection key preservation, and sorted JSON
write shape. The code module lives at `modules/pathfinder/app/foundry_import_state_ledger.py`.
Foundry import and projection modules must not duplicate the state-file schema or read-merge-write
rules.
_Avoid_: Foundry state helper, chat import JSON cache, projection dedupe file.

**PF Archive Import Plan**:
The side-effect-free Pathfinder module behavior that turns an on-disk archive root into planned
Pathfinder Vault writes: markdown walk, known NPC slug discovery, route decisions, large-import
cost guard, NPC-first limit ordering, NPC dedupe, and source-relative metadata. The code module
lives at `modules/pathfinder/app/pf_archive_import_plan.py`. Live Vault reads for skip-existing,
NPC extraction, token image download, Vault writes, and report persistence remain in the import
executor behind `modules/pathfinder/app/pf_archive_import.py`.
_Avoid_: Cartosia importer function, archive route logic, import preflight script.

**PF Archive Import Execution**:
The Pathfinder module behavior that executes a **PF Archive Import Plan** against the Vault:
skip-existing policy, per-bucket report counters, NPC frontmatter rendering, token image handoff,
dialogue consolidation, passthrough note rendering, and import report persistence. The code module
lives at `modules/pathfinder/app/pf_archive_import_execution.py`. The compatibility interface
`modules/pathfinder/app/pf_archive_import.py` builds the plan and delegates execution.
_Avoid_: live importer helper, Cartosia writer, report wrapper.

**Vault Sweep Plan**:
The Sentinel Core behavior that describes Vault sweep move intent before dry-run reporting or live
mutation: noise trash targets, misplaced-topic relocation targets, duplicate trash targets, and
their reportable reasons. The code module lives at `sentinel-core/app/services/vault_sweep_plan.py`.
`sentinel-core/app/services/vault_sweeper.py` owns orchestration, locks, safety probes, embedding,
and live Vault I/O; it should use sweep plans instead of rebuilding proposed-move dictionaries inline.
_Avoid_: sweep proposal dict helper, dry-run move formatter, vault move decision.

**Session**:
One user message + one Sentinel response. Bounded by a single `POST /message` request.

**Session summary**:
A markdown file written to `ops/sessions/{date}/` after every Session. Holds the user message and
the Sentinel response. Best-effort — write failure does not fail the response.

**Module** (Sentinel sense):
A pluggable container that attaches to Sentinel Core to add capabilities (Discord interface,
finance tracker, trading module). Distinct from the architectural sense — see Flagged ambiguities.
_Avoid_: plugin, extension, service.

**Module version**:
A version number owned by an individual Sentinel module and released independently from Sentinel Core.
Example: Sentinel Core `v0.50` and Pathfinder module `v1.0` can ship on different cadences.
_Avoid_: assuming one global version implies all module versions.

## Relationships

- A **Sentinel** owns one **Vault**.
- A **Vault** contains the **Self namespace**, the **Sentinel namespace**, the **Ops namespace**,
  and the **Trash namespace**.
- A **Session** writes one **Session summary** into `ops/sessions/`.
- A **Session** is answered by one **Active model**, recorded in its **Session summary**.
- The **Sentinel persona** is read from the **Sentinel namespace** at the start of every **Session**.
- The **Active model** is resolved at the start of every **Session**, like the **Sentinel persona** —
  neither is pinned at startup.
- The **Hot tier** combines the **Sentinel persona**, the **Self namespace**, and recent
  **Session summaries**. The **Warm tier** is sourced from **Vault** search.
- The **vault sweeper** never deletes — it relocates source files into the **Trash namespace**.
- A **Sentinel module** has its own **Module version** lifecycle independent of Sentinel Core.

## Example dialogue

> **Operator:** "I want to soften the Sentinel's tone — fewer questions, more acknowledgement."
> **Dev:** "Edit `sentinel/persona.md` in the Vault. The change takes effect on the next message —
> the Sentinel persona is read every Session, not pinned at startup."

> **Operator:** "What writes into `ops/sessions/`?"
> **Dev:** "Every Session writes one Session summary there. The Sentinel never writes to the Self
> namespace or the Sentinel namespace — those are operator-curated."

## Flagged ambiguities

- **"Module"** is overloaded. Sentinel-domain module = pluggable container (Discord, finance,
  trading). Architectural module = interface + implementation (any function/class/package). When
  the context isn't obvious, qualify: "Sentinel module" vs "architectural module".
- **"Self"** in `self/identity.md` refers to the **user's** self, not the Sentinel's self. The
  Sentinel's self lives under `sentinel/`. Resolved via the **Sentinel namespace**.

## Architecture memory for future agents (sentinel-core, machine-oriented)

### Canonical seams
- `app/state.py`
  - `RouteContext` is REQUIRED route dependency carrier.
  - `get_route_context(request)` strict: missing `route_ctx` => runtime error.
- `app/composition.py`
  - `initialize_startup(app, settings, http_client)` is startup orchestrator.
  - Performs state pinning + persona startup policy.
- `app/vault.py`
  - `Vault` protocol is sole persistence interface.

### Runtime state contract
- Lifespan pins:
  - `app.state.route_ctx` (primary)
  - `app.state.settings` (minimal non-route use)
  - `app.state.vault` (minimal non-route use)
- Do not reintroduce scattered `app.state.*` dependencies in routes.

### Adapter map
- `app/main.py` => `/health`
- `app/routes/message.py` => `/message`
- `app/routes/status.py` => `/status`, `/context/{user_id}`
- `app/routes/modules.py` => register/list/proxy
- `app/routes/note.py` => note/inbox/sweep endpoints

Adapters should do only translation/auth/delegation.

### Deep module map
- Startup: `app/composition.py`
- Runtime config view: `app/runtime_config.py`
- Runtime probe: `app/services/runtime_probe.py`
- Health payload: `app/services/health_response.py`
- Message request build: `app/services/message_request_factory.py`
- Message exception mapping: `app/services/message_http_mapping.py`
- Module forwarding: `app/services/module_gateway.py`
- Module registry ops: `app/services/module_registry.py`
- Player Onboarding Draft Store: `interfaces/discord/pathfinder_player_draft_store.py`
- Sweep orchestration: `app/services/note_sweep_runner.py`
- Sweep engine: `app/services/vault_sweeper.py`
- Sweep status store: `app/services/sweep_status_store.py`
- Background scheduling seam: `app/services/task_runner.py`
- PF2e Foundry NeDB chat import: `modules/pathfinder/app/foundry_chat_import.py`
- Foundry Import State Ledger: `modules/pathfinder/app/foundry_import_state_ledger.py`
- PF2e Rule Query: `modules/pathfinder/app/rule_query.py`
- Pathfinder Player Interaction: `modules/pathfinder/app/player_interaction_orchestrator.py`
- Rule Cache Catalog: `modules/pathfinder/app/rule_cache_catalog.py`

### Authoritative flows
- Message flow:
  1) route -> `get_route_context`
  2) `message_request_factory.build_message_request`
  3) `MessageProcessor.process`
  4) map exception via `message_http_mapping`
  5) schedule session summary write via `ctx.vault`

- Sweep flow:
  1) route admin check
  2) `note_sweep_runner.start_sweep`
  3) schedule background task via `task_runner`
  4) core execution in `vault_sweeper.run_sweep`
  5) status via `sweep_status_store` wrappers

- Health/status flow:
  - `runtime_probe.probe_runtime` drives runtime snapshot
  - `/health` additionally probes embedding model and formats through `health_response`

- PF2e Foundry NeDB chat import flow:
  1) Foundry/ops copies `messages.db` into inbox folder (`/vault/inbox/messages.db` default)
  2) PF2e route `POST /foundry/messages/import` validates `X-Sentinel-Key`
  3) `import_nedb_chatlogs_from_inbox(...)` parses line-delimited NeDB JSON
  4) each message classified to `ic|roll|ooc|system` from `type` + normalized content
  5) result persisted as markdown report note under `mnemosyne/pf2e/sessions/foundry-chat/YYYY-MM-DD/`
  6) response returns summary counts (`imported_count`, `invalid_count`, `class_counts`, `note_path`)

### Policy invariants
- Startup persona policy:
  - persona missing + reachable vault => hard fail
  - vault unreachable => warning + degraded startup
- Sweeper is non-destructive (`_trash/*` moves only).
- Pi harness probe is non-fatal.
- `/health` always returns 200 with degraded fields when needed.

### Validation baseline
- Shipped component versions: `sentinel-core 0.54.3`, `sentinel-discord 0.2.1`, `pf2e-module 1.1.2`, `sentinel-shared 0.1.0`, `music-module 0.1.0`.
- Architecture & milestone completions since `v0.50.1`:
  - **ADR-0007 ActiveModel**: `sentinel-core/app/model.py` `ModelSource` seam (`LMStudioModelSource` / `StaticModelSource`), request-time resolution behind a short TTL.
  - **Phases 44–47 (v0.4.1 Second-Brain Core restoration)**: PARA namespace & taxonomy reroute (`self/`, `notes/`, `ops/`, `inbox/`, `templates/`), trailing `_schema` + `links-index.json` graph analysis (`:graph`, `:stats`, `:check`), 6 Rs pipeline orchestrator (`:capture`, `:seed`, `:ralph`, `:pipeline`, `:reweave`, `:rethink`), and live migration cutover (`:migrate`).
  - **Phase 48 (v0.6.0 Music Lesson Tracker foundation)**: consolidated duplicated `ObsidianClient` into `shared/sentinel_shared/obsidian.py` (+ vendored `graph_check.py`) consumed by both `pf2e` and `music`, and shipped standalone `music-module` service with zero-orphan `music/` hub mesh + generated sweeper protection.
- Live smoke validated: `/health`, `/status` (auth+unauth), `/modules` (`['music', 'pathfinder']`), `/note/classify`, `/message`, warm-tier semantic + BM25 recall, and `:migrate` / `:vault-sweep`.

---

## session_issues
<!-- AI-readable. Compact YAML. Append-only. Each entry: stable ref → fact → mitigation → status. -->

```yaml
repo_state:
  - ref: GIT-001
    fact: ".planning/, .claude/, .agents/, CLAUDE.md, .gitignore are intentionally untracked"
    evidence: "commits 2eec6d2 (remove .gitignore from repo) and dc2a2f1 (untrack local agent/planning artifacts); .gitignore in .git/info/exclude"
    implication: "worktree-isolated agents cannot read .planning/* — fail at <files_to_read>"
    mitigation: "git.branching_strategy=none, workflow.use_worktrees=false; sequential execution on main tree"
    status: applied_for_phase_37
  - ref: GIT-002
    fact: ".gitignore extended locally for secrets/, mnemosyne/, node_modules/, __pycache__/, .env, .DS_Store, .pi/, .claude/settings.local.json, GSD-WORKTREE-DELETION-BUG-REPORT.md, V040-REFACTORING-DIRECTIVE.md"
    persistence: local-only (file is in .git/info/exclude, never tracked)
    note: "extensions survive across sessions on this machine; do not assume gitignore semantics from upstream main"

phase_37_contract_drift:
  - ref: PHASE37-A
    fact: "PlayerStartCommand shipped with payload {user_id} only; /player/onboard requires character_name, preferred_name, style_preset → 422"
    why_missed_by_verifier: "adapter unit tests mocked post_to_module without validating payload against route Pydantic model"
    mitigation_commit: "fix(discord): :pf player start parses pipe-separated onboard args (mitigation for Phase 38)"
    new_contract: "rest=`<character_name> | <preferred_name> | <style_preset>`; empty rest → usage hint, no POST"
    status: deployed
  - ref: PHASE37-B
    fact: "verb name asymmetry — ROADMAP success criterion #1 says 'onboard', dispatcher registers 'start'"
    canonical: "37-CONTEXT.md line 129 — verb is 'start' (start/style allowed pre-onboarding)"
    status: design_lock_honored_no_change_needed
  - ref: PHASE37-C
    fact: "PlayerStateCommand does not exist; GET /player/state is HTTP-only (no Discord verb)"
    intent: by_design
    consumers: orchestrator_gate_logic, foundry_projection_lookups
    status: not_a_bug
  - ref: PHASE37-D
    fact: "routes/foundry._identity_resolver typed for record dict but called with speaker-token string; every Foundry import silently classified speakers as 'unknown'"
    caught_by: "plan 37-14 closeout E2E test (test_phase37_integration.py)"
    fix_commit: 8aee784
    lesson: "wave-7 unit tests passed because they injected their own resolver callable; only route-stack E2E exercised the real wrapper"
    status: fixed_in_phase
  - ref: PHASE37-E
    fact: "PlayerAskCommand posted {user_id, question} but PlayerAskRequest schema requires {user_id, text}; every live :pf player ask 422'd"
    caught_by: "scripts/uat_phase37.py UAT-18 (adapter contract drift regression guard)"
    why_missed_by_verifier: "same blind spot as PHASE37-A — adapter unit test mocked post_to_module without validating against the route's Pydantic model"
    secondary_fix: "PlayerAskCommand response no longer fabricates question_id — route returns {ok, slug, path}, no id is generated; questions.md is a free-form append and the operator picks a question_id when canonizing"
    status: fixed
  - ref: PHASE37-F
    fact: "shipped Phase 37 USER-GUIDE.md described 6 wrong example responses + wrong canonize signature ('<question_id> <green|red> [reason]' instead of '<outcome> <question_id> <rule_text>' with yellow/green/red)"
    caught_by: "manual reconciliation against scripts/uat_phase37.py output"
    lesson: "doc examples must be copy-pasted from real adapter output, not transcribed from intent; verifier should diff doc claims against UAT output"
    status: fixed

doc_audit_findings:
  - ref: DOC-001
    fact: "README.md (3x) + ARCHITECTURE-Core.md (5x) prescribed --pathfinder flag, but shipped sentinel.sh only recognises --pf2e; new-user install instructions silently broke at the up step"
    canonical: "docker profile name = pf2e (compose.yml), module registry name = pathfinder (REGISTRATION_PAYLOAD); intentional split per CLAUDE.md D-12"
    caught_by: "audit triggered by /technical-writer 'confirm all verbs and commands'"
    status: fixed
  - ref: DOC-002
    fact: "README.md /sen subcommand table was correct but incomplete — 24 listed, ~35 shipped (missing :note, :inbox, :vault-sweep, plus 7 :plugin:* commands)"
    canonical: "interfaces/discord/command_router.py + bot.py _SUBCOMMAND_PROMPTS / _PLUGIN_PROMPTS"
    fix: "USER-GUIDE.md now holds the canonical /sen subcommand reference (25 standard + 10 plugin verbs); README.md replaced with a 6-row Quick Reference + pointer to USER-GUIDE; single source of truth"
    status: fixed
  - ref: DOC-003
    fact: "USER-GUIDE.md only documented :pf player verbs; :pf rule/session/npc/foundry/cartosia/ingest/harvest noun namespaces shipped without user-facing docs"
    canonical_source: "interfaces/discord/pathfinder_dispatch.py COMMANDS dict + each pathfinder_*_adapter.py PathfinderResponse content strings"
    fix: "USER-GUIDE.md now covers every shipped :pf <noun> <verb> with copy-pasted-from-source response examples (PHASE37-F discipline)"
    status: fixed

verifier_blind_spots:
  - "adapter→route contract drift invisible when adapter tests mock the HTTP boundary"
  - "verifier PASS requires goal-backward trace from success criterion to behavioral test that exercises the production seam, not the mocked seam"
  - "trust-but-verify must pull at least one E2E curl through the real container before accepting verifier PASS for shipped HTTP features"

deferred_pre_existing:
  - ref: DEFER-001
    file: modules/pathfinder/app/routes/foundry.py:110
    fact: "get_profile NameError"
    introduced_by: "Phase 35 commit ea7da29 (2026-04-26)"
    failing_tests: "test_foundry.py::{test_roll_event_accepted, test_notify_dispatched, test_llm_fallback}"
    status: tracked_in_deferred-items.md
  - ref: DEFER-002
    file: modules/pathfinder/tests/test_registration.py
    fact: "test_registration_payload_has_16_routes stale — payload now has 29 routes"
    rule: "Test-Rewrite Ban — operator decides whether to retire or update"
    status: tracked_in_deferred-items.md

infra_quirks:
  - ref: INFRA-001
    fact: "sentinel-core /modules/{name}/{path} proxy returns 405 for GET-with-query-string"
    repro: "curl -G --data-urlencode 'user_id=X' http://localhost:8000/modules/pathfinder/player/state → 405; same hit direct on pf2e-module:8000 → 200"
    impact_on_discord: "none — Discord adapter uses POST routes; only HTTP debug/curl affected"
    status: out_of_scope_unfiled

phase_38_queued:
  ref: PHASE38
  goal: "multi-step Discord onboarding dialog replacing one-shot pipe args"
  driver: "37-CONTEXT.md line 129 unimplemented in Phase 37"
  preserves: "v0.5 pipe-separated one-shot syntax (regression coverage required)"
  next_action: "/gsd-spec-phase 38"
  status: queued_in_ROADMAP

dockerfile_dep_check_phase_37:
  fact: "no new Python deps introduced in Phase 37"
  imports: stdlib + fastapi + pydantic + yaml (all pre-existing)
  dual_ship_required: false

vault_sweep_bugs_fixed_2026-05-11:
  - ref: SWEEP-001
    fact: "embed_texts / Embeddings did not pass api_key to litellm.aembedding; litellm requires non-empty api_key even for local LM Studio endpoints that do not validate it"
    symptom: "sweep stuck at 88/88 files_processed, never advancing past embedding step; no LLM activity visible"
    fix: "added api_key param to embed_texts (default 'lm-studio') and Embeddings.__init__; composition.py passes settings.lmstudio_api_key or 'lm-studio'"
    files: "app/clients/embeddings.py, app/composition.py"
    status: fixed
  - ref: SWEEP-002
    fact: "note_sweep_runner._dry_runner used get_status() which returns dict(_SWEEP_STATUS) — a copy; mutations to the copy never persisted, status stuck on 'running' forever"
    symptom: "dry-run sweep completes (logs show warning + finish) but GET /vault/sweep/status always returns status=running"
    fix: "added patch_sweep_status(**kwargs) to sweep_status_store that mutates _SWEEP_STATUS directly; _dry_runner now calls patch_sweep_status() instead of get_status()[...] ="
    files: "app/services/sweep_status_store.py, app/services/note_sweep_runner.py"
    status: fixed
  - ref: SWEEP-003
    fact: "ruff formatter drops imports it classifies as unused on every file save/format pass; affected both classify_note re-export in note.py and patch_sweep_status import in note_sweep_runner.py"
    rule: "intentional re-exports for test patching require # noqa: F401; imports used only in nested closures (like _dry_runner) survive only if formatter does not reorder the import block"
    mitigation: "classify_note import carries # noqa: F401; patch_sweep_status import must be present — verify after any formatter run touches note_sweep_runner.py"
    status: ongoing_vigilance

vault_sweep_features_added_2026-05-11:
  - ref: FEAT-001
    fact: "vault sweeper now accepts source_folder param to scope walk to a specific vault folder instead of the whole vault"
    api: "POST /vault/sweep/start body: {user_id, source_folder: str = '', force_reclassify, dry_run}"
    threading: "SweepStartRequest.source_folder → start_sweep(source_folder) → run_sweep(source_folder) → walk_vault(client, root=source_folder)"
    note: "walk_vault already had root param — feature was exposing it, not adding new logic"
    status: shipped

hot_tier_learning_areas_2026-05-11:
  fact: "self/learning-areas.md added to _SELF_PATHS in message_processing.py and status.py; read on every message alongside identity/methodology/goals/relationships/reminders"
  vault_path: "self/learning-areas.md (vault root, NOT mnemosyne/self/)"
  content: "operator-maintained summary of active learning domains (music production, bass, Coincert, Spanish, health)"
  removal: "delete vault file + revert one-line addition in message_processing.py and status.py self_paths lists"
  gotcha: "Obsidian REST API paths for self/ files are relative to vault root, not to the mnemosyne/ subfolder on disk — writing to /vault/mnemosyne/self/X is a different path than /vault/self/X"
  status: active

obsidian_path_gotcha:
  fact: "mnemosyne/ is the local git-ignored directory holding vault content on disk, but Obsidian REST API paths are relative to the vault root — self/identity.md in code = /vault/self/identity.md in REST = <obsidian_vault_root>/self/identity.md on disk, not mnemosyne/self/identity.md"
  implication: "when writing vault files via curl or code, use /vault/self/X not /vault/mnemosyne/self/X"
  status: documented

warm_tier_2026-05-11:
  status: verified_live_2026-05-11
  release: v0.50.1
  file: sentinel-core/app/services/message_processing.py
  fixes:
    WARM-001: "_append_warm_tier calls vault.read_note() in parallel; full body injected; snippet fallback if read fails"
    WARM-002: "threshold -200.0 (was 0.5); missing-score default float('-inf') (was 0.0); Obsidian BM25 scores are negative"
    WARM-003: "exclusions: ops/, _trash/, self/ (was ops/sessions/, ops/sweeps/ only)"
    WARM-004: "_best_search_query() returns longest consecutive non-stopword run; queries >5 words use run not full message"
  obsidian_search_invariant: "conjunctive AND only; more terms = fewer matches; OR is a literal term not a boolean"
  future_work: "vector-search path via litellm embeddings from sweeper would replace BM25 heuristics permanently"
```
