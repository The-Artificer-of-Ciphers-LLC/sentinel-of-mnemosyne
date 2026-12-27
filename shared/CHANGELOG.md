# Changelog

All notable changes to **Sentinel Shared Library** (`shared`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `shared-v<version>`.

## [Unreleased]

## [0.2.2] - 2026-12-27

### Changed
- Rebuilt `sentinel-shared` wheel/sdist for unified release `sentinel-v0.58.1`.

## [0.2.1] - 2026-12-27

### Added
- Packaged `sentinel-shared` (`setuptools` `[build-system]` exporting `sentinel_shared` and `sentinel_client`) as a real Python wheel/sdist installed into all 4 container images (`sentinel-core`, `sentinel-discord`, `sentinel-pathfinder`, `sentinel-music`) and attached to GitHub Releases.

## [0.2.0] - 2026-12-27

### Added
- `sentinel_shared.judge_contract` (`JudgePort`, `JudgeRequest`, `JudgeVerdict`, `Criterion`, `CriterionVerdict`, `DisabledJudgeAdapter`, `InMemoryJudgeAdapter`) with mandatory explicit polarity and `required`/`advisory` severity (ADR-0010).
- `SentinelCoreClient.judge()` and `RemoteJudgeAdapter` in `shared/sentinel_client.py` (with repo-root lazy-import fallback for Discord).
- Optional `purpose` parameter on `SentinelCoreClient.embed()` (omitted when unset for backwards compatibility).
- `FamilyProfile` and unified model profile resolution (ADR-0007).
- `SentinelCoreClient.complete()` and `SentinelCoreClient.embed()` HTTP client helpers.
- `sentinel_shared.obsidian` (`ObsidianClientCore` + mixins) and `sentinel_shared.graph_check`.

### Fixed
- Race condition in `acquire_sweep_lock` and `gemma4` architecture registration.

## [0.1.0] - 2026-08-01

### Added
- Initial `sentinel-shared` package extracted for `sentinel-core`, `modules/pathfinder`, and `modules/music`.
