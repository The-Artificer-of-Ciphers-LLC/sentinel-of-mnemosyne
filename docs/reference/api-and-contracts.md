# Sentinel API and contracts reference

**Type:** Reference (Diataxis)
**Version audit:** Sentinel Core `v0.56.1`, Discord interface `v0.5.0`, Pathfinder module `v1.2.0`, Music module `v0.6.0`, Shared `v0.1.0`
**Scope:** HTTP APIs, message envelopes, module registration, container contracts, deployment files, and route inventory.

For rationale, see [Architecture](../explanation/architecture.md). For vault paths, see [Obsidian Vault Layout](obsidian-vault.md). For environment variables, see [Configuration](configuration.md). For feature coverage, see [Feature Reference](features.md).

---

## Authentication

Every Sentinel Core endpoint except `GET /health` requires:

```http
X-Sentinel-Key: <contents of secrets/sentinel_api_key>
```

The Discord interface and module containers read the shared key from Docker secrets and forward it when calling Sentinel Core. Sentinel Core returns `401` when the header is missing or mismatched.

---

## Standard Message Envelope

Interfaces call `POST /message` with:

```json
{
  "content": "the user's message text",
  "user_id": "stable-user-id",
  "source": "discord",
  "channel_id": "channel-or-thread-id",
  "workspace_id": "guild-or-workspace-id",
  "thread_id": "optional-thread-id"
}
```

Fields:

| Field | Required | Notes |
|---|---:|---|
| `content` | yes | Raw user message |
| `user_id` | yes | Stable user identifier; Discord uses the snowflake string |
| `source` | no | Interface name such as `discord` or `imessage` |
| `channel_id` | no | Interface-specific channel or conversation id |
| `workspace_id` | no | Guild or workspace identifier (`null` for DMs) |
| `thread_id` | no | Optional thread sub-identifier for thread-level overrides |

Response (`ResponseEnvelope`):

```json
{
  "content": "assistant response",
  "model": "model-id",
  "domain_id": "second_brain",
  "persona_id": "sentinel",
  "display_name": "Sentinel",
  "avatar_url": null
}
```

`domain_id`, `persona_id`, `display_name`, and `avatar_url` are optional metadata populated by `ChannelGateway` / `PersonalityEngine` so interface adapters can render the active channel persona.

---

## Sentinel Core Endpoints

