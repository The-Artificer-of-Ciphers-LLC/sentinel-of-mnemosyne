# ADR-0011: Channel-Scoped Personalities & Private 2nd-Brain Isolation

- **Status:** Accepted
- **Date:** 2026-12-27
- **Scope:** `sentinel-core/`, `interfaces/discord/` (core seam)
- **Related:** [ADR-0001](0001-sentinel-persona-source.md), [ADR-0003](0003-recall-module.md), [ADR-0004](0004-semantic-recall.md), [ADR-0008](0008-discord-interaction-model.md), [ADR-0012](0012-discord-surface-decomposition-and-persona-delivery.md)

---

## Context

`sentinel-core` previously conflated the Sentinel gateway and AI runtime with the owner's private `arscontexta` 2nd brain:

1. **Routing context dropped at the seam:** `CorePort.chat` (`interfaces/discord/core_port.py`) accepted only `(user_id, content)` and omitted `source` and `channel_id`. `MessageEnvelope` (`sentinel-core/app/models.py`) defined `source` and `channel_id`, but `build_message_request` (`sentinel-core/app/services/message_request_factory.py`) discarded both, and `MessageRequest` had no fields for channel or workspace identity.
2. **Global persona and memory bleed:** `MessageProcessor.process` loaded a single global `sentinel/persona.md` for every caller and channel. `Recall.assemble` unconditionally loaded owner `self/*`, `ops/sessions/*`, and global `notes/*` semantic recall on every `POST /message`.
3. **Three-Space conflation (`self/`, `notes/`, `ops/`):** `RecallConfig.self_paths` mixed `ops/reminders.md` into the `self/` hot-tier list, and `post_message` unconditionally scheduled `_schedule_session_summary` (`ops/sessions/`) and `_schedule_chat_note` (`inbox/` -> `notes/`), polluting the owner's private vault with Pathfinder, Music, and general server chatter.
4. **Missing `arscontexta` personality layer:** There was no machine-readable 4-dimension derivation (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`), no per-identity `self/identities/*` natural-prose realization, and no structural enforcement of `arscontexta`'s invariant: *"Personality never contradicts methodology."*

Because privacy isolation belongs inside `sentinel-core` rather than any single interface adapter, Discord, Apple Messages, and future interfaces must inherit the exact same 2nd-brain isolation guarantee across one shared seam.

---

## Decision

Separate the `sentinel-core` gateway and channel-routing **module** from the private `arscontexta` 2nd-brain **module** behind a narrow `ChannelGateway` **interface** and a `SpaceScope` guardrail, using `/codebase-design` principles for **depth**, **leverage**, and **locality**.

### 1. Propagate Full Channel Identity Across the Core Seam

Extend the transport **interface** without breaking existing callers:

- **`ChannelAddress`:** `(source, channel_id, workspace_id, thread_id)` uniquely identifies the origin of any interaction (`discord`, `imessage`, etc.).
- **`CorePort` -> `MessageEnvelope` -> `MessageRequest`:** `CorePort.chat` propagates `source`, `channel_id`, `workspace_id`, and `thread_id` into `MessageEnvelope` (`sentinel-core/app/models.py`), and `build_message_request` preserves all four fields onto `MessageRequest`.
- **`ResponseEnvelope`:** Returns `content`, `model`, plus resolved presentation metadata (`domain_id`, `persona_id`, `display_name`, `avatar_url`) so interface **adapters** can render the active persona without re-querying.

### 2. Deep `ChannelGateway` Seam & Safe-by-Default Resolution

`ChannelGateway` is a deep **module** exposing three primary entry points (`resolve_binding`, `bind_channel`, `dispatch`) backed by a `ChannelBindingRegistry` (`ChannelBindingStore` **adapter**):

- **Owner DMs** (`source="discord"`, `workspace_id is None`, owner actor) resolve to `domain_id="second_brain"` with `memory_scope="owner_private"`.
- **Unbound guild channels** fail closed to `domain_id="general"` with `memory_scope="ephemeral"` (zero owner vault reads, zero `inbox/` or `ops/` writes).
- **Bound guild channels** (and optional `thread_id` overrides) resolve to their configured `(domain_id, persona_id, access_mode, memory_scope)`.
- **Authorization:** Only `AccessPolicy.admin_ids` (owner) may bind a channel to `second_brain`, and `second_brain` enforces `owner_only` at `dispatch` time.

### 3. `SpaceScope` & Private 2nd-Brain Isolation

`SpaceScope` enforces Three-Space separation (`self/`, `notes/`, `ops/`) and isolates owner memory from all other domains:

- **`Recall` parameterized by `SpaceScope`:**
  - `second_brain`: loads owner `self/*` (with `ops/reminders.md` separated from `self_paths` into its own explicit `ops` loader), owner `ops/sessions/*`, and `notes/*` semantic recall.
  - `pathfinder`: loads `mnemosyne/pf2e/*` only (NPCs, sessions, rulings, per-player namespaces).
  - `music`: loads `music/*` only (practice logs, lessons, ideas, routines).
  - `general`: empty memory scope (stateless conversation).
- **`SecondBrainModule` extraction:** `_schedule_chat_note` and `_schedule_session_summary` are removed from the unconditional `POST /message` path and gated behind `SpaceScope` so non-`second_brain` channels never read owner `self/*` or `notes/*` and never write to owner `inbox/` or `ops/sessions/`.

### 4. `arscontexta` `PersonalityEngine` & Methodology Invariant

`PersonalityEngine` separates machine-readable personality parameters from prompt prose:

- **Derivation (`ops/derivation/*`):** Stores the 4 `arscontexta` dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) and derivation rationale per persona.
- **Realization (`self/identities/*`):** Compiles those 4 dimensions into natural prose in `self/identities/{persona_id}.md` (never raw config keys or numeric scores in system prompts).
- **Methodology-Invariant Composition:** `MessageProcessor` always composes `system_prompt = [DomainMethodology] + [PersonaIdentityProse]`. *"Personality never contradicts methodology"* is enforced structurally: persona prose may shape tone and voice, but never disables domain rules (such as 6 Rs vault rules, PF2e rules accuracy, or trading/finance limits).

### 5. `/codebase-design` Architecture & Dependency Strategy

| Element | Role in `/codebase-design` | Strategy |
|---|---|---|
| `ChannelGateway`, `SpaceScope`, `PersonalityEngine` | Deep **modules** behind narrow **interfaces** | **In-process** policy, prompt composition, and scope checks; high **leverage** for callers (`discord`, `imessage`, tests) and high **locality** for privacy fixes. |
| `ChannelBindingStore`, `ScopedMemoryPort` / `Vault`, `self/identities/*` | **Local-substitutable** **seams** | JSON/SQLite and Obsidian Vault **adapters** in production; in-memory / `tmp_path` **adapters** in tests. Storage layout remains hidden behind the **interface**. |
| `CorePort` (`interfaces/discord` -> `sentinel-core`) | **Remote-but-owned** **seam** | `HttpCoreAdapter` in production, `InMemoryCoreAdapter` in tests; propagates `(source, channel_id, workspace_id, thread_id)`. |
| Discord Gateway/REST/Webhooks, LLM providers | **True-external** **adapters** | Isolated at the outer edge ([ADR-0012](0012-discord-surface-decomposition-and-persona-delivery.md), [ADR-0009](0009-openai-standard-local-model-runtime.md)). |

---

## Consequences

- **Fail-closed privacy:** Non-`second_brain` channels and non-owner actors cannot reach owner `self/*`, `notes/*`, or `inbox/` through `POST /message` or any interface **adapter**.
- **Interface portability:** Future interfaces (Apple Messages, Slack, Telegram) inherit channel-scoped personalities and 2nd-brain isolation automatically by sending `ChannelAddress` fields in `MessageEnvelope`.
- **Replace-don't-layer testing:** Contract tests exercise `ChannelGateway` and `SpaceScope` directly through the **interface** over in-memory **adapters**, verifying zero cross-domain reads or writes without mocking internal helpers.
