# Channel-Scoped Personalities & Private 2nd-Brain Separation — Architecture Redesign

**Status:** Implemented (see ADR-0011, ADR-0012)
**Date:** 2026-12-27
**Scope:** `sentinel-core/`, `interfaces/discord/`, `docs/PRD-Sentinel-of-Mnemosyne.md`, `modules/pathfinder/`, `modules/music/`
**Design Vocabulary:** Follows `/codebase-design` (`SKILL.md`, `DEEPENING.md`, `DESIGN-IT-TWICE.md`): **module**, **interface**, **implementation**, **depth**, **seam**, **adapter**, **leverage**, **locality**.

---

## 1. Executive Summary & PRD / Ars Contexta Audit

A parallel audit of `docs/PRD-Sentinel-of-Mnemosyne.md`, `The-Artificer-of-Ciphers-LLC/arscontexta` (`v0.8.0`), and the shipped `sentinel-core`, `interfaces/discord`, `modules/pathfinder`, and `modules/music` implementations revealed that **the current architecture conflates the Sentinel gateway/AI runtime with the owner's private 2nd brain**. Because channel identity is dropped at the transport seam, every Discord channel—whether `#pathfinder`, `#music`, or `#second-brain`—shares one global persona, reads the owner's private vault, and writes chat captures back into the owner's private inbox.

### 1.1 PRD Drift & Contradictions (`docs/PRD-Sentinel-of-Mnemosyne.md`)

| PRD Section | PRD Claim | Shipped Reality |
|---|---|---|
| Header & §6.2 / §8 | `v0.54.3`, `music v0.1.0` (Phase 48 scaffold), full `music` planned for `v0.6` | `modules/music/app/main.py` is `v0.4.4`, registering `practice/log`, `lesson/log`, `idea/capture`, `history/*`, `routine/*`, and `discovery/*`. |
| §2, §3.1, §3.2 | "LiteLLM-direct as the AI layer" with no intermediate layer | `docs/adr/0009-openai-standard-local-model-runtime.md` replaced vendored LiteLLM local routing with `ModelRuntime` + `OpenAIWirePort` (`HttpOpenAIWireAdapter` over `/v1/*`) and confined `litellm` to `LiteLLMCloudAdapter`. |
| §3.1, §3.2 | Core routes only `/message`, `/modules/*`, and provider chat | `docs/adr/0010-byoc-judge-decision-matrix.md` added `JudgePort` (`POST /provider/judge`, `JudgeRuntime`) inside `sentinel-core`. |
| §3.2, §7.1 | Discord is a thin translation layer using `@mention`/prefix triggers, `/recall [topic]`, and module-registered slash commands | `docs/adr/0008-discord-interaction-model.md` + `interfaces/discord/discord_commands.py` hardcode 4 global slash roots (`/sen`, `/vault`, `/music`, `/pf`) + 3 Message Context Menus on a zero-`MESSAGE_CONTENT` baseline, `ui.LayoutView` (Components V2), Modals V2, and HMAC `ActionToken`. |
| §3.1, §3.2, §3.4 | `sentinel-core` is a narrow gateway | §3.4 exposes 2nd-brain routes (`/self/profile`, `/note/classify`, `/inbox*`, `/vault/*`, `/context/{user_id}`), and `MessageProcessor` + `Recall` + `_schedule_chat_note` bake owner memory directly into `POST /message`. |
| §10 | Multi-user / multi-tenant is out of scope for `v1.0` | `modules/pathfinder/app/routes/player.py` and `docs/reference/obsidian-vault.md` already implement per-player isolated namespaces (`mnemosyne/pf2e/players/{player_slug}/`). |

### 1.2 Ars Contexta Alignment Gaps

Comparing `sentinel-core` against `arscontexta` (`reference/three-spaces.md`, `reference/self-space.md`, `reference/personality-layer.md`) surfaces three structural violations:

1. **Three-Space Conflation (`self/`, `notes/`, `ops/`):**
   - `RecallConfig.self_paths` (`sentinel-core/app/services/recall.py`) mixes `ops/reminders.md` into the `self/` hot-tier list.
   - `post_message` (`sentinel-core/app/routes/message.py`) unconditionally schedules `_schedule_session_summary` (`ops/sessions/`) and `_schedule_chat_note` (`NoteIntake.classify_and_apply` -> `ops/` or `inbox/` -> `notes/`), polluting the owner's private `ops/` and `notes/` with Pathfinder, Music, and server chatter.
   - `interfaces/discord/bot.py` (`_persist_thread_id`, `setup_hook`) writes transport thread IDs directly into `ops/discord-threads.md`.
2. **Missing Per-Identity `self/` Isolation:**
   - `arscontexta` (`reference/self-space.md`) specifies that `self/` is configurable (off for domain/research workspaces, on for personal assistant) and notes that multi-agent/multi-persona systems require separate `self/` spaces per identity.
   - `Recall._hot_self` (`sentinel-core/app/services/recall.py`) loads the same global `self/` files (and lazily creates missing stubs via `_ensure_self_stub`) on every `POST /message`, regardless of channel or domain.
