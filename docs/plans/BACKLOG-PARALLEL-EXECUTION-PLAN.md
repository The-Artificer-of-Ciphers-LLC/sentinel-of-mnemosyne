# Sentinel of Mnemosyne — Parallelized Backlog Execution Plan

**Date:** 2026-12-08  
**Governance Rule:** PR-first workflow. **Zero direct commits or merges to `main`.** Every stream executes on an isolated branch, passes component CI and contract checks, and lands via GitHub Pull Request.

This plan sequences all open backlog work from `v0.5.x` gap closure through `v0.6.0` (Music Lesson Tracker) and `pf2e-v1.2+` into four parallelizable execution waves. Each wave enforces a strict **file-ownership matrix** so concurrent PR streams never collide on the same files.

For non-code, operator cutover, GitHub Org/ruleset administration, release-cut ordering, and post-`v0.6.0` (`v0.7.0` → `v1.0.0`) milestone finalization, see [FINALIZATION-PLAN-OTHER-AREAS.md](FINALIZATION-PLAN-OTHER-AREAS.md). For the underlying feature audit, see [RELEASE-AUDIT-AND-ROADMAP-2026.md](RELEASE-AUDIT-AND-ROADMAP-2026.md).

---

## Dependency DAG (Waves 1–4)

```text
Wave 1 (5 Parallel PRs — executing now)
  ├── PR 1: ci/multi-module-releases-and-security   (merge FIRST)
  ├── PR 2: docs/diataxis-audit-and-execution-plans (this PR)
  ├── PR 3: feat/adr-0006-pathfinder-contracts
  ├── PR 4: fix/sweeper-dry-run-duplicate-preview
  └── PR 5: chore/planning-reconciliation-and-phase38-verification
        │
        ▼ (PR 1 + PR 2 + PR 3 + PR 4 + PR 5 merged to main)
Wave 2 (music-v0.2.0 — Phases 49–50, 3 Parallel PR Streams)
  ├── Stream 2A: feat/music-sweep-protection        (MUS-03)
  ├── Stream 2B: feat/music-practice-lesson-logging (LOG-01..07 + IDEA-01..03)
  └── Stream 2C: feat/discord-music-commands        (MUS-04)  ──[depends on 2B route contracts]
        │
        ▼ (Wave 2 merged + music-v0.2.0 tagged)
Wave 3 (music-v0.3.0 — Phases 51–52, 3 Parallel PR Streams)
  ├── Stream 3A: feat/music-history-engine          (HIST-01..04)
  ├── Stream 3B: feat/music-ambient-recall          (RCL-01)
  └── Stream 3C: feat/music-routine-builder         (AI-SPEC.md + RTN-01..07) ──[depends on 3A history queries]
        │
        ▼ (Wave 3 merged + music-v0.3.0 tagged)
Wave 4 (music-v0.4.0..v0.6.0 + pf2e-v1.2+, 3 Parallel Module Tracks)
  ├── Track A: music-v0.4.0 (ListenBrainz LBZ-01..03 + Discogs DSC-01..03)
  ├── Track B: music-v0.5.0 → v0.6.0 (Audio/DAW AUDIO-01..04, DAW-01..02 → Gamification GAME-01..02)
  └── Track C: pf2e-v1.2+ (PF2E-Future-Roadmap-Prioritized.md Priorities P2–P9)
```

---

## Global PR Merge & Isolation Rules

1. **No direct pushes to `main`:** All branches cut from `origin/main` and target `main` via GitHub Pull Request.
2. **Disjoint file ownership:** A PR may only modify files in its assigned ownership slice. If a stream discovers a cross-cutting need outside its slice, it must either wait for the owning PR or split a small prerequisite PR.
3. **Contract-first cross-service changes:** Any Discord dispatcher or cross-container call must validate request/response payloads against the target module's Pydantic models.
4. **Lockfile & local hygiene:** Do not commit `.venv/`, `.env*`, `secrets/*`, `mnemosyne/`, `.pi/`, `node_modules/`, or unrelated `uv.lock` churn.
5. **Rebase before merge:** If an earlier PR in the same wave updates shared docs or CI workflows, rebase dependent PRs on `origin/main` before final check & merge.

---

## Wave 1 — Executing Now (5 Parallel Non-Conflicting PRs)

Wave 1 closes the `v0.5.x` CI/security, documentation, ADR-0006 contract, sweeper dry-run, and `.planning/` verification gaps in parallel.

### Wave 1 File-Ownership Matrix

