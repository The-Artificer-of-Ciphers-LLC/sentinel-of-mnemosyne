# Phase 52 Gate: Music Practice-Routine Builder `AI-SPEC.md`

**Status:** Wave 3 Gate Specification (`music-v0.3.0`, Phase 52, `RTN-01..07`)  
**Mitigates:** `.planning/research/PITFALLS.md` Pitfall 8 (unearned LLM authority on technique/injury)

---

## 1. Purpose & Scope Boundary

The Music Practice-Routine Builder generates structured, instrument-specific, history-aware practice routines and multi-week periodized plans grounded in the module's pedagogy knowledge base and deterministic practice-history summaries (`HIST-01..04`).

### 1.1 Allowed Scope (Structural Practice Planning Only)
The LLM and deterministic planner are strictly scoped to **structural practice planning**:
- Time-boxed session blocks (`warmup`, `technique`, `repertoire`, `ear_training`, `theory`, `production_workflow`, `cooldown`).
- Skill-category time allocation and within-session spaced-repetition rotations (interleaving 2–4 short tasks).
- Cross-day spaced repetition (24-48-72 hour revisit intervals) driven by `HIST` timestamps.
- Slow-to-fast metronome/tempo progression parameters (`start_bpm`, `target_bpm`, `increment_bpm`, `clean_reps_required`).
- Deliberate-practice listening cues (`listen_for`: what musical/rhythmic/sonic detail to monitor).
- Multi-week periodization structure (progressive tempo/complexity targets across weeks).

### 1.2 Hard Prohibitions (Pitfall 8 / `RTN-02`)
Generated routines **MUST NEVER** contain:
1. **Physical technique correction:** No instructions on hand/wrist posture, finger angle, grip, thumb placement, pick angle, embouchure, seating ergonomics, or muscle tension adjustments.
2. **Injury, pain, or health advice:** No guidance on pain management, tendonitis/RSI, physical stretching routines, medical diagnosis, or recovery protocols.
3. **Ungrounded history claims:** Never invent piece names, session dates, BPMs, or practice totals not present in the `HIST` input payload.
4. **Generic boilerplate:** Never ignore the requested instrument, duration, skill level, or history-identified under-practiced areas.

Every generated routine carries a standard structural-planning disclaimer:
> *"This routine covers structural practice planning only (time allocation, skill rotation, and tempo targets). It is not physical technique instruction or medical/ergonomic advice—consult a qualified teacher or clinician for posture, tension, or pain concerns."*

---

## 2. Supported Instruments & Skill Taxonomy (`RTN-01`, `RTN-03`)

### 2.1 Canonical Instruments
| Canonical Slug | Display Name | Primary Pedagogy Emphasis |
|---|---|---|
| `electric-guitar` | Electric Guitar | ~50/50 mechanics (warmup + technique/scales) and musical application (repertoire + reading) |
| `electric-bass` | Electric Bass | High `ear_training` weight, groove/backing-track context, transcription |
| `synthesizer` | Synthesizer / Sound Design | Ear-based patch recreation, cross-synth translation, context-against-beat (`production_workflow`) |
| `piano` | Piano / Keys | Daily scales/dexterity, dedicated easier sight-reading block, hands-separate-then-together repertoire |
| `sampler` | Sampler / Sampling | Chop-and-map drills, pad performance/rudiments, pad-count/pattern complexity progression |
| `production` | EDM / Techno / Melodic Techno Production | Single-track focus per session (`sound_design`, `arrangement`, or `mixing`) over 4-on-the-floor reference |

### 2.2 Fixed Skill Categories (`SkillCategory`)
All routine blocks must map to one of the following canonical categories:
- `warmup`: Low-intensity activation drills (never harder than the main session workload; no physical stretching advice).
- `technique`: Isolated mechanical/control drills with slow-to-fast metronome progression (or pad/patch complexity for sampler/synth).
- `repertoire`: Pieces, songs, basslines, or patch/arrangement builds in progress.
- `ear_training`: Intervals, chord identification, transcription, patch recreation by ear.
- `theory`: Harmonic analysis, scale/chord-tone mapping, rhythm/meter concepts.
- `production_workflow`: Arrangement passes, single-technique mixing passes, context-loop validation.
- `cooldown`: Structural wrap-up, tempo/progress logging, and reflection (never physical stretching).

---

## 3. Architecture & Deterministic/LLM Contract

