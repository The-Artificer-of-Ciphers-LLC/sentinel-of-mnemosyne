# Sentinel of Mnemosyne — Roadmap

Current status: **Active Development — Unified Release `sentinel-v0.58.2` (Core `v0.57.3`, Discord `v0.6.2`, Pathfinder `v1.3.3`, Music `v0.6.0`, Shared `v0.2.2`).**

| Component | Version |
|---|---|
| `core` (`sentinel-core`) | `0.57.3` |
| `discord` (`interfaces/discord`) | `0.6.2` |
| `pathfinder` (`modules/pathfinder`) | `1.3.3` |
| `music` (`modules/music`) | `0.6.0` |
| `shared` (`shared/`) | `0.2.2` |

For the full verified feature audit, gap-resolution plan, and detailed `v0.6.0`–`v1.0.0` execution plan, see the [Release Audit & Roadmap (2026)](docs/plans/RELEASE-AUDIT-AND-ROADMAP-2026.md), [Backlog Parallel Execution Plan](docs/plans/BACKLOG-PARALLEL-EXECUTION-PLAN.md), [Finalization Plan (Operator, Org & Downstream)](docs/plans/FINALIZATION-PLAN-OTHER-AREAS.md), [PRD](docs/PRD-Sentinel-of-Mnemosyne.md), and [Architecture Doc](docs/explanation/architecture.md).

---

## Shipped Core & Foundation Milestones

### v0.1 — The Spark ✅ Shipped
**Goal:** Prove the core loop works end-to-end.
- Sentinel Core FastAPI container + root `docker-compose.yml` `include` structure
- Local LM Studio integration (Pi harness later retired from the chat path in favor of LiteLLM-direct)

### v0.2 — The Memory ✅ Shipped
**Goal:** Obsidian vault integration.
- `Vault` Protocol (`sentinel-core/app/vault.py`, ADR-0002) over Obsidian Local REST API
- Vault-sourced persona (`sentinel/persona.md`, ADR-0001) and `ops/sessions/` summaries

### v0.3 — The Voice ✅ Shipped
**Goal:** Real user interfaces without a terminal.
- Discord bot container (`interfaces/discord`, `v0.3.0`) with `/sen` threads, second-brain verbs, `:pf`, and `:music`
- Tier-2 macOS iMessage bridge (`interfaces/imessage`)

### v0.4 — Functional Alpha / The Brain ✅ Shipped
**Goal:** Swappable AI providers, security hardening, and pre-beta refactoring.
- LiteLLM-direct provider routing with retries, timeouts, and context-budget guards
- `InjectionFilter`, `OutputScanner`, OWASP LLM checklist, and scheduled `pentest-agent`

### v0.4.1 — Restore the Second-Brain Core ✅ Shipped (Phases 44–47)
**Goal:** Restore and harden the second-brain vault architecture.
- Three-space vault (`self/`, `notes/`, `ops/`, `inbox/`, `templates/`) + PARA taxonomy
- `_schema` footers, `links-index.json` sidecar, lazy MOC/hubs, and `/vault/graph|stats|check`
- 6 Rs background pipeline (`Record → Reduce → Reflect → Reweave → Verify → Rethink`)
- Live flat-7 → PARA migration cutover with `RollbackLedger` and `:migrate`

### v0.5.1 — The Second Brain ✅ Shipped (Phases 39–41)
**Goal:** Deepen memory retrieval beyond the 3-turn hot window.
- Extracted `Recall` module (`Recall.assemble`, `RecallConfig`, ADR-0003)
- `SemanticRecall` + `ops/sweeps/embedding-index.json` + RRF hybrid merge (ADR-0004)
- Typed `SessionSummary` and env-tunable `RetentionPolicy` (ADR-0005)

### v0.5.2 — Provider Independence 🔜 Near-Complete (Phases 42–43 + ADR-0007)
**Goal:** Unify model and embedding resolution across Core and modules.
- First-class `exo` provider, bidirectional LM Studio ↔ exo fallback, `POST /provider/complete` (Phase 42)
- Request-time `ActiveModel` seam (`sentinel-core/app/model.py`, ADR-0007)
- `POST /embeddings` gateway (Phase 43 code complete; paused at live LM Studio operator cutover)

