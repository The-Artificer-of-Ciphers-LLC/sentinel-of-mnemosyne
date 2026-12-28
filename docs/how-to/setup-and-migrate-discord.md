# How to set up and migrate the Discord bot

Use this guide to configure a Discord application for Sentinel's Ergonomic Hybrid Interaction Model, upgrade an existing `v0.5.x` or older bot deployment to `v0.6.x`, verify command sync, and migrate existing `:cmd` workflows to slash commands, context menus, and Modals V2. For design rationale, see [About the Discord interaction model](../explanation/discord-interaction-model.md); for the full command catalogue, see [Discord Command Reference](../reference/discord-commands.md).

---

## Upgrading an existing Discord bot deployment to `v0.6.x`

If you already ran Sentinel's older `:cmd`-only Discord bot (`v0.5.x` or earlier), you do **not** need to create a new Discord application:

1. In the [Discord Developer Portal](https://discord.com/developers/applications) under **Installation**, enable both **Guild Install** (`bot` + `applications.commands`) and **User Install** (`applications.commands`).
2. Under **OAuth2 → URL Generator**, re-generate the invite link with `bot` + `applications.commands` if you previously invited the bot without `applications.commands`, and re-authorize it on your server.
3. Keep your existing `secrets/discord_bot_token` and set `DISCORD_MESSAGE_CONTENT=auto` (plus `DISCORD_DEV_GUILD_ID=<your_server_id>` for instant command sync during rollout) in `.env`.
4. Pull and recreate `discord-bot` (`docker compose -f docker-compose.ghcr.yml pull discord-bot && docker compose -f docker-compose.ghcr.yml up -d discord-bot`).
5. Confirm `/sen`, `/vault`, `/music`, `/pf`, `/channel`, and the three **Apps** context menus appear in Discord while existing `:cmd` thread commands continue working.

---

## 1. Configure the Discord Developer Portal application

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and select (or create) your Sentinel application.
2. Under **Installation**:
   - Enable **Guild Install** and **User Install** (so `/sen`, `/vault`, `/music`, `/pf`, and `/channel` work in servers, DMs, and private channels).
   - Under **Default Install Settings**, ensure the **Guild Install** scopes include `bot` and `applications.commands`, and **User Install** includes `applications.commands`.
3. Under **Bot**:
   - Copy the **Bot Token** into `secrets/discord_bot_token` (or `DISCORD_BOT_TOKEN` in `.env` if not using Docker secrets).
   - **Privileged Gateway Intents:** `Message Content Intent` is **optional**.
     - Leave it **disabled** if you want a zero-intent deployment (slash commands, context menus, Bot DMs, `@Sentinel` mentions, and `Reply` / `Reply in Scene` buttons all work without it).
     - Enable it **only** if you want legacy `:command` prefixes and bare `:` thread replies to continue working alongside Interactions.
4. Under **OAuth2 → URL Generator**, select `bot` + `applications.commands`, grant `Send Messages`, `Send Messages in Threads`, `Create Public Threads`, `Add Reactions`, `Attach Files`, `Embed Links`, `Read Message History`, and optionally `Manage Webhooks` (for `/channel bind` persona webhooks), then invite the bot to your server.

---

## 2. Configure environment variables

In your `.env` (or `docs/deploy/.env.sample` copy), set the Discord variables:

```dotenv
# auto (default): try MESSAGE_CONTENT, fall back cleanly on Gateway 4014
# enabled: require MESSAGE_CONTENT
# disabled: run pure zero-intent Interactions
DISCORD_MESSAGE_CONTENT=auto

# Optional: set a test guild ID for instant slash-command sync (bypasses 1h global propagation)
# DISCORD_DEV_GUILD_ID=123456789012345678

# Optional: explicit HMAC key for ActionToken buttons (defaults to SENTINEL_API_KEY)
# DISCORD_ACTION_SECRET=

# Optional access controls
DISCORD_ALLOWED_CHANNELS=
DISCORD_NOTIFY_CHANNEL_ID=
SENTINEL_ADMIN_USER_IDS=
```

> [!TIP]
> Set `DISCORD_DEV_GUILD_ID` during initial setup or testing so command changes appear immediately in your test server instead of waiting up to an hour for Discord's global command cache. Remove or clear it once verified.

---

## 3. Start and verify the Discord interface

1. Start (or recreate) the Discord container:

   ```bash
   ./sentinel.sh --discord up -d
   ```

2. Inspect the startup logs to confirm command sync and intent mode:

   ```bash
   docker compose logs -f discord-bot
   ```

   - Look for global command registration (or dev-guild sync if `DISCORD_DEV_GUILD_ID` is set).
   - If `DISCORD_MESSAGE_CONTENT=auto` and `Message Content Intent` is disabled in the Portal, expect a warning on Gateway close `4014` followed by an automatic reconnect with `message_content=False`.

3. Verify the zero-intent baseline in Discord:
   - Run `/sen prompt:Hello Sentinel` in a server channel or DM.
   - Mention `@Sentinel` in an allowed channel and confirm the bot cycles through progress reactions (`👀` → `🧠` → `✍️`, or `❌` on error).
   - Right-click any message → **Apps → Capture to Vault** (or **Ask Sentinel**).
   - Click the inline **Reply** button on a bot response to verify Modals V2 and `ActionToken` verification.

---

## 4. Migrate from legacy `:cmd` workflows

If `MESSAGE_CONTENT` is enabled (`DISCORD_MESSAGE_CONTENT=auto` or `enabled`), existing `:cmd` prefixes and `:` thread replies continue to work during Phase 1. Use the mapping below to transition your habits and automation to Interactions:

| Legacy prefix / thread command | Modern Interaction equivalent | Notes |
|---|---|---|
| `/sen` (legacy thread starter) or `@Sentinel` | `/sen <prompt> [private]` | Set `private: True` for ephemeral replies |
| Thread reply starting with `:` | Bot DM, `@Sentinel` mention, or **Reply** button | **Reply** opens a Modal V2 without needing `MESSAGE_CONTENT` |
| `:seed <text>` / `:capture <text>` | `/vault note` or **Capture to Vault** context menu | Right-click any message to capture directly |
| `:note <topic> <content>` | `/vault note content:<text> topic:<topic>` | Typed topic choices |
| `:inbox` / `:inbox classify` / `:inbox discard` | `/vault inbox` | Interactive triage |
| `:onboard` | `/vault onboard` | Opens 2-step Modals V2 onboarding flow |
| `:check` / `:stats` / `:graph` | `/vault check`, `/vault stats`, `/vault graph` | Direct subcommands |
| `:vault-sweep` / `:pipeline` / `:ralph` / `:migrate` | `/vault ops sweep`, `/vault ops pipeline <mode>`, `/vault ops migrate` | Admin-gated via `SENTINEL_ADMIN_USER_IDS` |
| *(new)* | `/channel bind\|status\|unbind\|list` | Assign a channel domain/personality (`second_brain`, `pathfinder`, `music`, `general`) |
| `:music practice` / `lesson` / `idea` / `routine` | `/music practice`, `/music lesson`, `/music idea`, `/music routine ...` | Full typed options + `history`, `stats`, `status` |
| `:music listens` / `enrich` / `discogs` / `want` / `recs` | `/music listens`, `/music enrich`, `/music discogs`, `/music want`, `/music recs` | ListenBrainz + Discogs discovery |
| `:pf harvest` / `:pf npc ...` / `:pf session ...` | `/pf harvest`, `/pf npc ...`, `/pf session ...` | `/pf npc import` uses native Modal V2 `FileUpload` (up to 20 MiB) |
| `:pf foundry search` / `summarize` / `stats` | `/pf foundry search`, `/pf foundry summarize`, `/pf stats [player] [bard]` | Search/summarize imported chat and render campaign stats or Bard's Tally |
| `:pf rule ...` / `:pf player ...` | `/pf rule ...`, `/pf player ...` | Includes **Reply in Scene** inline button |
| `:pf ingest` / `:pf foundry import-messages` | `/pf admin ingest`, `/pf admin foundry-import` | Admin-gated via `SENTINEL_ADMIN_USER_IDS` |

### Lock in zero-intent mode when ready

Once your server members have switched to `/sen`, `/vault`, `/music`, `/pf`, `/channel`, and the three context menus:

1. Set `DISCORD_MESSAGE_CONTENT=disabled` in `.env`.
2. Restart the Discord container (`./sentinel.sh --discord up -d`).
3. Optionally disable **Message Content Intent** in the Discord Developer Portal.