Memtrace maps the HTTP endpoints across the repository, including Core and Pathfinder routes. Sentinel Core exposes the public gateway surface below.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health` | no | Container health and non-blocking runtime probes |
| `POST` | `/message` | yes | Process a standard message envelope (`ChannelGateway` + `SpaceScope`) |
| `POST` | `/channels/resolve` | yes | Resolve a `ChannelAddress` + `actor_id` to its effective `ChannelBinding` |
| `GET` | `/channels` | yes | List configured channel bindings (optionally filtered by `workspace_id` or `domain_id`) |
| `POST` | `/channels/bind` | yes | Admin-gated; bind a channel to a domain and `arscontexta` personality |
| `POST` | `/channels/unbind` | yes | Admin-gated; remove a channel binding |
| `GET` | `/personas` | yes | List available `PersonalityEngine` persona presets and dimensions |
| `POST` | `/embeddings` | yes | Embeddings gateway accepting optional `purpose` (`"document" \| "query" \| "raw"`, default `"raw"`) and returning `{embeddings, model, dimensions}` |
| `POST` | `/provider/complete` | yes | Narrow chat-completion gateway used by modules |
| `POST` | `/provider/judge` | yes | BYOC binary criteria evaluation gateway (`JudgeRequest` → `JudgeVerdict`; returns `200` with `status="unavailable"` when judge unconfigured/offline) |
| `GET` | `/status` | yes | Report runtime status for Obsidian and active AI provider |
| `GET` | `/context/{user_id}` | yes | Debug recall context for a user |
| `POST` | `/note/classify` | yes | Classify content and file, inbox, or drop it |
| `GET` | `/inbox` | yes | List pending inbox entries with Discord-ready rendering |
| `POST` | `/inbox/classify` | yes | File an inbox entry under a topic |
| `POST` | `/inbox/discard` | yes | Remove an inbox entry without filing |
| `POST` | `/vault/sweep/start` | yes | Admin-gated vault sweep start (`VaultJobs`); supports dry-run and force reclassify |
| `GET` | `/vault/sweep/status` | yes | Return current or last `VaultJobs` sweep status |
| `GET` | `/vault/graph` | yes | Wikilink-graph report: note count, orphans, hub count, link density |
| `GET` | `/vault/stats` | yes | Vault metrics |
| `GET` | `/vault/check` | yes | Per-note `_schema` compliance report |
| `POST` | `/vault/pipeline/start` | yes | Admin-gated; start a 6 Rs pipeline background run (`VaultJobs`) |
| `GET` | `/vault/pipeline/status` | yes | Report `VaultJobs` 6 Rs pipeline run status |
| `POST` | `/vault/migrate/start` | yes | Admin-gated; start the one-shot flat-7 → PARA/ops migration (`VaultJobs`) |
| `GET` | `/vault/migrate/status` | yes | Report `VaultJobs` migration status |
| `GET` | `/self/profile/status` | yes | Report `self/` onboarding profile completeness and unfilled paths |
| `POST` | `/self/profile` | yes | Admin-gated; write a canonical `self/` profile file |
| `POST` | `/modules/register` | yes | Module startup registration |
| `GET` | `/modules` | yes | List registered modules |
| `GET` | `/modules/{name}/{path:path}` | yes | Proxy a GET request to a registered module |
| `POST` | `/modules/{name}/{path:path}` | yes | Proxy a POST request to a registered module |

### `POST /message` behaviour

The message route:

1. Validates the API key and envelope (`source`, `channel_id`, `workspace_id`, `thread_id`).
2. Resolves the channel's `ChannelBinding` and `SpaceScope` (`second_brain`, `pathfinder`, `music`, or `general`) via `ChannelGateway`.
3. Assembles recall context strictly within `SpaceScope` (owner `self/`, `ops/sessions/`, and `notes/` semantic recall only when `second_brain` + owner-authorized) and composes `[DomainMethodology] + [PersonaIdentityProse]` via `PersonalityEngine`.
4. Applies prompt-injection filtering before provider calls.
5. Enforces context-window limits through the model registry and token guard.
6. Calls the configured `ModelRuntime` (`OpenAIWirePort` / `LiteLLMCloudAdapter`) path.
7. Scans the output before returning `ResponseEnvelope` with resolved persona metadata.
8. Schedules session summary writes and best-effort note filing **only** when `SpaceScope` permits (`second_brain`).

### Channel Binding & Personality Endpoints

`POST /channels/resolve`:

```json
{
  "source": "discord",
  "channel_id": "123456789",
  "workspace_id": "987654321",
  "thread_id": null,
  "actor_id": "discord-user-id"
}
```

Returns the resolved `ChannelBinding` (`domain_id`, `persona_id`, `access_mode`, `memory_scope`, `display_name`, `avatar_url`). Unbound guild channels fail closed to `domain_id="general"` and `memory_scope="ephemeral"`.

`GET /channels`:

Lists all persisted `ChannelBinding` records. Supports optional query filters `workspace_id` and `domain_id`.

`POST /channels/bind` (admin-gated):

```json
{
  "source": "discord",
  "channel_id": "123456789",
  "workspace_id": "987654321",
  "thread_id": null,
  "domain_id": "pathfinder",
  "persona_id": "amiri-chronicler",
  "display_name": "Amiri, Chronicler",
  "avatar_url": null,
  "dimensions": {
    "warmth": "medium",
    "opinionatedness": "opinionated",
    "formality": "casual",
    "emotional_awareness": "medium"
  },
  "actor_id": "discord-user-id"
}
```

Only `AccessPolicy.admin_ids` (owner) may bind a channel to `second_brain`.

`POST /channels/unbind` (admin-gated):

```json
{
  "source": "discord",
  "channel_id": "123456789",
  "workspace_id": "987654321",
  "thread_id": null,
  "actor_id": "discord-user-id"
}
```

`GET /personas`:

Returns available `PersonalityEngine` presets (including `persona_id`, `domain_id`, `display_name`, `avatar_url`, and the 4 `arscontexta` dimensions: `warmth`, `opinionatedness`, `formality`, `emotional_awareness`).

### Note intake request formats

`POST /note/classify`:

```json
{
  "content": "note body",
  "topic": "learning"
}
```

`topic` is optional. Response action is one of `filed`, `inboxed`, or `dropped`.

`POST /inbox/classify`:

```json
{
  "entry_n": 1,
  "topic": "reference"
}
```

`POST /inbox/discard`:

```json
{
  "entry_n": 1
}
```

`POST /vault/sweep/start`:

```json
{
  "user_id": "discord-user-id",
  "force_reclassify": false,
  "dry_run": true,
  "source_folder": ""
}
```

Live sweep requests fail closed unless the runtime can confirm both the embedding model and classifier model are ready.

`POST /vault/migrate/start` (admin-gated):

```json
{
  "user_id": "discord-user-id",
  "dry_run": true
}
```

`POST /vault/pipeline/start` (admin-gated):

```json
{
  "user_id": "discord-user-id",
  "mode": "pipeline"
}
```

`mode` is required and must be one of `ralph`, `pipeline`, `reweave`, or `rethink` (an invalid mode returns `422`). The Discord `:refactor` verb maps to `rethink`. Pipeline runs are always asynchronous background jobs — there is no dry-run mode; poll `GET /vault/pipeline/status` for progress.

---

## Module Registration Contract

Every module container registers itself with Sentinel Core:

```http
POST /modules/register
X-Sentinel-Key: <shared key>
Content-Type: application/json
```

```json
{
  "name": "pathfinder",
  "base_url": "http://pf2e-module:8000",
  "routes": [
    {
      "path": "npc/create",
      "description": "Create NPC in Obsidian"
    }
  ]
}
```

Sentinel Core stores registrations in memory. Modules re-register on startup, and Pathfinder also sends a periodic registration heartbeat so a Sentinel Core restart self-heals.

Proxy path:

```text
/modules/{name}/{path:path} -> {base_url}/{path}
```

Proxy errors:

| Condition | Status |
|---|---:|
| Module name is not registered | `404` |
| Module transport error | `503` |
| Module request timeout on POST | `504` |

---

## Pathfinder Module Endpoints

Direct module routes are served inside the `pf2e-module` container. In normal operation, callers use Sentinel Core's proxy:

```text
POST /modules/pathfinder/npc/create
GET  /modules/pathfinder/npcs/
```

Pathfinder registers these routes:

| Method | Module path | Purpose |
|---|---|---|
| `GET` | `/healthz` | Module health check |
| `POST` | `/npc/create` | Create an NPC profile |
| `POST` | `/npc/update` | Update NPC fields |
| `POST` | `/npc/show` | Show NPC summary data |
| `POST` | `/npc/relate` | Add NPC relationship |
| `POST` | `/npc/import` | Bulk import NPCs from Foundry JSON |
| `POST` | `/npc/export-foundry` | Export NPC as Foundry actor JSON |
| `POST` | `/npc/token` | Generate a token image prompt |
| `POST` | `/npc/token-image` | Store an NPC token image |
| `POST` | `/npc/stat` | Return structured stat block data |
| `POST` | `/npc/pdf` | Generate a PDF stat card |
| `POST` | `/npc/say` | Generate in-character NPC dialogue |
| `POST` | `/harvest` | Monster harvest report |
| `POST` | `/rule/query` | PF2e rules query (returns `RuleRulingOut`, including optional `verification` matrix summary on multi-rule queries when judge is active) |
| `POST` | `/rule/show` | Show cached rulings under a topic |
| `POST` | `/rule/history` | Recent cached rulings |
| `POST` | `/rule/list` | List cached rule topics |
| `POST` | `/session` | Session verb router for `start`, `show`, and `end` |
| `POST` | `/foundry/event` | Receive Foundry VTT events |
| `POST` | `/foundry/messages/import` | Import Foundry chat logs |
| `GET` | `/npcs/` | List Sentinel NPCs |
| `GET` | `/npcs/{slug}/foundry-actor` | Return PF2e actor JSON for Foundry |
| `POST` | `/ingest` | Bulk import a PF2e archive folder |
| `POST` | `/player/onboard` | Create a per-player profile |
| `POST` | `/player/note` | Append a player note |
| `POST` | `/player/ask` | Store a player question |
| `POST` | `/player/npc` | Record player-specific NPC knowledge |
| `POST` | `/player/todo` | Append a player todo |
| `POST` | `/player/recall` | Deterministic player recall |
| `POST` | `/player/canonize` | Record a player-facing ruling outcome |
| `POST` | `/player/style` | List or set player style |
| `GET` | `/player/state` | Read player onboarding/style state |

The Discord command reference maps these routes to `:pf` commands.

---

## Music Module Endpoints

The `music-module` container (`v0.6.0`) registers as `music` and exposes 28 routes (all proxied under `/modules/music/...`):

### Health

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `GET` | `/healthz` | `GET /modules/music/healthz` | Module health check |

### Practice, Lesson & Idea Logging

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `POST` | `/practice/log` | `POST /modules/music/practice/log` | Log a practice session note under `music/practice-log/` |
| `POST` | `/lesson/log` | `POST /modules/music/lesson/log` | Log a music lesson note under `music/lessons/` |
| `POST` | `/idea/capture` | `POST /modules/music/idea/capture` | Capture a musical idea note under `music/ideas/` |

### History & Streaks

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `POST` | `/history/piece` | `POST /modules/music/history/piece` | Practice history and BPM progression for a piece |
| `POST` | `/history/window` | `POST /modules/music/history/window` | Practice history within a date window |
| `GET` | `/history/summary` | `GET /modules/music/history/summary` | Overall practice summary and streak metrics |

### Routines & Plans

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `POST` | `/routine/build` | `POST /modules/music/routine/build` | Build a history-aware practice routine |
| `POST` | `/routine/plan` | `POST /modules/music/routine/plan` | Generate a multi-week progressive practice plan |
| `GET` | `/routine/list` | `GET /modules/music/routine/list` | List saved practice routines |
| `POST` | `/routine/feedback` | `POST /modules/music/routine/feedback` | Record feedback and rating for a practice routine |

### Discovery (ListenBrainz & Discogs)

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `GET` | `/discovery/listenbrainz` | `GET /modules/music/discovery/listenbrainz` | Recent listens and recommendations from ListenBrainz |
| `POST` | `/discovery/listenbrainz` | `POST /modules/music/discovery/listenbrainz` | Query ListenBrainz discovery with request body options |
| `POST` | `/discovery/listenbrainz/enrich` | `POST /modules/music/discovery/listenbrainz/enrich` | Enrich a vault note with ListenBrainz listens |
| `GET` | `/discovery/discogs` | `GET /modules/music/discovery/discogs` | Discogs wantlist and similar release recommendations |
| `POST` | `/discovery/discogs` | `POST /modules/music/discovery/discogs` | Query Discogs discovery with request body options |
| `POST` | `/discovery/discogs/wantlist` | `POST /modules/music/discovery/discogs/wantlist` | Add a Discogs release to wantlist and enrich an idea note |
| `POST` | `/discovery/recommendations` | `POST /modules/music/discovery/recommendations` | Paired ListenBrainz and Discogs recommendations |

### Audio, Metronome, Tuner & Transcription

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `POST` | `/audio/metronome/grid` | `POST /modules/music/audio/metronome/grid` | Generate a deterministic metronome click grid |
| `POST` | `/audio/metronome/tap` | `POST /modules/music/audio/metronome/tap` | Calculate BPM from tap-tempo timestamps |
| `POST` | `/audio/tuner/analyze` | `POST /modules/music/audio/tuner/analyze` | Analyze a pitch frequency against a tuning preset |
| `GET` | `/audio/tuner/presets` | `GET /modules/music/audio/tuner/presets` | List built-in instrument tuning presets |
| `POST` | `/audio/analyze` | `POST /modules/music/audio/analyze` | Analyze WAV audio DSP metrics and optionally attach to a note |
| `POST` | `/audio/transcribe` | `POST /modules/music/audio/transcribe` | Transcribe WAV audio to key, chords, melody, and ABC notation |

### DAW Integration

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `POST` | `/daw/parse` | `POST /modules/music/daw/parse` | Parse Ableton, FL Studio, or REAPER project metadata |
| `POST` | `/daw/link` | `POST /modules/music/daw/link` | Link parsed DAW project metadata to a vault note |

### Gamification & Goals

| Method | Module path | Proxied path | Purpose |
|---|---|---|---|
| `GET` | `/gamification/report` | `GET /modules/music/gamification/report` | Practice streak, XP, level, and challenge summary |
| `GET` | `/gamification/badges` | `GET /modules/music/gamification/badges` | List earned and locked practice achievement badges |
| `GET` | `/gamification/goals` | `GET /modules/music/gamification/goals` | List practice goals under `music/goals/` |
| `POST` | `/gamification/goals` | `POST /modules/music/gamification/goals` | Create or overwrite a practice goal note |
| `POST` | `/gamification/goals/update` | `POST /modules/music/gamification/goals/update` | Update status or target of an existing practice goal |

---

## Container Contracts

### Sentinel Core

| Item | Value |
|---|---|
| Service | `sentinel-core` |
| Port | `8000` |
| Framework | FastAPI, Python 3.12 |
| Image | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-core:latest` for deploy sample |
| Health | `GET /health` |

