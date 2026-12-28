# Discord Command Reference

**Type:** Reference (Diataxis)

Command reference for the Sentinel Discord interface. For setup and migration, see [How to set up and migrate the Discord bot](../how-to/setup-and-migrate-discord.md). For design rationale, see [About the Discord interaction model](../explanation/discord-interaction-model.md).

---

## Primary Surface: Global Slash Commands & Context Menus

All application commands are registered with `allowed_installs(guilds=True, users=True)` and `allowed_contexts(guilds=True, dms=True, private_channels=True)` and work without the privileged `MESSAGE_CONTENT` Gateway intent.

### 1. Global Slash Roots (5)

| Root | Subcommands / Options | Purpose |
|---|---|---|
| `/sen` | `prompt` *(required)*, `private` *(bool, optional)* | Send a prompt to Sentinel Core (ephemeral when `private: True`) |
| `/vault` | `note [content] [topic]` | Capture or classify a note into `inbox/` or `notes/` |
| | `inbox` | List and triage pending `inbox/` items |
| | `onboard` | Open the 2-step Modals V2 `self/` profile onboarding flow |
| | `stats` | Vault note counts, orphan counts, and link density |
| | `graph` | Vault hub sizes, backlinks, and orphan/triangle analysis |
| | `check` | Validate `_schema` compliance across `notes/` |
| | `ask <action> [target]` | Query second-brain state (`next`, `health`, `goals`, `reminders`, `tasks`, `learn`, `remember`, `connect`, `review`, `revisit`) |
| | `ops sweep [dry_run=True] [force=False]` | *(Admin)* Start a dry-run or live vault sweep via `VaultJobs` |
| | `ops pipeline <mode>` | *(Admin)* Run `ralph`, `full`, `reweave`, or `rethink` via `VaultJobs` |
| | `ops migrate [dry_run=True]` | *(Admin)* Run flat-7 → PARA cutover via `VaultJobs` |
| `/music` | `practice [instrument] [minutes] [pieces] [energy] [notes]` | Log a practice session |
| | `lesson [topics] [instructor] [instrument] [notes]` | Log a music lesson |
| | `idea [title] [key] [bpm] [instrument] [notes]` | Capture a musical idea |
| | `history [piece] [days]` | View piece or recent practice history |
| | `stats`, `status` | View practice totals, streaks, and Music module health |
| | `routine build <instrument> [minutes] [level] [focus]` | Generate a structured practice routine |
| | `routine list` | List saved practice routines |
| | `routine feedback <slug> <notes> [rating]` | Submit feedback on a routine |
| | `listens [count=10] [username]` | Fetch recent ListenBrainz listens and MBID recommendations |
| | `enrich <note_path> [count=5] [username]` | Attach recent ListenBrainz listens to a vault note |
| | `discogs [query] [release] [limit=10] [username]` | Query Discogs wantlist and deduplicated similar releases |
| | `want <release_id> [notes] [idea] [rating]` | Add a release to Discogs wantlist (and optionally link an idea note) |
| | `recs [count=10] [limit=10]` | Get paired ListenBrainz + style/genre-matched Discogs recommendations |
| | *(Extended commands via `:music`)* | Multi-week plans, audio, DAW, badges, and goals |
| `/pf` | `harvest <monsters>` | Generate PF2e monster harvesting DCs and craftables |
| | `npc show \| stat \| say \| create \| update \| relate \| export \| import` | Manage NPCs, generate dialogue, export Foundry JSON, or import via Modal V2 `FileUpload` |
| | `session start \| log \| undo \| show \| end` | Track PF2e session logs and recaps |
| | `rule ask \| show \| history \| list` | Query PF2e Remaster rules and inspect cached rulings |
| | `player onboard \| note \| ask \| npc \| recall \| todo \| style` | Per-player onboarding and isolated memory (`players/{slug}/`) |
| | `foundry search <query> [date_from] [date_to] [limit=10]` | Search imported Foundry chat logs |
| | `foundry summarize [query] [date_from] [date_to] [limit=20]` | Summarize imported Foundry chat logs |
| | `stats [player] [bard=False]` | Show Foundry campaign/player statistics and optional Bard's Tally |
| | `admin ingest \| foundry-import` | *(Admin)* Archive ingest and Foundry chat-log import |
| `/channel` | `bind` | *(Admin)* Open a Modals V2 form to bind the current channel to a `domain_id`, `persona_id`, and `arscontexta` dimensions |
| | `status` | Show the current channel's resolved `domain_id`, `persona_id`, `display_name`, and `access_mode` |
| | `unbind` | *(Admin)* Remove the current channel's explicit domain binding |
| | `list` | List bound channels in the current server |

### 2. Message Context Menus (3)

Right-click (or long-press) any Discord message → **Apps**:

| Context Menu | Action |
|---|---|
| `Capture to Vault` | Sends the target message text to Sentinel's note intake |
| `Ask Sentinel` | Sends the target message to `/sen` for analysis or response |
| `Log to PF2e Session` | Appends the target message to the active Pathfinder 2e session log |

### 3. Direct Messages, `@Sentinel` Mentions, Progress Reactions & Interactive Buttons

