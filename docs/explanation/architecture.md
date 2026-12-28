# Sentinel of Mnemosyne — Architecture Explanation

**Type:** Explanation (Diataxis)
**Version audit:** Sentinel Core `v0.58.1`, Discord interface `v0.8.0`, Pathfinder module `v1.4.0`, Music module `v0.7.0`, Shared `v0.2.2` (Unified Release `sentinel-v0.59.4`)
**Scope:** Core system (Path B) — interface layer, Sentinel Core container, AI provider layer, module API gateway, Obsidian vault, and module integrations.

For the full API specification, env vars, ports, schemas, and file formats, see [`../reference/api-and-contracts.md`](../reference/api-and-contracts.md).
For the full vault folder and file-format specification, see [`../reference/obsidian-vault.md`](../reference/obsidian-vault.md).

---

## 1. System Overview

The Sentinel of Mnemosyne is a self-hosted, containerised AI assistant platform. `sentinel-core` routes chat through its `ModelRuntime` seam ([ADR-0009](../adr/0009-openai-standard-local-model-runtime.md)) and acts as the API gateway for all module containers.

```
┌─────────────────────────────────────────────────┐
│            INTERFACE LAYER                      │
│   (Discord /sen, Messages — one container each) │
└────────────────────┬────────────────────────────┘
                     │  HTTP POST /message
                     │  X-Sentinel-Key header
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                 SENTINEL CORE CONTAINER                         │
│   FastAPI router · APIKeyMiddleware                             │
│   ModelRegistry · ProviderRouter · Module Registry              │
│   POST /message (chat) · POST /modules/register                 │
│   POST /modules/{name}/{path} (proxy)                           │
└──────────┬─────────────────┬───────────────────────────────────┘
           │                 │
           │ ModelRuntime    │ httpx proxy (registered modules)
           ▼                 ▼
┌──────────────────┐  ┌──────────────────────┐
│  AI PROVIDER     │  │  MODULE CONTAINERS   │
│  ModelRuntime    │  │  (Pathfinder v1.4.0, │
│  → Local OpenAI  │  │  Music v0.7.0, ...)  │
│  → Claude API    │  │  Each: FastAPI       │
└──────────────────┘  │  POST /register →    │
                      │  sentinel-core       │
                      └──────────────────────┘

              ┌──────────────────────────┐
              │  OBSIDIAN VAULT (host)   │
              │  REST API plugin         │
              └──────────────────────────┘
```

**Current release snapshot:**
- Core route seam uses `RouteContext` (`app.state.route_ctx`) with strict access, and startup wiring is centralized in `initialize_startup()`.
- `ActiveModel` (`sentinel-core/app/model.py`) resolves model identity, context window, and stop sequences at request time behind a 60s TTL instead of pinning scalars at startup.
- Pathfinder (`v1.4.0`) and Music (`v0.7.0`) register via `POST /modules/register` and serve through the `/modules/{name}/{path}` proxy (see [About the Music module architecture](music-module-architecture.md)).
- The second-brain memory subsystem — `Recall` + `SemanticRecall`, `_schema` + wikilink graph, the 6 Rs pipeline, and PARA taxonomy — is operational (see [About second-brain memory](second-brain-memory.md)).
- Channel-scoped routing and 2nd-brain isolation are enforced in-process by `ChannelGateway`, `SpaceScope`, and `PersonalityEngine` ([ADR-0011](../adr/0011-channel-scoped-personalities-and-second-brain-isolation.md); see [About channel-scoped personalities and 2nd-brain isolation](channel-personalities-and-isolation.md)).

**Chat path:** `POST /message → APIKeyMiddleware → InjectionFilter → ModelRuntime → OutputScanner → response`

**Module proxy path:** `POST /modules/{name}/{path} → APIKeyMiddleware → Module Registry lookup → httpx proxy → module container → response`

**The AI layer:** `ModelRuntime` ([ADR-0009](../adr/0009-openai-standard-local-model-runtime.md)) — selects `HttpOpenAIWireAdapter` (LM Studio, mlx-serve, llama.cpp, Ollama) or `LiteLLMCloudAdapter` (Claude API / cloud providers) behind one runtime interface.
**The memory:** Obsidian vault (Mnemosyne) — persists all knowledge as human-readable markdown.
**The gateway:** Sentinel Core — routes messages, proxies module requests, orchestrates Obsidian writes.

