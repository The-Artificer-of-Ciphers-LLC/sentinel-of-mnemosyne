# Release components and CI/CD reference

**Type:** Reference (Diataxis)
**Source of truth:** `release-components.json`, `scripts/release.py`, `.github/workflows/`, `.github/dependabot.yml`

Sentinel of Mnemosyne versions and releases each component independently from a single manifest (`release-components.json`). For step-by-step release instructions, see [How to release a Sentinel component or module](../how-to/release-a-module.md). For rationale, see [About the multi-module release strategy](../explanation/release-strategy.md).

---

## Component manifest (`release-components.json`)

| Scope / Component | Name | Version | Tag prefix | Path | Version files | Dependencies | Distribution / Docker image |
|---|---|---|---|---|---|---|---|
| `solution` | Sentinel of Mnemosyne | `0.59.4` | `sentinel-v*` | `.` | `release-components.json` | all | All 4 GHCR images (`:sentinel-v*`, `:latest`) + deploy bundle + `sentinel-shared` wheel/sdist |
| `core` | Sentinel Core | `0.58.1` | `core-v*` (legacy `v*`) | `sentinel-core` | `sentinel-core/pyproject.toml`, `sentinel-core/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-core` |
| `shared` | Sentinel Shared Library | `0.2.2` | `shared-v*` | `shared` | `shared/pyproject.toml` | — | Python wheel + sdist (`sentinel_shared-*.whl`) installed in all 4 images |
| `discord` | Discord Interface | `0.8.0` | `discord-v*` | `interfaces/discord` | `interfaces/discord/pyproject.toml` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord` |
| `pathfinder` | Pathfinder 2e Module | `1.4.0` | `pathfinder-v*` | `modules/pathfinder` | `modules/pathfinder/pyproject.toml`, `modules/pathfinder/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-pathfinder` |
| `music` | Music Lesson Module | `0.7.0` | `music-v*` | `modules/music` | `modules/music/pyproject.toml`, `modules/music/app/main.py` | `shared` | `ghcr.io/the-artificer-of-ciphers-llc/sentinel-music` |

Notes:
- `pathfinder` also ships the Foundry client asset `modules/pathfinder/foundry-client/sentinel-connector.zip` (`module.json` at `1.1.0`).
- Each component maintains its own Keep-a-Changelog file (`<path>/CHANGELOG.md`), and unified releases use root `CHANGELOG.md`.

---

## Release CLI (`scripts/release.py`)

Stdlib Python 3.12+ CLI; zero external dependencies.

| Subcommand | Arguments | Purpose |
|---|---|---|
| `list` | `[--json]` | List all components, versions, tag prefixes, and dependencies |
| `check` | `[--component <name\|solution>] [--expected-version <X.Y.Z>]` | Verify version alignment across `release-components.json`, `pyproject.toml`, `main.py`, and deploy assets |
| `bump` | `<component\|solution> <major\|minor\|patch\|X.Y.Z> [--dry-run]` | Bump version across all declared version files for a component or `solution` |
| `resolve-tag` | `<tag>` | Map a git tag (e.g. `sentinel-v0.58.0`, `pathfinder-v1.3.1`, or `v0.54.3`) to its target and version |
| `affected` | `--base <sha> --head <sha>` | Compute affected components for CI; `shared/` propagates to `core`, `discord`, `pathfinder`, and `music`; workflow/manifest/compose changes mark all components |
| `bundle-manifest` | `[--version <X.Y.Z>] --out <dir>` | Generate `release-bom.json`, pinned `docker-compose.ghcr.yml`, `release-notes.md`, and copy deploy/module assets |

---

## GitHub Actions workflows (`.github/workflows/`)

| Workflow | File | Triggers | Stages / Purpose |
|---|---|---|---|
| `CI` | `ci.yml` | `push`, `pull_request`, `merge_group` on `main`; `workflow_dispatch` | `changes` (`release.py affected`) → `release-tooling` + `test` matrix (`uv run pytest`) + `docker-build` matrix (with `sentinel-shared` import check) + `obsidian-smoke` → `CI Gate` (`ci-gate`) |
| `Release` | `release.yml` | Tags `v*.*.*`, `core-v*.*.*`, `discord-v*.*.*`, `pathfinder-v*.*.*`, `music-v*.*.*`, `shared-v*.*.*`, `sentinel-v*.*.*`; `workflow_dispatch` (`component` incl. `solution`, `version`, `dry_run` default `true`) | Single-component 4 checkpoints or unified `solution` release (`preflight` → `build-solution-images` + `package-solution-bundle` → `stage-draft` → `publish`) |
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
