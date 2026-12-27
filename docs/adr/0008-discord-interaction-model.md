# ADR-0008: Ergonomic Hybrid Discord Interaction Model (Interactions-First + Components V2 + Modals V2)

- **Status:** Accepted
- **Date:** 2026-12-26
- **Scope:** `interfaces/discord/`

## Context

Discord's 2025–2027 platform evolution has reshaped how bots must be architected:

1. **`MESSAGE_CONTENT` Privileged Intent Tightening:** Discord moved privileged-intent enforcement from 100 servers to 10,000 unique users, added annual reauthorization, and terminates unapproved clients with Gateway close code `4014`. Arbitrary unmentioned guild/thread message parsing (`:cmd | key=val`) is no longer a supported long-term foundation. Bot DMs, direct `@mention`s, and all **Interactions** (Slash Commands, Context Menus, Modals, Components) require zero `MESSAGE_CONTENT` intent.
2. **Components V2 (`IS_COMPONENTS_V2` / `discord.py >= 2.7` `ui.LayoutView`):** Replaces legacy `content` + `embeds` + flat `ActionRow`s with composable `Container`, `Section`, `TextDisplay`, `Separator`, `MediaGallery`, and `ActionRow` trees. Setting `IS_COMPONENTS_V2` is mutually exclusive with legacy `content`/`embeds`, and messages are capped at 40 components and 4,000 total characters across `TextDisplay` items.
3. **Modals V2:** Modals now support `Label`, `TextInput`, `Select`, `RadioGroup`, `CheckboxGroup`, `Checkbox`, and `FileUpload` (up to 10 files, 20 MiB limit), eliminating the need to hijack Discord threads with multi-turn text state machines just to collect structured form answers or file attachments.
4. **User-Installable Apps (`integration_types=[0, 1]`, `contexts=[0, 1, 2]`):** Commands can be installed onto user accounts and invoked in Guilds, Bot DMs, and Private/Group DMs. User-installed invocations cannot rely on `on_message` or `create_thread` in foreign guilds.
5. **Channel Obfuscation (`CHANNEL_OBFUSCATED`):** Hidden channels are masked over Gateway and REST, making cache-only `get_channel()` lookups brittle.
6. **Voice DAVE E2EE:** Sentinel's `music` module logs practice/lessons/ideas to Obsidian rather than streaming Discord voice, so DAVE imposes no runtime change.

Meanwhile, `interfaces/discord/` accumulated ~38 shallow modules tunneling a homemade `:` CLI through `/sen <message>`, maintaining two duplicate thread-scraping onboarding state machines that wrote directly to `OBSIDIAN_API_URL`, and using stateful in-memory `RecapView(timeout=180.0)` instances that broke across restarts.

## Decision

Adopt an **Ergonomic Hybrid** interaction model across two clean **seams**:

1. **Interactions-First Structured Surface (Zero `MESSAGE_CONTENT`, User-Installable `[0, 1]` / `[0, 1, 2]`):**
   - **4 global slash roots + 3 Message Context Menus:** `/sen`, `/vault`, `/music`, `/pf`, plus **`Capture to Vault`**, **`Ask Sentinel`**, and **`Log to PF2e Session`**.
   - **Modals V2:** Structured forms (`/vault onboard`, `/music practice|lesson|idea`, `/pf player onboard`, `/pf npc import` `FileUpload`, and context-menu pre-fills) compile from immutable `FormSpec` values.
   - **Components V2 (`ui.LayoutView`) + HMAC-signed `ActionToken` (`ui.DynamicItem`):** Responses compile from immutable `Card` / `FilePayload` values with automatic 40-component / 4,000-character overflow-to-`.md`-file enforcement. Stateless HMAC-SHA256 tokens (`<= 100` UTF-8 bytes) replace in-memory `View` timeouts so inbox triage, session recaps, job status refresh, and reply buttons survive restarts.
   - **Static Modal-Before-Defer Invariant:** `SentinelApp` returns `FinalResponse | OpenForm | Deferred` (`Deferred.work` can only return `FinalResponse`), statically preventing Discord's modal-after-defer ordering error.
2. **Natural Multi-Turn Chat Without `MESSAGE_CONTENT` Lock-In:**
   - **Zero-intent baseline (always active):** `/sen`, Bot DMs, `@Sentinel` mentions, and inline **`Reply`** / **`Reply in Scene`** buttons that open Modals V2.
   - **Optional self-hosted thread convenience (`DISCORD_MESSAGE_CONTENT=auto|enabled|disabled`):** Keeps unmentioned Sentinel-thread replies and legacy `:` shorthand working on private servers while automatically falling back to `message_content=False` on Gateway close `4014`.
3. **Ports & Adapters at the Core Seam (`CorePort`) & REST-Safe Push Delivery:**
   - All domain logic lives behind `SentinelApp` (`execute`, `invoke_token`, `render_notification`, `startup_nudge`) over `CorePort` (`HttpCoreAdapter` for production, `InMemoryCoreAdapter` for tests).
   - Outbound push delivery (`/internal/notify`, startup nudge) uses `get_channel(id) or get_partial_messageable(id)` so cold caches and `CHANNEL_OBFUSCATED` do not drop notifications.

## Phased Rollout

- **Phase 1 (PR 1 — Current):** Land ADR-0008, `action_token.py`, `surface_model.py`, `core_port.py`, `sentinel_app.py`, `discord_renderer.py`, and `discord_commands.py`, wired into `bot.py` alongside existing legacy thread/colon fallback so operators can test both postures live.
- **Phase 2 (Follow-up PR):** Once the user validates the interactive UX and chat/intent posture, retire legacy `:cmd` routing, `dialog_router.py`, `embed_builders.py`, `response_renderer.py`, and direct `OBSIDIAN_API_URL` calls from `interfaces/discord/`.
