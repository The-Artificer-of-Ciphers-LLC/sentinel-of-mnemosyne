# Feature reference

**Type:** Reference (Diataxis)
**Version audit:** Sentinel Core `v0.58.1`, Discord interface `v0.8.0`, Pathfinder module `v1.4.0`, Music module `v0.7.0`, Shared `v0.2.2` (Unified Release `sentinel-v0.59.4`)

This is a reference list of shipped capabilities. For setup steps, see [How to install and run Sentinel](../how-to/install.md). For command syntax, see [Discord Command Reference](discord-commands.md). For route-level details, see [API and contracts reference](api-and-contracts.md).

---

## Sentinel Core (`v0.58.1`)

| Area | Features |
|---|---|
| Channel-Scoped Personalities & 2nd-Brain Isolation | `ChannelGateway` (`GET /channels/resolve`, `GET /channels`, `POST /channels/bind`, `POST /channels/unbind`, `GET /personas`), `SpaceScope` memory isolation (`second_brain`, `pathfinder`, `music`, `general`), and `PersonalityEngine` (`ops/derivation/{persona_id}.md`, `self/identities/{persona_id}.md`, ADR-0011) |
| Message API | Authenticated `POST /message` endpoint using the standard Sentinel message envelope |
| AI provider path | OpenAI-first local runtime (`ModelRuntime` + `HttpOpenAIWireAdapter`, ADR-0009) with zero-config port auto-probing (`:1234`, `:11434`, `:11234`, `:8000`, `:8080`) and `LiteLLMCloudAdapter` / `OpenAICloudAdapter` fallback |
| Cross-platform embeddings | Centralized `EmbeddingSpec` family prompt formatting (`purpose="document"\|"query"\|"raw"`), `VaultEmbeddingLock`, and optional multi-arch CPU `--embeddings` sidecar (`services/embeddings/compose.yml`) |
| BYOC Judge & Decision Matrix | Optional `JudgeRuntime` + `POST /provider/judge` (`JUDGE_BASE_URL`, `JudgeSpec`, KV-prefix single-slot batching, `logprobs` calibration, selective `<think>` escalation, ADR-0010) |
| Model safety | Token budget allocation and context truncation before provider calls |
| Persona | Reads `sentinel/persona.md` from Obsidian at startup and per message, with fallback only when the vault is unreachable |
| Containerized Obsidian | Opt-in `--profile obsidian` (`lscr.io/linuxserver/obsidian` Selkies) + `--profile obsidian-proxy` (`alpine/socat`) sidecar, HTTP healthcheck, and external bind-mount, named-volume, or NFS/CIFS storage layouts (`services/obsidian/compose.yml`, `docs/deploy/docker-compose.obsidian-volumes.yml`) |
| Self profile | `GET /self/profile/status` and admin-gated `POST /self/profile` for `self/` onboarding |
| Recall | `Recall` + `SemanticRecall` sidecar index (`ops/sweeps/embedding-index.json`) with cold-start monotonic fix, typed `SessionSummary`, tunable `RetentionPolicy`, and `MUSIC_AMBIENT_RECALL_ENABLED` opt-in gate (`RCL-01`) |
| Note filing & inbox | Best-effort chat note filing via note classifier; `GET /inbox`, `POST /inbox/classify`, `POST /inbox/discard`, `POST /note/classify` |
| Vault sweep | Admin-gated dry-run/live sweep (`POST /vault/sweep/start`, `GET /vault/sweep/status`) coordinated by `VaultJobs` (`TaskRunner` strong task retention) with dry-run duplicate preview, runtime model readiness checks, and `music/` default protection in `sweep_skip_prefixes` and `protected_namespaces` |
| Note-quality schema + graph | `_schema`/claim-title/wikilink checks, `links-index.json`, and `GET /vault/graph`, `/vault/stats`, `/vault/check` |
| 6 Rs pipeline | Background Record → Reduce → Reflect → Reweave → Verify → Rethink orchestration via `POST /vault/pipeline/start` and `GET /vault/pipeline/status` (`VaultJobs`) |
| Vault migration | Admin-gated one-shot flat-7 → PARA/ops cutover via `POST /vault/migrate/*` (`VaultJobs`) with Track B lock handoff and atomic rollback |
| Module gateway | Module registration (`POST /modules/register`), listing (`GET /modules`), and authenticated `GET`/`POST` proxying under `/modules/{name}/{path}` |
| Shared gateways | `POST /embeddings` passthrough and `POST /provider/complete` completion gateway for modules |
| Security & browser access | Prompt-injection filtering, `OutputScanner`, `APIKeyMiddleware`, and CORS + Private Network Access middleware |
| Runtime diagnostics | `GET /health`, `GET /status`, and `GET /context/{user_id}` |