---

## 2. Technology Decisions

For the full decision records, see [ADR-0001](../adr/0001-sentinel-persona-source.md) through [ADR-0012](../adr/0012-discord-surface-decomposition-and-persona-delivery.md).

### LiteLLM-Direct for Chat and `ActiveModel` Resolution

**Status:** Accepted (2026-04-20)
**Decision:** Use LiteLLM-direct for all chat completions. Implement a module API gateway in sentinel-core.

**Context:** Phase 25 shipped LiteLLM-direct as the working chat path. Phase 27 formalises this as the canonical architecture (Path B). The original design (Path A) described Pi harness as the primary AI execution layer, but Pi was never in the critical message path in the deployed system. Pi harness has been fully removed as of v0.50.2.

**What Path B gives us:**
- Single, direct, auditable chat path: sentinel-core → LiteLLM → AI provider
- Module containers are independently deployable FastAPI apps that register with sentinel-core at startup
- sentinel-core proxies module requests — callers need only know sentinel-core's address

**Rationale:**
- Simpler message path — fewer hops, easier to reason about
- Module containers are independently testable and deployable; sentinel-core is the stable hub
- Path B was already the operational reality as of Phase 25

**Consequences:**
- sentinel-core is the single process that must be running for chat and module routing to work
- Module containers must implement `POST /register` and call it at startup

---

### ADR-002: Obsidian Local REST API for Vault Writes

