# Feature reference

**Type:** Reference (Diataxis)
**Version audit:** Sentinel Core `v0.56.1`, Discord interface `v0.5.0`, Pathfinder module `v1.2.0`, Music module `v0.4.0`, Shared `v0.1.0`

This is a reference list of shipped capabilities. For setup steps, see [How to install and run Sentinel](../how-to/install.md). For command syntax, see [Discord Command Reference](discord-commands.md). For route-level details, see [API and contracts reference](api-and-contracts.md).

---

## Sentinel Core (`v0.56.1`)

| Area | Features |
|---|---|
| Message API | Authenticated `POST /message` endpoint using the standard Sentinel message envelope |
| AI provider path | LiteLLM-direct chat completions via `ProviderRouter` (LM Studio default, `mlx-serve`, `llama.cpp`, Claude primary/fallback, and Ollama support) |
| Active model seam | Request-time `ActiveModel` resolution (`LMStudioModelSource`, `MlxServeModelSource`, `LlamaCppModelSource` with 60s TTL, and `StaticModelSource`), `MODEL_CONTEXT_CAP`, and stop-sequence enforcement |
| Model safety | Token budget allocation and context truncation before provider calls |
| Persona | Reads `sentinel/persona.md` from Obsidian at startup and per message, with fallback only when the vault is unreachable |
| Self profile | `GET /self/profile/status` and admin-gated `POST /self/profile` for `self/` onboarding |
| Recall | `Recall` + `SemanticRecall` sidecar index (`ops/sweeps/embedding-index.json`) with cold-start monotonic fix, typed `SessionSummary`, tunable `RetentionPolicy`, and `MUSIC_AMBIENT_RECALL_ENABLED` opt-in gate (`RCL-01`) |
| Note filing & inbox | Best-effort chat note filing via note classifier; `GET /inbox`, `POST /inbox/classify`, `POST /inbox/discard`, `POST /note/classify` |
| Vault sweep | Admin-gated dry-run/live sweep (`POST /vault/sweep/start`, `GET /vault/sweep/status`) with dry-run duplicate preview, runtime model readiness checks, and `music/` default protection in `sweep_skip_prefixes` and `protected_namespaces` |
| Note-quality schema + graph | `_schema`/claim-title/wikilink checks, `links-index.json`, and `GET /vault/graph`, `/vault/stats`, `/vault/check` |
| 6 Rs pipeline | Background Record → Reduce → Reflect → Reweave → Verify → Rethink orchestration via `POST /vault/pipeline/start` and `GET /vault/pipeline/status` |
| Vault migration | Admin-gated one-shot flat-7 → PARA/ops cutover via `POST /vault/migrate/*` with atomic rollback |
| Module gateway | Module registration (`POST /modules/register`), listing (`GET /modules`), and authenticated `GET`/`POST` proxying under `/modules/{name}/{path}` |
| Shared gateways | `POST /embeddings` passthrough and `POST /provider/complete` completion gateway for modules |
| Security & browser access | Prompt-injection filtering, `OutputScanner`, `APIKeyMiddleware`, and CORS + Private Network Access middleware |
| Runtime diagnostics | `GET /health`, `GET /status`, and `GET /context/{user_id}` |

---

## Discord Interface (`v0.5.0`)

| Area | Features |
|---|---|
| Slash command | `/sen <message>` creates a public thread and sends the message to Sentinel Core |
| Thread continuation | Replies inside Sentinel-created threads continue the same conversation path |
| Help routing | Short natural-language help requests return local command help without calling Core |
| Second-brain verbs | `:capture`, `:onboard`, `:seed`, `:next`, `:health`, `:goals`, `:reminders`, `:ralph`, `:pipeline`, `:reweave`, `:check`, `:rethink`, `:refactor`, `:tasks`, `:stats`, `:graph`, `:learn`, `:remember`, `:connect`, `:review`, `:revisit` |
| Note intake & admin verbs | `:note`, `:inbox`, `:inbox classify`, `:inbox discard`, `:vault-sweep` (`dry-run`, `force`, `status`), `:migrate` (`dry-run`, `status`, `live`) gated by `SENTINEL_ADMIN_USER_IDS` |
| Plugin verbs | `:plugin:help`, `:plugin:health`, `:plugin:ask`, `:plugin:architect`, `:plugin:setup`, `:plugin:tutorial`, `:plugin:upgrade`, `:plugin:reseed`, `:plugin:add-domain`, `:plugin:recommend` |
| Pathfinder dispatch | Registry-backed `:pf <noun> <verb>` dispatch with full noun-specific command contracts (ADR-0006: `session`, `npc`, `harvest`, `foundry`, `ingest`), typed text/embed/file outcomes, and multi-step player onboarding dialog |
| Music dispatch | `:music` command surface (`help`, `status`, `practice`, `lesson`, `idea`, `history`, `stats`, `streak`, `routine`, `routines`, `routine feedback`) backed by route-shaped contracts (`MUS-04`) |
| Foundry notifications | Internal HTTP notification listener (`8001`) used by the Pathfinder Foundry event bridge |

