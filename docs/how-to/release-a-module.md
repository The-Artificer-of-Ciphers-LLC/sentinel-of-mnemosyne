# How to release a Sentinel component or module

Use this guide to bump, verify, dry-run, and publish a release for any component in `release-components.json` (`core`, `shared`, `discord`, `pathfinder`, or `music`). For component metadata and tag prefixes, see [Release components reference](../reference/release-components.md).

---

## 1. Verify current alignment

```bash
python3 scripts/release.py list
python3 scripts/release.py check
```

Fix any version mismatch before bumping.

---

## 2. Bump the component version and update the changelog

1. Preview the bump:

   ```bash
   python3 scripts/release.py bump <component> <major|minor|patch|X.Y.Z> --dry-run
   ```

2. Apply the bump:

   ```bash
   python3 scripts/release.py bump <component> <major|minor|patch|X.Y.Z>
   ```

3. Update `<component_path>/CHANGELOG.md` with the new version heading and release notes.
4. Commit and merge the changes to `main` via a pull request (CI must pass `CI Gate` and `CodeQL`).

---

## 3. Dry-run the release workflow

1. In GitHub Actions, run the **Release** workflow (`release.yml`) via **Run workflow** (`workflow_dispatch`):
   - `component`: `<component>`
   - `version`: `<X.Y.Z>`
   - `dry_run`: `true` (default)
2. Confirm `preflight` and `build` pass. `stage-draft`, `publish`, and GHCR pushes are skipped in dry-run mode.

---

## 4. Publish the release

Create and push the component-scoped tag from `main`:

```bash
git checkout main
git pull
git tag <component>-v<X.Y.Z>
git push origin <component>-v<X.Y.Z>
```

The `Release` workflow runs `preflight` → `build` → `stage-draft` → `publish`, pushes the component image to GHCR (if containerized), and publishes the GitHub Release.

---

## 5. Publish a unified solution release (`sentinel-v<X.Y.Z>`)

To rebuild all 4 container images (`sentinel-core`, `sentinel-discord`, `sentinel-pathfinder`, `sentinel-music`), package `sentinel-shared` wheel/sdist artifacts, and attach pinned deployment templates (`docker-compose.ghcr.yml`, `docker-compose.obsidian-volumes.yml`, `.env.sample`, `release-bom.json`, `sentinel-connector.zip`) to one `Latest` GitHub Release:

1. Bump any updated components and `solution` (`python3 scripts/release.py bump solution <patch|minor|major|X.Y.Z>`), update changelogs (`CHANGELOG.md` + component changelogs), verify `python3 scripts/release.py check`, and merge via PR.
2. *(Optional)* Run `Release` (`release.yml`) via `workflow_dispatch` with `component=solution`, `version=<X.Y.Z>`, and `dry_run=true`.
3. Tag and push from `main`:

   ```bash
   git checkout main
   git pull --ff-only origin main
   git tag -a sentinel-v<X.Y.Z> -m "Release Sentinel of Mnemosyne <X.Y.Z>"
   git push origin sentinel-v<X.Y.Z>
   ```