| PR | Branch | Scope & Deliverables | Owned Files / Paths | Must Not Touch |
|---|---|---|---|---|
| **PR 1** | `ci/multi-module-releases-and-security` | Multi-module release manifest, `scripts/release.py`, release/dependabot/CI/image workflows, branch-protection guide, initial component `CHANGELOG.md` files | `.github/**`, `release-components.json`, `scripts/release.py`, `scripts/tests/**`, `*/CHANGELOG.md`, `modules/*/CHANGELOG.md`, `interfaces/*/CHANGELOG.md` | `docs/**`, `sentinel-core/app/**`, `modules/*/app/**`, `interfaces/discord/*.py` |
| **PR 2** | `docs/diataxis-audit-and-execution-plans` | Diátaxis docs refresh, `RELEASE-AUDIT-AND-ROADMAP-2026.md`, `BACKLOG-PARALLEL-EXECUTION-PLAN.md`, `FINALIZATION-PLAN-OTHER-AREAS.md`, `ROADMAP.md`, `README.md`, `CONTRIBUTING.md`, `docs/index.md` | `README.md`, `CONTRIBUTING.md`, `ROADMAP.md`, `docs/**`, `interfaces/imessage/README.md`, `modules/README.md`, `modules/music/README.md`, `modules/pathfinder/README.md` | `.github/**`, `scripts/**`, `*.py`, `.planning/**` |
| **PR 3** | `feat/adr-0006-pathfinder-contracts` | Complete ADR-0006 noun contracts (`session`, `npc`, `harvest`, `foundry`, `ingest`) + adapter wiring + Pydantic route-model parity tests | `interfaces/discord/pathfinder_*_contract.py`, `interfaces/discord/pathfinder_*_adapter.py`, `interfaces/discord/tests/test_pathfinder_*` | `sentinel-core/**`, `modules/pathfinder/**`, `docs/**`, `.github/**` |
| **PR 4** | `fix/sweeper-dry-run-duplicate-preview` | Fix vault sweeper dry-run duplicate preview (`48-VERIFICATION.md` finding #2) so dry-run computes read-only duplicate candidates without mutating vault/index | `sentinel-core/app/services/vault_sweeper.py`, `sentinel-core/app/services/note_sweep_runner.py`, `sentinel-core/tests/test_vault_sweeper.py` | `interfaces/discord/**`, `modules/**`, `docs/**`, `.planning/**` |
| **PR 5** | `chore/planning-reconciliation-and-phase38-verification` | Reconcile `.planning/` state (`48-05` checkbox in `.planning/ROADMAP.md`, `STATE.md`, `MILESTONES.md`, `CONTEXT.md`), author `38-VERIFICATION.md`, triage `PF2E-Future-Roadmap-Prioritized.md` P2–P9 | `.planning/**`, `CONTEXT.md`, `docs/plans/PF2E-Future-Roadmap-Prioritized.md` | `sentinel-core/**`, `interfaces/**`, `modules/**`, `.github/**`, `docs/index.md`, `ROADMAP.md` |

### Wave 1 Merge Order & Verification Commands

- **Merge Order:** Merge **PR 1** first so CI, CodeQL/security, and release-check workflows are active on `main`; then merge **PR 2**, **PR 3**, **PR 4**, and **PR 5** in any order.
- **Verification Commands:**
  - PR 1: `uv run pytest scripts/tests/` and workflow lint / dry-run validation.
  - PR 2: Relative markdown link checker across all `.md` files (`0` broken links).
  - PR 3: `cd interfaces/discord && uv run pytest -q` (includes all ADR-0006 contract parity tests).
  - PR 4: `cd sentinel-core && uv run pytest tests/test_vault_sweeper.py -q` (plus full `sentinel-core` suite).
  - PR 5: Verify `.planning/` cross-references and `38-VERIFICATION.md` test counts against live `.venv` runs.

---

## Wave 2 — `music-v0.2.0` (Phases 49–50, 3 Parallel PR Streams)

**Entry Gate:** Wave 1 PRs 1–5 merged to `main`.  
**Goal:** Ship core practice/lesson logging, idea capture, `music/` sweep protection, and `:music` Discord dispatch.

### Wave 2 File-Ownership Matrix

| Stream | Branch | Requirements | Owned Files / Paths | Dependencies |
|---|---|---|---|---|
| **2A** | `feat/music-sweep-protection` | `MUS-03` | `sentinel-core/app/config.py` (`sweep_skip_prefixes`), `sentinel-core/app/services/vault_sweeper.py`, `sentinel-core/tests/test_env_override_matches_core_defaults.py`, `sentinel-core/tests/test_vault_sweeper.py` | None |
| **2B** | `feat/music-practice-lesson-logging` | `LOG-01..07`, `IDEA-01..03` | `modules/music/app/routes/practice.py`, `modules/music/app/routes/lesson.py`, `modules/music/app/routes/idea.py`, `modules/music/app/models.py`, `modules/music/app/slugs.py`, `modules/music/app/obsidian.py`, `modules/music/tests/**` | None |
| **2C** | `feat/discord-music-commands` | `MUS-04` | `interfaces/discord/music_command_contract.py`, `interfaces/discord/music_adapter.py`, `interfaces/discord/command_router.py`, `interfaces/discord/bot.py`, `interfaces/discord/tests/test_music_*` | Route/Pydantic contract from **2B** |

### Wave 2 Merge Rules & Verification

- **Merge Order:** **2A** and **2B** can merge in any order; **2C** merges after **2B** (or reuses frozen Pydantic schemas from **2B**).
- **Verification Commands:**
  - 2A: `cd sentinel-core && uv run pytest tests/test_env_override_matches_core_defaults.py tests/test_vault_sweeper.py -q`
  - 2B: `cd modules/music && uv run pytest -q`
  - 2C: `cd interfaces/discord && uv run pytest tests/test_music_* -q`
  - End-to-end Wave 2 gate: Live `:vault-sweep` preserves `music/` notes; `:graph`/`:check` reports zero orphans.

---

## Wave 3 — `music-v0.3.0` (Phases 51–52, 3 Parallel PR Streams)

**Entry Gate:** Wave 2 merged and `music-v0.2.0` cut.  
**Goal:** Ship deterministic practice-history queries, opt-in ambient Recall, and pedagogy-grounded routine generation.

### Wave 3 File-Ownership Matrix

| Stream | Branch | Requirements | Owned Files / Paths | Dependencies |
|---|---|---|---|---|
| **3A** | `feat/music-history-engine` | `HIST-01..04` | `modules/music/app/history.py`, `modules/music/app/routes/history.py`, `modules/music/tests/test_history.py` | Wave 2 `_schema` footer conventions |
| **3B** | `feat/music-ambient-recall` | `RCL-01` | `sentinel-core/app/services/recall.py`, `sentinel-core/app/config.py` (feature flag), `sentinel-core/tests/test_recall.py` | None |
| **3C** | `feat/music-routine-builder` | `AI-SPEC.md`, `RTN-01..07` | `modules/music/AI-SPEC.md`, `modules/music/app/routine_builder.py`, `modules/music/app/routes/routine.py`, `modules/music/tests/test_routine_builder.py` | **3A** deterministic history query interface (`HIST-01..04`) |

### Wave 3 Merge Rules & Verification

- **Gate before 3C implementation:** `modules/music/AI-SPEC.md` must be ratified in PR review before routine-builder LLM prompt code is merged.
- **Verification Commands:**
  - 3A: `cd modules/music && uv run pytest tests/test_history.py -q` (100% deterministic math assertions; zero LLM calls in history aggregation).
  - 3B: `cd sentinel-core && uv run pytest tests/test_recall.py -q` (verify feature flag default-off and opt-in behavior).
  - 3C: `cd modules/music && uv run pytest tests/test_routine_builder.py -q`.

---

## Wave 4 — `music-v0.4.0..v0.6.0` & `pf2e-v1.2+` (Parallel Module Tracks)

**Entry Gate:** Wave 3 merged and `music-v0.3.0` cut.  
**Goal:** Advance external music discovery, audio/DAW tooling, and gamification in parallel with independent `pf2e-v1.2+` enhancements.

### Wave 4 File-Ownership Matrix

| Track | Branch Prefix | Scope | Owned Files / Paths | Sequencing & Gates |
|---|---|---|---|---|
| **Track A (`music-v0.4.0`)** | `feat/music-discovery-*` | `LBZ-01..03` (ListenBrainz async poller + `cf/recommendation`), `DSC-01..03` (Discogs wantlist + similarity via Docker secret PAT) | `modules/music/app/integrations/listenbrainz.py`, `modules/music/app/integrations/discogs.py`, `modules/music/app/routes/discovery.py`, `modules/music/tests/test_discovery.py` | Both integrations must fail-soft without blocking core logging (`LOG-*`). |
| **Track B (`music-v0.5.0` → `v0.6.0`)** | `feat/music-audio-*`, `feat/music-daw-*`, `feat/music-game-*` | Phase 55 (`AUDIO-01..04`: metronome, tuner, DSP, transcription), Phase 56 (`DAW-01..02`: project parsing & linking), Phase 57 (`GAME-01..02`: badges & goals) | `modules/music/app/audio/**`, `modules/music/app/daw/**`, `modules/music/app/gamification/**`, `modules/music/tests/test_audio*`, `test_daw*`, `test_gamification*` | Complete phase-specific research before planning Phases 55 and 56; Phase 57 closes `v0.6.0` milestone verification. |
| **Track C (`pf2e-v1.2+`)** | `feat/pf2e-p*` | [PF2E-Future-Roadmap-Prioritized.md](PF2E-Future-Roadmap-Prioritized.md) Priorities P2–P9 (Foundry timeline search, NPC attribution hardening, Session Fusion, Player knowledge boundaries, Yellow→Green/Red auto-loop, Off-hours rules mining, Actor/Party inbox import, Import Ops dashboard) | `modules/pathfinder/app/**`, `modules/pathfinder/foundry-client/**`, `modules/pathfinder/tests/**`, `interfaces/discord/pathfinder_*` (only when `:pf` commands expand) | Independent `pf2e-module` release cadence (`1.2.0+`); zero edits to `modules/music/**` or `sentinel-core/**` unless a shared contract PR is split first. |

### Wave 4 Verification Commands

- Track A: `cd modules/music && uv run pytest tests/test_discovery.py -q`
- Track B: `cd modules/music && uv run pytest -q` (full music suite + `v0.6.0` milestone verification)
- Track C: `cd modules/pathfinder && uv run pytest -q` and `cd interfaces/discord && uv run pytest -q`
