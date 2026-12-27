# Music Module (`music-module`)

Music Lesson Tracker module (`v0.6.0`, Phases 48–57) for the Sentinel of Mnemosyne.

`music-module` is a standalone FastAPI service (`profiles: ["music"]`) that registers with Sentinel Core on startup (`POST /modules/register` with a 30s heartbeat) and persists practice logs, lesson notes, song ideas, routines, DAW links, and goals directly under `music/` in the Obsidian vault.

## Documentation (Diátaxis)

Full guides, specifications, and architectural background live under [`docs/`](../../docs/index.md):

- **Tutorial (learning by doing):** [Your first music practice workflow](../../docs/tutorial/music-first-practice-workflow.md) · [Full Installation Walkthrough](../../docs/tutorial/full-install-walkthrough.md)
- **How-to guides (working to a goal):** [How to use Music integrations and tools](../../docs/how-to/use-music-integrations-and-tools.md)
- **Reference (facts while working):** [API and contracts reference](../../docs/reference/api-and-contracts.md) (HTTP routes) · [Discord Command Reference](../../docs/reference/discord-commands.md) (`:music` commands) · [Configuration reference](../../docs/reference/configuration.md) (env vars & feature flags) · [Obsidian vault reference](../../docs/reference/obsidian-vault.md) (`music/` schema & sweep protection)
- **Explanation (understanding why):** [About the Music module architecture](../../docs/explanation/music-module-architecture.md)

## Quick Start

```bash
# Start Sentinel Core + Music module:
./sentinel.sh --music up -d

# Check module health directly or through Sentinel Core's proxy:
curl -s http://localhost:8000/modules/music/healthz
```

## Tests

```bash
# Run music-module unit + E2E smoke suite:
(cd modules/music && PYTHONPATH=.:../../shared ../../sentinel-core/.venv/bin/pytest -q)

# Run Discord :music command & AST contract-parity suite:
(cd interfaces/discord && .venv/bin/python -m pytest tests/test_music_commands.py tests/test_music_contracts_parity.py -q)
```
