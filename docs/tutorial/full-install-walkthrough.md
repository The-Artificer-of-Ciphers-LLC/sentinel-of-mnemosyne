# Full Installation Walkthrough

In this tutorial, you will take Sentinel of Mnemosyne from an empty folder to a working personal AI assistant with Discord chat, Obsidian vault memory, the Pathfinder 2e DM co-pilot, and the Music Lesson Tracker. At each step, you will run a command and check the exact output before moving on.

**What you will set up:**

- **Sentinel Core** (`v0.56.0`, powered by **Shared** `v0.1.0`) — routing, recall, and Obsidian vault writes
- **Discord Interface** (`v0.4.0`) — `/sen` chat and `:command` dispatch
- **Pathfinder 2e Module** (`v1.1.3`) — rules lookup, NPC attribution, session notes, and Foundry VTT search/summarization
- **Music Module** (`v0.3.0`) — practice logs, lessons, ideas, history, routines, and ListenBrainz/Discogs discovery
- *(Optional Tier-2)* **macOS iMessage Bridge** — runs natively on macOS via `interfaces/imessage/launch.sh` (not in Docker)

> [!NOTE]
> Looking for a quick operator checklist instead of a step-by-step lesson? See [How to install and run Sentinel](../how-to/install.md). For architecture background, see [Architecture](../explanation/architecture.md).

---

## Step 1 — Check your prerequisites

Before you begin, make sure you have:

1. **Docker Desktop** (macOS) or **Docker Engine + Compose v2.20+** (Linux)
2. **Obsidian** with the **Local REST API** community plugin installed, enabled, and listening in **HTTP mode on port `27123`** *(running on a headless Linux server without desktop Obsidian? See [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md))*
3. **A Discord bot application** with a bot token and **Message Content Intent** enabled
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

## Step 2 — Create your deploy directory and download templates

Create a clean workspace directory with `secrets/` and `vault/` subdirectories, then download the GHCR compose file and sample environment file:

```bash
mkdir -p sentinel-deploy/secrets sentinel-deploy/vault
cd sentinel-deploy

curl -fsSLO https://raw.githubusercontent.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/main/docs/deploy/docker-compose.ghcr.yml
curl -fsSLo .env https://raw.githubusercontent.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/main/docs/deploy/.env.sample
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
2. `DISCORD_ALLOWED_CHANNELS=<comma_separated_channel_ids>`
3. `SENTINEL_ADMIN_USER_IDS=<your_discord_user_id>`

Next, configure **one** of the 5 supported inference backends in `.env`:

| Backend | Settings in `.env` | Notes |
|---|---|---|
| **LM Studio** *(default)* | `AI_PROVIDER=lmstudio`, `LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1`, `MODEL_NAME=google/gemma-4-31b` | Also serves `EMBEDDING_BASE_URL` on port `1234` |
| **`mlx-serve`** | `AI_PROVIDER=mlx-serve`, `MLX_SERVE_BASE_URL=http://host.docker.internal:11234/v1`, `MLX_SERVE_MODEL=local-model` | Native Apple Silicon MLX server; set `MLX_SERVE_API_KEY` if auth is enabled |
| **`llama.cpp`** | `AI_PROVIDER=llamacpp`, `LLAMACPP_BASE_URL=http://host.docker.internal:8080/v1`, `LLAMACPP_MODEL=local-model` | `llama-server`; set `LLAMACPP_API_KEY` if auth is enabled |
| **Claude API** | `AI_PROVIDER=claude`, `CLAUDE_MODEL=claude-haiku-4-5` | Put your Anthropic key in `secrets/anthropic_api_key` |
| **Ollama** | `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://host.docker.internal:11434`, `OLLAMA_MODEL=qwen2.5:14b` | Use `host.docker.internal` when Ollama runs on the Docker host |

*(Optional)* For Music module ListenBrainz or Discogs discovery, also set `LISTENBRAINZ_USER` / `LISTENBRAINZ_TOKEN` or `DISCOGS_USERNAME` / `DISCOGS_TOKEN` in `.env`. See [Configuration reference](../reference/configuration.md) for every variable and default.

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

Pull the pre-built images and start Sentinel Core, the Discord bot, Pathfinder 2e, and the Music module (using `--profile music`):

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
/sen :help
```

**Expected output:**

The bot creates a public thread and lists all command categories, including `:pf` and `:music`.

Inside that thread (or a new `/sen` message), test **Pathfinder 2e** (`v1.1.3` — rules, NPC attribution, and Foundry search):

```text
:pf rule list
:pf foundry search goblin
```

**Expected output:**

- `:pf rule list` lists loaded rules corpora or confirms rules lookup is ready.
- `:pf foundry search goblin` searches imported Foundry chat logs (or reports no matching logs yet if you have not imported any).

Next, test the **Music Module** (`v0.3.0` — practice, lesson, idea, history, routine, discovery):

```text
:music status
:music practice guitar | 25 | focus=scales
:music streak
```

**Expected output:**

- `:music status` reports the music module is healthy.
- `:music practice ...` logs a 25-minute guitar practice session to `music/` in your Obsidian vault and confirms the entry.
- `:music streak` returns your current and longest practice streak.

---

## Optional — Tier-2 macOS iMessage bridge

The Apple Messages bridge cannot run in Docker because it reads the local macOS `chat.db` database and sends replies through Messages.app. When running from a source checkout on macOS, you can start it natively with `./interfaces/imessage/launch.sh` (see `interfaces/imessage/README.md`).

---

## Next steps

- [Have your first conversation with Sentinel](first-conversation.md) — run `:onboard` and inspect saved sessions in `ops/sessions/`
- [Set up Sentinel Connector for the first time](foundry-first-setup.md) — connect Foundry VTT to the Pathfinder 2e module
- [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md) — tune `ActiveModel` and fallback providers
- [Feature reference](../reference/features.md) — full inventory of shipped capabilities
