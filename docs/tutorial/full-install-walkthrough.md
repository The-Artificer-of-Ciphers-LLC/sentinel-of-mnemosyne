# Full Installation Walkthrough

In this tutorial, you will take Sentinel of Mnemosyne from an empty folder to a working personal AI assistant with Discord chat, Obsidian vault memory, the Pathfinder 2e DM co-pilot, and the Music Lesson Tracker. At each step, you will run a command and check the exact output before moving on.

**What you will set up (Unified Release `sentinel-v0.58.2`):**

- **Sentinel Core** (`v0.57.3`, with `sentinel-shared` `v0.2.2` installed) — routing, recall, `VaultJobs`, OpenAI-first local runtime, BYOC judge, and Obsidian vault writes
- **Discord Interface** (`v0.6.2`, with `sentinel-shared` `v0.2.2` installed) — `/sen`, `/vault`, `/music`, `/pf` slash commands, context menus, Modals V2, and optional `:command` compatibility
- **Pathfinder 2e Module** (`v1.3.3`, with `sentinel-shared` `v0.2.2` installed) — rules lookup, BYOC multi-rule Decision Matrix, NPC attribution, session notes, and Foundry VTT search/summarization
- **Music Module** (`v0.6.0`, with `sentinel-shared` `v0.2.2` installed) — practice logs, lessons, ideas, deterministic history, routines, audio/DAW tools, badges/goals, and ListenBrainz/Discogs discovery
- *(Optional profile)* **Containerized Obsidian (`--profile obsidian --profile obsidian-proxy`)** — headless Selkies Obsidian UI + Local REST API proxy for Linux/NAS hosts without desktop Obsidian
- *(Optional profile)* **Portable CPU Embeddings (`--profile embeddings`)** — multi-arch `llama.cpp` sidecar (`nomic-embed-text-v1.5`) when your chat server only serves chat models
- *(Optional Tier-2)* **macOS iMessage Bridge** — runs natively on macOS via `interfaces/imessage/launch.sh` (not in Docker)

> [!NOTE]
> Looking for a quick operator checklist instead of a step-by-step lesson? See [How to install and run Sentinel](../how-to/install.md). For architecture background, see [Architecture](../explanation/architecture.md).

---

## Step 1 — Check your prerequisites

Before you begin, make sure you have:

1. **Docker Desktop** (macOS) or **Docker Engine + Compose v2.20+** (Linux)
2. **Obsidian** with the **Local REST API** community plugin installed, enabled, and listening in **HTTP mode on port `27123`** *(running on a headless Linux server without desktop Obsidian? See [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md))*
3. **A Discord bot application** with a bot token (`Message Content Intent` is optional—leave it off for pure Interactions, or enable it only if you also want legacy `:command` shortcuts)
4. **One inference backend** (you will choose one in Step 4):
   - **LM Studio** *(default)* on port `1234` with a chat model (for example `google/gemma-4-31b`) and an embedding model (`text-embedding-nomic-embed-text-v1.5`) loaded
   - **`mlx-serve`** on port `11234`
   - **`llama.cpp` (`llama-server`)** on port `8080`
   - **Claude API** (Anthropic API key)
   - **Ollama** on port `11434`

Verify Docker Compose is ready:

```bash
docker compose version
```

**Expected output:**

```text
Docker Compose version v2.20.0 (or newer)
```

---

## Step 2 — Create your deploy directory and download release templates

Create a clean workspace directory with `secrets/` and `vault/` subdirectories, then download the pinned deployment bundle from the latest `sentinel-v*` GitHub Release (or from `main`):

```bash
mkdir -p sentinel-deploy/secrets sentinel-deploy/vault
cd sentinel-deploy

curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/docker-compose.ghcr.yml
curl -fsSLo .env https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/env.sample
```

Verify the files are present:

```bash
ls -1
```

**Expected output:**

```text
docker-compose.ghcr.yml
secrets
vault
```

*(Hidden file `.env` is also present; check with `ls -la`.)*

---

## Step 3 — Create your secret files

Docker Compose mounts files in `secrets/` into containers at `/run/secrets/<name>`. Create your three active secrets now:

```bash
echo -n "<your_obsidian_api_key>" > secrets/obsidian_api_key
echo -n "$(openssl rand -hex 32)" > secrets/sentinel_api_key
echo -n "<your_discord_bot_token>" > secrets/discord_bot_token
```

Create empty placeholder files for the remaining optional secrets declared in `docker-compose.ghcr.yml` so Compose can mount them cleanly:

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

## Step 4 — Choose your inference backend and configure `.env`

Open `.env` in your editor and set:

1. `OBSIDIAN_VAULT_PATH=/path/to/your/obsidian/vault` (your real Obsidian vault folder on the host)
2. `DISCORD_MESSAGE_CONTENT=auto` (or `disabled` for pure Interactions; optionally set `DISCORD_DEV_GUILD_ID=<your_server_id>` for instant slash-command sync)
3. `DISCORD_ALLOWED_CHANNELS=<comma_separated_channel_ids>`
4. `SENTINEL_ADMIN_USER_IDS=<your_discord_user_id>`

