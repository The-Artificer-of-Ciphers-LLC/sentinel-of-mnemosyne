# Configuration reference

**Type:** Reference (Diataxis)
**Version audit:** Sentinel Core `v0.56.1`, Discord interface `v0.5.0`, Pathfinder module `v1.2.0`, Music module `v0.4.0`, Shared `v0.1.0`

Non-secret runtime settings are loaded from `.env` via `pydantic-settings` (and `os.environ` in the Discord interface). Secret values are read from Docker secret files under `/run/secrets/<name>` (mapped from `./secrets/<name>` in `docker-compose.yml`), falling back to environment variables for local development.

For setup steps, see [How to install and run Sentinel](../how-to/install.md) and [How to configure AI providers and models](../how-to/configure-ai-providers-and-models.md).

---

## Secret files (`secrets/`)

| File | Required | Consumed by | Purpose |
|---|---|---|---|
| `secrets/sentinel_api_key` | yes | Core, Discord, Pathfinder, Music | Shared key for `X-Sentinel-Key` authentication |
| `secrets/obsidian_api_key` | yes (if Obsidian auth enabled) | Core, Discord | Obsidian Local REST API bearer token |
| `secrets/discord_bot_token` | yes (for Discord) | Discord | Discord bot login token |
| `secrets/lmstudio_api_key` | no | Core | Optional LM Studio auth token |
| `secrets/mlx_serve_api_key` | no | Core | Optional `mlx-serve` bearer token |
| `secrets/llamacpp_api_key` | no | Core | Optional `llama.cpp` (`llama-server`) bearer token |
| `secrets/anthropic_api_key` | no | Core | Anthropic API key (required when `AI_PROVIDER=claude` or `AI_FALLBACK_PROVIDER=claude`) |
| `secrets/alpaca_paper_api_key` | no | Core (future Trader) | Alpaca paper trading API key |
| `secrets/alpaca_paper_secret_key` | no | Core (future Trader) | Alpaca paper trading secret key |
| `secrets/alpaca_live_api_key` | no | Core (future Trader) | Alpaca live trading API key |
| `secrets/alpaca_live_secret_key` | no | Core (future Trader) | Alpaca live trading secret key |

---

## Sentinel Core environment variables

Defined in `sentinel-core/app/config.py` (`Settings`).

### AI provider and model selection

| Variable | Default | Notes |
|---|---|---|
| `AI_PROVIDER` | `lmstudio` | Allowed: `lmstudio`, `claude`, `ollama`, `llamacpp`, `mlx-serve`. Invalid values fail startup |
| `AI_FALLBACK_PROVIDER` | `none` | Allowed: `lmstudio`, `claude`, `ollama`, `llamacpp`, `mlx-serve`, `none` |
| `LMSTUDIO_BASE_URL` | `http://host.docker.internal:1234/v1` | OpenAI-compatible LM Studio base URL |
| `MODEL_NAME` | `google/gemma-4-31b` | Default chat model id (no `openai/` prefix) |
| `CLAUDE_MODEL` | `claude-haiku-4-5` | Anthropic model id when using Claude |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `OLLAMA_MODEL` | `qwen2.5:14b` | Ollama model id |
| `LLAMACPP_BASE_URL` | `http://host.docker.internal:8080/v1` | llama.cpp (`llama-server`) OpenAI-compatible base URL |
| `LLAMACPP_MODEL` | `local-model` | llama.cpp fallback model id |
| `LLAMACPP_API_KEY` | `""` | Optional bearer token for `llama-server` (or `secrets/llamacpp_api_key`) |
| `MLX_SERVE_BASE_URL` | `http://host.docker.internal:11234/v1` | `mlx-serve` OpenAI-compatible base URL |
| `MLX_SERVE_MODEL` | `local-model` | `mlx-serve` fallback model id |
| `MLX_SERVE_API_KEY` | `""` | Optional bearer token for `mlx-serve` (or `secrets/mlx_serve_api_key`) |
| `MODEL_AUTO_DISCOVER` | `true` | Enable runtime model discovery |
| `MODEL_PREFERRED` | unset | Preferred model id override |
| `MODEL_TASK_CHAT` | unset | Task-specific override for `chat` |
| `MODEL_TASK_STRUCTURED` | unset | Task-specific override for `structured` |
| `MODEL_TASK_FAST` | unset | Task-specific override for `fast` |
| `MODEL_CONTEXT_CAP` | unset | Upper bound on resolved context window (ADR-0007) |
| `MODEL_TTL_SECONDS` | `60.0` | `ActiveModel` cache TTL in seconds |

