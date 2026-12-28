# Full Installation Walkthrough

In this tutorial, we will take Sentinel of Mnemosyne from an empty folder to a working personal AI assistant with Discord chat, Obsidian vault memory, the Pathfinder 2e DM co-pilot, and the Music Lesson Tracker. At each step, we will run a command and check the exact output before moving on.

We will set up Unified Release `sentinel-v0.59.4`:

- **Sentinel Core** (`v0.58.1`, with `sentinel-shared` `v0.2.2`) — routing, recall, `VaultJobs`, OpenAI-first local runtime, channel bindings, and Obsidian vault writes
- **Discord Interface** (`v0.8.0`, with `sentinel-shared` `v0.2.2`) — `/sen`, `/vault`, `/music`, `/pf`, and `/channel` slash commands, context menus, progress reactions, and Modals V2
- **Pathfinder 2e Module** (`v1.4.0`, with `sentinel-shared` `v0.2.2`) — rules lookup, BYOC multi-rule Decision Matrix, NPC attribution, session notes, Foundry VTT search, and campaign stats
- **Music Module** (`v0.7.0`, with `sentinel-shared` `v0.2.2`) — practice logs, lessons, ideas, deterministic history, routines, audio/DAW tools, badges/goals, and Discogs/ListenBrainz discovery

> [!NOTE]
> Looking for a quick operator checklist instead of a step-by-step lesson? See [How to install and run Sentinel](../how-to/install.md). For architecture background, see [Architecture](../explanation/architecture.md).

---

## Step 1 — Check your prerequisites

Before we begin, make sure we have:

1. **Docker Desktop** (macOS) or **Docker Engine + Compose v2.20+** (Linux)
2. **Obsidian** with the **Local REST API** community plugin enabled and listening in **HTTP mode on port `27123`** (for headless Linux hosts without desktop Obsidian, see [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md))
3. **A Discord bot application** with a bot token
4. **LM Studio** running on port `1234` with a chat model (such as `google/gemma-4-31b`) and an embedding model (`text-embedding-nomic-embed-text-v1.5`) loaded

Verify Docker Compose is ready:

```bash
docker compose version
```

**Expected output:**

```text
Docker Compose version v2.20.0 (or newer)
```

---

## Step 2 — Create the deploy directory and download release templates

Create a workspace directory with `secrets/`, `vault/`, and `data/` subdirectories, then download the pinned deployment bundle from the latest GitHub Release:

```bash
mkdir -p sentinel-deploy/secrets sentinel-deploy/vault sentinel-deploy/data
cd sentinel-deploy

curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/docker-compose.ghcr.yml
curl -fsSLo .env https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/env.sample
```

Verify the workspace layout:

```bash
ls -1
```

**Expected output:**

```text
data
docker-compose.ghcr.yml
secrets
vault
```

Notice that `.env` is also present as a hidden file (confirm with `ls -la`).

---

## Step 3 — Create the secret files

Docker Compose mounts files from `secrets/` into containers at `/run/secrets/<name>` so credentials stay out of `.env`. Create the three active secrets now:

```bash
echo -n "<your_obsidian_api_key>" > secrets/obsidian_api_key
echo -n "$(openssl rand -hex 32)" > secrets/sentinel_api_key
echo -n "<your_discord_bot_token>" > secrets/discord_bot_token
```

Create empty placeholder files for the remaining secret mounts declared in `docker-compose.ghcr.yml` so Compose can start cleanly:

```bash
touch secrets/lmstudio_api_key \
      secrets/anthropic_api_key \
      secrets/alpaca_paper_api_key \
      secrets/alpaca_paper_secret_key \
      secrets/alpaca_live_api_key \
      secrets/alpaca_live_secret_key
```

Verify all 9 files exist and `sentinel_api_key` is non-empty:

```bash
ls -1 secrets/
test -s secrets/sentinel_api_key && echo "sentinel_api_key OK"
```