Next, configure your inference backend in `.env`:

- **Plug-and-play (recommended):** Leave `AI_BASE_URL` unset. Sentinel Core automatically probes standard local OpenAI-compatible ports (LM Studio `:1234/v1`, Ollama `:11434/v1`, `mlx-serve` `:11234/v1`, `llama.cpp` `:8080/v1`), discovers your loaded chat and embedding models, and assigns roles automatically.
- **Explicit URL (LAN / multi-host):** Set `AI_BASE_URL=http://<ai-host>:<port>/v1` (for example, an `mlx-serve` Mac or a `llama.cpp` server on your LAN) and, if embeddings live on a different host, set `EMBEDDING_BASE_URL=http://<embed-host>:<port>/v1`.
- **Portable CPU embeddings sidecar:** If your local chat server does not serve an embedding model, start with `--profile embeddings` in Step 6 so `EMBEDDINGS_SIDECAR_URL=http://sentinel-embeddings:8081/v1` handles embeddings automatically.
- **Optional BYOC Judge:** Set `JUDGE_BASE_URL=http://<judge-host>:<port>/v1` if you run Granite Guardian 4.1 for multi-rule verification.
- **Optional cloud fallback:** Put your Anthropic key in `secrets/anthropic_api_key` to enable automatic Claude fallback when your local server is offline.

See [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md) for split embeddings and power-user overrides, and [Configuration reference](../reference/configuration.md) for every variable and default.

---

## Step 5 — Create `sentinel/persona.md` in your Obsidian vault

Sentinel Core checks for `sentinel/persona.md` in your Obsidian vault at startup and refuses to boot if Obsidian is reachable and the file is missing.

Create `sentinel/persona.md` inside your Obsidian vault with this seed prompt:

```markdown
You are the Sentinel — the user's second brain.

Respond conversationally. Preserve useful context in the vault through the
system's normal filing pipeline. Do not expose implementation details unless
the user asks for them.
```

---

## Step 6 — Pull images and start the full stack

Pull the pre-built images and start Sentinel Core, the Discord bot, Pathfinder 2e, and the Music module (using `--profile music`; add `--profile obsidian --profile obsidian-proxy` if running Obsidian in Docker, or `--profile embeddings` for the CPU embeddings sidecar):

```bash
docker compose -f docker-compose.ghcr.yml --profile music pull
docker compose -f docker-compose.ghcr.yml --profile music up -d
```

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

---

## Step 7 — Verify Sentinel Core over HTTP

Run the health, status, and module registration checks:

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

- `/health` returns JSON with `"status": "ok"` (HTTP `200`).
- `/status` returns `{"status": "ok", "obsidian": "ok", "ai_provider": "..."}`.
- `/modules` returns a JSON list containing both `"name": "pathfinder"` and `"name": "music"`.

Now send a direct smoke-test message to `/message`:

```bash
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"walkthrough","content":"Reply with exactly: ok","source":"walkthrough"}' \
  http://localhost:8000/message
```

**Expected output:**

A JSON response envelope containing `"content"` from your configured AI provider.

---

## Step 8 — Verify Discord, Pathfinder 2e, and Music commands

In an allowed Discord channel (`DISCORD_ALLOWED_CHANNELS`), send:

```text
/sen prompt:Hello Sentinel!
```

**Expected output:**

The bot responds with a Components V2 message and an inline **Reply** button.

Next, test **Pathfinder 2e** (`v1.3.3` — rules, BYOC multi-rule Decision Matrix, NPC attribution, and Foundry search):

```text
/pf rule list
```

**Expected output:**

- `/pf rule list` lists loaded rules corpora or confirms rules lookup is ready.

Next, test the **Music Module** (`v0.6.0` — practice, lesson, idea, history, routine, audio/DAW tools, badges/goals, and discovery):

```text
/music status
/music practice instrument:guitar minutes:25 notes:scales
/music stats
```

**Expected output:**

- `/music status` reports the music module is healthy.
- `/music practice ...` logs a 25-minute guitar practice session to `music/` in your Obsidian vault and confirms the entry.
- `/music stats` returns your practice totals and streak.

---

## Optional — Tier-2 macOS iMessage bridge

The Apple Messages bridge cannot run in Docker because it reads the local macOS `chat.db` database and sends replies through Messages.app. When running from a source checkout on macOS, you can start it natively with `./interfaces/imessage/launch.sh` (see `interfaces/imessage/README.md`).

---

## Next steps

- [Your first Music practice workflow](music-first-practice-workflow.md) — log a session, query history, generate a routine, and check badges
- [Have your first conversation with Sentinel](first-conversation.md) — run `/vault onboard` and inspect saved sessions in `ops/sessions/`
- [How to set up and migrate the Discord bot](../how-to/setup-and-migrate-discord.md) — configure Portal intents, `DISCORD_DEV_GUILD_ID`, and migrate from `:cmd`
- [Set up Sentinel Connector for the first time](foundry-first-setup.md) — connect Foundry VTT to the Pathfinder 2e module
- [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md) — tune `ActiveModel` and fallback providers
- [Feature reference](../reference/features.md) — full inventory of shipped capabilities
