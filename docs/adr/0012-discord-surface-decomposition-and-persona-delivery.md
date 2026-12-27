# ADR-0012: Discord Surface Decomposition & Persona Delivery

- **Status:** Accepted
- **Date:** 2026-12-27
- **Scope:** `interfaces/discord/`
- **Related:** [ADR-0008](0008-discord-interaction-model.md), [ADR-0011](0011-channel-scoped-personalities-and-second-brain-isolation.md)

---

## Context

Following [ADR-0008](0008-discord-interaction-model.md), `interfaces/discord/` still suffered from four structural issues that prevented clean channel-scoped domain and personality separation:

1. **`SentinelApp` monolith (`sentinel_app.py`, 1,287 lines):** `sen.*`, `vault.*`, `music.*`, and `pf.*` were hardcoded inside a single module with no **seam** for per-channel domain routing or persona presentation.
2. **Incomplete channel allowlist:** `discord_commands.py` relied on a single flat `ALLOWED_CHANNEL_IDS` set and only invoked `_guard_channel` on `/sen` and 6 `/vault` subcommands—omitting `vault_ask`, `vault_ops_*`, all `/music` commands, all `/pf` commands, and all 3 Message Context Menus.
3. **Global slash command visibility:** Discord does not support hiding individual global slash commands per channel; channel isolation must be enforced at dispatch time against a channel's `ChannelBinding`.
4. **Uniform bot identity & legacy Vault writes:** All channels rendered replies under the single bot name/avatar, while `bot.py` (`_persist_thread_id`) and draft stores still wrote directly to `OBSIDIAN_API_URL` instead of crossing `CorePort`.

---

## Decision

Keep a **single Discord bot container** (avoiding N bot tokens, N Gateway WebSocket connections, and fragmented `ActionToken` continuity) and decompose its **implementation** behind two clean **seams**:

### 1. `SurfaceRouter` Decomposition & Per-Channel `ChannelBinding` Enforcement

Split `SentinelApp` into a thin `SurfaceRouter` **module** dispatching to four focused surface **modules**:

- **`SecondBrainSurface`** (`/vault`, `Capture to Vault`, `Ask Sentinel`)
- **`PathfinderSurface`** (`/pf`, `Log to PF2e Session`)
- **`MusicSurface`** (`/music`)
- **`ChannelAdminSurface`** (`/channel`)

`SurfaceRouter` replaces flat `ALLOWED_CHANNEL_IDS` and partial `_guard_channel` checks with uniform `ChannelBinding` enforcement across **every** slash command, Message Context Menu, `@mention`, DM, and `ActionToken` button:

- On each interaction, `SurfaceRouter` resolves the channel's `ChannelBinding` via `CorePort.resolve_binding(source="discord", channel_id=..., workspace_id=..., thread_id=...)`.
- Invoking a domain-specific surface (e.g., `/pf` in a `second_brain` channel or `/vault` in a `pathfinder` channel) fails closed and returns an ephemeral `Card` naming the channel's bound domain rather than executing the command.
- `/sen` and `/channel` remain available across bound channels so users can converse with the channel's active persona or administer bindings.

### 2. `/channel` Admin UX (`ChannelAdminSurface` + Modals V2)

Add a global `/channel` slash command handled by `ChannelAdminSurface`:

- Preserves [ADR-0008](0008-discord-interaction-model.md)'s static modal-before-defer invariant (`FinalResponse | OpenForm | Deferred`): `/channel` opens a Modals V2 `FormSpec` synchronously before any defer.
- Allows admins (`SENTINEL_ADMIN_USER_IDS` / `AccessPolicy.admin_ids`) to bind or unbind the current channel's `domain_id` (`second_brain`, `pathfinder`, `music`, `general`), `persona_id` preset or custom `display_name`, and the 4 `arscontexta` dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) via `CorePort` (`/channels/bind`, `/channels/unbind`, `/personas`).

### 3. `ReplyDeliveryAdapter` (Webhook Persona Presentation + `LayoutView` V2 Fallback)

Introduce `ReplyDeliveryAdapter` as the true-external Discord outbound **adapter**:

- **Guild text channels (with `Manage Webhooks`):** Posts non-ephemeral persona replies via a channel-cached Discord Webhook using the resolved `ResponseEnvelope` `display_name` and `avatar_url` (e.g., *Amiri, Chronicler* in `#pathfinder`, *Luthier* in `#music`, *Sentinel* in `#second-brain`).
- **Fallback (`ui.LayoutView` / `IS_COMPONENTS_V2`):** In DMs, user-installed contexts (`is_user_install=True`), ephemeral responses (`private=True`), or when `Manage Webhooks` is unavailable, `ReplyDeliveryAdapter` falls back cleanly to `ui.LayoutView` Components V2.
- **`CHANNEL_OBFUSCATED` resilience:** Retains `get_channel(id) or get_partial_messageable(id)` so hidden channels and cold caches never drop outbound notifications.

### 4. Remove Direct `OBSIDIAN_API_URL` Writes from `interfaces/discord/`

Retire direct `OBSIDIAN_API_URL` writes from `bot.py` (`_persist_thread_id`) and draft stores so `interfaces/discord/` communicates exclusively through `CorePort` (`HttpCoreAdapter` in production, `InMemoryCoreAdapter` in tests).

---

## Consequences

- **High locality:** Each domain's Discord commands, modals, and cards live in its own surface **module**; adding a future domain surface (`finance`, `trader`) does not touch existing surfaces or `SurfaceRouter`'s binding **interface**.
- **Uniform guardrail coverage:** No command, context menu, or `ActionToken` button can bypass `ChannelBinding` enforcement.
- **Native persona UX with safe fallback:** Server channels gain per-channel persona names and avatars via Webhooks while DMs and restricted contexts degrade gracefully to Components V2 `ui.LayoutView`.
