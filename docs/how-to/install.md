# How to install, update, and run Sentinel

**Type:** How-to guide (Diátaxis)

Use this guide to deploy, update, verify, or stop Sentinel of Mnemosyne using either pre-built GHCR images (`docs/deploy/docker-compose.ghcr.yml`) or a source checkout (`docker-compose.yml` + `./sentinel.sh`).

- New to Sentinel and want a guided walkthrough with expected outputs? See [Full Installation Walkthrough](../tutorial/full-install-walkthrough.md).
- Looking for environment variable definitions or endpoint contracts? See [Configuration reference](../reference/configuration.md) and [API and contracts reference](../reference/api-and-contracts.md).
- Want background on release pinning or channel isolation? See [About the release strategy](../explanation/release-strategy.md) and [About channel personalities and isolation](../explanation/channel-personalities-and-isolation.md).

---

## Prerequisites

- Docker Desktop (macOS) or Docker Engine with Docker Compose v2.20+ (Linux)
- An OpenAI-compatible AI backend: LM Studio (`:1234`), Ollama (`:11434`), `mlx-serve` (`:11234`), `llama.cpp` (`:8080`), or Claude API
- Obsidian with the Local REST API community plugin enabled in HTTP mode on port `27123` (if running headless on Linux, see [How to run Obsidian in Docker](run-obsidian-in-docker.md))
- A Discord bot token (`Message Content Intent` is optional; zero-intent `/sen`, `/vault`, `/music`, `/pf`, `/channel`, and message context menu Interactions work without it)

---

## Option A — Pre-built GHCR deployment

### 1. Fetch deployment files

Create the deployment directories, including `data/` for persistent `sentinel-core` state (`channel_bindings.json`):

```bash
mkdir -p sentinel-deploy/secrets sentinel-deploy/vault sentinel-deploy/data
cd sentinel-deploy
```

- **If you want a pinned release (recommended):**

  ```bash
  curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/docker-compose.ghcr.yml
  curl -fsSLo .env https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/env.sample
  ```

- **If you want rolling `main` instead:** download `docs/deploy/docker-compose.ghcr.yml` and `docs/deploy/.env.sample` from `raw.githubusercontent.com`.

### 2. Configure `.env` and `secrets/`

Edit `.env` to set `OBSIDIAN_VAULT_PATH`, `DISCORD_ALLOWED_CHANNELS`, `SENTINEL_ADMIN_USER_IDS` (gates `/channel bind` and owner-only `second_brain` access), `SENTINEL_DATA_PATH` (default `./data`), and your AI endpoints (`AI_BASE_URL`, or leave unset for auto-probing; optionally `EMBEDDING_BASE_URL` and `JUDGE_BASE_URL`). See [How to configure AI providers and models](configure-ai-providers-and-models.md) and [Configuration reference](../reference/configuration.md).

Create the 9 secret files declared in `docker-compose.ghcr.yml`:

```bash
echo -n "<obsidian_api_key>" > secrets/obsidian_api_key
echo -n "$(openssl rand -hex 32)" > secrets/sentinel_api_key
echo -n "<discord_bot_token>" > secrets/discord_bot_token

touch secrets/lmstudio_api_key \
      secrets/anthropic_api_key \
      secrets/alpaca_paper_api_key secrets/alpaca_paper_secret_key \
      secrets/alpaca_live_api_key secrets/alpaca_live_secret_key
```

If you use optional provider or integration credentials (`MLX_SERVE_API_KEY`, `LLAMACPP_API_KEY`, `EMBEDDING_API_KEY`, `LISTENBRAINZ_TOKEN`, `DISCOGS_TOKEN`), set them in `.env` or mount them under `/run/secrets/<name>` by extending `secrets:` in compose.

### 3. Seed `sentinel/persona.md`

Create `sentinel/persona.md` in your Obsidian vault before starting `sentinel-core`. If Obsidian is reachable and this file is missing, `sentinel-core` fails startup intentionally.

