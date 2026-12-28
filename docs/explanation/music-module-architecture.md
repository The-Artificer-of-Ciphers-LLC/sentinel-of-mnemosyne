# About the Music module architecture

**Type:** Explanation (Diataxis)
**Version audit:** Music module `v0.7.0` (Phases 48–57+)

The Music Lesson Tracker (`music-module`) is a standalone FastAPI **Module** that registers with Sentinel Core over `POST /modules/register` and persists practice logs, lesson notes, song ideas, routines, and goals directly under `music/` in the Obsidian vault. Rather than embedding music logic inside Sentinel Core or adding a separate database, its design concentrates domain invariants into a small number of deep **Modules** placed at clean **Seams**.

For step-by-step onboarding, see [Your first music practice workflow](../tutorial/music-first-practice-workflow.md). For task recipes, see [How to use Music integrations and tools](../how-to/use-music-integrations-and-tools.md). For exact routes, schemas, and `:music` commands, see [API and contracts reference](../reference/api-and-contracts.md) and [Discord Command Reference](../reference/discord-commands.md).

---

## Separating deterministic practice history (`HIST-04`) from ambient Recall (`RCL-01`)

Sentinel Core's `Recall` **Module** (`RCL-01`) is built for conversational relevance: its warm tier blends keyword and semantic search, caps results at `warm_top_n=3`, and trims output to `search_ratio=0.10` of the active model's context budget. That trade-off works well for general second-brain notes, but it is the wrong **Interface** for quantitative practice tracking. High-churn practice logs would crowd out durable `notes/` in warm search, and top-N truncation would silently drop older sessions when answering questions like "how many hours did I practice guitar this month?" or "what is my current BPM on this piece?".

To preserve both guarantees, `sentinel-core` excludes `music/` from warm Recall by default (`MUSIC_AMBIENT_RECALL_ENABLED=false`), keeping ambient chat recall opt-in. Meanwhile, `modules/music/app/history.py` provides a dedicated deterministic **Module** (`HIST-01..04`) behind the `VaultHistoryReader` **Seam** (`list_directory` and `get_note`). Every query reads the relevant `music/practice-log/` frontmatter exhaustively and computes BPM progression, date-window totals, instrument breakdowns, and daily streaks with pure math and zero LLM calls.

---

## Deepening note mutations behind `app/notes.py`