3. **Global Persona vs. Ars Contexta Personality Layer:**
   - `MessageProcessor.process` (`sentinel-core/app/services/message_processing.py`) reads one global `sentinel/persona.md` (per ADR-0001), with `_FALLBACK_PERSONA` hardcoded as *"You are the Sentinel — the user's 2nd brain."*
   - There is no machine-readable 4-dimension derivation (`warmth`, `opinionatedness`, `formality`, `emotional_awareness` in `ops/derivation.md`), no natural-prose realization per identity (`self/identity.md`), and no enforcement of `arscontexta`'s core invariant: **"Personality never contradicts methodology."**

### 1.3 Concrete Privacy / Context-Bleed Defects & Shallow Pass-Throughs

1. **`CorePort.chat` drops routing context:** `interfaces/discord/core_port.py` (`CorePort.chat`, `HttpCoreAdapter.chat`, `InMemoryCoreAdapter.chat`) accepts only `(user_id, content)` and omits `channel_id` and `source` on `POST /message`.
2. **`build_message_request` drops envelope fields:** `MessageEnvelope` (`sentinel-core/app/models.py`) defines `source` and `channel_id`, but `build_message_request` (`sentinel-core/app/services/message_request_factory.py`) discards both; `MessageRequest` (`message_processing.py`) has no fields for them.
3. **Global persona bleed:** `MessageProcessor.process` injects `sentinel/persona.md` for all callers and channels.
4. **Global memory bleed:** `Recall.assemble` (`sentinel-core/app/services/recall.py`) unconditionally loads `_hot_self()`, `_hot_sessions(request.user_id)`, and `_warm_search(request.content)` (global `notes/*`) on every `POST /message`.
5. **Unconditional chat filing:** `_schedule_chat_note` (`sentinel-core/app/routes/message.py`) files every `POST /message` (`len >= 20`) into the owner's `inbox/` or `ops/`.
6. **`SentinelApp` monolith:** `interfaces/discord/sentinel_app.py` (1,287 lines) hardcodes `sen.*`, `vault.*`, `music.*`, and `pf.*` in one module with no channel-to-domain or channel-to-personality seam.
7. **`_guard_channel` gaps:** `interfaces/discord/discord_commands.py` checks a single flat `ALLOWED_CHANNEL_IDS` set, and only invokes `_guard_channel` on `sen_cmd` and 6 `/vault` subcommands (`note`, `inbox`, `onboard`, `stats`, `graph`, `check`). It is omitted from `vault_ask`, `vault_ops_*`, all `/music` commands, all `/pf` commands, and all 3 Message Context Menus.
8. **Legacy direct Obsidian writes:** `interfaces/discord/bot.py` (`_persist_thread_id`, `setup_hook`), `self_profile_draft_store.py`, and `pathfinder_player_draft_store.py` still call `OBSIDIAN_API_URL` directly, bypassing `CorePort`.

### 1.4 Discord Platform Constraints

- **Global vs. guild slash commands:** `SentinelBot.setup_hook` (`interfaces/discord/bot.py`) syncs globally (`tree.sync()`). Discord does not support hiding individual global slash commands per channel; channel isolation must be enforced at dispatch time (or via guild-specific command overrides), not registration time.
- **`MESSAGE_CONTENT` / ADR-0008 zero-intent baseline:** `bot.py` falls back to `message_content=False` on Gateway close `4014`. Without `MESSAGE_CONTENT`, `on_message` only receives Bot DMs and direct `@Sentinel` mentions; channel conversation continues via `/sen`, context menus, and `ActionToken` `Reply` buttons opening Modals V2.
- **Webhook persona display:** Custom per-channel display names and avatars require Discord channel Webhooks, which work in guild text channels (when the bot has `Manage Webhooks`) but are unavailable in DMs and user-installed foreign contexts.
- **`CHANNEL_OBFUSCATED`:** Hidden channels mask cache-only `get_channel()` lookups; outbound delivery must retain `get_channel(id) or get_partial_messageable(id)`.
- **User-installs vs. server channels:** `_apply_install_scopes` (`discord_commands.py`) enables `allowed_installs(guilds=True, users=True)` and `allowed_contexts(guilds=True, dms=True, private_channels=True)`. When `is_user_install=True`, `can_create_thread` is `False`, `on_message` and Webhooks are unavailable, and server channel bindings do not apply.

---

## 2. Problem Space Framing

### 2.1 Constraints Any New Interface Must Satisfy

1. **Zero Cross-Domain Bleed (Fail-Closed Privacy):** Owner `self/*`, private `notes/*`, `ops/reminders.md`, and `_schedule_chat_note` must be structurally unreachable unless the resolved channel binding explicitly targets the owner's private `second_brain` domain *and* the actor passes the owner/admin policy.
2. **Ars Contexta Fidelity:**
   - Three-Space separation (`self/`, `notes/`, `ops/`) is preserved without conflation.
   - Personalities derive from the 4 Ars Contexta dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) stored in `ops/derivation.md` and realized as natural prose in a scoped `self/identity.md` (never raw config syntax in prompts).
   - **Hard Invariant:** *Personality never contradicts domain methodology.*
