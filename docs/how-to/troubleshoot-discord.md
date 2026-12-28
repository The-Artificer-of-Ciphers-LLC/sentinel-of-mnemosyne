# How to troubleshoot the Discord interface

Problem/solution pairs for common issues with the Sentinel Discord interface. For setup and migration steps, see [How to set up and migrate the Discord bot](setup-and-migrate-discord.md). For the full command reference, see [Discord Command Reference](../reference/discord-commands.md).

---

## Bot disconnects with Gateway close code `4014` (`PrivilegedIntentsRequired`)

The bot requested `MESSAGE_CONTENT`, but **Message Content Intent** is disabled in the Discord Developer Portal:

- With `DISCORD_MESSAGE_CONTENT=auto` (default), the bot logs a warning and automatically reconnects with `message_content=False`. All slash commands, context menus, Bot DMs, `@Sentinel` mentions, and inline `Reply` buttons continue to work.
- If `DISCORD_MESSAGE_CONTENT=enabled`, either enable **Message Content Intent** in the Developer Portal or switch `.env` to `DISCORD_MESSAGE_CONTENT=auto` or `disabled` and restart `discord-bot`.

---

## Slash commands or context menus do not appear in Discord

Global application commands can take up to 1 hour to propagate across Discord clients:

1. For immediate testing, set `DISCORD_DEV_GUILD_ID=<your_server_id>` in `.env` and restart `discord-bot` to sync commands directly to that server.
2. In the Discord Developer Portal under **Installation**, verify that both **Guild Install** and **User Install** include the `applications.commands` scope.
3. In servers where external apps are restricted, grant members the **Use External Apps** (`USE_EXTERNAL_APPS`) permission if invoking user-installed commands.

---

## Clicking a `Reply` or `Reply in Scene` button says the action expired or belongs to another user

Interactive buttons carry a signed `ActionToken`:

- **Expired token:** The button's TTL elapsed. Run the command again or use `/sen`, `/pf`, or a context menu to start a fresh interaction.
- **Not your action:** `ActionToken` binds `actor_id` to the user who triggered the original message. Only that user can click its inline action buttons.
- **Invalid signature after restart:** Set an explicit `DISCORD_ACTION_SECRET` in `.env` if `SENTINEL_API_KEY` rotated or differs across restarts.

---

## Bot reply is truncated or attaches `sentinel-response.md`

Discord Components V2 (`ui.LayoutView`) caps messages at 40 components and 4,000 total characters. When a response exceeds `SAFE_TEXT_BUDGET` (`3600` characters), the bot places a summary in the message container and attaches the full output as `sentinel-response.md`. Download or open the attachment to read the complete response.

---

## No progress reactions (`👀` / `🧠` / `✍️`) appear, or a message ends with `❌`

`MessageReactionLifecycle` reacts on user messages (mentions, DMs, thread replies, and `:cmd` prefixes):

- **No reactions appear:** Confirm the bot role has **Add Reactions** permission in that channel. Reaction failures are fail-soft so commands still run.
- **Message ends with `❌`:** `sentinel-core` or the target module returned an error or timed out. Inspect logs with `docker compose -f docker-compose.ghcr.yml logs --tail=30 sentinel-core discord-bot`.

---

## Foundry roll notifications or onboarding nudges fail to deliver

Check `DISCORD_NOTIFY_CHANNEL_ID` in `.env` and ensure the bot has `View Channel` and `Send Messages` permissions in that channel. The bot falls back to `get_partial_messageable(id)` when the channel is not in the local cache (`CHANNEL_OBFUSCATED`), so missing cache entries do not block delivery as long as permissions are present.

---

## `/pf player onboard` (or `:pf player start`) says "Usage:..." or "Invalid style preset"

Provide all three fields (`character_name`, `preferred_name`, `style_preset`). The preset is case-sensitive and must be one of: `Tactician`, `Lorekeeper`, `Cheerleader`, `Rules-Lawyer Lite`. Note the hyphen in `Rules-Lawyer Lite`.

---

## `/pf player note` (or any verb) says "onboard first"

The onboarding gate is closed. Run `/pf player onboard` (or legacy `:pf player start ...`) to write your profile. The orchestrator checks `players/{slug}/profile.md` for `onboarded: true` before any non-`onboard`/non-`style` verb.

---

## `/pf rule ask` returns no ruling or "Cannot reach the Sentinel"

Check `docker ps` for `sentinel-core` and `pf2e-module` (or `pathfinder`). If absent, bring the stack up:

```bash
docker compose -f docker-compose.ghcr.yml up -d
```

If a command says it is not allowed in the current channel, run `/channel status` or `/channel bind` (or `/channel unbind`) in that channel.

---

## `/pf stats` says no campaign statistics are recorded

Run `/pf admin foundry-import` on your staged Foundry export, or rebuild the campaign ledger for an existing import without re-writing transcripts:

```bash
curl -sS --max-time 120 -X POST http://localhost:8000/modules/pathfinder/foundry/stats/rebuild \
  -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" \
  -H "Content-Type: application/json" \
  -d '{"inbox_dir":"/vault/inbox","include_imported":true}'
```

---

## Admin-only command says "Admin only..."

Commands under `/vault ops` (`sweep`, `pipeline`, `migrate`) and `/pf admin` (`ingest`, `foundry-import`)—as well as legacy `:vault-sweep`, `:migrate`, `:pf ingest`, and `:pf foundry import-messages`—require your Discord user ID to be in `SENTINEL_ADMIN_USER_IDS` in `.env` (comma-separated, or `*`). Add it and restart `discord-bot`.

---

## Recall returns nothing

`/pf player recall` (and legacy `:pf player recall`) only searches **your** namespace at `players/{slug}/*`, never the global vault. If you have never written a note, ask, npc record, or todo, recall has nothing to find. Empty query returns most-recent items; a query filters by keyword.

---

## Two players seem to share an NPC note

They don't. Each `/pf player npc` (or `:pf player npc <name> <note>`) writes to `players/{slug}/npcs/{npc_slug}.md` — a per-player file. The global NPC note at `mnemosyne/pf2e/npcs/{npc_slug}.md` is owned by the GM (`/pf npc create` / `/pf npc update`) and is never written by player verbs.

---

## See Also

- [Discord Command Reference](../reference/discord-commands.md) — complete verb catalogue
- [Set up Sentinel Connector for the first time](../tutorial/foundry-first-setup.md) — Foundry VTT module installation