Required secret files:

- `secrets/sentinel_api_key`
- `secrets/obsidian_api_key`

Optional secret files:

- `secrets/lmstudio_api_key`
- `secrets/anthropic_api_key`
- Alpaca keys for planned trading module work

### Discord Interface

| Item | Value |
|---|---|
| Source service | `discord` |
| Deploy sample service | `discord-bot` |
| Image | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord:latest` |
| Required secrets | `discord_bot_token`, `sentinel_api_key` |
| Main command | `/sen` |

### Pathfinder Module

| Item | Value |
|---|---|
| Service | `pf2e-module` |
| Registry name | `pathfinder` |
| Compose profile | `pf2e` |
| Internal port | `8000` |
| Image | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-pathfinder:latest` |
| Health | `GET /healthz` |
| Vault mount | Host `OBSIDIAN_VAULT_PATH` mounted at `/vault` |

The vault mount is read-write for import flows that need filesystem locks, marker renames, or co-located dedupe state.

### Music Module

| Item | Value |
|---|---|
| Service | `music-module` |
| Registry name | `music` |
| Compose profile | `music` |
| Internal port | `8000` |
| Health | `GET /healthz` |
| Obsidian access | Direct HTTP via `ObsidianClient` (`OBSIDIAN_BASE_URL`) |
| Optional secrets | `listenbrainz_token`, `discogs_token` |

