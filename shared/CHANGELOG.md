# Changelog

All notable changes to **Sentinel Shared Library** (`shared`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `shared-v<version>`.

## [Unreleased]

### Added
- `FamilyProfile` and unified model profile resolution (ADR-0007).
- `SentinelCoreClient.complete()` and `SentinelCoreClient.embed()` HTTP client helpers.
- `sentinel_shared.obsidian` (`ObsidianClientCore` + mixins) and `sentinel_shared.graph_check`.

### Fixed
- Race condition in `acquire_sweep_lock` and `gemma4` architecture registration.

## [0.1.0] - 2026-08-01

### Added
- Initial `sentinel-shared` package extracted for `sentinel-core`, `modules/pathfinder`, and `modules/music`.
