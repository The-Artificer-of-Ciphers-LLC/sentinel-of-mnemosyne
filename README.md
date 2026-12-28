# Sentinel of Mnemosyne

A self-hosted, containerized AI assistant platform built around an Obsidian vault as persistent memory, OpenAI-compatible local AI servers, and pluggable interface and module containers.

**Core value:** A message goes in, an AI response grounded in your vault history comes back — and what mattered gets filed cleanly to Obsidian so every conversation starts smarter.

---

## Architecture at a Glance

```
[ Interface Layer ]         (Discord v0.8.x Interactions, macOS iMessage bridge)
         │
         │ HTTP POST /message  (X-Sentinel-Key)
         ▼
[ Sentinel Core ]           (Python / FastAPI + sentinel-shared)
    ├── OpenAI Wire ───────► Local / LAN AI (LM Studio, mlx-serve, llama.cpp, Ollama)
    │                        + Optional CPU Embeddings Sidecar (--profile embeddings)
    │                        + Optional BYOC Judge (Granite Guardian; ADR-0010)
    │                        + Optional Cloud Fallback (Anthropic Claude / OpenAI)
    ├── httpx proxy ───────► Registered Modules (Pathfinder 2e, Music Lesson Tracker)
    └── Local REST API ────► Obsidian Vault (Desktop Obsidian or --profile obsidian)
```

For architectural rationale and ADRs, see [Architecture](docs/explanation/architecture.md).

---

## Quick Start

- **New to Sentinel?** Follow the step-by-step [Full Installation Walkthrough](docs/tutorial/full-install-walkthrough.md) (Tutorial) to deploy the unified `sentinel-v0.59.4` release and verify every endpoint.
- **Operator checklist?** Use [How to install and run Sentinel](docs/how-to/install.md) (How-to) for GHCR (`docker-compose.ghcr.yml`) or source (`./sentinel.sh`) commands.
- **No desktop Obsidian?** Follow [How to run Obsidian in Docker](docs/how-to/run-obsidian-in-docker.md).
- **Upgrading an older Discord bot?** Follow [How to set up and migrate the Discord bot](docs/how-to/setup-and-migrate-discord.md).

---

## Components & Current Release (`sentinel-v0.59.4`)

| Component | Version | Purpose | Status |
|---|---|---|---|
| `core` (`sentinel-core`) | `0.58.1` | Routing, Recall, `VaultJobs`, OpenAI runtime, BYOC judge, channel bindings, Obsidian writes | Shipped |
| `discord` (`interfaces/discord`) | `0.8.0` | `/sen`, `/vault`, `/music`, `/pf`, `/channel` slash roots, reaction lifecycle, `/pf foundry\|stats`, `/music` discovery, context menus | Shipped |
| `pathfinder` (`modules/pathfinder`) | `1.4.0` | Phase 1 RPG seam (`VaultNamespace`, `RulesetAdapter`), PF2e rules + BYOC judge, NPCs, sessions, harvest, Foundry v12+ chat stats & Bard's Tally | Shipped |
| `music` (`modules/music`) | `0.7.0` | Practice & lesson logs, ideas, history/streaks, routines, deduped style-based Discogs & ListenBrainz discovery | Shipped |
| `shared` (`shared/`) | `0.2.2` | Packaged `sentinel-shared` wheel installed in all 4 container images | Shipped |
| Coder / Finance / Trader | `v0.7.0`–`v0.10.0` | Coding workspace, OFX finance, Alpaca paper/live trading | Planned |

See [Release components reference](docs/reference/release-components.md) and [Feature reference](docs/reference/features.md) for the complete inventory.

---

## Source Checkout CLI (`./sentinel.sh`)

```bash
./sentinel.sh up -d                                        # Core + Discord + security tooling
./sentinel.sh --pf2e --music up -d                         # Add Pathfinder 2e + Music modules
./sentinel.sh --obsidian --obsidian-proxy up -d            # Add containerized Obsidian + REST proxy
./sentinel.sh --embeddings up -d                           # Add portable CPU embeddings sidecar
./sentinel.sh down                                         # Stop all services (including profiles)
```

---

## Repository Structure

```text
sentinel-of-mnemosyne/
├── docker-compose.yml          # Source-checkout Compose (Compose v2.20+ include)
├── sentinel.sh                 # Profile wrapper (--pf2e, --music, --obsidian, --embeddings)
├── release-components.json     # Unified (sentinel-v*) and per-component release manifest
├── sentinel-core/              # Python/FastAPI core container
├── interfaces/
│   ├── discord/                # Discord bot (v0.8.x Ergonomic Hybrid Interactions)
│   └── imessage/               # Tier-2 macOS iMessage bridge (native macOS)
├── modules/
│   ├── pathfinder/             # Pathfinder 2e DM co-pilot + Foundry VTT connector
│   └── music/                  # Music Lesson Tracker module
├── services/
│   ├── obsidian/               # Opt-in headless Obsidian (Selkies) + socat REST proxy
│   └── embeddings/             # Opt-in multi-arch CPU llama.cpp embeddings sidecar
├── shared/                     # Installable sentinel-shared Python package
├── secrets/                    # Docker secret files (gitignored; see secrets/README.md)
└── docs/                       # Diátaxis documentation hub (docs/index.md)
```

---

## Documentation

Start at [docs/index.md](docs/index.md) — organized by Diátaxis:

- **Tutorials:** [Full Installation Walkthrough](docs/tutorial/full-install-walkthrough.md) · [First Conversation](docs/tutorial/first-conversation.md) · [Foundry First Setup](docs/tutorial/foundry-first-setup.md) · [Channel Personalities First Setup](docs/tutorial/channel-personalities-first-setup.md) · [Music First Practice Workflow](docs/tutorial/music-first-practice-workflow.md)
- **How-to Guides:** [Install & Run](docs/how-to/install.md) · [Configure AI Providers](docs/how-to/configure-ai-providers-and-models.md) · [Run Obsidian in Docker](docs/how-to/run-obsidian-in-docker.md) · [Obsidian HTTPS (Certbot)](docs/how-to/configure-obsidian-tls-certbot-cloudflare.md) · [Set Up & Migrate Discord](docs/how-to/setup-and-migrate-discord.md) · [Build a Module](docs/how-to/build-a-module.md)
- **Reference:** [Configuration](docs/reference/configuration.md) · [Features](docs/reference/features.md) · [Discord Commands](docs/reference/discord-commands.md) · [API & Contracts](docs/reference/api-and-contracts.md) · [Obsidian Vault](docs/reference/obsidian-vault.md) · [Release Components](docs/reference/release-components.md)
- **Explanation:** [Architecture](docs/explanation/architecture.md) · [Second-Brain Memory](docs/explanation/second-brain-memory.md) · [Channel Personalities & Isolation](docs/explanation/channel-personalities-and-isolation.md) · [Discord Interaction Model](docs/explanation/discord-interaction-model.md) · [Music Module Architecture](docs/explanation/music-module-architecture.md) · [Release Strategy](docs/explanation/release-strategy.md)

---

## License

MIT — see [LICENSE](LICENSE).

*The Sentinel watches. Mnemosyne remembers.*
