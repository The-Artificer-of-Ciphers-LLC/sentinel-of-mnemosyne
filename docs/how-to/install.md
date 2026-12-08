# How to install and run Sentinel

This guide installs the full Sentinel stack with Docker Compose: Sentinel Core, the Discord interface, and the Pathfinder 2e module. It uses the checked-in deployment files under `docs/deploy/` for a pre-built image install, and notes the source-tree equivalent where it differs.

---

## Prerequisites

Install or prepare:

- Docker Desktop on macOS, or Docker Engine with Docker Compose v2.20+ on Linux.
- LM Studio with a chat model loaded and the local OpenAI-compatible server running.
- An embedding model loaded in LM Studio if you use vault sweep, semantic recall, or Pathfinder rules lookup. The default is `text-embedding-nomic-embed-text-v1.5`.
- Obsidian with the Local REST API community plugin enabled.
- A Discord bot token if you want the Discord interface.

---

## Create a deploy directory

```bash
mkdir -p sentinel-deploy/secrets
cd sentinel-deploy

curl -fsSLO https://raw.githubusercontent.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/main/docs/deploy/docker-compose.ghcr.yml
curl -fsSLo .env https://raw.githubusercontent.com/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/main/docs/deploy/.env.sample
```

For a source checkout instead, run commands from the repository root and copy the root template:

```bash
cp .env.example .env
```

---

## Configure `.env`

Edit `.env` for your machine. Set `OBSIDIAN_VAULT_PATH`, `DISCORD_ALLOWED_CHANNELS`, `SENTINEL_ADMIN_USER_IDS`, and your AI model settings (`LMSTUDIO_BASE_URL`, `MODEL_NAME`). For the full list of variables and defaults, see [Configuration reference](../reference/configuration.md).

---

## Create secret files

Secret files live under `secrets/`. Each file contains only the raw value.

```bash
echo -n "<obsidian_api_key>" > secrets/obsidian_api_key
echo -n "$(openssl rand -hex 32)" > secrets/sentinel_api_key
echo -n "<discord_bot_token>" > secrets/discord_bot_token
```

Create placeholders for optional secrets referenced by the compose file:

```bash
touch secrets/lmstudio_api_key
touch secrets/anthropic_api_key
touch secrets/alpaca_paper_api_key secrets/alpaca_paper_secret_key
touch secrets/alpaca_live_api_key secrets/alpaca_live_secret_key
```

When using Claude as the primary or fallback provider, put the Anthropic API key in `secrets/anthropic_api_key` and set `AI_PROVIDER=claude` or `AI_FALLBACK_PROVIDER=claude` in `.env`.

---

## Create the Sentinel persona

Create `sentinel/persona.md` in your Obsidian vault before first start.

If Obsidian is reachable and this file is missing, `sentinel-core` fails startup intentionally. A reachable vault without a persona file is treated as an incomplete operator setup.

Minimal seed:

```markdown
You are the Sentinel — the user's second brain.

Respond conversationally. Preserve useful context in the vault through the
system's normal filing pipeline. Do not expose implementation details unless
the user asks for them.
```

---

## Start the stack

For the pre-built image deployment:

```bash
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml up -d
```

For a source checkout:

```bash
./sentinel.sh --discord --pf2e up -d
```

Core-only source start:

```bash
./sentinel.sh up -d
```

Stop all source-checkout services, including profiled services:

```bash
./sentinel.sh down
```

---

## Validate the installation

Check container state:

```bash
docker compose -f docker-compose.ghcr.yml ps
```

For a source checkout, omit `-f docker-compose.ghcr.yml`.

Check Sentinel Core:

```bash
SENTINEL_KEY=$(cat secrets/sentinel_api_key)

curl -s http://localhost:8000/health
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/modules
```

Send a smoke-test message:

```bash
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"smoke","content":"Reply with exactly: ok","source":"smoke"}' \
  http://localhost:8000/message
```

Expected results:

- `/health` returns HTTP 200.
- `/status` returns `status: ok` when Obsidian is reachable, or `degraded` when the core is up but Obsidian is unreachable.
- `/modules` includes a `pathfinder` registration when the Pathfinder module is running.
- `/message` returns a response envelope with `content`.

In Discord:

```text
/sen :help
/sen :pf rule list
/sen :pf player style list
```

---

## Update

Pre-built deployment:

```bash
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml up -d
```

Source checkout:

```bash
git pull
./sentinel.sh --discord --pf2e up -d --build
```

---

## Troubleshooting quick checks

Use these first:

```bash
docker compose -f docker-compose.ghcr.yml logs -f sentinel-core
docker compose -f docker-compose.ghcr.yml logs -f sentinel-discord
docker compose -f docker-compose.ghcr.yml logs -f sentinel-pf2e
```

Common causes:

| Symptom | Check |
|---|---|
| `401 Unauthorized` | `X-Sentinel-Key` must match `secrets/sentinel_api_key` |
| Core startup fails with missing persona | Create `sentinel/persona.md` in the vault |
| `/status` is degraded | Obsidian Local REST API URL, key, and plugin state |
| Pathfinder does not appear in `/modules` | `pf2e-module` logs; rules embedding model must be loaded during startup |
| Discord bot is silent | Bot token, channel allowlist, bot intents, and `discord`/`discord-bot` logs |
| Foundry import cannot read archive files | `OBSIDIAN_VAULT_PATH` must point at the host vault path mounted into the Pathfinder container |

Further guides:

- [How to troubleshoot the Discord interface](troubleshoot-discord.md)
- [How to troubleshoot the Foundry module](troubleshoot-foundry.md)
- [How to configure Tailscale HTTPS for Forge-hosted games](foundry-forge-tailscale.md)
- [Feature reference](../reference/features.md) — shipped capabilities and component versions