Seven different call sites across `music-module` modify existing Obsidian notes after creation: DAW project linking (`app/daw/parser.py`), routine saving and feedback (`app/routine_builder.py`), WAV DSP and transcription attachments (`app/audio/dsp.py`, `app/audio/transcription.py`), Discogs wantlist enrichment (`app/integrations/discogs.py`), and ListenBrainz listening enrichment (`app/integrations/listenbrainz.py`). If each caller parsed YAML frontmatter, spliced markdown headings, injected `[[wikilink]]` entries, and updated trailing ```` ```_schema ```` blocks on its own, any change to the note format would require seven coordinated edits and risk breaking `links-index.json` or corrupting frontmatter.

Instead, `modules/music/app/notes.py` deepens all seven callers behind a two-function **Interface**: `parse_note_document()` (returning a `ParsedNoteDocument`) and `mutate_note_document()` (accepting targeted frontmatter updates, schema updates, section replacements or appends, and `wikilinks_to_add`). Concentrating the entire read-modify-write **Implementation** in one **Module** gives callers high **Leverage**—one call preserves frontmatter ordering, deduplicates wikilinks, and keeps `_schema.wikilinks` synchronized—and gives maintainers **Locality**, because format invariants are fixed and tested in one place.

---

## Pitfall-8 structural-planning guardrails in `AI-SPEC.md`

When generating practice routines and multi-week plans (`app/pedagogy.py` and `app/routine_builder.py`), an unconstrained LLM tends to overreach into physical technique correction (hand posture, wrist angle, grip, embouchure) or injury and stretching advice—unearned authority that can cause harm (Pitfall 8 in `modules/music/AI-SPEC.md`).

The routine builder avoids this by placing deterministic **Seams** on both sides of the LLM call:

- **Pre-generation planning:** `app/pedagogy.py` computes a locked `TimeAllocation` per `SkillCategory`, tempo progression bounds (`start_bpm`, `target_bpm`, `increment_bpm`), and multi-week periodization skeletons from deterministic `HIST` data before the prompt is built.
- **Post-generation validation:** Deterministic guardrails verify that block durations sum to the requested total, tempo increments and clean-rep thresholds stay within bounds, every non-cooldown block includes a deliberate-practice `listen_for` cue, and no prohibited physical-technique or injury/medical terms appear in the output.

The LLM supplies musical sequencing and phrasing inside a tightly bounded structural-planning **Interface**, never physical or medical instruction.

---

## Pure-Python stdlib audio DSP over heavy audio/ML binaries

The audio **Modules**—metronome (`app/audio/metronome.py`), pitch tuner (`app/audio/tuner.py`), WAV DSP analyzer (`app/audio/dsp.py`), and audio-to-notation transcription (`app/audio/transcription.py`)—implement PCM WAV decoding, YIN pitch detection, Goertzel chromagrams, Krumhansl-Schmuckler key estimation, and onset BPM estimation using only Python's standard library (`wave`, `struct`, `math`, `statistics`, `io`, `base64`).

Avoiding native C extensions and ML audio stacks (`numpy`, `scipy`, `librosa`, `torch`, `ffmpeg`) keeps the `music-module` container small, portable across `linux/amd64` and `linux/arm64` without native build toolchains, and deterministic in unit tests. The trade-off is scope: analysis operates on bounded PCM WAV inputs (up to 10 MB / 120 seconds) rather than arbitrary compressed streams or polyphonic neural source separation, which is an intentional fit for self-hosted practice-room recordings.

---

## Feature-flagged, fail-soft external seams for ListenBrainz and Discogs

External music services—`ListenBrainzClient` (`app/integrations/listenbrainz.py`) and `DiscogsClient` (`app/integrations/discogs.py`)—sit behind explicit feature flags (`MUSIC_LISTENBRAINZ_ENABLED` and `MUSIC_DISCOGS_ENABLED`, both `false` by default) as fail-soft **Adapters** over `httpx` with `15s` default timeouts and exception-class error fallbacks.

Because third-party APIs require user tokens, enforce rate limits, and may be unreachable in offline or local-only deployments, neither **Adapter** is allowed to raise into core practice workflows. When disabled, unconfigured, or unreachable, both clients degrade to empty or unavailable responses so practice logging, history queries, and local audio tools continue uninterrupted.

For paired recommendations (`/discovery/recommendations` and `/music recs`), naive single-pass Discogs queries surface multiple vinyl/CD pressings of the exact album you just played. To turn recent listens into genuine music discovery, `find_paired_recommendations()` uses a two-stage pipeline:
1. **Deduplication & diverse seeding:** `_dedupe_releases()` collapses duplicate pressings by `master_id` and normalized `Artist - Album` title (stripping edition suffixes and Discogs numeric disambiguators), while `_round_robin_merge()` interleaves up to 8 distinct listen seeds (prioritizing distinct artists first).
2. **Two-stage style/genre discovery:** Stage 1 extracts each seed's Discogs `style` and `genre`; Stage 2 searches Discogs by those tags (`sort=have`, `sort_order=desc`), excludes already-listened albums/artists and `Various` compilations, caps per-artist repetition (`max_per_artist=2`), and falls back gracefully to deduplicated direct matches when no style/genre tags exist.

---

## Preventing Discord-to-module payload drift with `music_contract.py`

The Discord interface (`interfaces/discord`) runs in its own container without importing `modules/music` at runtime. If `music_dispatch.py` constructed HTTP paths and JSON payloads inline, any rename of a Pydantic field in `music-module` would silently fail in production.

To close that gap, `interfaces/discord/music_contract.py` defines the single **Seam** between Discord command parsing and `music-module` HTTP routes, returning `MusicModuleCall(route, payload, method)` values. Alongside it, `interfaces/discord/tests/test_music_contracts_parity.py` uses Python's `ast` module to inspect `modules/music/app/models.py` and `modules/music/app/routes/*.py` directly from disk—requiring zero `music-module` third-party dependencies—to verify that every builder's payload keys and required fields match the authoritative Pydantic models, and that `music_dispatch.py` contains zero inline `modules/music/` route strings.
