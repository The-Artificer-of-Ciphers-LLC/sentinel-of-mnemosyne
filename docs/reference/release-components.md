# Release components and CI/CD reference

**Type:** Reference (Diataxis)
**Source of truth:** `release-components.json`, `scripts/release.py`, `.github/workflows/`, `.github/dependabot.yml`

Sentinel of Mnemosyne versions and releases each component independently from a single manifest (`release-components.json`). For step-by-step release instructions, see [How to release a Sentinel component or module](../how-to/release-a-module.md). For rationale, see [About the multi-module release strategy](../explanation/release-strategy.md).

---

## Component manifest (`release-components.json`)

| Component | Name | Version | Tag prefix | Path | Version files | Dependencies | Docker image |
|---|---|---|---|---|---|---|---|
| `core` | Sentinel Core | `0.54.3` | `core-v*` (legacy `v*`) | `sentinel-core` | `sentinel-core/pyproject.toml`, `sentinel-core/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-core` |
| `shared` | Sentinel Shared Library | `0.1.0` | `shared-v*` | `shared` | `shared/pyproject.toml` | — | — |
| `discord` | Discord Interface | `0.2.1` | `discord-v*` | `interfaces/discord` | `interfaces/discord/pyproject.toml` | — | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord` |
| `pathfinder` | Pathfinder 2e Module | `1.1.2` | `pathfinder-v*` | `modules/pathfinder` | `modules/pathfinder/pyproject.toml`, `modules/pathfinder/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-pathfinder` |
| `music` | Music Lesson Module | `0.1.0` | `music-v*` | `modules/music` | `modules/music/pyproject.toml`, `modules/music/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-music` |

Notes:
- `pathfinder` also ships the Foundry client asset `modules/pathfinder/foundry-client/sentinel-connector.zip` (`module.json` currently at `1.1.0`).
- Each component maintains its own Keep-a-Changelog file (`<path>/CHANGELOG.md`).

---

## Release CLI (`scripts/release.py`)

Stdlib Python 3.12+ CLI; zero external dependencies.

| Subcommand | Arguments | Purpose |
|---|---|---|
| `list` | `[--json]` | List all components, versions, tag prefixes, and dependencies |
| `check` | `[--component <name>] [--expected-version <X.Y.Z>]` | Verify version alignment across `release-components.json`, `pyproject.toml`, and `main.py` |
| `bump` | `<component> <major\|minor\|patch\|X.Y.Z> [--dry-run]` | Bump version across all declared version files for a component |
| `resolve-tag` | `<tag>` | Map a git tag (e.g. `pathfinder-v1.1.2` or `v0.54.3`) to its component and version |
| `affected` | `--base <sha> --head <sha>` | Compute affected components for CI; `shared/` propagates to `core`, `pathfinder`, and `music`; workflow/manifest/compose changes mark all components |

---

## GitHub Actions workflows (`.github/workflows/`)

| Workflow | File | Triggers | Stages / Purpose |
|---|---|---|---|
| `CI` | `ci.yml` | `push`, `pull_request`, `merge_group` on `main`; `workflow_dispatch` | `changes` (`release.py affected`) → `release-tooling` + `test` matrix (`uv run pytest`) + `docker-build` matrix → `CI Gate` (`ci-gate`) |
| `Release` | `release.yml` | Tags `v*.*.*`, `core-v*.*.*`, `discord-v*.*.*`, `pathfinder-v*.*.*`, `music-v*.*.*`, `shared-v*.*.*`; `workflow_dispatch` (`component`, `version`, `dry_run` default `true`) | 4 checkpoints: `preflight` → `build` → `stage-draft` → `publish` (`dry_run=true` skips `stage-draft`, `publish`, and GHCR push) |
| `Publish Images` | `publish-images.yml` | `push` on `main`; `workflow_dispatch` | Builds and pushes affected containerized components (`core`, `discord`, `pathfinder`, `music`) to GHCR |
| `Dependabot Auto-Merge` | `dependabot-auto-merge.yml` | `workflow_run` (`CI` completed); `workflow_dispatch` | Auto-merges minor/patch `dependabot[bot]` PRs targeting `main` using `taoc-dependabot-updater` App token; skips major bumps |

---

## Security and dependency automation

- **Dependabot (`.github/dependabot.yml`):** Weekly grouped minor/patch updates (major bumps ungrouped for manual review):
  - `uv`: `/sentinel-core`, `/shared`, `/interfaces/discord`, `/modules/pathfinder`, `/modules/music`
  - `docker`: `/sentinel-core`, `/interfaces/discord`, `/modules/pathfinder`, `/modules/music`, `/security/pentest-agent`
  - `github-actions`: `/`
- **Repository security settings (`The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne`):**
  - CodeQL Default Setup enabled (`query_suite: default`)
  - Dependabot vulnerability alerts and automated security updates enabled
  - Secret scanning and secret scanning push protection enabled
  - `allow_auto_merge: true`, `delete_branch_on_merge: true`
  - Branch protection (`.github/BRANCH-PROTECTION.md`): `main` requires `CI Gate` and `CodeQL` with merge queue; release tags are protected
