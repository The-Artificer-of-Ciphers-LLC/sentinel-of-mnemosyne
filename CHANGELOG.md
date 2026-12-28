# Changelog

All notable unified releases of **Sentinel of Mnemosyne** (`sentinel-v<version>`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `sentinel-v<version>` (individual component tags remain `<component>-v<version>`).

## [Unreleased]

## [0.59.5] - 2026-12-28

### Added & Fixed
- Unified release bundling `interfaces/discord` `0.8.1` (fixed `/pf stats` missing `pathfinder_foundry_adapter` import and added deferred exception guard in `SentinelApp._deferred`; #175), `modules/pathfinder` `1.4.1` (fixed `SentinelCoreCompletionAdapter` reading `content` from `SentinelCoreClient.complete()` dict for Bard's Tally; #175), and Diátaxis documentation sync across all quadrants for `sentinel-v0.59.4` (#173).

## [0.59.4] - 2026-12-28

### Added & Fixed
- Unified release bundling `modules/pathfinder` `1.4.0` (Phase 1 multi-ruleset RPG seam `VaultNamespace`/`RulesetAdapter`/`GameSystemRegistry`, Foundry v12+ chat importer fix, 3-layer `CampaignStats` ledger + WR-07 Bard's Tally, `POST /foundry/stats` & `POST /foundry/stats/rebuild`; #171), `modules/music` `0.7.0` (album-title/`master_id` deduplication, round-robin seeding across up to 8 listens, and two-stage Discogs style/genre related-artist discovery; #170), `interfaces/discord` `0.8.0` (`/pf stats` & `:pf stats` commands + style-tagged `/music recs` formatting; #170, #171), and repository-wide privacy/example-domain sanitization (`example.com`, `192.0.2.x`, `CONTRIBUTING.md` guardrail; #169).

## [0.59.3] - 2026-12-28

### Added & Fixed
- Unified release bundling `interfaces/discord` `0.7.2` (message reaction progress lifecycle `👀`/`🧠`/`✍️`/`❌`, `/pf foundry search|summarize` slash commands, direct `/music listens|enrich|discogs|want|recs` slash commands, and discovery formatter fixes for `paired_releases`, `similar_releases`, and MBID recommendations; #165, #166, #167) and `modules/music` `0.6.1` (`ListenBrainzClient` 15s default timeout and exception class fallback on empty error messages; #166).

## [0.59.2] - 2026-12-27

### Fixed
- Unified patch release bundling `interfaces/discord` `0.7.1` (fix `_dispatch_guarded` closure recursion on slash commands and default blank `persona_id` by domain in `/channel bind`, #161), `modules/pathfinder` `1.3.5` (GET-then-PUT fallback when Obsidian `patch_heading` returns HTTP 400/404 during Foundry NPC chat history projection, #162), and Diátaxis documentation + `.env.sample` onboarding & Forge world import streamlining (#163).

## [0.59.1] - 2026-12-27

### Fixed
- Unified patch release bundling `sentinel-core` `0.58.1` (preset `display_name`/`dimensions` preservation on `/channels/bind`, Granite Guardian native violation framing), `modules/pathfinder` `1.3.4` (lazy `rules_index` self-healing, `violation_is_yes` adjudicator criteria), and persistent `/app/data` bind mounts (`docker-compose.ghcr.yml`, `sentinel-core/compose.yml`) with Diátaxis-rewritten installation docs.

## [0.59.0] - 2026-12-27

### Added
- Unified solution release bundling `sentinel-core` `0.58.0` (`ChannelGateway`, `SpaceScope` 2nd-brain isolation, Ars Contexta `PersonalityEngine`, `/channels/*` + `/personas`, extended `MessageEnvelope`/`ResponseEnvelope`, ADR-0011), `interfaces/discord` `0.7.0` (`SurfaceRouter` domain isolation, `/channel` Modals V2 admin surface, `DiscordWebhookDeliveryAdapter` persona delivery, ADR-0012), and `modules/music` `0.6.0` (Music Lesson Tracker).
- Updated Diátaxis documentation, ADR-0011, and ADR-0012.

## [0.58.2] - 2026-12-27

### Fixed
- Fixed `POST /modules/register` and heartbeat `X-Sentinel-Key` headers in `modules/pathfinder` (`1.3.3`) and `modules/music` (`0.4.4`) (plus `modules/pathfinder/app/routes/foundry.py`) to read `settings.sentinel_api_key` so Docker `/run/secrets/sentinel_api_key` works without duplicating `SENTINEL_API_KEY` into `.env`.

## [0.58.1] - 2026-12-27

### Fixed
- Added `/run/secrets/` Docker secret loading (`sentinel_api_key`, `obsidian_api_key`) to `modules/pathfinder` (`1.3.2`) and `modules/music` (`0.4.3`), and mounted `obsidian_api_key` in Compose templates.
- Fixed release bundle upload so `.env.sample` is published as `env.sample` (`scripts/release.py`) with `shopt -s dotglob nullglob` in `release.yml`.

### Docs
- Refreshed `README.md` per Diátaxis and updated `run-obsidian-in-docker.md`, `full-install-walkthrough.md`, and `install.md` from live Linux Docker deployment validation.

## [0.58.0] - 2026-12-27

### Added
- Unified solution release pipeline (`sentinel-v*`) building all 4 container images, `sentinel-shared` wheel/sdist artifacts, pinned `docker-compose.ghcr.yml`, `release-bom.json`, and `sentinel-connector.zip` into a single GitHub Release.
- `sentinel-shared` (`0.2.1`) packaged as an installable Python wheel (`[build-system]` + `[tool.setuptools]`) and installed into `sentinel-core`, `sentinel-discord`, `sentinel-pathfinder`, and `sentinel-music`.
- Discord `0.6.1` Ergonomic Hybrid Interactions (`/sen`, `/vault`, `/music`, `/pf` slash roots, message context menus, Components V2, Modals V2 with 20 MiB `FileUpload`, signed `ActionToken` buttons, `DISCORD_MESSAGE_CONTENT=auto`).
- Sentinel Core `0.57.2` OpenAI-standard local model runtime (ADR-0009), cross-platform `EmbeddingSpec` + optional CPU `--embeddings` sidecar, BYOC Judge runtime (ADR-0010), and hardened headless Obsidian Selkies Compose stack (`project_directory: .`, healthcheck, `OBSIDIAN_REST_HOST_PORT`).
- Pathfinder `1.3.1` (multi-rule BYOC Decision Matrix + `Rule Check` badge) and Music `0.4.2` (bundled `sentinel_client` runtime fix).
