# About the multi-module release strategy

**Type:** Explanation (Diataxis)
**Scope:** Independent component versioning, dependency propagation, 4-checkpoint release gating, and automated dependency hygiene.

For component tables, CLI flags, and workflow triggers, see [Release components reference](../reference/release-components.md). For release steps, see [How to release a Sentinel component or module](../how-to/release-a-module.md).

---

## Why components version independently

Sentinel Core, the Discord interface, the shared library, and each domain module (`pathfinder`, `music`) evolve on different cadences. A Pathfinder bugfix or a new Music feature should not force a Core version bump, and Core refactoring should not imply breaking changes in an unrelated module.

Each component therefore declares its own semantic version and tag prefix (`core-v*`, `discord-v*`, `pathfinder-v*`, `music-v*`, `shared-v*`) in `release-components.json`. Legacy `v*` tags remain mapped to `core` for backward compatibility.

---

## Why `shared/` is packaged and propagates across CI

`sentinel-shared` is packaged as an installable Python distribution (`shared/pyproject.toml` via `setuptools`) and installed into `sentinel-core`, `sentinel-discord`, `pf2e-module`, and `music-module` during Docker image builds, as well as built as `.whl` and `.tar.gz` assets in releases. Because a change in `shared/` can affect any consumer at build or test time, `scripts/release.py affected` automatically fans out `shared/` diffs to `core`, `discord`, `pathfinder`, and `music` in CI (`ci.yml` and `publish-images.yml`). Changes to root compose or workflow files fan out to all components.

---

## Why unified `sentinel-v*` releases complement per-component releases

Per-component tags (`core-v*`, `discord-v*`, `pathfinder-v*`, `music-v*`, `shared-v*`) remain ideal for targeted patches. When rolling out coordinated platform milestones or installing Sentinel on a new host, a unified `sentinel-v*` solution release rebuilds all four container images under one shared tag, attaches `sentinel-shared` wheel/sdist packages, and attaches a pinned `docker-compose.ghcr.yml` + `release-bom.json` so operators deploy a single tested snapshot.

---

## Why releases use a 4-checkpoint pipeline with `dry_run`

Publishing container images and GitHub Releases is harder to undo than a failed PR check. `release.yml` separates validation from publication across four checkpoints:

1. **`preflight`** — resolves the tag or `workflow_dispatch` inputs against `release-components.json` and runs `scripts/release.py check --component ... --expected-version ...`.
2. **`build`** — runs component tests and builds container images (without pushing during dry-run).
3. **`stage-draft`** — prepares release artifacts and draft release notes.
4. **`publish`** — pushes images to GHCR and publishes the GitHub Release.

Manual `workflow_dispatch` runs default to `dry_run=true`, allowing operators to verify `preflight` and `build` before pushing a live `<component>-vX.Y.Z` tag.

---

## Automated dependency hygiene

Dependabot groups minor and patch updates per component ecosystem (`uv`, `docker`, `github-actions`) and leaves major bumps ungrouped. After `CI` (`CI Gate`) passes on a minor/patch Dependabot PR targeting `main`, `dependabot-auto-merge.yml` queues squash auto-merge via the `taoc-dependabot-updater` GitHub App, while major bumps wait for human review. CodeQL, vulnerability alerts, secret scanning, and push protection provide continuous baseline checks on `main`.
