# Sentinel of Mnemosyne — Finalization Plan for Operator, Org-Admin & Downstream Areas

**Date:** 2026-12-08  
**Scope:** Non-code, operator cutover, GitHub Organization / repository governance, release-cut ordering, local workspace hygiene, and post-`v0.6.0` (`v0.7.0` → `v1.0.0`) milestone finalization.

This document complements [BACKLOG-PARALLEL-EXECUTION-PLAN.md](BACKLOG-PARALLEL-EXECUTION-PLAN.md) (which governs parallel code/PR waves) and [RELEASE-AUDIT-AND-ROADMAP-2026.md](RELEASE-AUDIT-AND-ROADMAP-2026.md) (which documents the verified feature audit).

---

## Area 1: Live Operator Cutover & Runtime Verification

These runtime checkpoints require live local services (LM Studio, Docker Compose, Foundry VTT) and cannot be completed in offline CI or isolated worktrees.

### 1.1 Phase 43 Plan 05 — Live LM Studio Embeddings Cutover
- **Goal:** Complete the paused operator checkpoint from Phase 43 (`43-05-SUMMARY.md`) and close `43-VERIFICATION.md`.
- **Steps:**
  1. Start LM Studio with `text-embedding-nomic-embed-text-v1.5` loaded and confirm `EMBEDDING_BASE_URL` in live `.env` points to the active LM Studio host.
  2. Bring up the stack (`docker compose up -d --build`) and verify `GET /health` on `sentinel-core` reports `embedding_model_loaded: true`.
  3. Run the live UAT suite: `LIVE_TEST=1 pytest scripts/uat_rules.py`.
  4. Send a paraphrase query to `POST /message` and confirm `RecalledContext.warm` returns semantic hits via `SemanticRecall`.
  5. Record results in `.planning/phases/43-embeddings-through-sentinel/43-VERIFICATION.md` (`PASS`) via a dedicated PR.

### 1.2 Live Foundry VTT Smoke Test (`sentinel-connector.js` `v1.1.0`)
- **Goal:** Verify live Foundry VTT v13+ integration with `modules/pathfinder` (`pf2e-module v1.1.2`).
- **Steps:**
  1. Confirm `sentinel-connector.js` `v1.1.0` (`module.json`) is installed/linked in Foundry VTT (or Forge via [Foundry Forge Tailscale guide](../how-to/foundry-forge-tailscale.md)).
  2. Test `SentinelNpcImporter` (`ApplicationV2`) pull import against `GET /npcs/`.
  3. Trigger a live roll/chat event and confirm `POST /foundry/event` narration and chat memory projection write to `players/{slug}/` without duplicates.

---

## Area 2: GitHub Org, Rulesets, Merge Queue, CodeQL & Dependabot App Finalization

After Wave 1 PR 1 (`ci/multi-module-releases-and-security`) merges to `main`, complete the GitHub Organization and repository-level settings documented in [BRANCH-PROTECTION.md](../../.github/BRANCH-PROTECTION.md) and [Release Components Reference](../reference/release-components.md).

### 2.1 Dependabot Auto-Merge GitHub App (`taoc-dependabot-updater`)
- **Action:** Share organization-level `vars.APP_ID` and `secrets.APP_PRIVATE_KEY` for the `taoc-dependabot-updater` GitHub App with this repository.
- **Verification:** Run a manual `workflow_dispatch` on `.github/workflows/dependabot-auto-merge.yml` after PR 1 merges and confirm token minting and check gating succeed.

### 2.2 Release Workflow Dry-Run Verification
- **Action:** Trigger `workflow_dispatch` on `.github/workflows/release.yml` in dry-run mode after PR 1 merges.
- **Verification:** Confirm `scripts/release.py` matrix resolution against `release-components.json` succeeds without pushing tags or publishing images.

### 2.3 Repository Rulesets (`Protect main` & `Protect release tags`)
- **Action:** Configure both GitHub rulesets per [BRANCH-PROTECTION.md](../../.github/BRANCH-PROTECTION.md):
  1. **`Protect main`:** Require PR before merging, require status checks (`ci.yml` / component checks), enable merge queue (or linear history), and block force-pushes / direct pushes.
  2. **`Protect release tags`:** Restrict creation/deletion/update of `core-v*`, `discord-v*`, `shared-v*`, `pf2e-v*`, and `music-v*` tags to maintainers / release automation.

### 2.4 Initial CodeQL Scan Triage
- **Action:** Triage the initial CodeQL scan (`run_id: 48054620400`) in the GitHub Security tab.
- **Verification:** Dismiss false positives with documented reasons or open scoped fix PRs for any valid findings before cutting the first multi-module release.

---

## Area 3: First Multi-Module Release Cut & Local Workspace Hygiene

### 3.1 Ordered Wave 1 PR Review & Merge Sequence
1. **Merge PR 1 first:** `ci/multi-module-releases-and-security` (establishes CI, release workflows, and `release-components.json` on `main`).
2. **Merge PRs 2–5 in any order** (rebasing on `origin/main` if needed):
   - PR 2: `docs/diataxis-audit-and-execution-plans`
   - PR 3: `feat/adr-0006-pathfinder-contracts`
   - PR 4: `fix/sweeper-dry-run-duplicate-preview`
   - PR 5: `chore/planning-reconciliation-and-phase38-verification`