---

## Module Milestones

### v0.5 — The Dungeon (Pathfinder 2e DM Assistant `v1.1.3`) ✅ Shipped (Phases 28–38)
- Standalone `pf2e-module` container (`profiles: ["pf2e"]`) with 29 registered routes
- NPC CRUD, Foundry JSON / Midjourney prompt / token image / stat block / PDF outputs, and multi-NPC dialogue
- Monster harvesting (`:pf harvest`), Remaster rules RAG/cache (`:pf rule`), and session notes (`:pf session`)
- Foundry VTT event bridge, `SentinelNpcImporter` (`sentinel-connector.js` `v1.1.0`), and chat memory projection
- Isolated per-player memory (`players/{slug}/`) with multi-step Discord onboarding (`:pf player`)
- *Remaining `v0.5.x` polish:* complete ADR-0006 noun contracts for 5 remaining adapters and close `38-VERIFICATION.md`

### v0.6.0 — The Practice Room (Music Lesson Tracker) ✅ Shipped (Phases 48–57)
- **Phases 48–50:** `sentinel_shared` (`ObsidianClientCore` + mixins + `graph_check`), `music-module` (`profiles: ["music"]`), zero-orphan `_schema` hub-mesh seed, practice/lesson logging (`POST /practice/log`, `POST /lesson/log`), idea capture (`POST /idea/capture`), `:music` Discord surface, and `music/` default sweep protection (`sweep_skip_prefixes` + `protected_namespaces`)
- **Phases 51–52 (`HIST-01..04`, `RCL-01`, `RTN-01..07`):** Deterministic practice-history & streak engine, opt-in `MUSIC_AMBIENT_RECALL_ENABLED` warm Recall gate, and `AI-SPEC.md`-guarded practice-routine & multi-week plan builder
- **Phases 53–54 (`LBZ-01..03`, `DSC-01..03`):** Fail-soft ListenBrainz & Discogs discovery, enrichment, and wantlist integrations
- **Phases 55–56 (`AUDIO-01..04`, `DAW-01..02`):** Pure-Python stdlib metronome, tuner, WAV DSP analyzer, audio-to-ABC transcription, and Ableton/FL Studio/REAPER/JSON DAW project parser + vault linking
- **Phase 57 (`GAME-01..02`):** Practice XP/level/streak report, milestone badges, persistent practice goals, and `music_contract.py` + AST contract-parity coverage across all 28 routes

### v0.7.0 — The Workshop (Coder Interface)
- Isolated Pi-harness coding environment (`./sentinel.sh --pi`), separate from production Sentinel
- Cloud-model routing (Claude API) for heavy code tasks and module scaffolding generator

### v0.8.0 — The Ledger (Personal Finance Module)
- `modules/finance/` (`profiles: ["finance"]`) with `ofxtools` OFX parsing and deduplication
- AI-assisted categorization, budget tracking, recurring charge detection, and monthly Obsidian reports

### v0.9.0 — The Trader (Stock Trader — Paper Mode)
- `modules/trader/` (`profiles: ["trader"]`) connected to Alpaca Paper Trading API (`alpaca-py`)
- Plain-English rules (`trading/rules/my-rules.md`), watchlist research, hard risk limits + PDT counter, full Obsidian audit trail

### v0.10.0 — The Trader Goes Live (Explicit Opt-In)
- Separate live Alpaca API keys via Docker secrets, optional human-approval step, `STOP TRADING` kill-switch, weekly P&L summaries

---

## v1.0.0 — Community Release

- Frozen `docs/contracts/module-runtime-contract.md` + `sentinel_shared` SDK versioning
- Pathfinder module extraction (`sentinel-module-pathfinder`) with independent GHCR releases and Core compatibility matrix (see [Extraction Plan](docs/plans/PF2E-Repo-Extraction-and-GitHub-Presentation-Plan.md))
- Expanded jailbreak baseline, `CONTRIBUTING.md` module authoring guide, and GitHub ecosystem homepage