### Embeddings

Embeddings are configured independently of `AI_PROVIDER`.

| Variable | Default | Notes |
|---|---|---|
| `EMBEDDING_BASE_URL` | `http://host.docker.internal:1234/v1` | OpenAI-compatible embeddings endpoint |
| `EMBEDDING_MODEL` | `text-embedding-nomic-embed-text-v1.5` | Bare embedding model id |
| `EMBEDDING_API_KEY` | `""` | Optional bearer token for embeddings backend |

### Obsidian, recall, and vault safety

| Variable | Default | Notes |
|---|---|---|
| `OBSIDIAN_API_URL` | `http://host.docker.internal:27123` | Obsidian Local REST API URL (HTTP mode on port `27123`) |
| `OBSIDIAN_API_KEY` | `""` | Fallback if `secrets/obsidian_api_key` is absent |
| `RETENTION_HOT_LIMIT` | `3` | Max recent sessions in hot recall window |
| `RETENTION_HOT_WINDOW_DAYS` | `2` | Day window for hot session recall |
| `MUSIC_AMBIENT_RECALL_ENABLED` | `false` | Opt-in gate for ambient `music/` note recall (`true` includes `music/` in warm Recall) |
| `SWEEP_SKIP_PREFIXES` | `["_trash/", "pf2e/", "mnemosyne/", "core/", "self/", "templates/", "archive/", "security/", "ops/sessions/", "ops/sweeps/", ".obsidian/", "music/"]` | JSON list; **replaces** Core's entire default tuple when set |
| `PROTECTED_NAMESPACES` | `["sentinel/", "self/", "security/", "templates/", "music/"]` | JSON list; **replaces** Core's entire default tuple when set |

> [!WARNING]
> Setting `SWEEP_SKIP_PREFIXES` or `PROTECTED_NAMESPACES` in `.env` **replaces** the entire default tuple rather than appending to it. When running the Music module, regenerate both lines with `cd modules/music && .venv/bin/python scripts/gen_sweep_protection_env.py` so `music/` is included without dropping Core defaults.

### Security, CORS, and logging

| Variable | Default | Notes |
|---|---|---|
| `SENTINEL_API_KEY` | *(required)* | Fallback if `secrets/sentinel_api_key` is absent; startup fails fast if missing |
| `SENTINEL_ADMIN_USER_IDS` | `""` | Comma-separated admin user IDs for gated routes (`/vault/sweep/start`, `/vault/pipeline/start`, `/vault/migrate/start`, `/self/profile`), or `*` |
| `CORS_ALLOW_ORIGINS` | `http://localhost:30000` | Comma-separated explicit browser origins |
| `CORS_ALLOW_ORIGIN_REGEX` | `https://.*\.forge-vtt\.com` | Regex for variable browser origins (empty string disables) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` |

---

## Discord interface environment variables

Defined in `interfaces/discord/bot.py`.

| Variable | Default | Notes |
|---|---|---|
| `DISCORD_BOT_TOKEN` | *(required)* | Fallback if `secrets/discord_bot_token` is absent |
| `SENTINEL_API_KEY` | *(required)* | Fallback if `secrets/sentinel_api_key` is absent |
| `SENTINEL_CORE_URL` | `http://sentinel-core:8000` | Sentinel Core base URL |
| `DISCORD_ALLOWED_CHANNELS` | `""` | Comma-separated channel IDs (empty allows all channels) |
| `DISCORD_NOTIFY_CHANNEL_ID` | unset | Dedicated channel ID for Foundry roll notifications |
| `SENTINEL_ADMIN_USER_IDS` | `""` | Comma-separated Discord user IDs for admin commands (`/vault ops`, `/pf admin`, `:vault-sweep`, `:migrate`, `:pf ingest`, `:pf foundry import-messages`), or `*` |
| `DISCORD_BOT_INTERNAL_PORT` | `8001` | Internal HTTP listener port for Foundry notifications |
| `DISCORD_MESSAGE_CONTENT` | `auto` | `auto` (try `MESSAGE_CONTENT`, fall back to `False` on Gateway `4014`), `enabled`, or `disabled` |
| `DISCORD_DEV_GUILD_ID` | unset | Optional guild ID for instant slash-command sync (bypasses 1h global propagation) |
| `DISCORD_ACTION_SECRET` | unset | Optional HMAC key override for `ActionToken` buttons (defaults to `SENTINEL_API_KEY`) |
| `OBSIDIAN_API_URL` | `http://host.docker.internal:27123` | Used for onboarding draft persistence |
| `OBSIDIAN_API_KEY` | `""` | Fallback if `secrets/obsidian_api_key` is absent |