---

## Pathfinder 2e Module (`v1.2.0`)

The Pathfinder module registers with Sentinel Core as `pathfinder` and runs under the Docker Compose profile `pf2e`.

| Area | Features |
|---|---|
| NPC profiles | Create, update, show, relate, and bulk-import NPCs into `mnemosyne/pf2e/npcs/` |
| NPC outputs | Foundry actor JSON export, Midjourney token prompt, token image upload, structured stat block, printable PDF stat card |
| Dialogue | In-character NPC dialogue through `:pf npc say`, including multi-NPC scenes and recent thread history |
| Monster harvest | PF2e monster component reports with Medicine DCs, craftable outputs, Crafting DCs, and value estimates |
| Rules lookup & cache | PF2e Remaster rule query, cached topic listing, cached ruling display, and recent history |
| Session notes | Start, show, and end session notes under `mnemosyne/pf2e/sessions/` with recap support |
| Archive ingest | Admin-only PF2e archive import (plus deprecated `:pf cartosia` alias) with path containment guards |
| Foundry VTT integration | Static client assets (`/foundry/static`, `sentinel-connector` `v1.1.0`), `SentinelNpcImporter`, event bridge, idempotent chat-log projection with path containment guards, timeline search/summarize (`POST /foundry/search`, `/foundry/summarize`), and NPC attribution confidence scoring |
| Per-player memory | Player onboarding, note, ask, NPC knowledge, recall, todo, style, canonize, and cancel flows isolated under `mnemosyne/pf2e/players/{slug}/` |

---

## Music Module (`v0.4.0`)

The Music module registers with Sentinel Core as `music` and runs under the Docker Compose profile `music`.

| Area | Features |
|---|---|
| Service & health | FastAPI service (`music-module`) with startup registration, 30s heartbeat, and `GET /healthz` |
| Practice & lesson logging | `POST /practice/log` and `POST /lesson/log` (`LOG-01..07`) writing structured notes with deterministic piece slugging and collision-safe paths |
| Idea capture | `POST /idea/capture` (`IDEA-01..03`) writing structured idea notes with wikilinks |
| History & streaks | Deterministic `POST /history/piece`, `POST /history/window`, and `GET /history/summary` (`HIST-01..04`) |
| Routine builder | Phase 52 `AI-SPEC.md`, deterministic pedagogy allocator, and `POST /routine/build`, `GET /routine/list`, `POST /routine/feedback` (`RTN-01..07`) |
| Discovery, audio, DAW & badges | Fail-soft ListenBrainz & Discogs integrations (`GET /discovery/listenbrainz`, `GET /discovery/discogs`), deterministic metronome/tuner (`AUDIO-01..04`), DAW `.als`/JSON metadata parser (`DAW-01..02`), and streak/milestone badge evaluator (`GAME-01..02`) |
| Vault integration | Direct `ObsidianClient` (`sentinel-shared`) seeding a zero-orphan 4-note `_schema` hub mesh under `music/` and trailing `_schema` blocks on all generated notes |
| Sweep protection | `music/` protected by default in Sentinel Core `sweep_skip_prefixes` and `protected_namespaces` (`MUS-03`) |

---

## Shared Library & Security

| Area | Features |
|---|---|
| `sentinel-shared` (`v0.1.0`) | `SentinelCoreClient` (`complete()`, `embed()`), `ObsidianClientCore` + mixins, and `graph_check` |
| Apple Messages bridge | Tier-2 macOS-native bridge (`interfaces/imessage/bridge.py`), disabled by default |
| Security tooling | `pentest-agent` + `ofelia` scheduler included in `docker-compose.yml`; 41-case `jailbreak_baseline.py` suite |

---

## Planned / Future

- **Music Lesson Tracker (`v0.6.0`, Phases 49–57):** Practice logging, idea capture, history queries, routine builder
- **Coder Interface (`v0.7.0`):** Parallel coding-agent workspace
- **Personal Finance (`v0.8.0`):** OFX import, categorization, budgets
- **Stock Trader (`v0.9.0`–`v0.10.0`):** Paper and opt-in live trading via Alpaca
- **Media Discovery:** ListenBrainz and Discogs integrations