---

## Discord Interface (`v0.8.0`)

| Area | Features |
|---|---|
| Channel-Scoped Personalities & Surface Routing | `SurfaceRouter` per-channel domain gating (`/vault`, `/pf`, `/music`, `/sen`, `/channel`), `/channel` (`bind`, `status`, `unbind`, `list`) Modals V2 administration, and `DiscordWebhookDeliveryAdapter` (`Sentinel Persona Relay` Webhooks with `ui.LayoutView` fallback, ADR-0012) |
| Global slash roots | Five domain-grouped roots (`/sen`, `/vault`, `/music`, `/pf`, `/channel`) with guild + user install (`allowed_installs` / `allowed_contexts`) and zero-intent baseline — including `/pf foundry search\|summarize`, `/pf stats`, and `/music listens\|enrich\|discogs\|want\|recs` |
| Progress reaction lifecycle | Fail-soft `MessageReactionLifecycle` (`👀` seen → `🧠` thinking → `✍️` writing → clear, `❌` on error) on DMs, `@Sentinel` mentions, and `/sen` thread replies |
| Message context menus | `Capture to Vault`, `Ask Sentinel`, and `Log to PF2e Session` under right-click **Apps** |
| Components V2 & Modals V2 | `ui.LayoutView` (`IS_COMPONENTS_V2`) with `SAFE_TEXT_BUDGET = 3600` overflow to `sentinel-response.md`; Modals V2 for onboarding, inline replies, and 20 MiB `FileUpload` NPC import |
| Signed `ActionToken` buttons | Stateless HMAC-SHA256 `Reply` and `Reply in Scene` buttons (`<= 100` bytes) with actor binding and expiry |
| Intent resilience | `DISCORD_MESSAGE_CONTENT=auto` automatically falls back to `message_content=False` on Gateway `4014`; `DISCORD_DEV_GUILD_ID` enables instant guild command sync |
| Legacy thread & colon dispatch | Phase 1 compatibility for `:subcommand`, `:pf`, `:music`, and `:plugin:*` inside `/sen` threads when `has_message_content=True` |
| Foundry notifications | Internal HTTP notification listener (`8001`) with `get_partial_messageable` fallback for obfuscated/uncached channels |

---

## Pathfinder 2e Module (`v1.4.0`)

The Pathfinder module registers with Sentinel Core as `pathfinder` and runs under the Docker Compose profile `pf2e`.

| Area | Features |
|---|---|
| Phase 1 RPG seam | `VaultNamespace`, `RulesetAdapter`, `Pf2eAdapter`, `GenericNarrativeAdapter`, and `GameSystemRegistry` (`app/rpg_system.py`), routing all Vault paths through `PF2E_NAMESPACE` with 100% backward compatibility ([Architecture Plan](../plans/RPG-MODULE-AND-CHAT-STATS.md)) |
| NPC profiles | Create, update, show, relate, and bulk-import NPCs into `mnemosyne/pf2e/npcs/` |
| NPC outputs | Foundry actor JSON export, Midjourney token prompt, token image upload, structured stat block, printable PDF stat card |
| Dialogue | In-character NPC dialogue through `:pf npc say`, including multi-NPC scenes and recent thread history |
| Monster harvest | PF2e monster component reports with Medicine DCs, craftable outputs, Crafting DCs, and value estimates |
| Rules lookup & cache | PF2e Remaster rule query (`rapidfuzz>=4.0.1`), multi-rule BYOC Decision Matrix (`RULE_VERIFICATION_MODE`, bounded 1-pass revision, Discord `Rule Check` badge), cached topic listing, cached ruling display, and recent history |
| Session notes | Start, show, and end session notes under `mnemosyne/pf2e/sessions/` with recap support |
| Archive ingest | Admin-only PF2e archive import (plus deprecated `:pf cartosia` alias) with path containment guards |
| Foundry VTT integration | Static client assets (`/foundry/static`, `sentinel-connector` `v1.1.0`), `SentinelNpcImporter`, event bridge, Foundry v11 + v12+ (`style` + `rolls[]`) chat classification, idempotent chat-log projection with path containment guards, timeline search/summarize (`POST /foundry/search`, `/foundry/summarize`), and NPC attribution confidence scoring |
| Foundry chat stats & Bard's Tally | 3-layer `CampaignStats` ledger (`mnemosyne/pf2e/stats/campaign-ledger.md`) with `speaker.actor` alias unification, non-reverted `appliedDamage`, XP normalization, `POST /foundry/stats`, `POST /foundry/stats/rebuild` (`include_imported=True`), `WR-07` Bard's Tally narration, and `/pf stats` / `:pf stats` |
| Per-player memory | Player onboarding, note, ask, NPC knowledge, recall, todo, style, canonize, and cancel flows isolated under `mnemosyne/pf2e/players/{slug}/` |