### 4. Start or stop

- **Start Core, Discord, and Pathfinder 2e:**

  ```bash
  docker compose -f docker-compose.ghcr.yml pull
  docker compose -f docker-compose.ghcr.yml up -d
  ```

- **If you also want the Music module:**

  ```bash
  docker compose -f docker-compose.ghcr.yml --profile music pull
  docker compose -f docker-compose.ghcr.yml --profile music up -d
  ```

- **If you run headless on Linux with containerized Obsidian and CPU embeddings:**

  ```bash
  docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music pull
  docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music up -d
  ```

- **Stop all active services** (pass the same `--profile` flags you started with):

  ```bash
  docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music down
  ```

### 5. Update a pinned `sentinel-v*` release

Running `docker compose -f docker-compose.ghcr.yml pull && up -d` alone does **not** upgrade a pinned release because `docker-compose.ghcr.yml` pins explicit image tags (for example, `:sentinel-v0.58.2` to `:sentinel-v0.59.0`).

1. Back up your current compose file and fetch the latest release files:

   ```bash
   cp docker-compose.ghcr.yml docker-compose.ghcr.yml.bak
   curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/docker-compose.ghcr.yml
   curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/env.sample
   ```

2. Diff for any local compose edits and re-apply them if needed:

   ```bash
   diff -u docker-compose.ghcr.yml.bak docker-compose.ghcr.yml
   ```

3. Check `env.sample` for newly added variables (such as `SENTINEL_DATA_PATH` or `SENTINEL_ADMIN_USER_IDS`) and merge them into `.env`.

4. Pull and recreate containers with **all** active `--profile` flags:

   ```bash
   docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music pull
   docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music up -d
   ```

   *(Omit profiles you do not run. If you track rolling `main` `:latest` tags instead of pinned releases, step 4 alone pulls the newest images.)*

---

## Option B — Source checkout via `./sentinel.sh`

### 1. Clone and prepare environment

```bash
git clone https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne.git
cd sentinel-of-mnemosyne
cp .env.example .env
mkdir -p secrets sentinel-core/data
```

Configure `.env`, create the 9 secret files under `secrets/` (same list as Option A), and ensure `sentinel/persona.md` exists in your Obsidian vault.

### 2. Start, update, or stop

`sentinel-core`, `interfaces/discord/compose.yml` (`discord`), and `security/pentest-agent/compose.yml` (`pentest-agent`, `ofelia`) start by default:

```bash
# Default stack: sentinel-core, discord, pentest-agent, ofelia
./sentinel.sh up -d

# Add Pathfinder 2e module (profile: pf2e)
./sentinel.sh --pf2e up -d

# Add both Pathfinder 2e and Music modules (profiles: pf2e, music)
./sentinel.sh --pf2e --music up -d
```

Update from `main` and rebuild:

```bash
git pull
./sentinel.sh --pf2e --music up -d --build
```

Stop all services (including all profiled services):

```bash
./sentinel.sh down
```

> [!NOTE]
> `./sentinel.sh --imessage` exits with `"iMessage runs natively on Mac, not in Docker."` Run `interfaces/imessage/launch.sh` directly on macOS if you use the iMessage bridge.

---

## Verify the stack

Run health, module, persona, channel-resolution, and message smoke checks:

```bash
SENTINEL_KEY=$(cat secrets/sentinel_api_key)

curl -s http://localhost:8000/health
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/modules
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/personas
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  "http://localhost:8000/channels/resolve?source=smoke&channel_id=smoke&workspace_id=guild1"
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"smoke","content":"Reply with exactly: ok","source":"smoke","channel_id":"smoke","workspace_id":"guild1"}' \
  http://localhost:8000/message
```

Pass `"channel_id":"smoke"` and `"workspace_id":"guild1"` in the `POST /message` smoke test so it routes to `domain_id="general"` instead of running as a DM and writing into the owner's private `second_brain` `inbox/` or `ops/sessions/`.