3. **ADR-0008 Compliance:** Zero-`MESSAGE_CONTENT` baseline, static modal-before-defer (`FinalResponse | OpenForm | Deferred`), `ui.LayoutView` Components V2, Modals V2, stateless HMAC `ActionToken`, and `CHANNEL_OBFUSCATED` resilience.
4. **Multi-Interface Envelope:** `sentinel-core` remains interface-agnostic (`discord`, `imessage`, future `slack`/`telegram`) via a single standard envelope carrying `source` and `channel_id`.
5. **Domain & Module Extensibility:** Adding future domains (`finance`, `trader`, `coder`, multiple PF2e campaigns) must not require modifying core routing or other domains.

### 2.2 Dependency Classification (`DEEPENING.md`)

| Dependency | Category | Strategy & Seam Treatment |
|---|---|---|
| Channel binding resolution, `AccessPolicy`, `SpaceScope` guardrail, `PersonalityCompiler`, `ActionToken` signing, `Card`/`FormSpec` builders | **In-process** | Pure computation; no adapter needed. Tested directly through the module's external interface. |
| Channel binding persistence (`channel_bindings.json`/SQLite), Obsidian Vault (`self/`, `notes/`, `ops/`, `mnemosyne/pf2e/`, `music/`), sidecar embedding index | **Local-substitutable** | Internal seam behind `ChannelBindingStore` and `ScopedMemoryPort` / `Vault`. Tested with in-memory or `tmp_path` stand-ins; storage layout stays hidden behind the interface. |
| `sentinel-core` HTTP gateway (from `interfaces/discord`), `pf2e-module` & `music-module` HTTP proxies (from `sentinel-core`), local LLM `OpenAIWirePort` & `JudgePort` | **Remote-but-owned** | **Ports & Adapters** at the seam: `CorePort` (`HttpCoreAdapter` in prod, `InMemoryCoreAdapter` in tests); `ModuleGateway` (`httpx` in prod, in-memory fake in tests). |
| Discord Gateway/REST & Webhooks (`discord.py`), Apple Messages bridge, ListenBrainz/Discogs | **True-external** | Thin edge adapter (`DiscordReplyAdapter` / `DiscordSurfaceAdapter`); mocked only at the outer edge. |

### 2.3 Illustrative Problem-Space Sketch

```python
# Every inbound interaction/message carries where it came from:
#   address = ChannelAddress(source="discord", channel_id="123456", workspace_id="999")
#
# Before any AI call, Recall, or note capture:
#   binding = registry.resolve(address, actor_id=user_id)
#   # -> domain: "pathfinder" | "music" | "second_brain" | "general"
#   # -> persona: PersonaSpec(id="amiri-chronicler", display_name="Amiri", ...)
#   # -> memory_scope: ScopedMemoryPort (isolated by domain; owner_private ONLY for second_brain)
#   # -> capture_enabled: bool (True ONLY for owner_private second_brain)
```

---

## 3. Three Radically Different Designs (Design It Twice)

### Design 1: Minimal Interface (`design-minimal`)
*Constraint: Minimize the interface — 1–3 entry points max at each major seam, maximizing leverage per entry point.*

#### 1. Interface
Two primary external seams govern the system: `ChannelGateway` (in `sentinel-core`) and `CorePort` (in `interfaces/discord`), with one internal `DomainModule` seam inside `sentinel-core`.

```python
DomainId = Literal["second_brain", "pathfinder", "music"]

@dataclass(frozen=True)
class ChannelRef:
    source: str          # "discord" | "imessage"
    channel_id: str      # channel/thread ID, or "dm:<user_id>"

@dataclass(frozen=True)
class PersonalitySpec:
    warmth: Literal["low", "medium", "high"] = "medium"
    opinionatedness: Literal["neutral", "balanced", "opinionated"] = "balanced"
    formality: Literal["casual", "conversational", "formal"] = "conversational"
    emotional_awareness: Literal["low", "medium", "high"] = "medium"
    identity_prose: str | None = None
    display_name: str = "Sentinel"

@dataclass(frozen=True)
class ChannelBinding:
    channel: ChannelRef
    domain: DomainId
    personality: PersonalitySpec
    vault_namespace: str | None  # "owner_private" ONLY for second_brain

class ChannelGateway(Protocol):
    async def resolve_binding(self, channel: ChannelRef) -> ChannelBinding: ...
    async def bind_channel(
        self, channel: ChannelRef, domain: DomainId, personality: PersonalitySpec
    ) -> ChannelBinding: ...
    async def dispatch(self, envelope: MessageEnvelope) -> ResponseEnvelope: ...

class DomainModule(Protocol):
    domain_id: DomainId
    async def handle(self, turn: DomainTurn) -> MessageResult: ...

class CorePort(Protocol):
    async def dispatch(self, envelope: MessageEnvelope) -> ResponseEnvelope: ...
    async def resolve_binding(self, source: str, channel_id: str) -> ChannelBinding: ...
    async def bind_channel(
        self, source: str, channel_id: str, domain: DomainId, personality: PersonalitySpec
    ) -> ChannelBinding: ...
```

