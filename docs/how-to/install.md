# How to install and run Sentinel

**Type:** How-to guide (Diataxis)

Use this guide to deploy, update, or tear down Sentinel of Mnemosyne using either pre-built GHCR images (`docs/deploy/docker-compose.ghcr.yml`) or a source checkout (`docker-compose.yml` + `./sentinel.sh`).

For a step-by-step learning walkthrough with expected outputs, see [Full Installation Walkthrough](../tutorial/full-install-walkthrough.md).

---

## Prerequisites

- Docker Desktop (macOS) or Docker Engine with Docker Compose v2.20+ (Linux)
- An OpenAI-compatible AI backend: LM Studio (`:1234`), Ollama (`:11434`), `mlx-serve` (`:11234`), `llama.cpp` (`:8080`), or Claude API
- Obsidian with the Local REST API community plugin enabled in HTTP mode on port `27123` (for headless Linux/server deployments, see [How to run Obsidian in Docker](run-obsidian-in-docker.md))
- A Discord bot token (`Message Content Intent` is optional — zero-intent `/sen`, `/vault`, `/music`, `/pf` Interactions work without it)

---

## Option A — Pre-built GHCR deployment

### 1. Fetch deployment files

```bash
mkdir -p sentinel-deploy/secrets sentinel-deploy/vault
cd sentinel-deploy

# Pinned unified release bundle (recommended):
curl -fsSLO https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/docker-compose.ghcr.yml
curl -fsSLo .env https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/releases/latest/download/.env.sample
```

*(To track rolling `main` instead, download `docs/deploy/docker-compose.ghcr.yml` and `docs/deploy/.env.sample` from `raw.githubusercontent.com`.)*

### 2. Configure `.env` and `secrets/`

Edit `.env` to set `OBSIDIAN_VAULT_PATH`, `DISCORD_ALLOWED_CHANNELS`, `SENTINEL_ADMIN_USER_IDS`, and your AI endpoints (`AI_BASE_URL` or leave unset for zero-config auto-probing; optionally `EMBEDDING_BASE_URL` and `JUDGE_BASE_URL`). See [How to configure AI providers and models](configure-ai-providers-and-models.md) and [Configuration reference](../reference/configuration.md).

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

Optional provider/integration credentials (`MLX_SERVE_API_KEY`, `LLAMACPP_API_KEY`, `EMBEDDING_API_KEY`, `LISTENBRAINZ_TOKEN`, `DISCOGS_TOKEN`) can be set in `.env` (or mounted as `/run/secrets/<name>` if you extend `secrets:` in compose).

### 3. Seed `sentinel/persona.md`

Create `sentinel/persona.md` in your Obsidian vault before starting `sentinel-core`. If Obsidian is reachable and this file is missing, `sentinel-core` fails startup intentionally.

### 4. Start, update, or stop

Start Core, Discord, and Pathfinder 2e:

```bash
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml up -d
```

Include optional profiles as needed (`--profile music`, `--profile obsidian --profile obsidian-proxy`, `--profile embeddings`):

```bash
docker compose -f docker-compose.ghcr.yml --profile music pull
docker compose -f docker-compose.ghcr.yml --profile music up -d
```

For headless Linux servers running Obsidian in Docker with the CPU embeddings sidecar:

```bash
docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music pull
docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy --profile embeddings --profile music up -d
```

Update to latest images:

```bash
docker compose -f docker-compose.ghcr.yml --profile music pull
docker compose -f docker-compose.ghcr.yml --profile music up -d
```

Stop all services:

```bash
docker compose -f docker-compose.ghcr.yml --profile music down
```

---

## Option B — Source checkout via `./sentinel.sh`

### 1. Clone and prepare environment

```bash
git clone https://github.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne.git
cd sentinel-of-mnemosyne
cp .env.example .env
mkdir -p secrets
```

Configure `.env`, create the 9 secret files under `secrets/` (same list as Option A), and ensure `sentinel/persona.md` exists in your Obsidian vault.

### 2. Start, update, or stop

In `docker-compose.yml`, `sentinel-core`, `interfaces/discord/compose.yml` (`discord`), and `security/pentest-agent/compose.yml` (`pentest-agent`, `ofelia`) have no `profiles:` key, so they start by default:

```bash
# Default stack: sentinel-core, discord, pentest-agent, ofelia
./sentinel.sh up -d

# Add Pathfinder 2e module (profile: pf2e)
./sentinel.sh --pf2e up -d

# Add both Pathfinder 2e and Music modules (profiles: pf2e, music)
./sentinel.sh --pf2e --music up -d
```

Rebuild and update from `main`:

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

```bash
SENTINEL_KEY=$(cat secrets/sentinel_api_key)

curl -s http://localhost:8000/health
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/modules
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"smoke","content":"Reply with exactly: ok","source":"smoke"}' \
  http://localhost:8000/message
```

---

## Troubleshooting

Use **Compose service names** (not container names) with `docker compose logs`:

| Deployment | `sentinel-core` | Discord service | Pathfinder service | Music service |
|---|---|---|---|---|
| GHCR (`docker-compose.ghcr.yml`) | `sentinel-core` | `discord-bot` | `pf2e-module` | `music-module` |
| Source (`docker-compose.yml`) | `sentinel-core` | `discord` | `pf2e-module` | `music-module` |

Examples:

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

| Symptom | Check |
|---|---|
| `401 Unauthorized` | `X-Sentinel-Key` must match `secrets/sentinel_api_key` |
| Core startup fails with missing persona | Create `sentinel/persona.md` in your Obsidian vault |
| `/status` returns `degraded` | Obsidian Local REST API URL (`http://host.docker.internal:27123`), key, and plugin state |
| Pathfinder missing from `/modules` | `pf2e-module` logs; ensure `RULES_EMBEDDING_MODEL` is loaded |
| Music missing from `/modules` | Start with `--profile music` (GHCR) or `--music` (source) and check `music-module` logs |
| Discord bot is silent | `secrets/discord_bot_token`, `DISCORD_ALLOWED_CHANNELS`, `DISCORD_MESSAGE_CONTENT=auto`, `DISCORD_DEV_GUILD_ID`, and `discord`/`discord-bot` logs |
| Foundry import cannot read archive files | `OBSIDIAN_VAULT_PATH` must point to your host vault directory mounted at `/vault` |

Further guides:

- [How to troubleshoot the Discord interface](troubleshoot-discord.md)
- [How to troubleshoot the Foundry module](troubleshoot-foundry.md)
- [How to configure Tailscale HTTPS for Forge-hosted games](foundry-forge-tailscale.md)
- [Configuration reference](../reference/configuration.md)