- **Bot DMs and `@Sentinel` mentions:** Route straight to Sentinel Core chat without requiring `MESSAGE_CONTENT`.
- **Fail-soft progress reactions (`MessageReactionLifecycle`):** On DMs, `@Sentinel` mentions, and `/sen` thread replies, the bot adds and clears status reactions (`👀` seen → `🧠` thinking → `✍️` writing → cleared on reply, or `❌` on error). Missing `Add Reactions` permissions fail soft without blocking the reply. Slash commands use Discord's native deferred thinking state instead.
- **Inline buttons (`Reply`, `Reply in Scene`):** Open Modals V2 for follow-up input and carry a signed stateless `ActionToken`.

### 4. Per-Channel Domain Gating (`SurfaceRouter`)

`SurfaceRouter` resolves the channel's `ChannelBinding` via `GET /channels/resolve` before dispatching commands:

| Command prefix | `second_brain` | `pathfinder` | `music` | Unbound `general` (guild) | DM (`workspace_id=None`) |
|---|---|---|---|---|---|
| `/sen` (`sen.*`) | Allowed | Allowed | Allowed | Allowed | Allowed |
| `/channel` (`channel.*`) | Allowed | Allowed | Allowed | Allowed | Allowed |
| `/vault` (`vault.*`) | Allowed (owner-only) | Blocked (ephemeral redirect) | Blocked (ephemeral redirect) | Blocked (ephemeral redirect) | Allowed (owner) |
| `/pf` (`pf.*`) | Blocked (ephemeral redirect) | Allowed | Blocked (ephemeral redirect) | Allowed only if no `pathfinder` channel is bound in the guild | Allowed (if unbound) |
| `/music` (`music.*`) | Blocked (ephemeral redirect) | Blocked (ephemeral redirect) | Allowed | Allowed only if no `music` channel is bound in the guild | Allowed (if unbound) |

### 5. Persona Delivery (`DiscordWebhookDeliveryAdapter` vs `LayoutView`)

- **Webhook delivery:** Non-ephemeral guild channel replies with a resolved `persona_name` post via a cached channel Webhook named `Sentinel Persona Relay`, setting `username` (up to 80 chars) and `avatar_url` from `ResponseEnvelope`.
- **`ui.LayoutView` fallback:** DMs, user-installed contexts (`is_user_install=True`), ephemeral responses, channels without `Manage Webhooks`, or failed Webhook sends fall back to `channel.send(view=..., files=...)` using `ui.LayoutView` (`IS_COMPONENTS_V2`).

### 6. Components V2, Modals V2 & `ActionToken` Limits

| Constraint | Value | Notes |
|---|---|---|
| Components V2 ceiling | `40` components, `4,000` chars | Rendered via `ui.LayoutView` (`IS_COMPONENTS_V2`) |
| Text overflow threshold | `SAFE_TEXT_BUDGET = 3600` chars | Larger replies place a summary in-message and attach `sentinel-response.md` |
| Modals V2 fields | `1`–`5` `Label` fields | Used for onboarding, inline replies, and NPC import |
| Modal `FileUpload` cap | `20 MiB` | Used by `/pf npc import` |
| `ActionToken` `custom_id` | `<= 100` UTF-8 bytes | Format `v1\|<action_id>\|<params>\|a=<actor_id>\|e=<exp>\|<sig12>`, HMAC-SHA256 signed (PBKDF2 from `DISCORD_ACTION_SECRET` or `SENTINEL_API_KEY`) |

---

## Legacy Surface: Colon-Prefix & Thread Dispatch (Phase 1 Compatibility)

When `MESSAGE_CONTENT` is enabled (`DISCORD_MESSAGE_CONTENT=auto` with Portal intent enabled, or `enabled`), the bot also dispatches `:`-prefixed commands inside `/sen` threads:

- `:<subcommand>` — second-brain capture/recall verbs documented in [/sen Subcommands](#sen-subcommands).
- `:pf <noun> <verb> ...` — Pathfinder 2e module commands (`npc`, `harvest`, `rule`, `session`, `ingest`, `cartosia`, `foundry`, `player`, `stats`).
- `:music <subcommand> ...` — Music module commands (`help`, `status`, `practice`/`log`, `lesson`, `idea`, `history`, `stats`/`streak`, `routine`, `routines`, `listens`, `enrich`, `discogs`, `want`, `recs`, `metronome`, `tap`, `tuner`, `audio`, `daw`, `badges`, `goals`/`goal`).
- Plain text (no `:` prefix) inside a `/sen` thread — routed straight to the AI for free-form conversation.

---

## /sen Subcommands

Type these inside a `/sen` thread, prefixed with `:`. Most expect no arguments and dispatch to the Sentinel's second-brain agent in `sentinel-core`. Argless verbs return whatever the Sentinel's response agent produces — exact wording varies. Verbs that require arguments return a usage hint when called bare.

Special verb: `:pf <noun> <verb> ...` is documented separately under [Pathfinder 2e Commands](#pathfinder-2e-commands).

### Standard verbs

| Verb | Args | Purpose |
|------|------|---------|
| `:help` | — | List all subcommands grouped by category |
| `:capture <text>` | required | Extract insights from source material; route to `inbox/` |
| `:onboard` | admin | Guided multi-step dialog to populate `self/` profile files (`identity.md`, `methodology.md`, `goals.md`, `relationships.md`) |
| `:seed <text>` | required | Drop raw content into `inbox/` with zero processing |
| `:next` | — | Surface what to work on next based on vault state |
| `:health` | — | Vault health: orphan notes, stale goals, neglected gear |
| `:goals` | — | Show current active goals |
| `:reminders` | — | Show current time-bound reminders |
| `:ralph` | — | Batch-process the inbox queue (Reduce + Reflect) |
| `:pipeline` | — | Run the full 6 Rs pipeline (Record → Reduce → Reflect → Reweave → Verify → Rethink) |
| `:reweave` | — | Backward pass: update older notes with recent vault additions |
| `:check` | — | Validate `_schema` compliance across all `notes/` files |
| `:rethink` | — | Review accumulated observations and tensions; triage each |
| `:refactor` | — | Alias for `:rethink` (D-09 synonym) — review accumulated observations and tensions; triage each |
| `:tasks` | — | Show the `ops/queue/` task queue |
| `:stats` | — | Vault metrics: note count, orphan count, link density, hub sizes |
| `:graph [query]` | optional | Graph analysis — orphans, triangles, density, backlinks |
| `:learn <topic>` | required | Research a topic and grow the knowledge graph |
| `:remember <observation>` | required | Capture an operational observation to `ops/observations/` |
| `:connect <note title>` | required | Find connections for a note; add wikilink to hub MOC |
| `:review <note title>` | required | Verify note quality (claim title, schema, wikilinks) |
| `:revisit <note title>` | required | Revisit and update an old note |
| `:note <content>` *or* `:note <topic> <content>` | required | Capture a classified note. Closed-vocab topics: `learning`, `accomplishment`, `journal`, `reference`, `observation`, `noise`, `unsure` |
| `:inbox` | — | List unclassified inbox entries |
| `:inbox classify <n> <topic>` | required | Classify inbox entry `n` with the given topic |
| `:inbox discard <n>` | required | Discard inbox entry `n` |
| `:vault-sweep` | admin | Trigger a sweep over `inbox/` and reclassify (admin only — set `SENTINEL_ADMIN_USER_IDS` in env) |
| `:vault-sweep status` | admin | Show in-flight or last sweep status |
| `:vault-sweep dry-run` | admin | Sweep without persisting changes |
| `:vault-sweep force` | admin | Sweep and force reclassification of everything |
| `:migrate` | admin | Preview the flat-7 → PARA/ops data migration (dry-run; default) |
| `:migrate status` | admin | Show in-flight or last migration status |
| `:migrate live` | admin | Execute the one-shot live cutover (requires the explicit `live` verb) |

`:migrate` mirrors `:vault-sweep` and is gated by `SENTINEL_ADMIN_USER_IDS`. Bare `:migrate` and `:migrate dry-run` both preview the migration with zero vault writes; only `:migrate live` mutates the vault, and it requires the explicit `live` verb — stricter than `:vault-sweep`, whose bare form is already live. A live run backfills existing `journal/` and `accomplishments/` content into `ops/` and folds `learning/` and `references/` into born-compliant `notes/` files, preserving wikilinks and rolling back atomically on failure. It is a one-shot cutover, not a routine command.

**Usage patterns**

```
/sen :help
→ Shows the full subcommand list grouped by Standard / Plugin.

/sen :capture I read that PF2e Strike action targets AC by default.
→ Capture this insight to my inbox/ for processing: I read that PF2e Strike action targets AC by default.
  (the agent processes and replies)

/sen :next
→ Returns the agent's recommendation for what to work on next.

/sen :note learning Discord adapter→route contract drift is invisible to mocked unit tests.
→ Routes the content with topic=learning into the classified-note pipeline.
```

When a required-argument verb is called bare, the bot replies with a usage hint, e.g.:

```
/sen :capture
→ Usage: `:capture <text>` — provide something to capture.
```

### Plugin verbs (`:plugin:*`)

The `:plugin:*` family addresses the Sentinel's methodology layer (the "second-brain" framework itself), separate from your day-to-day notes.

| Verb | Args | Purpose |
|------|------|---------|
| `:plugin:help` | — | Contextual guidance on commands and when to use each |
| `:plugin:health` | — | Full vault diagnostics (orphan notes, dangling wikilinks, hub coherence, stale content) |
| `:plugin:ask <question>` | required | Query the methodology knowledge base |
| `:plugin:architect` | — | Research-backed advice for vault evolution |
| `:plugin:setup` | — | Create the initial vault structure (`self/`, `notes/`, `ops/`, `inbox/`, `templates/`) |
| `:plugin:tutorial` | — | Interactive walkthrough of the second-brain system |
| `:plugin:upgrade` | — | Check for methodology improvements |
| `:plugin:reseed` | — | Principled vault restructuring |
| `:plugin:add-domain <domain>` | required | Extend vault with a new domain area |
| `:plugin:recommend` | — | Architecture advice for the current vault state |

Bare invocation of arg-required plugin verbs returns the matching usage hint (e.g. ``Usage: `:plugin:ask <question>` — query the methodology knowledge base.``).

---

## Pathfinder 2e Commands

`:pf <noun> <verb> ...` — type these inside a `/sen` thread. The `pf2e` module must be running (`./sentinel.sh --discord --pf2e up -d`). The parser requires both a noun and a verb; bare `:pf` and `:pf <noun>` return usage hints.

Eight nouns are registered: `npc`, `harvest`, `rule`, `session`, `ingest`, `cartosia`, `foundry`, `player`. Unknown nouns reply with `Unknown pf category \`<noun>\`. Currently supported: ...`.

### `:pf npc`

NPC CRUD plus exports, token tooling, stat blocks, and dialogue. NPCs persist as YAML-frontmatter notes under `mnemosyne/pf2e/npcs/{npc_slug}.md`.

#### `:pf npc create <name> | <description>`

Generates an NPC profile (ancestry, class, level, stats, personality, backstory) from a free-text description and writes it to the vault.

```
:pf npc create Varek | Wiry tiefling locksmith with a grudge against the city watch.
→ NPC **Varek** created.
  Path: `mnemosyne/pf2e/npcs/varek.md`
  Ancestry: tiefling | Class: rogue | Level: 4
```

Empty name returns ``Usage: `:pf npc create <name> | <description>` ``.

#### `:pf npc update <name> | <correction>`

Surgical PATCH against the NPC's frontmatter — does not overwrite prose sections. The correction is free-text; the LLM resolves which fields to change.

```
:pf npc update Varek | Bump him to level 6 and switch ancestry to half-elf.
→ NPC **Varek** updated. Fields changed: level, ancestry
```

Empty name *or* empty correction returns ``Usage: `:pf npc update <name> | <correction>` ``.

#### `:pf npc show <name>`

Render a multi-line summary embed for an existing NPC.

```
:pf npc show Varek
→ **Varek** (Level 4 tiefling rogue)
  *Wiry, watchful, slow to trust.*
  Grew up in the alley sweeps of Westgate; lost his sister to a
  press-gang and now runs a small fence shop as cover...
  AC 19 | HP 52 | Fort 8 Ref 12 Will 9
  Relationships: Mira (ally), Captain Halrick (enemy)
  *Mood: neutral | mnemosyne/pf2e/npcs/varek.md*
```

Empty name returns ``Usage: `:pf npc show <name>` ``.

#### `:pf npc relate <npc-name> | <relation> | <target-npc-name>`

Add a relationship row to the NPC's frontmatter. The `<relation>` must be one of the project's valid relation types (e.g. `ally`, `enemy`, `rival`, `mentor`, `family` — the bridge injects the canonical set).

```
:pf npc relate Varek | ally | Mira
→ Relationship added: **Varek** ally **Mira**.
```

Invalid relation returns ``\`<relation>\` is not a valid relation type. Valid options: <list>``.

Missing parts returns the usage hint.

#### `:pf npc import` (attach a Foundry actor list JSON)

Bulk-import NPCs from a Foundry world export. Attach the JSON file as a reply in the thread.

```
:pf npc import   (with foundry-actors.json attached)
→ Imported **12** NPC(s).
  Skipped (already exist): Varek, Halrick
```

No attachment returns ``Usage: `:pf npc import` — attach a Foundry actor list JSON file as a reply in this thread.``.

#### `:pf npc export <name>`

Returns a Foundry-importable PF2e actor JSON file as a Discord attachment.

```
:pf npc export Varek
→ (file attachment: varek.json)
  Foundry actor JSON for **Varek**:
```

Empty name returns ``Usage: `:pf npc export <name>` ``.

#### `:pf npc token <name>`

Returns a Midjourney `/imagine` prompt as plain text — copy/paste it into your Midjourney workflow.

```
:pf npc token Varek
→ /imagine prompt: portrait of a wiry tiefling rogue, alley shadows,
  ar 2:3 — locksmith's tools at belt, watchful expression, ...
```

Empty name returns ``Usage: `:pf npc token <name>` ``.

#### `:pf npc token-image <name>` (attach the Midjourney PNG)

Once Midjourney has produced the image, attach the PNG as a reply with the command. The image is stored alongside the NPC profile and embedded in the PDF stat card.

```
:pf npc token-image Varek   (with varek.png attached)
→ Token image saved for **Varek** (124387 bytes) → `mnemosyne/pf2e/tokens/varek.png`.
  Run `:pf npc pdf Varek` to see it embedded in the stat card.
```

No attachment returns a usage hint scoped to the named NPC. Non-image attachment returns ``Expected an image attachment (got `<content_type>`). Midjourney exports PNG — re-attach the PNG and try again.``.

#### `:pf npc stat <name>`

Render the NPC stat block as a Discord embed (AC, HP, saves, attacks).

```
:pf npc stat Varek
→ (Discord embed rendered by build_stat_embed — AC, HP, Fort/Ref/Will, attacks, skills)
```

#### `:pf npc pdf <name>`

Returns a printable PDF stat card as a Discord attachment.

```
:pf npc pdf Varek
→ (file attachment: varek-statcard.pdf)
  PDF stat card for **Varek**:
```

#### `:pf npc say <Name>[,<Name>...] | <party line>`

In-character dialogue. One name → one NPC reply. Multiple comma-separated names → a multi-NPC scene where each NPC replies in their own voice. The bot reads back recent thread history (up to 50 messages) so dialogue stays in scene.

```
:pf npc say Varek | The guards are at your door — talk fast.
→ (rendered dialogue from Varek with mood/voice from his profile)

:pf npc say Varek, Mira | We need to vanish before sunrise.
→ (multi-NPC scene — distinct replies from each)
```

Missing pipe separator returns ``Usage: `:pf npc say <Name>[,<Name>...] | <party line>` ``.

### `:pf harvest`

Returns a harvest report for one or more monster names: components, Medicine DCs, craftable potions/poisons/armour with Crafting DCs and PF2e gp/sp/cp values. The render is a Discord embed.

```
:pf harvest Boar
→ (Discord embed: components, Medicine DCs, craftables)

:pf harvest Boar,Wolf,Orc
→ (aggregated multi-monster report)

:pf harvest Giant Rat
→ (single monster, multi-word name)
```

Bare `:pf harvest` returns ``Usage: `:pf harvest <Name>[,<Name>...]` ``.

For monsters not in the harvest tables, components are AI-generated and flagged `[GENERATED — verify]`.

### `:pf rule`

Rules lookups against the PF2e Remaster corpus. Free-text questions are supported
directly after `:pf rule`; the named verbs are `query`, `list`, `show`, and
`history`.

#### `:pf rule query <question>`

Look up a rule. Returns a Discord embed with the ruling, marker (`[SOURCED]` / `[GENERATED — verify]`), and citation.

```
:pf rule query Does Sneak Attack work on grabbed targets?
→ (embed with ruling text, marker, source citation)

:pf rule Does Sneak Attack work on grabbed targets?
→ (same query path, with the question beginning immediately after `rule`)
```

Bare `:pf rule query` (or bare `:pf rule`) returns
``Usage: `:pf rule <question>` | `:pf rule show <topic>` | `:pf rule history [N]` | `:pf rule list` ``.

#### `:pf rule list`

List all rule topics that have cached rulings.

```
:pf rule list
→ **Rule topics with cached rulings:**
  • `sneak-attack` (3 rulings, last active 2026-05-07T13:22:01)
  • `grappled` (1 rulings, last active 2026-05-04T08:11:44)
  • ...
```

Empty cache returns `_No rulings cached yet._`.

#### `:pf rule show <topic>`

Show every cached ruling under a topic slug.

```
:pf rule show sneak-attack
→ **Rulings under `sneak-attack`** (3):
  • `a1b2c3d4` — Does Sneak Attack work on grabbed targets? [SOURCED]
  • `e5f6a7b8` — Can a familiar trigger Sneak Attack? [GENERATED — verify]
  • ...
```

Empty topic returns ``Usage: `:pf rule show <topic>` ``. Unknown topic returns ``_No rulings under \`<topic>\`._``.

#### `:pf rule history [N]`

Recent rulings ordered by reuse time. Default N=10, max N=50.

```
:pf rule history 5
→ **Recent rulings (N=5):**
  • 2026-05-07T13:22:01 — `sneak-attack/Does Sneak Attack work on grabbed targets?` → [SOURCED]
  • 2026-05-04T08:11:44 — `grappled/Can a grappled creature take Reactions?` → [SOURCED]
  • ...
```

Empty cache returns `_No rulings yet._`. Non-integer N is silently clamped to the default.

### `:pf session`

Per-day session notes under `mnemosyne/pf2e/sessions/YYYY-MM-DD.md`. Three sub-verbs. All return embeds rendered by `build_session_embed`.

#### `:pf session start [<event>] [--force] [--recap] [--retry-recap]`

Open a new session note for today. Free-text after the verb is logged as the first event.

| Flag | Effect |
|------|--------|
| `--force` | Overwrite an existing session note for today |
| `--recap` | Suppress automatic recap-from-yesterday rendering |
| `--retry-recap` | Re-run the LLM recap after a previous failure |

```
:pf session start The party arrives at the dragon's gate at dusk.
→ (session embed: today's note path, recap-from-yesterday button if a prior ended session exists)

:pf session start --force
→ (session embed for a fresh note, overwriting today's existing one)
```

#### `:pf session show`

Render the current session's note as an embed (events so far, NPC links, location anchors).

```
:pf session show
→ (session embed)
```

#### `:pf session end [--force]`

Close the current session and trigger recap generation.

```
:pf session end The party retreats; the dragon escapes south.
→ (session embed with recap text and the closed-note path)

:pf session end --force
→ (closes even if validations would normally block)
```

### `:pf foundry`

Foundry VTT bridge commands (`import-messages`, `search`, `summarize`).

#### `:pf foundry search <query> [--limit N]` / `:pf foundry summarize <query|date-range>`

Search or summarize imported Foundry chat logs under `mnemosyne/pf2e/sessions/foundry-chat/` (`POST /foundry/search`, `POST /foundry/summarize`).

#### `:pf foundry import-messages <inbox_dir> [--dry-run|--live] [--limit N]` (admin only)

Import a Foundry chat log dump from disk (v11 NeDB and v12+ LevelDB `type="base"` / `style` + `rolls[]` exports). Dry-run reports counts; live writes chat-import notes, per-player/per-NPC projections, and updates `mnemosyne/pf2e/stats/campaign-ledger.md`.

| Flag | Effect (default: `--dry-run`) |
|------|--------------------------------|
| `--dry-run` | Parse + report counts; vault unchanged |
| `--live` | Actually persist the report note + projections |
| `--limit N` | Cap the number of messages processed |

```
:pf foundry import-messages /vault/inbox --dry-run
→ Foundry chat import dry-run complete.
  Source: `/vault/inbox`
  Report: `mnemosyne/pf2e/sessions/foundry-chat/2026-05-08/report.md`
  Imported: 412 | Invalid: 3
  IC: 287 | Rolls: 64 | OOC: 41 | System: 20
```

Non-admin users get ``Admin only. Set SENTINEL_ADMIN_USER_IDS in your env to use this command.``. Missing `<inbox_dir>` returns the usage hint.

#### Foundry Chat Memory Projection

The HTTP endpoint for programmatic access:

```
POST /foundry/messages/import {"inbox_dir": "/vault/inbox", "dry_run": true}
```

Dry-run mode reports projection metrics (player_updates, npc_updates, unmatched_speakers, deduped counts) without touching the vault. A live run projects each chat record into:

- `players/{slug}.md` — the per-player chat-map (sections: Voice Patterns, Notable Moments, Party Dynamics, Chat Timeline).
- `npcs/{npc_slug}.md` — appends a row to `## Foundry Chat History` on existing NPC notes (created if missing).

Idempotency is per-record per-target — re-running a live import on the same inbox produces zero new writes (FCM-04). The dedupe state is stored in-place at `<inbox_dir>/.foundry_chat_import_state.json` with three arrays: `imported_keys`, `player_projection_keys`, `npc_projection_keys`.

### `:pf stats [player] [--bard]` *(alias `:pf foundry stats`)*

Query deterministic Foundry campaign or player statistics from `mnemosyne/pf2e/stats/campaign-ledger.md` (`POST /modules/pathfinder/foundry/stats`).

| Flag / Arg | Effect |
|---|---|
| `[player]` | Filter to a canonical character/player (unifies multi-year aliases via `speaker.actor` and `_aliases.json`) |
| `--bard` | Append a `WR-07`-grounded **Bard's Tally** narrative summary generated strictly from the deterministic ledger and top highlights |

### `:pf ingest` / `:pf cartosia`

Bulk-import a PF2e archive folder (NPCs, locations, sessions, arcs, factions, etc.) — admin only. `:pf cartosia` is a deprecated alias that forwards to `:pf ingest archive/cartosia`.

#### `:pf ingest <subfolder> [--live] [--dry-run] [--limit N] [--force] [--confirm-large]`

| Flag | Effect (default: `--dry-run`) |
|------|--------------------------------|
| `--live` | Actually persist; default is `--dry-run` |
| `--limit N` | Cap items processed per kind |
| `--force` | Force reprocessing of items already in vault |
| `--confirm-large` | Required when item count exceeds the safety threshold |

```
:pf ingest archive/saltmarsh --live
→ PF2e archive ingest live import complete.
  Report: `mnemosyne/pf2e/ingest-reports/2026-05-08-saltmarsh.md`
  NPCs: 23 (skipped existing: 5) | Locations: 8 | Homebrew: 2 |
  Harvest: 4 | Lore: 11 | Sessions: 0 | Arcs: 1 | Factions: 3 |
  Dialogue: 6 | Skipped: 0 | Errors: 0
```

Non-admin: same admin-only message as foundry import. Bare invocation returns the long usage hint.

#### `:pf cartosia <archive_path>` (deprecated)

```
:pf cartosia /archives/cartosia-pack
→ Deprecated: use `:pf ingest archive/cartosia` instead — forwarding...

  PF2e archive ingest dry-run complete.
  Report: `...`
  NPCs: ... | Locations: ... | ...
```

Forwards transparently. Migrate to `:pf ingest archive/cartosia` when convenient.

### `:pf player`

The `:pf player <verb>` family (Phase 37) gives every Discord user their own isolated vault namespace at `mnemosyne/pf2e/players/{player_slug}/`. The slug is derived deterministically from the Discord user id; an optional alias map at `mnemosyne/pf2e/players/_aliases.json` lets the operator give specific players readable slugs.

All eight verbs are gated by onboarding — `:pf player start` must run before `note`/`ask`/`npc`/`recall`/`todo`/`canonize` will accept input. The `style` verb's `list` action is exempt from the gate so a new player can preview options before onboarding.

#### `:pf player start`

Onboards a player. Two forms are supported: a multi-step conversational dialog (default, no arguments) and a one-shot pipe-separated form for scripted setup.

**Argument contract (one-shot form):**

```
:pf player start <character_name> | <preferred_name> | <style_preset>
```

**Valid style presets** (case-sensitive):

- `Tactician` — concise, mechanics-first
- `Lorekeeper` — setting-rich, context-heavy
- `Cheerleader` — encouraging, positive framing
- `Rules-Lawyer Lite` — RAW citations with brief reasoning

**Restart safety.** The draft persists in the vault at `mnemosyne/pf2e/players/_drafts/{thread_id}-{user_id}.md` until the dialog is completed or cancelled. If the bot restarts mid-dialog, prior answers are preserved and the next reply continues where it left off. Re-issuing `:pf player start` inside the same thread re-asks the current step rather than restarting from the top.

**Mid-dialog command rejection.** While a dialog is open, other `:pf player <verb>` commands (`note`, `ask`, `npc`, `recall`, `todo`, `style`, `canonize`) are blocked and the bot replies with a link back to the open thread. Run `:pf player cancel` to abort.

**One-shot pipe syntax:**

```
:pf player start Kael Stormblade | Kael | Tactician
→ Player onboarded as `Kael` (Tactician). Profile: `mnemosyne/pf2e/players/p-<hash>/profile.md`
```

This path does not create a thread and does not write a draft — it calls `/player/onboard` directly with the four-field payload.

For a guided walkthrough, see [How to onboard a player](../how-to/onboard-a-player.md).

#### `:pf player cancel`

Abort an open onboarding dialog. Deletes the draft file from the vault, posts a cancel acknowledgement, and archives the dialog thread.

```
:pf player cancel
→ Cancelled the onboarding dialog.
```

- With **no draft** in progress: the bot replies `No onboarding dialog in progress.`
- With **one draft**: cancels and archives that thread (may be run from inside the dialog thread or from any other channel).
- With **multiple drafts** (parallel onboarding in different threads): all drafts are cancelled and all corresponding threads archived; the reply reads `Cancelled N onboarding dialogs.`

#### `:pf player note <text>`

Append a free-form note to the player's `inbox.md`. v1: store-only — the Sentinel does not summarise or react.

```
:pf player note Found a hidden door behind the tapestry.
→ Note recorded for player. Inbox: `mnemosyne/pf2e/players/<slug>/inbox.md`
```

#### `:pf player ask <question>`

Queue a rules or lore question for later canonisation. v1 contract: **store-only — no LLM call**. The question persists in `questions.md` until the operator runs `:pf player canonize` against it.

The route does not generate a question_id. The operator picks an id when canonising — typically a short slug they invent (e.g. `q-sneak-grab`).

```
:pf player ask Does Sneak Attack work on grabbed targets?
→ Question logged at `mnemosyne/pf2e/players/<slug>/questions.md`. The GM can canonize it via `:pf player canonize`.
```

#### `:pf player npc <npc_name> <note>`

Record per-player NPC knowledge. The note lands at `players/{slug}/npcs/{npc_slug}.md` and is never mixed with the global `mnemosyne/pf2e/npcs/{npc_slug}.md` note (PVL-07 isolation). The first whitespace-bounded token is the NPC name; everything after is the note.

```
:pf player npc Varek Allied — owes me a favor from the dragon hunt.
→ Personal note on **Varek** recorded. Path: `mnemosyne/pf2e/players/<slug>/npcs/varek.md`
```

Two players writing different notes about the same NPC produce two distinct files; neither sees the other's view.

#### `:pf player recall [query]`

Deterministic keyword + recency recall over the player's own namespace. v1: no LLM, no embeddings — keyword count + recency-weighted scoring. Empty query returns most-recent notes; a query filters to keyword matches.

```
:pf player recall dragon
→ Recall (3 hits):
  - Found a hidden door behind the tapestry.
  - Allied — owes me a favor from the dragon hunt.
  - ...
```

#### `:pf player todo <text>`

Append a todo line to `players/{slug}/todo.md`.

```
:pf player todo Buy alchemist's fire before next session.
→ Todo recorded. Path: `mnemosyne/pf2e/players/<slug>/todo.md`
```

#### `:pf player style [list | set <preset>]`

Manage the per-player style preset that influences how the assistant phrases responses. `list` is read-only and exempt from the onboarding gate; `set` requires onboarding.

```
:pf player style list
→ Available style presets:
  - Cheerleader
  - Lorekeeper
  - Rules-Lawyer Lite
  - Tactician

:pf player style set Lorekeeper
→ Style preset set to **Lorekeeper**.
```

The `set` form persists `style_preset` into `players/{slug}/profile.md` frontmatter via GET-then-PUT (preserves the rest of the profile).

#### `:pf player canonize <outcome> <question_id> <rule_text>`

Operator-authorised verb that records a rule outcome in `players/{slug}/canonization.md` with provenance back to a question. v1: every canonisation is operator-driven (no timeout-based auto-resolution).

**Argument order:** `<outcome>` first, then `<question_id>`, then the free-form `<rule_text>` (which may contain spaces).

**Valid outcomes:** `yellow`, `green`, `red` (lowercase, exact). Use `yellow` to mark a question as still ambiguous, `green` for a confirmed ruling, `red` for an explicit disallow.

```
:pf player canonize green q-sneak-grab Sneak Attack triggers on grabbed targets per RAW.
→ Ruling canonized (green). Path: `mnemosyne/pf2e/players/<slug>/canonization.md`
```

The `question_id` is operator-chosen — there is no auto-generated id from `:pf player ask`. Pick a short, unique slug that you will recognise when reviewing `canonization.md` later.

---

## Music Module Commands

`:music <subcommand> ...` — type these inside a `/sen` thread. The `music` module must be running (`./sentinel.sh --discord --music up -d`).

| Subcommand | Args | Purpose |
|---|---|---|
| `:music help` | — | Show Music module command usage guide |
| `:music status` | — | Check Music module health (`GET /modules/music/healthz`) |
| `:music practice <instrument> \| <minutes> [\| key=value ...]` | required | Log a practice session (`POST /modules/music/practice/log`); alias `:music log` |
| `:music lesson <topics comma-separated> [\| key=value ...]` | required | Log a music lesson (`POST /modules/music/lesson/log`) |
| `:music idea <title> [\| key=value ...]` | required | Capture a musical idea (`POST /modules/music/idea/capture`) |
| `:music history [piece \| days=N \| YYYY-MM-DD..YYYY-MM-DD]` | optional | Query piece BPM progression or practice window (`POST /modules/music/history/piece`, `/history/window`) |
| `:music stats` / `:music streak` | — | Show cumulative practice totals and streaks (`GET /modules/music/history/summary`) |
| `:music routine <instrument> [minutes=N] [level=...] [focus=...] [pieces=...] [track=...] [save=true\|false]` | required | Build and optionally save a pedagogy-balanced practice routine (`POST /modules/music/routine/build`) |
| `:music routine plan <instrument> [weeks=4] [sessions=4] [minutes=45] [level=...] [goal=...] [save=true\|false]` | required | Generate a multi-week progressive practice plan (`POST /modules/music/routine/plan`) |
| `:music routines` | — | List saved practice routines (`GET /modules/music/routine/list`) |
| `:music routine feedback <slug> <notes> [\| rating=1..5 \| completed=true\|false]` | required | Record routine completion feedback (`POST /modules/music/routine/feedback`) |
| `:music listens [count=10] [username=...]` | optional | Fetch recent ListenBrainz listens and recommendations (`GET /modules/music/discovery/listenbrainz`) |
| `:music enrich <note_path> [count=5] [username=...]` | required | Attach recent ListenBrainz listens to a vault note (`POST /modules/music/discovery/listenbrainz/enrich`) |
| `:music discogs [query=... \| release=123] [limit=10]` | optional | Query Discogs wantlist and similar releases (`GET /modules/music/discovery/discogs`) |
| `:music want <release_id> [\| notes=... \| idea=<slug> \| rating=0..5]` | required | Add a Discogs release to wantlist and optionally enrich an idea note (`POST /modules/music/discovery/discogs/wantlist`) |
| `:music recs [count=10] [limit=10]` | optional | Fetch paired ListenBrainz and Discogs recommendations (`POST /modules/music/discovery/recommendations`) |
| `:music metronome <bpm> [time=4/4] [bars=4] [sub=1] [countin=0]` | required | Generate a deterministic metronome click grid (`POST /modules/music/audio/metronome/grid`) |
| `:music tap <ms1,ms2,...>` | required | Estimate BPM from tap-tempo timestamps (`POST /modules/music/audio/metronome/tap`) |
| `:music tuner <hz> [preset=guitar_standard]` | required | Analyze pitch frequency against a tuning preset (`POST /modules/music/audio/tuner/analyze`) |
| `:music tuner presets` | — | List built-in instrument tuning presets (`GET /modules/music/audio/tuner/presets`) |
| `:music audio analyze <file_or_b64> [\| note=<path>]` | required | Analyze WAV audio DSP metrics and optionally attach to a note (`POST /modules/music/audio/analyze`) |
| `:music audio transcribe <file_or_b64> [\| title=... \| instrument=... \| save=true\|false \| note=<path>]` | required | Transcribe WAV audio to key, chords, melody, and ABC notation (`POST /modules/music/audio/transcribe`) |
| `:music daw parse <file_path> [\| create=idea\|practice \| instrument=... \| minutes=... \| daw=... \| title=... \| date=YYYY-MM-DD]` | required | Parse Ableton, FL Studio, or REAPER project metadata (`POST /modules/music/daw/parse`) |
| `:music daw link <note_path> \| <project_path> [\| daw=... \| title=... \| bpm=...]` | required | Link parsed DAW project metadata to a vault note (`POST /modules/music/daw/link`) |
| `:music badges` | — | List earned and locked achievement badges (`GET /modules/music/gamification/badges`) |
| `:music goals` | — | List practice goals (`GET /modules/music/gamification/goals`) |
| `:music goal set <title> \| <metric>=<target> [\| piece=... \| instrument=... \| deadline=YYYY-MM-DD]` | required | Create or overwrite a practice goal (`POST /modules/music/gamification/goals`) |
| `:music goal update <goal_id> \| status=<active\|completed\|paused\|archived> [\| target=... \| title=... \| deadline=YYYY-MM-DD]` | required | Update an existing practice goal (`POST /modules/music/gamification/goals/update`) |

Optional `key=value` fields:
- `:music practice` / `:music log`: `pieces=Name@118/128,Other`, `focus=`, `mood=`, `energy=` (1–5), `goal=`, `reflection=`, `audio=`, `routine=`, `daw=`, `daw_type=`, `notes=`, `date=YYYY-MM-DD`
- `:music lesson`: `instructor=`, `instrument=`, `assignments=a,b`, `pieces=p1,p2`, `notes=`, `date=YYYY-MM-DD`
- `:music idea`: `key=`, `bpm=`, `time=4/4`, `chords=a,b`, `melody=`, `instrument=`, `pieces=p1,p2`, `sessions=s1,s2`, `daw=`, `daw_type=`, `notes=`
- `:music routine`: `minutes=`, `level=`, `focus=`, `pieces=`, `track=`, `save=true|false`
- `:music routine plan`: `weeks=4`, `sessions=4`, `minutes=45`, `level=`, `goal=`, `save=true|false`
- `:music routine feedback`: `rating=1..5`, `completed=true|false`
- `:music listens` / `:music enrich`: `count=`, `username=`
- `:music discogs` / `:music want` / `:music recs`: `query=`, `release=`, `limit=`, `count=`, `notes=`, `idea=`, `note=`, `rating=0..5`, `username=`
- `:music metronome` / `:music tuner`: `time=4/4`, `bars=4`, `sub=1`, `countin=0`, `preset=guitar_standard`
- `:music audio analyze` / `:music audio transcribe`: `note=<path>`, `title=`, `instrument=`, `save=true|false`
- `:music daw parse` / `:music daw link`: `create=idea|practice`, `instrument=`, `minutes=`, `daw=`, `title=`, `date=YYYY-MM-DD`, `bpm=`
- `:music goal set` / `:music goal update`: `piece=`, `instrument=`, `deadline=YYYY-MM-DD`, `status=`, `target=`, `title=`

---

## Troubleshooting

For diagnostic steps and fixes, see [How to troubleshoot the Discord interface](../how-to/troubleshoot-discord.md).

---

## See Also

- [Foundry VTT First Setup](../tutorial/foundry-first-setup.md) — Foundry VTT module installation.
- [Obsidian vault reference](obsidian-vault.md) — Vault namespaces, `players/{slug}/` isolation, and `stats/campaign-ledger.md`.
- [API and contracts reference](api-and-contracts.md) — Module routes and payload schemas.
- [Multi-Ruleset RPG Module & Foundry Chat Statistics](../plans/RPG-MODULE-AND-CHAT-STATS.md) — Phase 1 RPG seam and stats architecture.
