# About second-brain memory

**Type:** Explanation (Diataxis)
**Version audit:** Sentinel Core `v0.54.3`

Sentinel's memory is stored in an Obsidian vault as plain markdown files owned by the operator. Rather than keeping a separate database, Sentinel Core organizes retrieval and persistence around two distinct layers: a **Recall** subsystem that decides what enters the prompt, and a **PARA + 6 Rs** pipeline that turns raw captures into a durable, linked knowledge graph.

For exact vault paths and schemas, see [Obsidian vault reference](../reference/obsidian-vault.md). For operational steps, see [How to run the second-brain pipeline](../how-to/run-the-second-brain-pipeline.md).

---

## Why Recall is a separate seam

Early versions of Sentinel assembled context inline inside the message processor with hardcoded thresholds and limits—causing the "forgets after three" ceiling where conversations beyond the last three sessions disappeared from context.

Extracting `Recall` above the `Vault` Protocol separates *what to remember* from *how to present and defend it*:

- **Hot tier:** `sentinel/persona.md`, `self/` identity files, `ops/reminders.md`, and recent `SessionSummary` records governed by `RetentionPolicy` (defaulting to 3 sessions over 2 days, tunable via environment variables).
- **Warm tier:** `SemanticRecall` over a sidecar embedding index (`ops/sweeps/embedding-index.json`) rather than reading embeddings out of note frontmatter on every request. Keeping embeddings in a sidecar index avoids scanning the entire vault on each chat turn and keeps note markdown clean.

The assembled `RecalledContext` is trimmed against the active model's context budget before `MessageProcessor` wraps it with prompt-injection guards.

---

## Why `notes/` and `ops/` are separated

Notes in `notes/` are required to be **born-compliant**: a claim-style H1 title, at least one `[[wikilink]]`, and a trailing `_schema` block. A graph is only as navigable as its weakest node; enforcing structure at write time prevents the vault from decaying into unlinked prose.

Operational and temporal records—`ops/sessions/`, `ops/journal/`, `ops/accomplishments/`, `ops/observations/`, `ops/tensions/`, and `ops/sweeps/`—have high value immediately but decay in relevance over time. Excluding `ops/` and `inbox/` from warm semantic recall keeps retrieval focused on durable claims while preserving full operational history for direct inspection.

---

## The 6 Rs pipeline and one-shot migration

The **6 Rs pipeline** (Record → Reduce → Reflect → Reweave → Verify → Rethink) runs asynchronously in the background:

- **Reduce & Reflect** turn raw `inbox/` captures into born-compliant `notes/` and link them into hub/MOC notes.
- **Reweave** updates older notes when new claims arrive.
- **Verify** checks `_schema` compliance and link integrity (`links-index.json`).
- **Rethink** triages accumulated observations and tensions.

Because a wikilink graph cannot cleanly straddle two folder layouts at once, the Phase 47 flat-7 → PARA migration was designed as an admin-gated, dry-run-previewed, all-or-nothing cutover with atomic rollback rather than a dual-write transition.