**Invariants & Error Modes:**
- `build_message_request` preserves `source` and `channel_id`. Owner DMs default to `second_brain`; unbound guild channels raise `ChannelUnboundError` (never `owner_private`).
- `MemoryScope` for `pathfinder` and `music` cannot read owner `self/*`, global `notes/*`, or invoke `_schedule_chat_note`.
- `PersonalityCompiler` always composes `[DomainModule methodology] + [compiled self/identity.md prose]`.
- Error modes: `ChannelUnboundError` -> ephemeral `Card` with `/sen channel` bind button (`ActionToken`); `DomainMismatchError` -> ephemeral `Card` explaining the channel's bound domain; `OwnerPrivilegeError` -> denied at `bind_channel`.

#### 2. Usage Example
```python
# sentinel-core POST /message:
return await channel_gateway.dispatch(envelope)

# interfaces/discord SentinelApp:
binding = await self._core.resolve_binding("discord", ctx.conversation_id)
if command_root not in (binding.domain, "sen"):
    return self._domain_mismatch_card(binding)
reply = await self._core.dispatch(
    MessageEnvelope(content=text, user_id=ctx.user_id, source="discord", channel_id=ctx.conversation_id)
)
return Card(title=binding.personality.display_name, blocks=(TextSection(reply.content),))
```

#### 3. What the Implementation Hides Behind the Seam
- Channel-to-binding lookup (`dm:<user_id>` vs. guild `channel_id`).
- `PersonalityCompiler` translating 4 dimensions into `self/identity.md`-style prose appended after domain methodology.
- Scoped `MemoryScope` construction and moving `_schedule_chat_note` / `_schedule_session_summary` exclusively inside `SecondBrainModule.handle`.
- ADR-0008 `ui.LayoutView`, Modals V2 `FormSpec`, and stateless HMAC `ActionToken` rendering in `interfaces/discord`.

#### 4. Dependency Strategy and Adapters
- **In-process:** `PersonalityCompiler`, `DomainMismatch` guard, `ActionToken` signer, `Card`/`FormSpec` builders.
- **Local-substitutable:** `BindingStore` (JSON/SQLite in prod; dict in tests), `VaultAdapter` (`ObsidianVault` in prod; in-memory vault in tests).
- **Remote-but-owned:** `CorePort` (`HttpCoreAdapter` / `InMemoryCoreAdapter`), `ActiveModel` (`HttpProviderAdapter` / `InMemoryProviderAdapter`).
- **True-external:** `discord.py` Gateway/REST at the outer Discord adapter.

#### 5. Trade-offs
- **High leverage:** Future interfaces (Apple Messages, Slack) only learn 3 methods; fixing vault leaks or tuning personality prose has total locality inside `ChannelGateway`.
- **Thin:** Structured domain actions (`/pf npc import` `FileUpload`, `/vault inbox` triage) do not fit cleanly into a single `MessageEnvelope` without either payload-encoding conventions or keeping auxiliary methods on `CorePort`. 1-to-1 channel binding requires thread sub-keys for multi-NPC rooms.

---

### Design 2: Extensible Multi-Domain & Ars-Contexta Engine (`design-flexible`)
*Constraint: Maximize flexibility — future domains (`finance`, `trader`, `coder`), multiple personalities per domain, multi-interface portability, and `arscontexta`-style personality derivation & evolution.*

#### 1. Interface
Introduces hierarchical addressing (`ChannelAddress`), pluggable `DomainModule` registration (`DomainRegistry`), explicit `MemoryPolicy`, and a dedicated `PersonalityEngine` with derivation and evolution.

```python
@dataclass(frozen=True)
class ChannelAddress:
    source: str                 # "discord" | "imessage" | "slack" | "telegram"
    channel_id: str
    workspace_id: str | None = None
    thread_id: str | None = None

@dataclass(frozen=True)
class ChannelBinding:
    address: ChannelAddress
    domain_id: str              # "second_brain" | "pathfinder" | "music" | "finance" | ...
    persona_id: str             # e.g. "tavern-npc", "rules-lawyer", "gm-prep"
    access_mode: Literal["owner_only", "allowlisted_users", "channel_members"]
    allowed_user_ids: frozenset[str] = frozenset()
    memory_namespace: str       # "owner:private" | "guild:123:pf" | "ephemeral"

class ChannelBindingRegistry(Protocol):
    def resolve(self, address: ChannelAddress) -> ChannelBinding: ...
    def bind(self, binding: ChannelBinding, actor_id: str) -> ChannelBinding: ...
    def unbind(self, address: ChannelAddress, actor_id: str) -> None: ...
    def list_bindings(self, workspace_id: str | None = None, domain_id: str | None = None) -> tuple[ChannelBinding, ...]: ...

@dataclass(frozen=True)
class MemoryPolicy:
    allow_owner_vault: bool     # True ONLY for "second_brain" + owner_only
    read_namespaces: tuple[str, ...]
    write_namespace: str | None
    enable_chat_note_intake: bool
    enable_session_summary: bool

class DomainModule(Protocol):
    domain_id: str
    memory_policy: MemoryPolicy
    methodology_path: str
    async def prepare_context(self, req: GatewayRequest, binding: ChannelBinding, memory: ScopedMemoryPort) -> DomainContext: ...
    async def post_process(self, req: GatewayRequest, result: GatewayResult, binding: ChannelBinding, memory: ScopedMemoryPort) -> None: ...

class PersonalityEngine(Protocol):
    def resolve_persona(self, domain_id: str, persona_id: str) -> PersonaSpec: ...
    def derive_persona(self, domain_id: str, persona_id: str, dimensions: PersonalityDimensions, seed_brief: str) -> PersonaSpec: ...
    def evolve_persona(self, domain_id: str, persona_id: str, feedback: str) -> PersonaSpec: ...
```

