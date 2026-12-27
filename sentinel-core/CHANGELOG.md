# Changelog

All notable changes to **Sentinel Core** (`sentinel-core`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `core-v<version>` (legacy tags `v<version>` prior to component-scoped releases).

## [Unreleased]

## [0.58.1] - 2026-12-27

### Fixed
- Preserved preset `display_name` and `dimensions` when omitted on `POST /channels/bind` (`routes/channels.py`, `services/channel_gateway.py`).
- Retuned `judge_policy.py` for Granite Guardian (`gg4-byoc-v1`, `gg3-risk-v1`) native violation framing (`compliance_is_yes` reframed so `<score>no</score>` maps to `passed=True` and calibrated `p_pass`).

## [0.58.0] - 2026-12-27

### Added
- `ChannelGateway` and `SpaceScope` second-brain isolation for per-channel vault scoping, persona binding, and cross-space retrieval boundaries (ADR-0011).
- Ars Contexta `PersonalityEngine` with persona resolution, system-prompt composition, and `/channels/*` + `/personas` management endpoints.
- Extended `MessageEnvelope` and `ResponseEnvelope` contracts with channel/space/persona metadata.

## [0.57.3] - 2026-12-27

### Changed
- Aligned `sentinel-core` container image with unified release `sentinel-v0.58.1` (`sentinel-shared` `0.2.2`).

## [0.57.2] - 2026-12-27

### Changed
- Installed packaged `sentinel-shared` (`0.2.1`) wheel into the `sentinel-core` Docker image via `pip install --no-deps`, and included `sentinel-core` in unified release `sentinel-v0.58.0`.

## [0.57.1] - 2026-12-27

### Added
- Live `Obsidian Container Smoke Test` (`obsidian-smoke`) job in `.github/workflows/ci.yml` verifying all Compose layouts, path resolution, `lscr.io/linuxserver/obsidian` Selkies healthcheck readiness, `/vaults/Mnemosyne` R/W mounts, and `obsidian-api-proxy` forwarding (`obsidian:27125` → `127.0.0.1:27123`).
- Auth-safe Selkies HTTP `healthcheck` and configurable `OBSIDIAN_REST_HOST_PORT` (`127.0.0.1:${OBSIDIAN_REST_HOST_PORT:-27123}:27123`) in `services/obsidian/compose.yml` and `docs/deploy/docker-compose.ghcr.yml`.

### Changed
- Fixed relative bind-mount path resolution in `docker-compose.yml` (`project_directory: .` on `services/obsidian/compose.yml`) and unified `./obsidian-config` / `./vault` defaults.
- Brought `docs/deploy/docker-compose.ghcr.yml` to parity with `extra_hosts` on `sentinel-core` and the optional `sentinel-embeddings` (`--profile embeddings`) sidecar.
- Updated Diátaxis documentation (`docs/how-to/run-obsidian-in-docker.md`, `docs/reference/configuration.md`, `docs/reference/features.md`, `docs/explanation/architecture.md`) for Selkies, `bindingHost: 0.0.0.0`, `OBSIDIAN_REST_HOST_PORT`, and container health verification.

## [0.57.0] - 2026-12-27

### Added
- OpenAI-standard local model runtime (`ModelRuntime` + `HttpOpenAIWireAdapter` with zero-config port auto-probing across `:1234`, `:11434`, `:11234`, `:8000`, `:8080`, ADR-0009).
- Cross-platform `EmbeddingSpec` family prompt formatting (`purpose="document"|"query"|"raw"`), `extra_hosts: ["host.docker.internal:host-gateway"]` in `sentinel-core/compose.yml`, and optional multi-arch CPU `--embeddings` sidecar profile (`services/embeddings/compose.yml`) with lock-respecting fallback.
- BYOC `JudgeRuntime`, `judge_policy.py`, and `POST /provider/judge` (`JUDGE_BASE_URL`, `JudgeSpec`, KV-prefix single-slot batching, `logprobs` calibration, selective `<no-think>` → `<think>` escalation, ADR-0010).

### Changed
- Deepened vault background-job lifecycle into unified `VaultJobs` (`app/services/vault_jobs.py`).
- Updated core minor/patch dependencies and Diátaxis documentation.

## [0.56.1] - 2026-12-13

### Added
- Opt-in Docker Obsidian container profile (`services/obsidian/compose.yml`, `./sentinel.sh --obsidian`, `--obsidian-proxy`, and `docs/deploy/docker-compose.obsidian-volumes.yml`) for running `lscr.io/linuxserver/obsidian` with external bind mounts or Docker named/NFS volumes.
- Diátaxis installation walkthrough (`docs/tutorial/full-install-walkthrough.md`), Docker Obsidian How-To (`docs/how-to/run-obsidian-in-docker.md`), and aligned `docs/deploy/` templates.

### Changed
- Updated `anthropic` dependency to `2.17.0` and GitHub Actions (`setup-buildx-action` v4, `build-push-action` v7, `setup-uv` v7).

## [0.56.0] - 2026-12-08

### Added
- First-class `mlx-serve` and `llama.cpp` (`llamacpp`) local inference provider support (`AI_PROVIDER`, `AI_FALLBACK_PROVIDER`, `MlxServeModelSource`, `LlamaCppModelSource`, and `/v1/models` embedding readiness fallback).
- `RCL-01` opt-in `music/` ambient recall gate (`MUSIC_AMBIENT_RECALL_ENABLED`, default `false`).

## [0.55.0] - 2026-12-08

### Added
- Active model seam (`ActiveModel` request-time seam) and `complete(messages, profile)` provider contract (ADR-0007).
- Vault sweeper dry-run duplicate preview.
- `MUS-03` `music/` default sweep protection (`sweep_skip_prefixes` and `protected_namespaces`).
- Degenerate response anomaly detection and session summary anomaly-rate measurement.
- Unfilled self-profile detection at startup and standalone inbox note absorption.

### Fixed
- `SemanticRecall` cold-start monotonic fix.
- Chat stop sequences on the message path and backend-reported model resolution.
- Second-brain recall, sweeper chunked embedding rebuild, and pipeline legibility.

## [0.54.0] - 2026-08-01

### Changed
- Bumped `sentinel-core` to `0.54.0` following Phase 48 shared library extraction and pipeline hardening.

## [0.53.4] - 2026-08-01

### Fixed
- Live sweeper moves on local LLM backends.

## [0.52.0] - 2026-07-07

### Added
- Phase 41–44 recall, embedding sidecar, and pipeline improvements.

## [0.51.1] - 2026-06-15

### Changed
- Coordinated release with Pathfinder `1.1.2` and Discord `0.2.1`.

## [0.50.3] - 2026-05-30

### Fixed
- Stability and deployment fixes following `0.50.0`.