---

## Pathfinder module environment variables

Defined in `modules/pathfinder/app/config.py` and `modules/pathfinder/compose.yml`.

| Variable | Default | Notes |
|---|---|---|
| `SENTINEL_CORE_URL` | `http://sentinel-core:8000` | Sentinel Core URL for registration and `/provider/complete` |
| `SENTINEL_API_KEY` | *(required)* | Fallback if `secrets/sentinel_api_key` is absent |
| `OBSIDIAN_BASE_URL` | `http://host.docker.internal:27123` | Obsidian Local REST API URL |
| `OBSIDIAN_API_KEY` | `""` | Obsidian REST API bearer token |
| `OBSIDIAN_VAULT_PATH` | `./vault` (GHCR compose fallback) | Host vault path mounted read-write at `/vault` inside `pf2e-module`; set explicitly in `.env` |
| `LITELLM_API_BASE` | `http://host.docker.internal:1234/v1` | Embeddings endpoint for rules index (`embed_texts`) |
| `RULES_EMBEDDING_MODEL` | `text-embedding-nomic-embed-text-v1.5` | Bare embedding model id for PF2e rules corpus |
| `SESSION_AUTO_RECAP` | `false` | Auto-generate recap on `:pf session end` |
| `SESSION_TZ` | `America/New_York` | IANA timezone for session note timestamps |
| `DISCORD_BOT_INTERNAL_URL` | `http://discord-bot:8001` | Discord bot internal notification endpoint |

---

## Music module environment variables

Defined in `modules/music/app/config.py` and `modules/music/app/integrations/`.

| Variable | Default | Notes |
|---|---|---|
| `SENTINEL_CORE_URL` | `http://sentinel-core:8000` | Sentinel Core URL for registration and heartbeat |
| `SENTINEL_API_KEY` | *(required)* | Fallback if `secrets/sentinel_api_key` is absent |
| `OBSIDIAN_BASE_URL` | `http://host.docker.internal:27123` | Obsidian Local REST API URL |
| `OBSIDIAN_API_KEY` | `""` | Obsidian REST API bearer token |
| `LISTENBRAINZ_USER` | `""` | Optional ListenBrainz username for discovery (`:music` / `/discovery/listenbrainz`) |
| `LISTENBRAINZ_TOKEN` | `""` | Optional ListenBrainz user token (or `/run/secrets/listenbrainz_token` / `LISTENBRAINZ_TOKEN_FILE`) |
| `DISCOGS_USERNAME` | `""` | Optional Discogs username for wantlist discovery (`/discovery/discogs`) |
| `DISCOGS_TOKEN` | `""` | Optional Discogs personal access token (or `/run/secrets/discogs_token` / `DISCOGS_TOKEN_FILE`) |

---

## Containerized Obsidian environment variables (`--profile obsidian`)

Optional variables used by `services/obsidian/compose.yml` and `docs/deploy/docker-compose.ghcr.yml` when running the opt-in `obsidian` and `obsidian-proxy` profiles. See [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md).

| Variable | Default | Notes |
|---|---|---|
| `OBSIDIAN_CONFIG_PATH` | `./obsidian-config` (`../../obsidian-config` in `services/obsidian/compose.yml`) | Host path mounted at `/config` for Obsidian app/KasmVNC state |
| `OBSIDIAN_PUID` | `1000` | User ID (`PUID`) inside the `lscr.io/linuxserver/obsidian` container |
| `OBSIDIAN_PGID` | `1000` | Group ID (`PGID`) inside the `lscr.io/linuxserver/obsidian` container |
| `OBSIDIAN_UI_USER` | `""` | Optional KasmVNC web UI basic auth username (`CUSTOM_USER`) |
| `OBSIDIAN_UI_PASSWORD` | `""` | Optional KasmVNC web UI basic auth password (`PASSWORD`) |
| `OBSIDIAN_UI_HTTP_PORT` | `3000` | Host port mapped to container HTTP UI port `3000` |
| `OBSIDIAN_UI_HTTPS_PORT` | `3001` | Host port mapped to container HTTPS UI port `3001` |
