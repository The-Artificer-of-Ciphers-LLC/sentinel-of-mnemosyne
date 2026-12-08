# Changelog

All notable changes to **Pathfinder 2e Module** (`modules/pathfinder`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `pathfinder-v<version>`.

## [Unreleased]

### Changed
- Removed duplicated model-resolution surface and migrated LLM calls to `core_client.complete()` / `SentinelCoreClient.embed()` (ADR-0007).
- Retired `exo` backend defaults in favor of LM Studio and `ObsidianClient` shared composition.

## [1.1.2] - 2026-06-15

### Changed
- Aligned Pathfinder module release with `v0.51.1`.

## [1.1.1] - 2026-05-30

### Fixed
- Bug fixes and stability improvements following `1.1.0`.

## [1.1.0] - 2026-05-08

### Added
- Initial tagged Pathfinder 2e module and Foundry VTT `sentinel-connector` companion release.