In `interfaces/discord`, `SentinelApp` splits into `SurfaceRouter` + `DomainSurfacePlugin` per domain (`SecondBrainSurface`, `PathfinderSurface`, `MusicSurface`).

#### 2. Usage Example
```python
# Thread-level override inside a Pathfinder server:
# #tavern channel -> ("pathfinder", "tavern-npc"), thread #rules-check -> ("pathfinder", "rules-lawyer")
binding = binding_registry.resolve(
    ChannelAddress(source="discord", channel_id="ch_tavern", workspace_id="g_1", thread_id="th_rules")
)
domain = domain_registry.get(binding.domain_id)
persona = personality_engine.resolve_persona(binding.domain_id, binding.persona_id)
```

#### 3. What the Implementation Hides Behind the Seam
- **`GatewayProcessor`:** Prompt assembly (`MethodologySpec` + `PersonaSpec.identity_prose` + `DomainContext.recalled_blocks`), `TokenBudget` memoization, `ActiveModel`, injection filtering, output scanning.
- **`ScopedMemoryPort`:** Parameterizes `Recall` by namespace so `second_brain` reads Three-Space `self/`, `notes/`, `ops/`, `pathfinder` reads `mnemosyne/pf2e/`, and `music` reads `music/` or an ephemeral buffer.
- **`PersonalityEngine`:** Two-file `arscontexta` split (`ops/derivation.md` numeric/categorical dimensions + evolution log; `self/identity.md` compiled prose) and `MethodologyConflictError` validation.
- **`SurfaceRouter`:** Splits `SentinelApp` (1,287 lines) into isolated domain surface plugins + Discord Webhook persona rendering.

#### 4. Dependency Strategy and Adapters
- **In-process:** `DomainRegistry`, `ChannelBinding` resolution, `MemoryPolicy`, `PersonalityDimensions`, `ActionToken`.
- **Local-substitutable:** `ScopedMemoryPort` (`ObsidianVaultMemoryAdapter` vs. `DomainFolderMemoryAdapter` vs. `EphemeralMemoryAdapter`), `ChannelBindingRegistry` (`JsonFileBindingAdapter` / `InMemoryBindingAdapter`), `PersonalityEngine` (`ArsContextaFileAdapter`).
- **Remote-but-owned:** `CorePort` (`HttpCoreAdapter` / `InMemoryCoreAdapter`), `AIProvider` / `ActiveModel`.
- **True-external:** `discord.py` gateway/webhook/interaction transport, Apple Messages bridge.

#### 5. Trade-offs
- **High leverage:** Adding `finance`, `trader`, or `coder` requires zero edits to `GatewayProcessor`, `Recall`, or other domains. Supports multiple personas per domain (`tavern-npc` vs. `rules-lawyer`) and `arscontexta` personality evolution.
- **Thin:** Higher upfront surface area (`DomainModule`, `DomainRegistry`, `PersonalityEngine`, `DomainSurfacePlugin`); `derive_persona` / `evolve_persona` adds an LLM validation step on bind/evolution unless cached on disk.

---

### Design 3: Ergonomic Discord-First (`design-ergonomic`)
*Constraint: Optimize for the most common caller & Discord UX — trivial channel binding, natural chat without slash-command friction, safe zero-config fallback, and ADR-0008 Webhook + Components V2 presentation.*

#### 1. Interface
One deep `ChannelRouter` module in `sentinel-core` paired with `SpaceScope` and a `ReplyDeliveryAdapter` in `interfaces/discord`.

```python
DomainKind = Literal["second_brain", "pathfinder", "music", "general"]

@dataclass(frozen=True)
class PersonaReply:
    text: str
    model: str
    domain: DomainKind
    personality: PersonalitySpec
    is_private: bool            # True -> ephemeral LayoutView; False -> channel Webhook or Card
    quick_actions: tuple[ActionButton, ...] = ()

class ChannelRouter(Protocol):
    async def chat(self, envelope: MessageEnvelope, *, private: bool = False) -> PersonaReply: ...
    async def bind_channel(
        self, channel_id: str, *, domain: DomainKind, personality_id: str, actor_id: str, overrides: PersonalitySpec | None = None
    ) -> ChannelBinding: ...
    def resolve(self, channel_id: str | None, *, source: str = "discord", user_id: str) -> ChannelBinding: ...
```

