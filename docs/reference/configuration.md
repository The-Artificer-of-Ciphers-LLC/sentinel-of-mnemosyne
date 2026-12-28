# Configuration reference

**Type:** Reference (Diataxis)
**Version audit:** Sentinel Core `v0.58.1`, Discord interface `v0.8.0`, Pathfinder module `v1.4.0`, Music module `v0.7.0`, Shared `v0.2.2` (`sentinel-v0.59.4`)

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
| `secrets/ai_api_key` | no | Core | Optional bearer token for `AI_BASE_URL` |
| `secrets/ai_fallback_api_key` | no | Core | Optional bearer token for `AI_FALLBACK_BASE_URL` |
| `secrets/judge_api_key` | no | Core | Optional bearer token for `JUDGE_BASE_URL` |
| `secrets/listenbrainz_token` | no | Music | Optional ListenBrainz user token (`/run/secrets/listenbrainz_token`) |
| `secrets/discogs_token` | no | Music | Optional Discogs personal access token (`/run/secrets/discogs_token`) |
| `secrets/alpaca_paper_api_key` | no | Core (future Trader) | Alpaca paper trading API key |
| `secrets/alpaca_paper_secret_key` | no | Core (future Trader) | Alpaca paper trading secret key |
| `secrets/alpaca_live_api_key` | no | Core (future Trader) | Alpaca live trading API key |
| `secrets/alpaca_live_secret_key` | no | Core (future Trader) | Alpaca live trading secret key |

---

## Sentinel Core environment variables

Defined in `sentinel-core/app/config.py` (`Settings`).

### AI server and model selection (ADR-0009)

| Variable | Default | Notes |
|---|---|---|
| `AI_BASE_URL` | unset *(auto-probe)* | Single OpenAI-compatible `/v1` URL. When unset, Sentinel probes `:1234/v1`, `:11434/v1`, `:11234/v1`, `:8000/v1`, `:8080/v1` |
| `AI_API_KEY` | `""` | Optional bearer token (or `secrets/ai_api_key`) |
| `AI_MODEL` | unset *(auto-pick)* | Optional preferred chat model ID |
| `AI_FALLBACK_BASE_URL` | unset | Optional second OpenAI-compatible URL for fallback |
| `AI_FALLBACK_API_KEY` | `""` | Optional fallback bearer token (or `secrets/ai_fallback_api_key`) |
| `AI_FALLBACK_MODEL` | unset | Model ID for `AI_FALLBACK_BASE_URL` |
| `CLOUD_FALLBACK` | `true` | Enables automatic fallback when `ANTHROPIC_API_KEY` or `AI_FALLBACK_BASE_URL` is configured |
| `CLAUDE_MODEL` | `claude-haiku-4-5` | Anthropic model id when using Claude fallback |
| `MODEL_AUTO_DISCOVER` | `true` | Enable live `/v1/models` discovery |
| `MODEL_STRICT_DISAMBIGUITY` | `false` | When `true`, raises if >1 unpinned chat models exist instead of auto-assigning |
| `MODEL_PREFERRED` | unset | Legacy preferred model id override |
| `MODEL_TASK_CHAT` | unset | Task-specific override for `chat` |
| `MODEL_TASK_STRUCTURED` | unset | Task-specific override for `structured` |
| `MODEL_TASK_FAST` | unset | Task-specific override for `fast` |
| `MODEL_CONTEXT_CAP` | unset | Upper bound on resolved context window (ADR-0007 / ADR-0009) |
| `MODEL_TTL_SECONDS` | `60.0` | `ModelRuntime` discovery cache TTL in seconds |

*(Legacy vendor variables `AI_PROVIDER`, `AI_FALLBACK_PROVIDER`, `LMSTUDIO_*`, `OLLAMA_*`, `LLAMACPP_*`, `MLX_SERVE_*`, and `MODEL_NAME` remain supported for existing `.env` files with a deprecation warning.)*

### Embeddings

| Variable | Default | Notes |
|---|---|---|
| `EMBEDDING_BASE_URL` | `""` *(inherits `AI_BASE_URL`)* | Optional separate OpenAI-compatible embeddings URL (disables sidecar fallback when set) |
| `EMBEDDING_MODEL` | `""` *(auto-pick & lock)* | Optional explicit embedding model anchor |
| `EMBEDDING_API_KEY` | `""` | Optional bearer token for embeddings backend |
| `EMBEDDINGS_SIDECAR_URL` | `http://sentinel-embeddings:8081/v1` | Fallback OpenAI-compatible CPU sidecar URL used when primary has no embedding model; set `""` to disable |
| `EMBEDDINGS_SIDECAR_REPO` | `nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0` | Hugging Face GGUF repo pulled by `services/embeddings/compose.yml` (`--embeddings` profile) |
| `EMBEDDINGS_SIDECAR_MODEL` | `nomic-embed-text-v1.5` | Model alias exposed by `sentinel-embeddings` on `/v1/models` |

#### Embedding model family formatting (`EmbeddingSpec`)

Sentinel Core applies family-specific prefixes for `purpose="document"` and `purpose="query"` (`purpose="raw"` passes text unmodified):

