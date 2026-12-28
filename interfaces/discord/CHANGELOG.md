# Changelog

All notable changes to **Discord Interface** (`interfaces/discord`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `discord-v<version>`.

## [Unreleased]

## [0.8.1] - 2026-12-28

### Fixed
- Added missing `pathfinder_foundry_adapter` import in `sentinel_app.py` so `/pf stats` renders stats cards instead of crashing with `NameError` (#175).
- Guarded unexpected exceptions in `SentinelApp._deferred` to return an ephemeral `Command Error` card instead of stranding deferred Discord interactions (#175).

## [0.8.0] - 2026-12-28

### Added
- Added `/pf stats [player] [bard]` slash command and `:pf stats [player] [--bard]` prefix command wired to `POST /modules/pathfinder/foundry/stats` (#171).
- Updated `_format_recs` in `music_dispatch.py` to display matched Discogs style/genre tags alongside the seed listen (#170).

## [0.7.2] - 2026-12-28

### Added & Fixed
- Added `MessageReactionLifecycle` (`👀` seen → `🧠` thinking → `✍️` typing → clear, `❌` on error) for DMs, `@Sentinel` mentions, and Sentinel thread replies, plus `/pf foundry search` and `/pf foundry summarize` slash commands (#165).
- Added direct `/music listens`, `/music enrich`, `/music discogs`, `/music want`, and `/music recs` slash commands (#166).
- Fixed Discord discovery formatters to read `paired_releases` and `similar_releases` and format MBID-only ListenBrainz recommendations with MusicBrainz links (#167).

## [0.7.1] - 2026-12-27

### Fixed
- Captured `_raw_dispatch = dispatch` before rebinding `dispatch = _dispatch_guarded` in `discord_commands.py` to prevent `RecursionError` across all slash commands (#161).
- Added `_DEFAULT_PERSONA_BY_DOMAIN` fallback in `channel_admin_surface.py` when `Persona ID / Preset` is left blank in `/channel bind` (#161).

## [0.7.0] - 2026-12-27

### Added
- `SurfaceRouter` domain isolation routing Discord channels and threads to scoped second-brain spaces and personas (ADR-0012).
- `/channel` Modals V2 admin surface for configuring channel bindings, spaces, and active personas.
- `DiscordWebhookDeliveryAdapter` for persona-styled webhook delivery.

## [0.6.2] - 2026-12-27

### Changed
- Aligned `sentinel-discord` container image with unified release `sentinel-v0.58.1` (`sentinel-shared` `0.2.2`).

## [0.6.1] - 2026-12-27

### Changed
- Installed packaged `sentinel-shared` (`0.2.1`) wheel into `sentinel-discord` while preserving `/app/shared/` compatibility imports, and included `discord` in unified release `sentinel-v0.58.0`.

## [0.6.0] - 2026-12-27

### Added
- Ergonomic Hybrid Interactions Model (`sentinel_app.py`, `discord_commands.py`, `discord_renderer.py`, `action_token.py`, `surface_model.py`, ADR-0008): global `/sen`, `/vault`, `/music`, and `/pf` slash roots, message context menus, Components V2 `LayoutView`, Modals V2 with 20 MiB `FileUpload`, and signed stateless `ActionToken` buttons.
- Optional `Rule Check` verification badge in `build_ruling_embed()` for multi-rule PF2e rulings (ADR-0010).

### Changed
- Updated `pyyaml` and aligned `shared/sentinel_client.py` lazy-import fallback for repo-root imports.

## [0.5.0] - 2026-12-13

### Added
- `:pf foundry search <query> [--limit N]` and `:pf foundry summarize <query|date-range>` command contracts and adapter wiring (`pathfinder_foundry_contract.py`, `pathfinder_foundry_adapter.py`).

## [0.4.0] - 2026-12-08

### Added
- `:music history <piece | days=N | YYYY-MM-DD..YYYY-MM-DD>`, `:music stats`, and `:music streak` commands (`music_contract.py`, `music_dispatch.py`).
- `:music routine <instrument> [minutes=N] [level=...] [focus=...]`, `:music routines`, and `:music routine feedback <slug> <notes>` commands.

## [0.3.0] - 2026-12-08

### Added
- Full noun-specific Pathfinder command contracts (`session`, `npc`, `harvest`, `foundry`, `ingest`) (ADR-0006).
- `MUS-04` `:music` command surface (`help`, `status`, `practice`, `lesson`, `idea`).
- Startup self-profile onboarding prompt when user profile is unfilled.
- `:migrate` dispatch and `core_gateway` HTTP wrappers.
- Pipeline verb rewiring (`call_core_pipeline_start`, `call_core_pipeline_status`) and `:graph`/`:stats`/`:check` gateway wiring.

### Fixed
- Replaced deprecated `datetime.utcnow()` with timezone-aware `datetime.now(UTC)`.

## [0.2.1] - 2026-06-15

### Changed
- Deepened Pathfinder command contracts and released alongside `v0.51.1`.

## [0.2.0] - 2026-05-30

### Added
- Expanded Discord slash commands and subcommand routing.

## [0.1.1] - 2026-05-08

### Added
- Initial tagged Discord interface release.