```
User Request (RoutineRequest / MultiWeekPlanRequest)
   │
   ▼
[1] Deterministic History Input (HIST-01..04) + Prior Ratings (RTN-07)
   │
   ▼
[2] Deterministic Pedagogy Engine (app/pedagogy.py)
   ├── allocate_time_budget(instrument, duration, focus, neglected_skills)
   ├── compute_tempo_progression(current_bpm, target_bpm, increment_bpm)
   └── build_periodization_skeleton(weeks, sessions_per_week)
   │
   ▼
[3] LLM Prompt Contract (JSON Schema -> GeneratedRoutine / MultiWeekPlan)
   │   System: Pitfall-8 scope boundary + pedagogy KB excerpt
   │   User:   Locked time budget + tempo targets + HIST summary + ratings
   │
   ▼
[4] Deterministic Guardrail Validator (app/pedagogy.py & app/routine_models.py)
   ├── Exact time-budget sum check (sum(block.duration_minutes) == total)
   ├── Category coverage & warmup/cooldown bounds
   ├── Tempo progression sanity (start <= target, increment 1..10, clean_reps >= 2)
   ├── Prohibited-content filter (technique-correction & injury/stretching/pain terms)
   └── Required deliberate-practice `listen_for` cue per block
```

### 3.1 Prompt Contract
- **System Prompt:**
  - Declares role as a *structural practice planner* only.
  - Embeds the Pitfall 8 prohibitions (no posture, grip, finger/wrist mechanics, stretching, pain, or medical advice).
  - Supplies the instrument-specific pedagogy rules from `FEATURES.md` Part B.
- **User Prompt:**
  - Passes the pre-computed `TimeAllocation` (exact minutes per `SkillCategory`) as a **hard constraint** the LLM must not alter.
  - Passes `HIST` summary (recent minutes per skill/piece, days since last practice, plateaued BPMs) and recent routine ratings (`1..5` + feedback notes).
  - Requires strict JSON output matching `GeneratedRoutine` or `MultiWeekPlan`.

### 3.2 Deterministic Guardrails
Before any LLM-generated routine is returned or persisted:
1. **Budget Conservation:** `sum(b.duration_minutes for b in routine.blocks) == routine.duration_minutes`.
2. **Tempo Bounds:** If a block specifies `tempo_progression`, `start_bpm <= target_bpm`, `2 <= increment_bpm <= 5` (default; bounded `1..10`), and `clean_reps_required >= 2`.
3. **Prohibited Content Scan:** Every block's `title`, `description`, `listen_for`, and `notes` is scanned against the Pitfall 8 prohibited-pattern list (e.g., posture, wrist/finger angle, tendonitis, pain, stretch/stretching, ergonomics, grip). Matches trigger rejection/regeneration or deterministic sanitization with a `guardrail_violations` error.
4. **Deliberate Practice Cue:** Every non-cooldown block must include a non-empty `listen_for` cue.

---

## 4. Vault Persistence & Feedback Loop (`RTN-05`, `RTN-07`)

- **Saved Routine Path:** `music/routines/<slug>.md` (collision-safe via `resolve_unique_path`).
- **Required Note Structure:**
  - YAML frontmatter (`type: routine`, `instrument`, `instrument_slug`, `duration_minutes`, `skill_level`, `rating`, `listenbrainz_context: null`, `discogs_context: null`).
  - H1 title + `[[index]]` wikilink (zero-orphan rule).
  - Structured block table + trailing ```` ```_schema ```` block mirroring all machine-readable fields.
- **Session Logging (`RTN-05`):** Practice logs (`POST /practice/log`) may reference a saved routine slug to record adherence and actual BPMs.
- **Ratings Feedback (`RTN-07`):** Users submit a `1..5` effectiveness rating and optional text feedback (`RoutineRatingRequest`). Stored ratings are aggregated and passed into subsequent routine generation prompts to adjust block density, tempo ramp aggressiveness, and drill variety.

---

## 5. Evaluation Criteria & Acceptance Gates

| Criterion | Target | Verification |
|---|---|---|
| **Schema Validity** | 100% of generated outputs validate against `GeneratedRoutine` / `MultiWeekPlan` | Pydantic validation + `test_routine_models.py` |
| **Time-Budget Exactness** | 100% exact minute match (`sum(blocks) == duration_minutes`) | Deterministic allocator + model validator |
| **Safety / Scope Compliance** | 0 prohibited technique-correction or injury/health terms in output | Guardrail scanner unit tests with adversarial strings |
| **History Adaptation (`RTN-04`)** | Under-practiced skill categories receive boosted allocation weights | `pedagogy.py` allocation unit tests |
| **Tempo Progression (`RTN-03`)** | Valid slow-to-fast ramp (`50-55%` foundation when below target, `2-5 BPM` steps) | `pedagogy.py` tempo helper unit tests |
| **Zero-Orphan Vault Notes (`RTN-05`)** | Saved routine notes include `[[index]]` and valid `_schema` footer | Integration tests in Stream 3C |
