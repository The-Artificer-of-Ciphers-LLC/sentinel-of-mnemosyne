# Sentinel of Mnemosyne — Documentation

This documentation follows the [Diataxis](https://diataxis.fr/) framework. Each document belongs to one of four quadrants: tutorials (learning by doing), how-to guides (working to a goal), reference (facts while working), or explanation (understanding why). Navigate by what you need right now.

---

## Tutorials (learning by doing)

Step-by-step lessons that build understanding through practice. Follow these when you are new to a topic and want to be guided through it end to end.

| Doc | Purpose |
|---|---|
| [Full Installation Walkthrough](tutorial/full-install-walkthrough.md) | Step-by-step setup from scratch for Core, Discord, Pathfinder 2e, and Music with expected outputs |
| [Have your first conversation with Sentinel](tutorial/first-conversation.md) | Verify your stack, send your first `/sen` message, and inspect the saved session in Obsidian |
| [Set up Sentinel Connector for the first time](tutorial/foundry-first-setup.md) | Install and configure the Pathfinder 2e Foundry VTT module from scratch |
| [Set up channel-scoped personalities for the first time](tutorial/channel-personalities-first-setup.md) | Bind a Discord channel to a domain and persona and verify 2nd-brain isolation |
| [Your first music practice workflow](tutorial/music-first-practice-workflow.md) | Log a practice session, inspect history, generate a routine, and capture a song idea with `:music` |

---

## How-to guides (working to a goal)

Goal-oriented recipes that assume you know the basics and need to accomplish a specific task.

| Doc | Purpose |
|---|---|
| [How to install and run Sentinel](how-to/install.md) | Deploy the stack with Docker Compose |
| [How to run Obsidian in Docker](how-to/run-obsidian-in-docker.md) | Run headless Obsidian in Docker with host bind mounts or named/NFS volumes |
| [How to configure trusted HTTPS for Docker Obsidian](how-to/configure-obsidian-tls-certbot-cloudflare.md) | Issue and auto-renew a trusted LAN TLS cert with Certbot + Cloudflare DNS-01 |
| [How to configure AI providers and models](how-to/configure-ai-providers-and-models.md) | Switch between LM Studio, mlx-serve, llama.cpp, Claude, and Ollama, and tune `ActiveModel` |
| [How to run the second-brain pipeline](how-to/run-the-second-brain-pipeline.md) | Capture notes, triage `inbox/`, run the 6 Rs pipeline, and check graph health |
| [How to onboard a Pathfinder player](how-to/onboard-a-player.md) | Add a new player to the Pathfinder 2e module |
| [How to import a Foundry / Forge world export into Sentinel](how-to/import-foundry-world-export.md) | Stage `data/messages/` and `data/actors/`, import NPCs/PCs, and project Foundry chat history |
| [How to configure Tailscale HTTPS for Forge-hosted games](how-to/foundry-forge-tailscale.md) | Expose a local Sentinel instance over HTTPS for Forge VTT |
| [How to set up and migrate the Discord bot](how-to/setup-and-migrate-discord.md) | Configure Discord Portal intents, `DISCORD_DEV_GUILD_ID`, and migrate `:cmd` workflows |
| [How to configure channel-scoped personalities](how-to/configure-channel-personalities.md) | Bind channels, customize `arscontexta` persona dimensions, and manage `second_brain` access |
| [How to troubleshoot the Discord interface](how-to/troubleshoot-discord.md) | Diagnose and fix common Discord bot issues |
| [How to troubleshoot the Foundry module](how-to/troubleshoot-foundry.md) | Diagnose and fix common Foundry VTT integration issues |
| [How to build a Sentinel module](how-to/build-a-module.md) | Scaffold, register, and test a new Path B module container |
| [How to release a Sentinel component or module](how-to/release-a-module.md) | Bump versions, run a release dry-run, and publish component tags |
| [How to use Music integrations and tools](how-to/use-music-integrations-and-tools.md) | Configure ListenBrainz/Discogs, run metronome/tuner/WAV DSP/transcription, link DAW projects, and track badges and goals |

---

## Reference (facts while working)

Authoritative, neutral technical descriptions.

| Doc | Purpose |
|---|---|
| [Feature reference](reference/features.md) | Shipped capabilities and component versions |
| [Configuration reference](reference/configuration.md) | Environment variables, defaults, and secret files across all services |
| [API and contracts reference](reference/api-and-contracts.md) | Sentinel Core HTTP API, message envelope schema, module protocol, and container contracts |
| [Discord Command Reference](reference/discord-commands.md) | Every `/sen`, `/vault`, `/music`, `/pf`, and `/channel` slash command, context menu, and legacy `:pf`/`:music` verb |
| [Obsidian vault reference](reference/obsidian-vault.md) | Vault directory structure, frontmatter/schema conventions, and sweep protection |
| [Foundry secrets and port reference](reference/foundry-secrets-and-ports.md) | Secret file names and port assignments for Foundry |
| [Release components and CI/CD reference](reference/release-components.md) | `release-components.json` manifest, `scripts/release.py`, workflows, and security settings |

---

## Explanation (understanding why)

Background reading that builds conceptual understanding—context, trade-offs, and architecture.

| Doc | Purpose |
|---|---|
| [Architecture](explanation/architecture.md) | How the components fit together, design decisions, and request flow |
| [About the Discord interaction model](explanation/discord-interaction-model.md) | Why Sentinel uses 5 slash roots, `SurfaceRouter`, `MessageReactionLifecycle`, context menus, Components V2, `ActionToken`, and Webhook delivery |
| [About channel-scoped personalities and 2nd-brain isolation](explanation/channel-personalities-and-isolation.md) | Why `ChannelGateway`, `SpaceScope`, `PersonalityEngine`, and single-bot Webhooks isolate 2nd-brain memory |
| [About second-brain memory](explanation/second-brain-memory.md) | Recall tiers, `SemanticRecall` sidecar, PARA taxonomy, and the 6 Rs pipeline |
| [About the multi-module release strategy](explanation/release-strategy.md) | Independent component versioning, `shared/` propagation, and 4-checkpoint releases |
| [About the Music module architecture](explanation/music-module-architecture.md) | Deterministic `HIST-04` vs `RCL-01`, deep note mutation (`app/notes.py`), Pitfall-8 guardrails, stdlib DSP, fail-soft two-stage Discogs discovery, and AST contract parity |

---

## Decision records & Planning

| Document | Purpose |
|---|---|
| [ADR-0001](adr/0001-sentinel-persona-source.md) | Sentinel persona sourced from Obsidian vault |
| [ADR-0002](adr/0002-vault-seam-location.md) | Vault Protocol seam location (`app/vault.py`) |
| [ADR-0003](adr/0003-recall-module.md) | Recall module above the Vault seam |
| [ADR-0004](adr/0004-semantic-recall.md) | Semantic recall strategy and sidecar embedding index |
| [ADR-0005](adr/0005-typed-session-summary.md) | Typed `SessionSummary` and `RetentionPolicy` |
| [ADR-0006](adr/0006-pathfinder-command-contracts.md) | Noun-specific Pathfinder command contracts |
| [ADR-0007](adr/0007-active-model-seam.md) | Request-time `ActiveModel` seam |
| [ADR-0008](adr/0008-discord-interaction-model.md) | Ergonomic Hybrid Discord Interactions Model |
| [ADR-0009](adr/0009-openai-standard-local-model-runtime.md) | Standard OpenAI-Compatible Local Model Runtime |
| [ADR-0010](adr/0010-byoc-judge-decision-matrix.md) | BYOC Judge Decision Matrix |
| [ADR-0011](adr/0011-channel-scoped-personalities-and-second-brain-isolation.md) | Channel-Scoped Personalities & Private 2nd-Brain Isolation |
| [ADR-0012](adr/0012-discord-surface-decomposition-and-persona-delivery.md) | Discord Surface Decomposition & Persona Delivery |
| [Product Requirements Document](PRD-Sentinel-of-Mnemosyne.md) | Vision, module specs, and milestone definitions |
| [Roadmap](../ROADMAP.md) | High-level milestone status and upcoming releases |
| [Multi-Ruleset RPG Module & Foundry Chat Statistics](plans/RPG-MODULE-AND-CHAT-STATS.md) | 3-Tier Ruleset Strategy, Phase 1–5 RPG seam (`VaultNamespace`, `RulesetAdapter`), and Foundry v12+ `CampaignStats` + Bard's Tally |
| [Release Audit & Roadmap 2026](plans/RELEASE-AUDIT-AND-ROADMAP-2026.md) | Detailed feature audit, gap plan, and `v0.6.0`–`v1.0.0` roadmap |
| [Backlog Parallel Execution Plan](plans/BACKLOG-PARALLEL-EXECUTION-PLAN.md) | Parallelized PR-first execution waves, dependency DAG, and file-ownership matrix |
| [Finalization Plan (Operator, Org & Downstream)](plans/FINALIZATION-PLAN-OTHER-AREAS.md) | Live cutovers, GitHub org/ruleset setup, release cuts, and `v0.7.0`–`v1.0.0` gates |