**Expected output:**

```text
alpaca_live_api_key
alpaca_live_secret_key
alpaca_paper_api_key
alpaca_paper_secret_key
anthropic_api_key
discord_bot_token
lmstudio_api_key
obsidian_api_key
sentinel_api_key
sentinel_api_key OK
```

---

## Step 4 — Configure `.env` for local LM Studio auto-probe

Open `.env` and set these three values:

1. `OBSIDIAN_VAULT_PATH=/path/to/your/obsidian/vault` (your Obsidian vault folder on the host)
2. `DISCORD_ALLOWED_CHANNELS=` (leave blank when using multi-channel `/channel bind`, or set comma-separated channel IDs)
3. `SENTINEL_ADMIN_USER_IDS=<your_discord_user_id>`

Leave `AI_BASE_URL` unset. When `AI_BASE_URL` is unset, Sentinel Core automatically probes LM Studio on port `1234` and discovers the loaded chat and embedding models. For `mlx-serve`, `llama.cpp`, Claude, Ollama, `--profile embeddings`, or `JUDGE_BASE_URL`, see [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md); for every variable and default, see [Configuration reference](../reference/configuration.md).

---

## Step 5 — Create `sentinel/persona.md` in your Obsidian vault

Sentinel Core checks for `sentinel/persona.md` at startup so it has a base identity prompt, and refuses to boot if Obsidian is reachable and the file is missing.

Create `sentinel/persona.md` inside your Obsidian vault with this seed prompt:

```markdown
You are the Sentinel — the user's second brain.

Respond conversationally. Preserve useful context in the vault through the
system's normal filing pipeline. Do not expose implementation details unless
the user asks for them.
```

---

## Step 6 — Pull images and start the stack

Pull the pre-built images and start Sentinel Core, the Discord bot, Pathfinder 2e, and the Music module:

```bash
docker compose -f docker-compose.ghcr.yml --profile music pull && docker compose -f docker-compose.ghcr.yml --profile music up -d
```

For optional profiles such as containerized Obsidian or the CPU embeddings sidecar, see [How to install and run Sentinel](../how-to/install.md) and [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md).

Check that all four containers are running:

```bash
docker compose -f docker-compose.ghcr.yml --profile music ps
```

**Expected output:**

```text
NAME               IMAGE                                                                   STATUS
sentinel-core      ghcr.io/the-artificer-of-ciphers-llc/sentinel-core:latest               Up (healthy)
sentinel-discord   ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord:latest            Up
sentinel-music     ghcr.io/the-artificer-of-ciphers-llc/sentinel-music:latest              Up
sentinel-pf2e      ghcr.io/the-artificer-of-ciphers-llc/sentinel-pathfinder:latest         Up (healthy)
```

Check the Discord bot logs to confirm slash commands synced:

```bash
docker compose -f docker-compose.ghcr.yml logs discord-bot | grep "Slash commands synced"
```

**Expected output:**

```text
Slash commands synced to Discord API: 8 command(s) registered
```

---

## Step 7 — Verify Sentinel Core over HTTP

First, check `/health`, `/status`, and `/modules`:

```bash
SENTINEL_KEY=$(cat secrets/sentinel_api_key)

curl -s http://localhost:8000/health
echo
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
echo
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/modules
echo
```

**Expected output:**

```json
{"status":"ok","obsidian":"ok","embedding_model":"loaded","profile":"complete","chat_model":"ready","setup_ready":true}
{"status":"ok","obsidian":"ok","ai_provider":"..."}
[{"name":"pathfinder",...},{"name":"music",...}]
```

Next, verify the persona presets and channel-resolution endpoints:

```bash
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/personas
echo
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  "http://localhost:8000/channels/resolve?source=discord&channel_id=smoke&workspace_id=guild1&user_id=smoke"
echo
```

**Expected output:**