| Family pattern | Document prefix | Query prefix |
|---|---|---|
| `nomic` | `search_document: ` | `search_query: ` |
| `bge` | *(none)* | `Represent this sentence for searching relevant passages: ` |
| `e5` | `passage: ` | `query: ` |
| `snowflake-arctic` | *(none)* | `Represent this sentence for searching relevant passages: ` |
| `qwen3` | *(none)* | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ` |
| `mxbai` | *(none)* | `Represent this sentence for searching relevant passages: ` |
| *(generic fallback)* | *(none)* | *(none)* |

### BYOC Judge

| Variable | Default | Notes |
|---|---|---|
| `JUDGE_BASE_URL` | unset *(auto-detect on `AI_BASE_URL`)* | Optional OpenAI-compatible `/v1` URL for a dedicated judge server (e.g., Granite Guardian 4.1 on `llama-server`). When unset, Core uses a `granite-guardian*` model if loaded on `AI_BASE_URL`, or degrades cleanly (`status="unavailable"`). |
| `JUDGE_API_KEY` | `""` | Optional bearer token for `JUDGE_BASE_URL` (fallback if `secrets/judge_api_key` is absent) |
| `JUDGE_MODEL` | unset *(auto-pick)* | Optional explicit judge model ID pin |
| `JUDGE_NEGATIVE_TTL_SECONDS` | `15.0` | Negative-cache cooldown in seconds when the judge endpoint is unreachable |
| `JUDGE_MAX_AUTO_ESCALATIONS` | `1` | Max borderline criteria per request escalated from `<no-think>` to `<think>` under `escalate="auto"` |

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
| `SENTINEL_ADMIN_USER_IDS` | `""` | Comma-separated admin/owner user IDs for gated routes (`/vault/sweep/start`, `/vault/pipeline/start`, `/vault/migrate/start`, `/self/profile`, `/channels/bind`, `/channels/unbind`), and owner-only gating for `second_brain` channels and DMs, or `*` |
| `SENTINEL_DATA_PATH` | `./data` | Host directory mounted to `/app/data` in `docker-compose.ghcr.yml` for persistent Core state such as `channel_bindings.json` |
| `CHANNEL_BINDINGS_PATH` | `data/channel_bindings.json` | JSON persistence path for `ChannelGateway` channel/thread bindings |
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
| `DISCORD_ALLOWED_CHANNELS` | `""` | Comma-separated channel IDs; leave empty when using `/channel bind` across multiple channels |
| `DISCORD_NOTIFY_CHANNEL_ID` | unset | Dedicated channel ID for Foundry roll notifications and startup onboarding nudges |
| `SENTINEL_ADMIN_USER_IDS` | `""` | Comma-separated Discord user IDs for admin commands (`/channel`, `/vault ops`, `/pf admin`, `:vault-sweep`, `:migrate`, `:pf ingest`, `:pf foundry import-messages`), or `*` |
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
| `RULES_EMBEDDING_MODEL` | `text-embedding-nomic-embed-text-v1.5` | Fallback embedding model label for PF2e rules corpus; Core's active `model` returned by `POST /embeddings` takes precedence |
| `RULE_VERIFICATION_MODE` | `auto` | Multi-rule BYOC judge verification mode (`auto` verifies multi-rule queries, `always` verifies all corpus-hit rulings, `off` disables) |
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
| `LISTENBRAINZ_USER` | `""` | Optional ListenBrainz username for discovery (`/music` / `/discovery/listenbrainz`, `15s` default HTTP timeout) |
| `MUSIC_LISTENBRAINZ_ENABLED` | `false` | Feature flag enabling ListenBrainz background polling and discovery enrichment |
| `LISTENBRAINZ_POLL_INTERVAL_SECONDS` | `300` | Background ListenBrainz poll interval in seconds (when `MUSIC_LISTENBRAINZ_ENABLED=true`) |
| `LISTENBRAINZ_TOKEN` | `""` | Optional ListenBrainz user token; set in `.env` for `docker-compose.ghcr.yml` (or `/run/secrets/listenbrainz_token` / `LISTENBRAINZ_TOKEN_FILE` when mounted) |
| `MUSIC_DISCOGS_ENABLED` | `false` | Feature flag enabling Discogs wantlist and release discovery |
| `DISCOGS_USERNAME` | `""` | Optional Discogs username for wantlist discovery (`/discovery/discogs`, `15s` default HTTP timeout) |
| `DISCOGS_TOKEN` | `""` | Optional Discogs personal access token; set in `.env` for `docker-compose.ghcr.yml` (or `/run/secrets/discogs_token` / `DISCOGS_TOKEN_FILE` when mounted) |

---

## Containerized Obsidian environment variables (`--profile obsidian`)

Optional variables used by `services/obsidian/compose.yml` and `docs/deploy/docker-compose.ghcr.yml` when running the opt-in `obsidian` and `obsidian-proxy` profiles. See [How to run Obsidian in Docker](../how-to/run-obsidian-in-docker.md).

| Variable | Default | Notes |
|---|---|---|
| `OBSIDIAN_CONFIG_PATH` | `./obsidian-config` | Host path mounted at `/config` for Obsidian app/Selkies state |
| `OBSIDIAN_PUID` | `1000` | User ID (`PUID`) inside the `lscr.io/linuxserver/obsidian` container |
| `OBSIDIAN_PGID` | `1000` | Group ID (`PGID`) inside the `lscr.io/linuxserver/obsidian` container |
| `OBSIDIAN_UI_USER` | `""` | Optional Selkies web UI basic auth username (`CUSTOM_USER`) |
| `OBSIDIAN_UI_PASSWORD` | `""` | Optional Selkies web UI basic auth password (`PASSWORD`) |
| `OBSIDIAN_UI_HTTP_PORT` | `3000` | Host port mapped to container HTTP UI port `3000` |
| `OBSIDIAN_UI_HTTPS_PORT` | `3001` | Host port mapped to container HTTPS UI port `3001` |
| `OBSIDIAN_REST_HOST_PORT` | `27123` | Loopback host port (`127.0.0.1`) mapped to container Local REST API port `27123` |
