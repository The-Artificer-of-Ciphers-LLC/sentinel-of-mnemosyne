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
