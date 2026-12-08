# Branch & Tag Protection

Repository rulesets protect `main` and all component release tags.

## Ruleset: `Protect main`

- Target branch: `main`
- Require a pull request before merging
  - Require 1 approving review
  - Require review from Code Owners (`CODEOWNERS`)
  - Require approval of the most recent reviewable push
  - Dismiss stale pull request approvals when new commits are pushed
  - Require conversation resolution before merging
- Require merge queue (`merge_group` triggers `CI` -> `CI Gate`)
- Require status checks to pass before merging (strict / up-to-date):
  - `CI Gate`
  - `CodeQL`
- Require linear history
- Block force pushes and deletions
- Enforce for administrators
- Restrict bypass/merge actors to `@trek-e` (and `taoc-dependabot-updater` for automated dependency PRs)

## Ruleset: `Protect release tags`

- Target tag patterns:
  - `v*.*.*` (legacy `core` tags)
  - `core-v*.*.*`
  - `shared-v*.*.*`
  - `discord-v*.*.*`
  - `pathfinder-v*.*.*`
  - `music-v*.*.*`
- Restrict tag creation, update, and deletion:
  - Block tag deletion and force updates (immutable release tags)
  - Restrict tag creation to maintainers (`@trek-e`) / release automation

## Legacy update command (reference)

```bash
gh api repos/The-Artificer-of-Ciphers-LLC/sentinel-of-mnemosyne/rulesets
```