- `/personas` returns the 6 built-in presets (`sentinel-default`, `pf-chronicler`, `pf-rules-sage`, `pf-tavern-keeper`, `music-coach`, `general-assistant`).
- `/channels/resolve` returns the unbound default channel state:

```json
{"source":"discord","channel_id":"smoke","workspace_id":"guild1","thread_id":null,"domain_id":"general","persona_id":"general-assistant","display_name":"Assistant","avatar_url":null,"access_mode":"channel_members","is_bound":false,"owner_only":false,...}
```

Now run a `POST /message` smoke test. We include `channel_id` and `workspace_id` so the gateway routes the test to the `general` domain instead of writing to your private `inbox/` (see [Channel personalities and isolation](../explanation/channel-personalities-and-isolation.md)):

```bash
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"smoke","content":"Reply with exactly: ok","source":"smoke","channel_id":"smoke","workspace_id":"guild1"}' \
  http://localhost:8000/message
echo
```

**Expected output:**

```json
{"content":"ok","model":"...","domain_id":"general","persona_id":"general-assistant","display_name":"Assistant","avatar_url":null}
```

---

## Step 8 — Verify Discord, Pathfinder 2e, Music, and channel binding

In an unbound Discord channel (leave `DISCORD_ALLOWED_CHANNELS=` blank in `.env` when using multi-channel `/channel bind`), send:

```text
/sen prompt:Hello Sentinel!
```

**Expected output:**

The bot replies with a Components V2 message and an inline **Reply** button.

Next, test **Pathfinder 2e** (`v1.4.0`) and the **Music Module** (`v0.7.0`) before binding this channel to `second_brain`:

```text
/pf rule list
/music status
/music practice instrument:guitar minutes:25 notes:scales
```

**Expected output:**

- `/pf rule list` lists loaded rules corpora or confirms rules lookup is ready.
- `/music status` reports the music module is healthy.
- `/music practice ...` logs a 25-minute guitar practice session to `music/` in your Obsidian vault and confirms the entry.

Finally, bind this channel to your private `second_brain` domain and verify vault access:

```text
/channel bind
```

In the **Bind Channel Domain & Persona** modal, set **Domain** to `Second Brain (Private)` (`second_brain`), **Persona ID / Preset** to `sentinel-default`, and **Display Name** to `Sentinel`, then submit and run `/vault stats`.

**Expected output:**

An ephemeral **Channel Bound** card confirms the channel is bound to `second_brain` with `owner_only` access, and `/vault stats` returns your second-brain vault statistics. To set up separate `second_brain`, `pathfinder`, and `music` channels, see [Set up channel personalities and 2nd-brain isolation](channel-personalities-first-setup.md).

We now have a running `sentinel-v0.59.4` stack with verified HTTP health, channel routing, Discord slash commands, Pathfinder 2e rules lookup, and Music practice tracking.

---

## Next steps

- [Set up channel personalities and 2nd-brain isolation](channel-personalities-first-setup.md) — bind dedicated `#second-brain`, `#pathfinder`, and `#music` channels
- [How to import a Foundry / Forge world export into Sentinel](../how-to/import-foundry-world-export.md) — import Forge chat history, NPCs, and PC timelines
- [Your first Music practice workflow](music-first-practice-workflow.md) — log a session, query history, generate a routine, and check badges
- [Have your first conversation with Sentinel](first-conversation.md) — run `/vault onboard` and inspect saved sessions in `ops/sessions/`
- [How to set up and migrate the Discord bot](../how-to/setup-and-migrate-discord.md) — configure Portal intents, `DISCORD_DEV_GUILD_ID`, and migrate from `:cmd`
- [Set up Sentinel Connector for the first time](foundry-first-setup.md) — connect Foundry VTT to the Pathfinder 2e module
- [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md) — configure `mlx-serve`, `llama.cpp`, Claude, Ollama, or split embeddings
- [Feature reference](../reference/features.md) — full inventory of shipped capabilities
