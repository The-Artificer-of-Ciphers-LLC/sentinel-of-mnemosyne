# Changelog

All notable unified releases of **Sentinel of Mnemosyne** (`sentinel-v<version>`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `sentinel-v<version>` (individual component tags remain `<component>-v<version>`).

## [Unreleased]

## [0.58.0] - 2026-12-27

### Added
- Unified solution release pipeline (`sentinel-v*`) building all 4 container images, `sentinel-shared` wheel/sdist artifacts, pinned `docker-compose.ghcr.yml`, `release-bom.json`, and `sentinel-connector.zip` into a single GitHub Release.
- `sentinel-shared` (`0.2.1`) packaged as an installable Python wheel (`[build-system]` + `[tool.setuptools]`) and installed into `sentinel-core`, `sentinel-discord`, `sentinel-pathfinder`, and `sentinel-music`.
- Discord `0.6.1` Ergonomic Hybrid Interactions (`/sen`, `/vault`, `/music`, `/pf` slash roots, message context menus, Components V2, Modals V2 with 20 MiB `FileUpload`, signed `ActionToken` buttons, `DISCORD_MESSAGE_CONTENT=auto`).
- Sentinel Core `0.57.2` OpenAI-standard local model runtime (ADR-0009), cross-platform `EmbeddingSpec` + optional CPU `--embeddings` sidecar, BYOC Judge runtime (ADR-0010), and hardened headless Obsidian Selkies Compose stack (`project_directory: .`, healthcheck, `OBSIDIAN_REST_HOST_PORT`).
- Pathfinder `1.3.1` (multi-rule BYOC Decision Matrix + `Rule Check` badge) and Music `0.4.2` (bundled `sentinel_client` runtime fix).