---

## Environment Variables

Non-secret configuration belongs in `.env`; secrets belong in `secrets/`.

| Variable | Used by | Purpose |
|---|---|---|
| `LMSTUDIO_BASE_URL` | Core | LM Studio `/v1` API base URL |
| `MODEL_NAME` | Core | Core chat model without provider prefix |
| `EMBEDDING_MODEL` | Core | Embedding model for recall/sweep |
| `AI_PROVIDER` | Core | `lmstudio`, `claude`, `ollama`, `llamacpp`, or `mlx-serve` |
| `AI_FALLBACK_PROVIDER` | Core | `lmstudio`, `claude`, `ollama`, `llamacpp`, `mlx-serve`, or `none` |
| `MLX_SERVE_BASE_URL` | Core | `mlx-serve` `/v1` API base URL |
| `LLAMACPP_BASE_URL` | Core | `llama.cpp` `/v1` API base URL |
| `CLAUDE_MODEL` | Core | Claude model id |
| `OBSIDIAN_API_URL` | Core | Obsidian Local REST API URL |
| `OBSIDIAN_BASE_URL` | Pathfinder | Obsidian Local REST API URL |
| `OBSIDIAN_API_KEY` | Pathfinder | Optional direct Obsidian REST bearer token |
| `OBSIDIAN_VAULT_PATH` | Pathfinder | Host path mounted as `/vault` |
| `LITELLM_MODEL` | Pathfinder | Module model with LiteLLM provider prefix |
| `LITELLM_API_BASE` | Pathfinder | OpenAI-compatible model server URL |
| `RULES_EMBEDDING_MODEL` | Pathfinder | Fallback embedding model label; Core's active `model` from `POST /embeddings` takes precedence |
| `SESSION_AUTO_RECAP` | Pathfinder | Auto-recap setting for session end |
| `SESSION_TZ` | Pathfinder | Timezone for session notes |
| `SESSION_RECAP_MODEL` | Pathfinder | Optional recap model override |
| `FOUNDRY_NARRATION_MODEL` | Pathfinder | Optional Foundry narration model override |
| `DISCORD_BOT_INTERNAL_URL` | Pathfinder | Internal Discord notification service URL |
| `DISCORD_ALLOWED_CHANNELS` | Discord | Comma-separated channel allowlist |
| `DISCORD_NOTIFY_CHANNEL_ID` | Discord | Foundry notification channel override |
| `SENTINEL_ADMIN_USER_IDS` | Core, Discord | Admin allowlist for destructive operations |
| `CORS_ALLOW_ORIGINS` | Core | Explicit browser origins |
| `CORS_ALLOW_ORIGIN_REGEX` | Core | Regex browser origins, typically Forge |
| `LOG_LEVEL` | All Python services | Logging verbosity |

---

## Compose Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | Source-checkout stack using Compose `include` |
| `sentinel-core/compose.yml` | Core service |
| `interfaces/discord/compose.yml` | Discord interface service |
| `modules/pathfinder/compose.yml` | Pathfinder service with `pf2e` profile |
| `modules/music/compose.yml` | Music service with `music` profile |
| `docs/deploy/docker-compose.ghcr.yml` | Pre-built image deployment sample |
| `docs/deploy/.env.sample` | Pre-built deployment environment template |

Source-checkout wrapper:

```bash
./sentinel.sh up -d
./sentinel.sh --discord --pf2e up -d
./sentinel.sh down
```

Pre-built image deployment:

```bash
docker compose -f docker-compose.ghcr.yml up -d
```
