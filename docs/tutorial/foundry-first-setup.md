# Set up Sentinel Connector for the first time

> **Version audit:** Reviewed for Sentinel Core `v0.58.1` and Pathfinder module `v1.4.0` (`sentinel-v0.59.4`).

By the end of this tutorial you will have a working **Sentinel Connector** that watches every attack roll, save, and skill check in your Pathfinder 2e game and posts a Discord embed to your DM channel within a second or two of each roll. You will finish in webhook-only mode — roll embeds appear without AI narration — which is the correct starting point and works from anywhere, including Forge-hosted games.

---

## What you need before starting

| Item | Notes |
|------|-------|
| Running Sentinel stack | Complete the [Full Installation Walkthrough](full-install-walkthrough.md) first (`sentinel-core`, `discord-bot`, and `pf2e-module` running) |
| Foundry VTT v12 or newer | v14 recommended |
| Pathfinder 2e system installed in Foundry | Required — this module targets PF2e |
| A Discord server where you are admin | You'll verify bot permissions and create a webhook |

---

## Part 1 — Discord: permissions and roll webhook

### 1.1 Verify Discord bot permissions

1. In the [Discord Developer Portal](https://discord.com/developers/applications) under **OAuth2 → URL Generator**, confirm your bot invite includes both `bot` and `applications.commands` scopes.
2. Confirm the bot role has **Send Messages**, **Read Message History**, **Embed Links**, **Attach Files**, and **Add Reactions** in your `#pathfinder` channel.

### 1.2 Create a Discord webhook (for webhook-only mode)

A webhook lets Sentinel Connector post roll embeds directly to Discord without requiring inbound connectivity to your Sentinel host.

1. In Discord, right-click your `#pathfinder` channel → **Edit Channel → Integrations → Webhooks**.
2. Click **New Webhook**, give it a name like "Sentinel Rolls", then click **Copy Webhook URL**. Save this URL.

> The webhook URL is a secret — anyone who has it can post to your channel. Don't share it publicly.

---

## Part 2 — Host machine: verify Pathfinder module and local IP

### 2.1 Verify `pf2e-module` is healthy

From your `sentinel-deploy` directory:

```bash
docker compose -f docker-compose.ghcr.yml ps
```

Confirm `sentinel-pf2e` shows **Up (healthy)**. If it does not, check its logs:

```bash
docker compose -f docker-compose.ghcr.yml logs pf2e-module --tail=30
```

### 2.2 Find your host's local IP address

On macOS, open Terminal and run:

```bash
ipconfig getifaddr en0
```

If that returns nothing, try `en1` instead. Write down the address — it will look like `192.0.2.XX`. This gives you the manifest URL `http://192.0.2.XX:8000/foundry/static/module.json`.

---

## Part 3 — Foundry VTT: install and configure Sentinel Connector

### 3.1 Install Sentinel Connector

1. In Foundry, click **Setup → Add-on Modules → Install Module**.
2. At the bottom, paste this URL in the **Manifest URL** field:
   ```
   http://192.0.2.XX:8000/foundry/static/module.json
   ```
   Replace `192.0.2.XX` with your host's actual IP from Step 2.2.
3. Click **Install**. Foundry will download and install the module.

### 3.2 Enable and configure webhook-only mode

1. Open your World, go to **Settings → Manage Modules**, find **Sentinel Connector**, and enable it.
2. Go to **Settings → Configure Settings → Module Settings → Sentinel Connector**.
3. Fill in the fields:

| Field | Value |
|-------|-------|
| **Sentinel Base URL** | Leave empty for webhook-only mode (to add AI narration over HTTPS later, see [How to configure Tailscale HTTPS for Forge-hosted games](../how-to/foundry-forge-tailscale.md)) |
| **API Key** | Leave blank in webhook-only mode, or paste `cat secrets/sentinel_api_key` when connecting to Sentinel Core |
| **Chat Prefix** | Optional trigger phrase (e.g. `!sentinel`) for chat-message forwarding |
| **Discord Webhook URL** | The webhook URL from Step 1.2 |

4. Click **Save** (or close — Foundry saves automatically).

### 3.3 Test it

Make an attack roll in Foundry against a target with a DC. Within a few seconds you should see an embed appear in your `#pathfinder` Discord channel showing the outcome emoji, actor, roll total, and DC/AC.

If no embed appears at all, see [How to troubleshoot the Foundry module](../how-to/troubleshoot-foundry.md).

---

## Next steps

- [How to install and run Sentinel](../how-to/install.md) — start, stop, update, and inspect logs for your Sentinel stack
- [How to import a Foundry / Forge world export into Sentinel](../how-to/import-foundry-world-export.md) — import historical chat logs, NPCs, and campaign stats
- [How to configure Tailscale HTTPS for Forge-hosted games](../how-to/foundry-forge-tailscale.md) — enable full AI narration when Foundry runs on Forge or over the internet
- [How to troubleshoot the Foundry module](../how-to/troubleshoot-foundry.md) — fix common problems
- [Foundry secrets and port reference](../reference/foundry-secrets-and-ports.md) — what each secret file and port does