---

## Music Module (`v0.7.0`)

The Music module registers with Sentinel Core as `music` and runs under the Docker Compose profile `music` (42 shipped requirements).

| Area | Features |
|---|---|
| Service & health | FastAPI service (`music-module`) with startup registration, 30s heartbeat, and `GET /healthz` |
| Practice & lesson logging | `POST /practice/log` and `POST /lesson/log` (`LOG-01..07`) writing structured notes with deterministic piece slugging, collision-safe paths, routine linking, and DAW/audio metadata |
| Idea capture | `POST /idea/capture` (`IDEA-01..03`) writing structured idea notes with wikilinks, DAW metadata, and discovery context |
| History & streaks | Deterministic `POST /history/piece`, `POST /history/window`, and `GET /history/summary` (`HIST-01..04`) |
| Routines & multi-week plans | Phase 52 `AI-SPEC.md`, deterministic pedagogy allocator, multi-week progressive plans (`POST /routine/plan`), ratings feedback loop (`POST /routine/feedback`), `POST /routine/build`, and `GET /routine/list` (`RTN-01..07`) |
| Discovery (ListenBrainz & Discogs) | Feature-flagged (`MUSIC_LISTENBRAINZ_ENABLED`, `MUSIC_DISCOGS_ENABLED`) fail-soft `15s`-timeout ListenBrainz poller/enrichment, Discogs wantlist + release lookup, album-title/`master_id` deduplication, round-robin seeding (up to 8 listens), two-stage Discogs `style`/`genre` related-artist discovery (`sort=have`, excluding listened albums/artists and `Various`), and `/music listens\|enrich\|discogs\|want\|recs` |
| Audio, metronome & transcription | Pure-Python WAV metronome click grid & tap-tempo (`POST /audio/metronome/grid`, `/audio/metronome/tap`), YIN pitch tuner & built-in presets (`POST /audio/tuner/analyze`, `GET /audio/tuner/presets`), WAV DSP analysis (`POST /audio/analyze`), and Goertzel chromagram + K-S key + ABC transcription (`POST /audio/transcribe`) (`AUDIO-01..04`) |
| DAW integration | Ableton (`.als`), REAPER (`.rpp`), and JSON DAW project parser with plugin extraction (`POST /daw/parse`) and vault note linking (`POST /daw/link`) (`DAW-01..02`) |
| Gamification & goals | Streak/XP/level report (`GET /gamification/report`), piece and routine achievement badges (`GET /gamification/badges`), and persistent markdown goals under `music/goals/` (`GET`/`POST /gamification/goals`, `POST /gamification/goals/update`) (`GAME-01..02`) |
| Vault integration | Direct `ObsidianClient` (`sentinel-shared`) seeding a zero-orphan 4-note `_schema` hub mesh under `music/` and trailing `_schema` blocks on all generated notes |
| Sweep protection | `music/` protected by default in Sentinel Core `sweep_skip_prefixes` and `protected_namespaces` (`MUS-03`) |

---

## Shared Library & Security

| Area | Features |
|---|---|
| `sentinel-shared` (`v0.2.2`) | `SentinelCoreClient` (`complete()`, `embed()`, `judge()`), `judge_contract` (`JudgePort`, `JudgeRequest`, `JudgeVerdict`), `ObsidianClientCore` + mixins, and `graph_check` |
| Apple Messages bridge | Tier-2 macOS-native bridge (`interfaces/imessage/bridge.py`), disabled by default |
| Security tooling | `pentest-agent` + `ofelia` scheduler included in `docker-compose.yml`; 41-case `jailbreak_baseline.py` suite |

---

## Planned / Future

- **Coder Interface (`v0.7.0`):** Parallel coding-agent workspace
- **Personal Finance (`v0.8.0`):** OFX import, categorization, budgets
- **Stock Trader (`v0.9.0`–`v0.10.0`):** Paper and opt-in live trading via Alpaca
