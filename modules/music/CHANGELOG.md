# Changelog

All notable changes to **Music Lesson Module** (`modules/music`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `music-v<version>`.

## [Unreleased]

## [0.4.4] - 2026-12-27

### Fixed
- Use `settings.sentinel_api_key` in `_register_with_retry` and `_heartbeat_loop` so Docker `/run/secrets/sentinel_api_key` authenticates against Sentinel Core without `401 Unauthorized`.

## [0.4.3] - 2026-12-27

### Fixed
- Added `/run/secrets/` Docker secret loading for `sentinel_api_key` and `obsidian_api_key` in `app/config.py` and mounted `obsidian_api_key` in `compose.yml`.

## [0.4.2] - 2026-12-27

### Fixed
- Installed packaged `sentinel-shared` (`0.2.1`) wheel into `sentinel-music`, bundling `sentinel_client.py` alongside `sentinel_shared`, and included `music` in unified release `sentinel-v0.58.0`.

## [0.4.1] - 2026-12-27

### Changed
- Updated `fastapi`, `uvicorn[standard]`, and minor/patch dependencies; rebuilt against `sentinel-shared` `0.2.0`.

## [0.4.0] - 2026-12-13

### Added
- `LBZ-01..03` ListenBrainz fail-soft integration (`app/integrations/listenbrainz.py`, `GET /discovery/listenbrainz`).
- `DSC-01..03` Discogs fail-soft wantlist & release similarity integration (`app/integrations/discogs.py`, `GET /discovery/discogs`).
- `AUDIO-01..04` deterministic metronome beat-grid/tap-tempo (`app/audio/metronome.py`) and pitch-to-MIDI/cents tuner (`app/audio/tuner.py`).
- `DAW-01..02` deterministic DAW project metadata parser (`app/daw/parser.py`, Ableton `.als` / Logic / JSON).
- `GAME-01..02` streak, total-hours, instrument-diversity, and milestone badge evaluator (`app/gamification/badges.py`).

## [0.3.0] - 2026-12-08

### Added
- `HIST-01..04` deterministic practice history & streak engine (`POST /history/piece`, `POST /history/window`, `GET /history/summary`).
- Phase 52 Gate: `modules/music/AI-SPEC.md`, deterministic pedagogy allocator (`pedagogy.py`), and Pydantic routine models (`routine_models.py`).
- `RTN-01..07` practice-routine builder (`POST /routine/build`, `GET /routine/list`, `POST /routine/feedback`) with structural-planning-only safety guardrails and optional Core completion enrichment.

## [0.2.0] - 2026-12-08

### Added
- `LOG-01..07` practice and lesson logging (`POST /practice/log`, `POST /lesson/log`).
- `IDEA-01..03` idea capture (`POST /idea/capture`).
- Deterministic piece slugging and zero-orphan `_schema` notes.
- Initial Music Lesson Module FastAPI service (`modules/music`), Docker packaging, compose profile (`music`), and hub-mesh vault seed.
- Health check (`/healthz`), core module registration, and unit test suite.
