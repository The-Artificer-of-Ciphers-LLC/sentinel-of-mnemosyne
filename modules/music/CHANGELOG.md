# Changelog

All notable changes to **Music Lesson Module** (`modules/music`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Tag format: `music-v<version>`.

## [Unreleased]

## [0.2.0] - 2026-12-08

### Added
- `LOG-01..07` practice and lesson logging (`POST /practice/log`, `POST /lesson/log`).
- `IDEA-01..03` idea capture (`POST /idea/capture`).
- Deterministic piece slugging and zero-orphan `_schema` notes.
- Initial Music Lesson Module FastAPI service (`modules/music`), Docker packaging, compose profile (`music`), and hub-mesh vault seed.
- Health check (`/healthz`), core module registration, and unit test suite.