**Zero-Config Fallback & Invariants:**
- `channel_id is None` or owner DM -> `domain="second_brain"`, `owner_only=True`, `auto_file_notes=True`.
- Unbound guild channel -> `domain="general"`, `owner_only=False`, `auto_file_notes=False`, neutral assistant (zero private vault recall, zero `inbox/` writes).
- `Recall` and `_schedule_chat_note` only touch owner `self/*` and `notes/*` when `binding.domain == "second_brain" and user_id == owner_id`.
- `/channel` opens a Modals V2 `FormSpec` immediately (static modal-before-defer invariant).

#### 2. Usage Example
```python
# Natural chat in #pathfinder:
reply = await channel_router.chat(
    MessageEnvelope(content=clean_text, user_id=str(message.author.id), source="discord", channel_id=str(message.channel.id))
)
await reply_delivery.send(message.channel, reply)  # posts via Webhook as "Amiri, Chronicler"
```

#### 3. What the Implementation Hides Behind the Seam
- **`SpaceScope`:** Attaches domain/privacy policy onto `MessageRequest` inside `build_message_request`; physically blocks `Recall` and `_schedule_chat_note` outside `second_brain`.
- **`ReplyDeliveryAdapter`:** Hides Discord Webhook creation/caching (rendering `personality.display_name` + `avatar_url`), `ui.LayoutView` `IS_COMPONENTS_V2` fallback (when in DMs, user-installs, or missing `Manage Webhooks`), ephemeral guardrail `Card`s, and `CHANNEL_OBFUSCATED` `get_partial_messageable(id)` fallback.

#### 4. Dependency Strategy and Adapters
- **In-process:** `SpaceScope` guardrail evaluation, `PersonalitySpec` prompt assembly, `ActionToken`, `Card`/`FormSpec` construction.
- **Local-substitutable:** `ChannelBindingStore` (SQLite/JSON), `Vault` (`self/identities/*.md`).
- **Remote-but-owned:** `CorePort` (`HttpCoreAdapter` / `InMemoryCoreAdapter`), `ModuleGateway`.
- **True-external:** `ReplyDeliveryAdapter` (`DiscordReplyAdapter` in prod; `FakeReplyDeliveryAdapter` in tests), LLM `AIProvider`.

#### 5. Trade-offs
- **High leverage:** Zero-friction 90% path—callers pass `MessageEnvelope` and get a guardrail-safe, persona-styled `PersonaReply`. Safe-by-default fallback prevents accidental leaks on newly created channels.
- **Thin:** Optimized for 1 personality per channel; non-Discord interfaces ignore `avatar_url` and `ActionButton`s.

---

## 4. Comparative Analysis & Opinionated Recommendation

### 4.1 Comparison Across `/codebase-design` Dimensions

- **Depth (leverage per unit of interface):** Design 1 (`design-minimal`) achieves the highest interface compression (3 entry points on `ChannelGateway` and `CorePort`), but pushes structured module commands (`/pf npc import`, `/vault inbox`) into awkward envelope-encoding workarounds. Design 3 (`design-ergonomic`) matches that 3-method simplicity on the chat/binding seam while adding `PersonaReply` and `general` safe fallback, delivering the highest day-one leverage for Discord callers. Design 2 (`design-flexible`) has a wider interface (`DomainModule`, `PersonalityEngine`, `DomainSurfacePlugin`), which is warranted for multi-domain growth but heavier than needed if `SentinelApp` is not decomposed carefully.
- **Locality (where change concentrates):** All three designs fix the root defect—dropping `source` and `channel_id` in `CorePort.chat` and `build_message_request`—at the exact seam where it belongs. Design 2 gives the best locality for adding future domains (`finance`, `trader`, `coder`) and evolving `arscontexta` personalities without touching `MessageProcessor` or `Recall`. Design 3 gives the best locality for Discord UX (Webhook vs. `LayoutView` vs. ephemeral fallback).
- **Seam placement:** All three place the privacy & domain-isolation seam inside `sentinel-core` rather than trusting `interfaces/discord` alone. This is essential: Apple Messages, CLI callers, and future interfaces must inherit the exact same 2nd-brain isolation guarantee.

### 4.2 Recommendation: Hybrid Architecture (`ChannelGateway` + `SpaceScope` + `PersonalityEngine` + `SurfaceRouter`)

Adopt a **clean hybrid** combining Design 1's narrow `CorePort` / `ChannelGateway` seam, Design 3's safe-by-default fallback and Webhook/`LayoutView` delivery ergonomics, and Design 2's `SpaceScope`/`ScopedMemoryPort`, `arscontexta` `PersonalityEngine`, and `SurfaceRouter` decomposition.

#### 1. Channel Binding & Personality Registry (`sentinel-core`)
- **Interface (`ChannelGateway`, 3 core methods + structured module proxy):**
  - `resolve_binding(address: ChannelAddress, actor_id: str) -> ChannelBinding`
  - `bind_channel(address: ChannelAddress, domain_id: str, persona_id: str, actor_id: str, dimensions: PersonalityDimensions | None = None) -> ChannelBinding`
  - `dispatch(envelope: MessageEnvelope) -> PersonaReply`