If `DISCORD_DEV_GUILD_ID` is set, confirm `discord-bot` logs `Instant dev-guild sync complete (8 commands -> guild ...)` (5 slash roots `/sen`, `/vault`, `/music`, `/pf`, `/channel` plus 3 Message Context Menus).

---

## Troubleshooting

Use **Compose service names** (not container names) with `docker compose logs`:

| Deployment | `sentinel-core` | Discord service | Pathfinder service | Music service |
|---|---|---|---|---|
| GHCR (`docker-compose.ghcr.yml`) | `sentinel-core` | `discord-bot` | `pf2e-module` | `music-module` |
| Source (`docker-compose.yml`) | `sentinel-core` | `discord` | `pf2e-module` | `music-module` |

```bash
# GHCR deployment
docker compose -f docker-compose.ghcr.yml logs -f sentinel-core
docker compose -f docker-compose.ghcr.yml logs -f discord-bot
docker compose -f docker-compose.ghcr.yml logs -f pf2e-module
docker compose -f docker-compose.ghcr.yml --profile music logs -f music-module

# Source checkout
./sentinel.sh logs -f sentinel-core
./sentinel.sh logs -f discord
./sentinel.sh --pf2e logs -f pf2e-module
./sentinel.sh --music logs -f music-module
```

Common issues:

| Symptom | Action |
|---|---|
| `401 Unauthorized` | Ensure `X-Sentinel-Key` matches `secrets/sentinel_api_key`. |
| Core startup fails with missing persona | Create `sentinel/persona.md` in your Obsidian vault. |
| `/status` returns `degraded` | Check Obsidian Local REST API URL (`http://host.docker.internal:27123` or `http://obsidian:27125`), API key, and plugin state. |
| Channel bindings lost after container recreation | Mount `/app/data` (`${SENTINEL_DATA_PATH:-./data}:/app/data:rw` in `docker-compose.ghcr.yml` or `./data:/app/data:rw` in `sentinel-core/compose.yml`) so `CHANNEL_BINDINGS_PATH=data/channel_bindings.json` persists on the host. |
| `pf2e-module` logs `503` on `/embeddings` at startup | Non-fatal if `sentinel-embeddings` is still warming up; wait for `sentinel-embeddings` healthcheck to pass and confirm `Application startup complete` in `pf2e-module` logs. |
| `obsidian-api-proxy` fails or is unreachable after recreating `obsidian` | Recreate `obsidian-api-proxy` because it shares `obsidian`'s network namespace (`network_mode: "service:obsidian"`): `docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy up -d --force-recreate obsidian-api-proxy`. |
| Pathfinder missing from `/modules` | Check `pf2e-module` logs and ensure `RULES_EMBEDDING_MODEL` is loaded. |
| Music missing from `/modules` | Start with `--profile music` (GHCR) or `--music` (source) and check `music-module` logs. |
| Discord bot is silent | Verify `secrets/discord_bot_token`, `DISCORD_ALLOWED_CHANNELS`, `DISCORD_MESSAGE_CONTENT=auto`, `DISCORD_DEV_GUILD_ID`, and `discord`/`discord-bot` logs. |
| Foundry import cannot read archive files | Point `OBSIDIAN_VAULT_PATH` to your host vault directory mounted at `/vault`. |

Further guides:

- [How to configure channel personalities and isolate your 2nd brain](configure-channel-personalities.md)
- [How to run the second-brain pipeline](run-the-second-brain-pipeline.md)
- [How to import a Foundry / Forge world export into Sentinel](import-foundry-world-export.md)
- [How to use Music integrations and tools](use-music-integrations-and-tools.md)
- [How to troubleshoot the Discord interface](troubleshoot-discord.md)
- [How to troubleshoot the Foundry module](troubleshoot-foundry.md)
- [How to configure Tailscale HTTPS for Forge-hosted games](foundry-forge-tailscale.md)
- [Configuration reference](../reference/configuration.md)
