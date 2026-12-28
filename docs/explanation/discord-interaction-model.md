# About the Discord Interaction Model

**Type:** Explanation (Diataxis)
**Related:** [ADR-0008: Ergonomic Hybrid Discord Interactions Model](../adr/0008-discord-interaction-model.md) · [ADR-0012: Discord Surface Decomposition & Persona Delivery](../adr/0012-discord-surface-decomposition-and-persona-delivery.md) · [How to set up and migrate the Discord bot](../how-to/setup-and-migrate-discord.md) · [Discord commands reference](../reference/discord-commands.md)

The Discord interface uses an **Ergonomic Hybrid Interaction Model**: native Discord Interactions (slash commands, context menus, Components V2, and Modals V2) serve as the zero-intent baseline, while legacy `:` prefix and thread shortcuts remain available whenever `MESSAGE_CONTENT` is enabled.

---

## Why Move Away from Prefix Commands Alone

Earlier versions of the Discord interface relied on a `:command` prefix parser and bare `:` thread replies. That design required the privileged `MESSAGE_CONTENT` Gateway intent (`discord.Intents.message_content = True`) for every channel message.

Two shifts made that posture fragile as the sole entry point:

1. **Privileged intent friction:** Bots without approved `MESSAGE_CONTENT` access receive Gateway close code `4014` on startup or receive empty message content in guilds, blocking prefix parsing entirely.
2. **Surface discoverability and ergonomics:** Prefix commands require users to memorize subcommands and flag syntax, whereas Discord's Interactions API provides client-side autocomplete, typed options, right-click message context menus, and structured forms (Modals V2).

At the same time, dropping prefix and thread conversation workflows altogether would break fast keyboard-driven habits—especially in active threads where typing `:follow-up` or replying directly to the bot is faster than opening a slash command.

---

## The Hybrid Design

Rather than forcing an all-or-nothing rewrite, the interface separates **capability transport** from **interaction ergonomics**:

### 1. Five Domain-Grouped Slash Roots & `SurfaceRouter` Decomposition

Discord limits global slash commands and flattens long lists into noisy autocomplete menus. Grouping commands under five domain roots—`/sen`, `/vault`, `/music`, `/pf`, and `/channel`—keeps the top-level command palette small while preserving clear ownership per backend module.

- `/sen` handles general conversation and ephemeral (`private`) queries.
- `/vault` exposes second-brain capture, triage, inspection, and `ops` administration.
- `/music` exposes practice logging, lessons, ideas, routines, and ListenBrainz/Discogs discovery (`listens`, `enrich`, `discogs`, `want`, `recs`).
- `/pf` exposes Pathfinder 2e NPCs, sessions, rules, player actions, Foundry chat search/summarize, campaign/player stats (`stats`), and Foundry admin imports.
- `/channel` (`bind`, `status`, `unbind`, `list`) manages per-channel domain bindings and persona settings via Modals V2.

Inside the bot, `SurfaceRouter` enforces per-channel `ChannelBinding` boundaries across every slash command, Message Context Menu, `@mention`, DM, and `ActionToken` button—blocking cross-domain commands with an ephemeral redirect card ([ADR-0012](../adr/0012-discord-surface-decomposition-and-persona-delivery.md)). Each command is registered with `allowed_installs(guilds=True, users=True)` and `allowed_contexts(guilds=True, dms=True, private_channels=True)`, allowing both server channels and personal DMs without extra configuration.

### 2. Zero-Intent Baseline Plus Three Context Menus

Every core workflow works even when `MESSAGE_CONTENT` is disabled (`DISCORD_MESSAGE_CONTENT=disabled` or automatic `4014` fallback):

- **Slash commands** carry all parameters explicitly through the Interaction payload.
- **Message context menus** (`Capture to Vault`, `Ask Sentinel`, `Log to PF2e Session`) let users right-click any existing Discord message to ingest or query it without copying text or needing `MESSAGE_CONTENT`.
- **Direct Messages and `@Sentinel` mentions** still deliver message content to the bot under Discord's gateway rules, keeping natural-language chat available without the privileged intent.
- **Inline `Reply` and `Reply in Scene` buttons** open a Modal V2 directly from a bot response, preserving conversational continuity in public channels without reading arbitrary channel messages.

### 3. Signed Stateless `ActionToken` Instead of Server-Side Button State

Interactive buttons (`Reply`, `Reply in Scene`, pagination, or follow-up actions) cannot rely on in-memory button state that vanishes when the bot container restarts. Storing every button's state in a database would add operational weight to a stateless interface container.

Instead, each button `custom_id` embeds a compact `ActionToken` (`<= 100` UTF-8 bytes) signed with HMAC-SHA256 (keyed via PBKDF2-HMAC-SHA256 from `DISCORD_ACTION_SECRET` or `SENTINEL_API_KEY`). The token encodes the action ID, compact parameters, actor user ID, and expiration timestamp. When a user clicks a button, the bot verifies the signature, checks expiry, and enforces actor ownership before executing—requiring zero external state.

### 4. `DiscordWebhookDeliveryAdapter`, Components V2, and Overflow Budgeting

For non-ephemeral guild channel replies with a resolved persona, `DiscordWebhookDeliveryAdapter` posts through a channel-cached Discord Webhook (`Sentinel Persona Relay`) using the `ResponseEnvelope`'s `display_name` and `avatar_url`. In DMs, user-installed contexts, ephemeral responses, or channels without `Manage Webhooks`, delivery falls back to `ui.LayoutView` (`IS_COMPONENTS_V2`), which enforces a 40-component limit and a 4,000-character total text budget per message. To stay safely under the ceiling across headers and action buttons, the interface reserves `SAFE_TEXT_BUDGET = 3600` characters. Responses exceeding that budget place a concise summary in the container and attach the full output as `sentinel-response.md` rather than splitting messages across unpredictable boundaries.

### 5. Obfuscated-Channel Resilience for Outbound Notifications

Foundry roll notifications (`/internal/notify`) and onboarding nudges target a configured channel ID. When the bot operates without full guild/channel caching or inside restricted contexts, `bot.get_channel(id)` can return `None` even though the bot has permission to post. Falling back to `bot.get_partial_messageable(id)` ensures outbound notifications still succeed without requiring full guild cache hydration.

### 6. Phase 1 Compatibility via `DISCORD_MESSAGE_CONTENT=auto`

With `DISCORD_MESSAGE_CONTENT=auto` (the default), the bot attempts to connect with `message_content=True`. If Discord rejects the intent with Gateway close code `4014`, the bot logs a warning and automatically reconnects with `message_content=False`. When `has_message_content=True`, legacy `:cmd` prefixes and `:` thread replies continue to route alongside modern Interactions, giving teams a gradual migration path.

### 7. Fail-Soft Message Progress Reactions (`MessageReactionLifecycle`)

Local LLM responses can take several seconds, and free-form DMs, `@Sentinel` mentions, and `/sen` thread replies do not have Discord's built-in slash-command "thinking" indicator. To give immediate visual feedback without posting extra noise messages, `MessageReactionLifecycle` cycles emoji reactions on the triggering message (`👀` seen → `🧠` thinking → `✍️` writing → cleared on reply, or `❌` on error) alongside typing indicators. Reaction calls are strictly fail-soft so missing `Add Reactions` permissions never block a reply, while slash commands rely on Discord's native deferred thinking state.