- **Safe-by-Default Resolution Rules:**
  - `source="discord"` + DM (`workspace_id is None`) from owner -> `domain_id="second_brain"`, `memory_scope="owner_private"`.
  - Unbound guild channel -> `domain_id="general"`, `memory_scope="ephemeral"` (zero owner vault reads, zero `inbox/` writes).
  - Bound guild channel -> resolved `(domain_id, persona_id, access_mode, memory_scope)`.
  - Only `AccessPolicy.admin_ids` (owner) may bind a channel to `second_brain`, and `second_brain` enforces `owner_only` at `dispatch` time.
- **Ars Contexta Personality Model (`PersonalityEngine`):**
  - Stores machine-readable 4 dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) + derivation rationale in `ops/derivation.md` (or `self/identities/{persona_id}.derivation.md` per persona).
  - Compiles natural-prose persona into `self/identities/{persona_id}.md` (no config syntax in prompt prose).
  - **Methodology-Invariant Composition:** `GatewayProcessor` always builds `system_prompt = [DomainMethodology] + [PersonaIdentityProse]`. Personality never disables domain rules (6 Rs, PF2e rules accuracy, trading limits).

#### 2. Private 2nd-Brain Isolation (`arscontexta` Domain vs. Core Gateway)
- **Separate `SecondBrainModule` behind `SpaceScope`:**
  - Move `_schedule_chat_note`, `_schedule_session_summary`, `self/*` hot-loading, and global `notes/*` `SemanticRecall` out of the unconditional `POST /message` path and into `SecondBrainModule`.
  - `Recall` (`sentinel-core/app/services/recall.py`) is parameterized by `SpaceScope`:
    - `second_brain`: loads owner `self/*` (excluding `ops/reminders.md`, which moves to its own explicit `ops` loader), owner `ops/sessions/*`, and `notes/*` semantic index.
    - `pathfinder`: loads `mnemosyne/pf2e/*` only (NPCs, sessions, rules, per-player namespaces).
    - `music`: loads `music/*` only (practice logs, lessons, ideas, routines).
    - `general`: empty memory scope (stateless conversation).
  - **Physical Guarantee:** `MessageProcessor` / `GatewayProcessor` cannot pass `owner_private` `Vault` handles to non-`second_brain` domains.

