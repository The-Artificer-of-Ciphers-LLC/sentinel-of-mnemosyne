# Music Module (`music-module`)

Music Lesson Tracker module (`v0.1.0`, Phase 48 scaffold) for the Sentinel of Mnemosyne.

For full documentation, see [docs/index.md](../../docs/index.md), [API and contracts reference](../../docs/reference/api-and-contracts.md), and [Obsidian vault reference](../../docs/reference/obsidian-vault.md).

## Current Scope (Phase 48)

- FastAPI service (`music-module`) registering as `music` with Sentinel Core on startup and maintaining a 30-second re-registration heartbeat.
- `GET /healthz` health check (proxied by Core at `GET /modules/music/healthz`).
- Direct `ObsidianClient` (`sentinel-shared`) seeding a zero-orphan 4-note `_schema` hub mesh under `music/` (`music/index.md`, `music/lessons/lessons-index.md`, `music/practice-log/practice-log-index.md`, `music/ideas/ideas-index.md`).

Practice logging, idea capture, history queries, and routine-building routes arrive in `v0.6.0` (Phases 49–57).

## Quick Start

```bash
# Regenerate sweep protection env vars so music/ is excluded from Core's vault sweeper:
cd modules/music && .venv/bin/python scripts/gen_sweep_protection_env.py

# Start Core + Music module:
./sentinel.sh --music up -d

# Verify registration and health:
SENTINEL_KEY=$(cat secrets/sentinel_api_key)
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/modules/music/healthz
```

## Development

```bash
cd modules/music
uv sync
uv run pytest tests/ -q
```
