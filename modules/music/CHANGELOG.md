# Changelog

All notable changes to **Music Lesson Module** (`modules/music`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `music-v<version>`.

## [Unreleased]

## [0.7.0] - 2026-12-28

### Added
- Added album-title and `master_id` deduplication plus round-robin seeding across up to 8 distinct listens in `modules/music/app/integrations/discogs.py` (#170).
- Added two-stage Discogs `style`/`genre` related-artist discovery (`sort=have`, `sort_order=desc`), excluding already-listened albums/artists and `Various` compilations (#170).
- Increased `DiscogsClient` default HTTP timeout to `15.0s` and preserved exception class names when `str(exc)` is empty (#170).

## [0.6.1] - 2026-12-28

### Fixed
- Increased `ListenBrainzClient` default HTTP timeout from `5.0s` to `15.0s` and preserved exception class names when `str(exc)` is empty (e.g., `ReadTimeout`) (#166).

## [0.6.0] - 2026-12-27

### Added
- **Module Foundation (`MUS-01..05`, `XMOD-01`):** Standalone `music-module` FastAPI service registering 28 routes with Sentinel Core, shared `sentinel_shared.obsidian.ObsidianClientCore`, `music/` sweeper skip prefix in Core, `:music` Discord dispatch & contract parity, and zero-orphan `_schema` hub mesh.
- **Practice, Lesson & Idea Capture (`LOG-01..07`, `IDEA-01..03`):** Practice logging (`POST /practice/log`) with BPM/target, mood/energy, pre-goal/post-reflection, audio ref, routine/DAW links, and deterministic piece slugs; lesson logging (`POST /lesson/log`); structured chord/melody idea capture (`POST /idea/capture`) with reserved `discogs_*` fields.
- **Deterministic History & Ambient Recall (`HIST-01..04`, `RCL-01`):** Exhaustive piece/window/summary history and streak engine (`POST /history/piece`, `POST /history/window`, `GET /history/summary`), plus opt-in `MUSIC_AMBIENT_RECALL_ENABLED` warm Recall gate in `sentinel-core`.
- **Pedagogy & Routine Builder (`RTN-01..07`):** `AI-SPEC.md`-constrained structural practice routine builder (`POST /routine/build`), multi-week progressive periodization plans (`POST /routine/plan`), saved routine listing (`GET /routine/list`), and feedback/rating loop (`POST /routine/feedback`).
- **Fail-Soft ListenBrainz & Discogs (`LBZ-01..03`, `DSC-01..03`):** Feature-flagged async ListenBrainz poller/enrichment/recs (`GET/POST /discovery/listenbrainz`, `POST /discovery/listenbrainz/enrich`), Discogs similarity search & idempotent wantlist writes (`GET/POST /discovery/discogs`, `POST /discovery/discogs/wantlist`), and paired recommendations (`POST /discovery/recommendations`).
- **Audio Tools (`AUDIO-01..04`):** Deterministic metronome grid & tap-tempo (`POST /audio/metronome/grid`, `POST /audio/metronome/tap`), instrument tuner & presets (`POST /audio/tuner/analyze`, `GET /audio/tuner/presets`), WAV DSP analysis (`POST /audio/analyze`), and audio-to-notation/ABC transcription (`POST /audio/transcribe`).
- **DAW & Gamification (`DAW-01..02`, `GAME-01..02`):** Ableton/FL Studio/REAPER/JSON DAW project parser & note linker (`POST /daw/parse`, `POST /daw/link`), plus XP/level/badge evaluator and persistent goal tracker (`GET /gamification/report`, `GET /gamification/badges`, `GET/POST /gamification/goals`, `POST /gamification/goals/update`).
- **End-to-End Verification:** Added `tests/test_music_e2e_smoke.py` exercising the full `:music` Discord lifecycle against `app.main::app` with zero vault orphans under `sentinel_shared.graph_check.build_graph_report`.

### Changed
- **Deepened `app/notes.py` & `interfaces/discord/music_dispatch.py`:** Consolidated note parsing and read-modify-write mutation onto `ParsedNoteDocument`, `parse_note_document()`, and `mutate_note_document()` in `app/notes.py`, and refactored `:music` Discord dispatch onto a table-driven `_SUBCOMMANDS` registry and `_execute_call()` seam.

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