**Status:** Accepted
**Decision:** Use the [obsidian-local-rest-api](https://github.com/coddingtonbear/obsidian-local-rest-api) community plugin for all programmatic reads and writes to the vault.

**Context:** Obsidian is a local file-based system. External programmes can write `.md` files directly to the vault folder and Obsidian will detect them. However, direct file writes have race conditions and don't integrate with Obsidian's indexing. The Local REST API plugin provides a proper HTTPS API with authentication.

**Key capabilities this gives us:**
- `PUT /vault/{path}` — create or replace a file
- `PATCH /vault/{path}` — surgical edits (append to section, prepend, replace specific heading)
- `GET /vault/{path}` — read a file
- `GET /search/simple/` — full-text search across the vault
- `GET /tags/` — query all tags and usage counts
- Requires an API key (set once in Obsidian settings, stored as `OBSIDIAN_API_KEY` env var)

**Consequences:**
- Obsidian must be running on the Mac for the REST API to be available
- API key must be configured on first setup

---

### ADR-003: LM Studio as Primary AI Provider

**Status:** Accepted
**Decision:** Target LM Studio running on the local AI host as the primary AI backend. Use its OpenAI-compatible API endpoint via LiteLLM.

**LM Studio technical details:**
- Runs at `http://<your-host>:1234` by default (configurable)
- Exposes OpenAI-compatible API at `/v1/` — same request format as OpenAI's API
- Endpoints: `GET /v1/models`, `POST /v1/chat/completions`

**LiteLLM configuration for LM Studio:**
```python
# model_string: "openai/<model_name>"
# api_base: LMSTUDIO_BASE_URL
```

**Provider swap path:** Because LiteLLM abstracts provider differences, switching to `mlx-serve`, `llama.cpp`, Claude, or Ollama requires only changing environment variables. No code changes.

**Consequences:**
- The AI host must be on the same local network as the Docker host
- LM Studio must have a model loaded before the Sentinel can respond

---

### ADR-004: FastAPI (Python) for Sentinel Core

**Status:** Accepted
**Decision:** Implement the Sentinel Core container in Python using [FastAPI](https://fastapi.tiangolo.com/).

**Why Python + FastAPI:**
- Async-native — handles concurrent interface calls and module proxy requests cleanly
- FastAPI produces automatic API documentation (`/docs`)
- Pydantic v2 integration for request/response validation
- Python is the standard AI/automation ecosystem language

**Consequences:**
- Single Python container serves chat, module registry, and module proxy
- Standard Python 3.12 Docker image (`python:3.12-slim`)

---

### ADR-005: Docker Compose with `include` Directive for Modularity

**Status:** Accepted
**Decision:** Base system in `docker-compose.yml`. Each interface and module provides its own compose fragment included via the `include` directive (Compose v2.20+).

**How it works:**
```bash
# Start just the core
docker compose up

# Start core + Discord interface + Pathfinder module
./sentinel.sh --discord --pf2e up -d
```

`sentinel.sh` builds the compose invocation from flags. The `include` directive resolves paths relative to each included file's directory — no `-f` flag stacking.

**Consequences:**
- Adding a module never touches `docker-compose.yml`
- Each module compose fragment is self-contained

---

### ADR-006 / ADR-0009: Standard OpenAI Local Wire + LiteLLM Cloud Fallback

**Status:** Accepted ([ADR-0009](../adr/0009-openai-standard-local-model-runtime.md))
**Decision:** Route all local OpenAI-compatible servers (LM Studio, Ollama, `llama.cpp`, `mlx-serve`, vLLM) directly over `httpx` through `HttpOpenAIWireAdapter` and `ModelRuntime` (`sentinel-core/app/model_runtime.py`), confining `LiteLLM` (`LiteLLMCloudAdapter`) strictly to non-OpenAI cloud fallback (Anthropic Claude).

**What this gives us:**
- Zero-config plug-and-play port auto-probing (`:1234`, `:11434`, `:11234`, `:8000`, `:8080`) or single-URL `AI_BASE_URL` setup
- Automatic model discovery, chat/embedding partitioning, and curated preferred-model tie-breaking without hardcoded vendor switches
- Fail-closed embedding drift protection and vendor-agnostic destructive-sweep readiness checks

### Cross-platform embeddings and the portable CPU sidecar

Instead of maintaining separate per-accelerator adapters for Apple Silicon (MLX), NVIDIA (CUDA), and AMD (ROCm/Vulkan), Sentinel Core treats every local or hosted inference server as a single OpenAI-compatible wire (`HttpOpenAIWireAdapter`) and centralizes model-family differences behind `EmbeddingSpec` in `sentinel-core/app/model_policy.py`. Callers pass raw text plus a semantic `purpose` (`"document"`, `"query"`, or `"raw"`), and `ModelRuntime` applies the active model's required prompt prefix automatically, while returning the active `model` and `dimensions` from `POST /embeddings` so downstream modules such as Pathfinder record true model provenance.

For setups where the primary server only serves chat models (or when running cloud-only), the opt-in `--embeddings` Compose profile launches a multi-arch (`linux/amd64` + `linux/arm64`) CPU-only `llama.cpp` sidecar (`sentinel-embeddings:8081`). `ModelRuntime` always prefers an embedding model on the primary GPU server when one is available, falls back to the sidecar only when the primary has no matching embedder (with a 10s negative cache when stopped), and enforces `VaultEmbeddingLock` across both wires so switching servers never silently mixes incompatible vector spaces.

### BYOC judge and decision matrix

Sentinel Core exposes one shared binary criteria-evaluation seam (`JudgePort.evaluate` in `shared/sentinel_shared/judge_contract.py` and `POST /provider/judge` backed by `sentinel-core/app/judge_runtime.py`). No new Sentinel container is introduced: Core connects over HTTP to any OpenAI-compatible judge endpoint (`JUDGE_BASE_URL`, or auto-detected on `AI_BASE_URL`) via `OpenAIWirePort.chat_complete_raw`.

Each `JudgeRequest` evaluates 1..N atomic binary criteria (each requiring explicit `polarity` and `severity`) sequentially over a byte-identical `(documents, turns)` prefix so single-slot `llama-server` deployments reuse KV cache across checks (~647ms/criterion in `<no-think>` mode), escalating at most one borderline check (`0.25 <= p_pass <= 0.75`) to `<think>` while keeping calibrated `logprobs` authoritative. When no judge server is configured or reachable, `POST /provider/judge` returns `200 OK` with `status="unavailable"` so workflows degrade cleanly.

### Containerized Obsidian and the Local REST API proxy

For headless Linux or NAS deployments without a desktop Obsidian instance, Sentinel uses the upstream multi-arch `lscr.io/linuxserver/obsidian` (Selkies) image under the opt-in `obsidian` profile rather than maintaining a custom Obsidian container image. Vault notes (`/vaults/Mnemosyne`) and Electron/Selkies application state (`/config`) are mounted separately so vault backups and snapshots stay clean without capturing browser caches. Because `obsidian-local-rest-api` defaults to loopback (`127.0.0.1:27123`), the optional `obsidian-proxy` profile runs a lightweight `alpine/socat` sidecar sharing Obsidian's network namespace (`0.0.0.0:27125` → `127.0.0.1:27123`) so `sentinel-core` and module containers can reach the REST API over the internal Docker network without modifying the upstream image.

---

## The Second-Brain Memory Subsystem

For a full explanation of Recall tiers, PARA taxonomy, born-compliant notes, the 6 Rs pipeline, and the flat-7 → PARA cutover, see [About second-brain memory](second-brain-memory.md).

### Unified Background-Job Lifecycle (`VaultJobs`)

Long-running vault operations—vault sweeps, 6 Rs pipeline runs, and vault migrations—execute asynchronously via `VaultJobs` (`sentinel-core/app/services/vault_jobs.py`), attached to `AppGraph.vault_jobs` and `RouteContext.vault_jobs`. Consolidating four separate status stores into a single `VaultJobs` coordinator gives all `/vault/{sweep,pipeline,migrate}/{start,status}` endpoints a consistent lifecycle, retains strong task references in `TaskRunner` (with `ManualTaskRunner` for deterministic tests) so background tasks are never garbage-collected mid-flight, and preserves the Track B lock handoff during vault migrations.

---

## The Discord Interaction Subsystem

The Discord interface (`interfaces/discord`) uses an Ergonomic Hybrid Interaction Model combining global slash commands, message context menus, Components V2, Modals V2, and signed stateless `ActionToken` buttons with optional `MESSAGE_CONTENT` compatibility for legacy `:` thread shortcuts. For the full design rationale, see [About the Discord interaction model](discord-interaction-model.md) and [ADR-0008](../adr/0008-discord-interaction-model.md).

## Channel-Scoped Personalities & 2nd-Brain Isolation

`ChannelGateway` resolves each incoming `ChannelAddress` (`source`, `channel_id`, `workspace_id`, `thread_id`) into a `ChannelBinding` and `SpaceScope`, isolating private `arscontexta` second-brain memory (`self/`, `notes/`, `ops/`) from domain channels (`pathfinder`, `music`) and unbound `general` channels. `PersonalityEngine` compiles 4-dimension `arscontexta` parameters (`ops/derivation/{persona_id}.md`) into natural prose (`self/identities/{persona_id}.md`) while preserving the invariant that personality never contradicts methodology ([ADR-0011](../adr/0011-channel-scoped-personalities-and-second-brain-isolation.md)).

---

## 10. Build Sequence History (v0.1 → v0.52.0)

### Phases 1–4: Core Loop, Memory, Voice, AI Layer

The foundation was built incrementally across the first four phases. Phase 1 established the sentinel-core FastAPI container and the LiteLLM-direct chat path. Phase 2 introduced Obsidian integration, encoding the design principle that the vault — not a relational database — is the system of record for all persistent knowledge. Phase 3 added the Discord interface container, validating the multi-interface model in which each channel adapter is an independent, replaceable container that speaks the standard message envelope. Phase 4 hardened the AI layer with the token guard, model registry, and ProviderRouter fallback logic. By the end of Phase 4, the core loop was complete and proven in production.

### Phase 11: First Path B Module (v0.50 — Pathfinder 2e)

Phase 11 delivered the first module under the Path B contract. The Pathfinder module container was scaffolded as a standalone FastAPI service exposing NPC management, session capture, and dialogue generation endpoints. The module registered itself with sentinel-core at container startup by calling `POST /modules/register`, which populated the in-memory `ModuleRegistry` with the module's name, reachable URL, and declared routes. A compose fragment (`modules/pathfinder/docker-compose.yml`) was added for the module, and the `sentinel.sh` wrapper was extended with a `--pf2e` flag that maps to the Docker Compose profile `pf2e`. The distinction between the Docker profile name (`pf2e`) and the module registry name (`pathfinder`) was deliberate: profile names are short compose identifiers; registry names are the logical keys used by the proxy router. Proxy correctness was verified by confirming that `POST /modules/pathfinder/npcs` reached the pathfinder container transparently. The phase concluded with `./sentinel.sh --discord --pf2e up -d` bringing up the full stack.

### Phases 39–41 and v0.6.0 Phases 44–47: The Second-Brain Arc

Phases 39–41 laid the groundwork for the memory subsystem: Phase 39 extracted recall into its own module, Phase 40 added semantic (embedding-backed) recall alongside the existing keyword/recency paths, and Phase 41 introduced typed session summaries so episodic history could be recalled with the same structure the rest of the system relies on. v0.6.0 then built the second-brain proper across four phases: Phase 44 established the PARA taxonomy foundation (`inbox/`, `notes/`, `ops/`); Phase 45 added the note-quality schema and wikilink graph (`_schema`, born-compliant notes, `GET /vault/graph`); Phase 46 shipped the 6 Rs pipeline orchestrator as a background process; and Phase 47 executed the one-shot migration cutover that moved legacy flat-7 vault content into the new structure.

---

## 11. Design Decisions Still Open

| # | Question | Notes | Target |
|---|---|---|---|
| 1 | Registry durability beyond heartbeat | Pathfinder now re-registers on startup and by heartbeat. A durable registry is still optional unless more modules need stronger discovery guarantees. | Future |
| 2 | Module health aggregation | Sentinel Core exposes `/modules` and returns proxy errors, but does not yet aggregate module health into `/status`. | Future |
| 3 | Module API versioning | Module routes are unversioned. Add version prefixes only when there is a concrete compatibility boundary to maintain. | Future |

---

## Module: Pathfinder Chat Projection

### Concept

When the Foundry VTT module exports a chat log, the Pathfinder module's import endpoint processes each chat record and projects it into the Obsidian vault. The projection writes into two target namespaces: per-player chat-maps (capturing voice patterns, notable moments, party dynamics, and a chronological timeline) and per-NPC notes (appending a row to each NPC's Foundry Chat History section). This makes session dialogue a first-class memory artifact: the next conversation can recover not just what was discussed in abstract but who said what, in what tone, and to whom.

### Idempotency

Idempotency is per-record per-target. Re-running a live import against the same inbox produces zero new vault writes. This guarantee matters because chat exports from Foundry are cumulative — a second export of the same campaign will contain all records from the first export plus any new ones. Without per-record tracking, every re-run would duplicate existing notes. The design therefore tracks each projected record individually rather than by import batch: a record is either in the dedupe set or it is not, regardless of how many times the import endpoint has been called.

### State File

The dedupe state is stored in-place at `<inbox_dir>/.foundry_chat_import_state.json`. This file contains three arrays: `imported_keys` (chat records that have been parsed and classified), `player_projection_keys` (records that have been projected into a player chat-map), and `npc_projection_keys` (records that have been projected into an NPC note). Storing the state file alongside the inbox rather than in the vault or in a database was a deliberate choice: it keeps the import artefacts co-located with their source data, survives vault restructuring without path changes, and remains human-readable and easily inspectable or reset.

### Phase 1 RPG Seam & Campaign Stats

Pathfinder `v1.4.0` introduces the Phase 1 RPG boundary (`VaultNamespace`, `RulesetAdapter`, `Pf2eAdapter`, `GenericNarrativeAdapter`, and `GameSystemRegistry`) alongside Foundry v12+ chat export support (`type="base"` / `style` and `rolls[]` classification). Deterministic chat-event extraction populates `mnemosyne/pf2e/stats/campaign-ledger.md` via `POST /foundry/stats` and `POST /foundry/stats/rebuild`, powering `/pf stats` and the `WR-07` Bard's Tally narrative summary. See [RPG Module and Chat Stats](../plans/RPG-MODULE-AND-CHAT-STATS.md) for the multi-ruleset roadmap.