### 3.2 First Multi-Module Release Cut
Once Wave 1 PRs 1–5 are merged and live `.venv` pytest suites are green on `main`, cut the initial component releases following [How to release a Sentinel component or module](../how-to/release-a-module.md):
- `core-v0.55.0` (`sentinel-core`)
- `discord-v0.3.0` (`interfaces/discord`)
- `shared-v0.1.0` (`shared/sentinel_shared`)
- `music-v0.1.0` (`modules/music`)

For each component: run `scripts/release.py bump` on a release branch, open and merge the version-bump PR, then push the component tag to trigger `.github/workflows/release.yml`.

### 3.3 Local Workspace Hygiene Triage Checklist
Before starting Wave 2 in the primary local checkout (`/Users/trekkie/projects/sentinel-of-mnemosyne`), triage pre-existing untracked files so they never leak into PR branches:

| Local Path / Pattern | Recommended Action |
|---|---|
| `.env.bak-*` (`.env.bak-43cutover-*`, `.env.bak-48-05-smoke-*`, `.env.bak-chatmodel-*`, `.env.bak-chatswitch-*`, `.env.bak-gemma4-*`, etc.) | Verify live `.env` has all needed keys, then archive or remove stale backups outside git. |
| `V040-REFACTORING-DIRECTIVE.md` | Archive to `.planning/archive/` or remove if superseded by shipped `v0.4.x`–`v0.5.x` work. |
| `GSD-WORKTREE-DELETION-BUG-REPORT.md` | Archive to `.planning/archive/` or file externally if no longer needed in repo root. |
| `SENTINEL_RECALL_TESTING_GUIDE.md` | Fold any unique test recipes into [How to run the second-brain pipeline](../how-to/run-the-second-brain-pipeline.md) or remove if redundant. |
| `docs/AGENT-CODEBASE-MAP.md` | Decide whether to commit in a follow-up docs PR or keep local-only (gitignored). |
| `docs/plans/PF2E-Per-Player-Memory-Combined.md` | Confirm superseded by shipped Phase 37–38 + [RELEASE-AUDIT-AND-ROADMAP-2026.md](RELEASE-AUDIT-AND-ROADMAP-2026.md); archive or remove. |
| `node_modules/` | Keep untracked/gitignored locally (never stage or commit). |

---

## Area 4: Post-`v0.6.0` Major Milestones (`v0.7.0` → `v1.0.0`) & Ecosystem Extraction Finalization

Each post-`v0.6.0` milestone has explicit entry gates and risk controls before implementation begins:

| Milestone | Scope | Entry Gate | Key Risk Controls |
|---|---|---|---|
| **`v0.7.0` — The Workshop** | Isolated Pi-harness coding environment (`./sentinel.sh --pi`), Claude API routing for heavy code tasks, module scaffolding generator | `v0.6.0` (`music-v0.6.0`) verified and tagged | Strict isolation from production `sentinel-core` and production Obsidian Vault; optional `coder/` namespace only. |
| **`v0.8.0` — The Ledger** | `modules/finance/` (`profiles: ["finance"]`), `ofxtools` OFX parsing, `(date, amount, merchant)` deduplication, budgets, monthly reports | `v0.7.0` complete (or scheduled as independent module stream) | Zero bank credentials stored; `finance/` added to `sweep_skip_prefixes` and `protected_namespaces`. |
| **`v0.9.0` — The Trader (Paper)** | `modules/trader/` (`profiles: ["trader"]`), Alpaca Paper API (`alpaca-py`), plain-English rules (`trading/rules/my-rules.md`), PDT counter | `alpaca_paper_api_key` / `alpaca_paper_secret_key` Docker secrets configured | Cash-only, equities/ETFs only, hard trade/allocation/PDT limits, **30-day paper-trading soak test** with 100% audit trail completeness. |
| **`v0.10.0` — The Trader (Live)** | Real-money execution via Alpaca Live API (`alpaca_live_*` secrets), Discord `YES` approval, `STOP TRADING` kill-switch | `v0.9.0` 30-day paper soak passed with zero guardrail bypasses | Disabled by default; requires explicit mode flag + interactive human-in-the-loop approval before order submission. |
| **`v1.0.0` — Community Release** | Freeze `docs/contracts/module-runtime-contract.md`, formalize `sentinel_shared` SDK versioning, extract `sentinel-module-pathfinder` (per [PF2E Extraction Plan](PF2E-Repo-Extraction-and-GitHub-Presentation-Plan.md)), expand `security/JAILBREAK-BASELINE.md` | Core ↔ Module contracts stable and tested across `pathfinder` and `music` | Preserve git history on extraction; publish Core ↔ Module compatibility matrix and GHCR pinned compose (`docs/deploy/docker-compose.ghcr.yml`); verify clean-clone quickstart end-to-end. |