#### 3. Discord App Separation & Interaction Ergonomics (`interfaces/discord`)
- **Single Bot Container + `SurfaceRouter` + Per-Channel Binding (Recommended over Multi-Bot Containers):**
  - **Why 1 bot container:** Avoids managing N Discord bot tokens, N Gateway WebSocket connections, and N Docker containers; preserves unified `/sen` + `/channel` UX and ADR-0008 `ActionToken` continuity.
  - **How channels are separated:**
    1. **Decompose `SentinelApp` (`sentinel_app.py`, 1,287 lines)** into a thin `SurfaceRouter` + 3 focused domain surface modules (`SecondBrainSurface`, `PathfinderSurface`, `MusicSurface`) + `ChannelAdminSurface` (`/channel`).
    2. **Replace `ALLOWED_CHANNEL_IDS` & `_guard_channel` gaps:** Every slash command, context menu, `@mention`, and `ActionToken` button passes through `SurfaceRouter`, which checks `ChannelBinding` from `CorePort.resolve_binding`. Invoking `/pf` in `#second-brain` or `/vault` in `#pathfinder` returns an ephemeral `Card` naming the channel's bound domain and linking to the right channel.
    3. **Per-Channel Persona Presentation (`ReplyDeliveryAdapter`):** In guild text channels, `ReplyDeliveryAdapter` posts via a channel-cached Discord Webhook using `persona.display_name` and `persona.avatar_url` (e.g., *Amiri, Chronicler* in `#pathfinder`, *Luthier* in `#music`, *Sentinel* in `#second-brain`). In DMs, user-installs, ephemeral replies (`private=True`), or when `Manage Webhooks` is absent, it falls back cleanly to `ui.LayoutView` (`IS_COMPONENTS_V2`).
    4. **Channel Personality Assignment (`/channel`):** Admins run `/channel` (opens Modals V2 `FormSpec` synchronously before defer) to pick `domain` (`second_brain`, `pathfinder`, `music`, `general`), `persona` preset or custom `display_name`, and the 4 `arscontexta` dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`).

#### 4. Core Envelope & Seam Changes
- `interfaces/discord/core_port.py`: Extend `CorePort.chat` (and `HttpCoreAdapter` / `InMemoryCoreAdapter`) to require `source` and `channel_id` (plus optional `workspace_id` / `thread_id`).
- `sentinel-core/app/models.py`: Add optional `workspace_id: str | None = None` and `thread_id: str | None = None` to `MessageEnvelope`; extend `ResponseEnvelope` with optional `domain_id`, `persona_id`, `display_name`.
- `sentinel-core/app/services/message_request_factory.py`: Preserve `source`, `channel_id`, `workspace_id`, `thread_id` onto `MessageRequest` / `GatewayRequest`.
- `interfaces/discord/bot.py`: Remove direct `OBSIDIAN_API_URL` calls (`_persist_thread_id`, `*_draft_store.py`) and route state through `CorePort`.

---

## 5. Proposed PRD Updates & ADR Drafts

### 5.1 Deltas for `docs/PRD-Sentinel-of-Mnemosyne.md`
- **Header & §6.2 / §8:** Sync versions (`music v0.4.4`, unified release state) and mark `v0.6` Music core features as shipped.
- **§2 & §3.1–§3.2:** Replace "LiteLLM-direct" with `ModelRuntime` + `OpenAIWirePort` (`ADR-0009`) + `JudgePort` (`ADR-0010`), and explicitly separate **Sentinel Core (Gateway + AI Runtime + Channel Router)** from the **Private 2nd-Brain Module (`arscontexta` Three-Space)**.
- **§3.3 & §3.4:** Add `workspace_id`/`thread_id` to the Standard Message Envelope, document `/channels/*` binding endpoints, and mark `/vault/*`, `/inbox/*`, `/self/*`, `/note/*` as `second_brain`-scoped.
- **§7.1:** Update Discord Interface spec to reflect `ADR-0008` (4 slash roots + `/channel`, 3 Context Menus, zero-`MESSAGE_CONTENT` baseline, Webhook persona delivery).
- **§10 (Out of Scope):** Clarify that *multi-tenant 2nd-brain* is out of scope, while *multi-player server channels* (`pathfinder` player namespaces) are supported and isolated from the owner's private 2nd brain.

### 5.2 Proposed ADRs
1. **`ADR-0011: Channel-Scoped Personalities & Private 2nd-Brain Isolation`** — Captures `ChannelAddress`, `ChannelBinding`, `SpaceScope`, `SecondBrainModule` extraction from unconditional `POST /message`, and the `arscontexta` 4-dimension `PersonalityEngine` + methodology invariant.
2. **`ADR-0012: Discord Surface Decomposition & Webhook Persona Delivery`** — Captures `SurfaceRouter` + domain surface modules, replacing flat `ALLOWED_CHANNEL_IDS`, and `ReplyDeliveryAdapter` (guild Webhook impersonation with `LayoutView` V2 fallback).

---

## 6. Phased Implementation Roadmap & Replace-Don't-Layer Test Strategy

### Phase 1 — Stop the Bleed (Core Transport & Isolation Seam)
- Propagate `source`, `channel_id`, `workspace_id`, `thread_id` through `CorePort.chat` -> `MessageEnvelope` -> `build_message_request` -> `MessageRequest`.
- Introduce `ChannelBindingRegistry` (JSON/SQLite adapter + `InMemoryBindingAdapter`) and `SpaceScope`.
- Gate `Recall.assemble`, `_schedule_chat_note`, and `_schedule_session_summary` behind `SpaceScope` so non-`second_brain` channels never read owner `self/*`/`notes/*` or write to owner `inbox/`/`ops/`.
- Fix `RecallConfig.self_paths` so `ops/reminders.md` is not conflated into `self/`.

### Phase 2 — Ars Contexta `PersonalityEngine` & `/channel` Discord UX
- Implement `PersonalityEngine` (`ops/derivation.md` 4 dimensions -> compiled `self/identities/{id}.md` prose + methodology-invariant guard).
- Add `/channel` slash command + Modals V2 `FormSpec` in `interfaces/discord` for binding a channel's domain and personality.
- Add `ReplyDeliveryAdapter` for guild Webhook persona display with `ui.LayoutView` V2 fallback.

### Phase 3 — Decompose `SentinelApp` & Enforce Per-Channel Domain Guards
- Split `interfaces/discord/sentinel_app.py` into `SurfaceRouter` + `SecondBrainSurface`, `PathfinderSurface`, `MusicSurface`, and `ChannelAdminSurface`.
- Replace flat `ALLOWED_CHANNEL_IDS` / partial `_guard_channel` with uniform `SurfaceRouter` binding enforcement across all slash commands, context menus, mentions, and `ActionToken` buttons.

### Phase 4 — Legacy Cleanup & Docs Sync
- Remove direct `OBSIDIAN_API_URL` writes from `interfaces/discord/bot.py` (`_persist_thread_id`) and draft stores.
- Retire legacy `:cmd` routing (per ADR-0008 Phase 2) and apply the §5 PRD updates + ADR-0011 / ADR-0012.

### Testing Strategy: Replace, Don't Layer (`DEEPENING.md`)
- **Test at the deepened interfaces:**
  - `ChannelGateway` / `ChannelRouter` contract suite over `InMemoryBindingAdapter` + `InMemoryVaultAdapter`: assert that a `#pathfinder` or `#music` `dispatch()` returns the bound persona, never reads owner `self/*` or `notes/*`, and produces zero `inbox/` or `ops/sessions/` writes; assert that an owner DM (`second_brain`) reads `self/*` and files substantive notes; assert that non-owners are denied `second_brain` binding and recall.
  - `SurfaceRouter` contract suite over `InMemoryCoreAdapter` + `FakeReplyDeliveryAdapter`: assert domain-mismatch cards, `/channel` modal-before-defer ordering, and Webhook vs. `LayoutView` fallback in DMs/user-installs.
- **Delete shallow waste:** As `SentinelApp` and `Recall` tests are migrated to these interface-level contracts, delete redundant unit tests that mock internal helpers (`_guard_channel`, `build_message_request` scalar mocks, or per-verb `sentinel_app` patch chains) so tests survive internal refactors.
