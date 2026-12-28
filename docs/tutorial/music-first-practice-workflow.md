# Your first Music practice workflow

In this tutorial, we will start Sentinel with the Music module enabled, verify its health from Discord, log a guitar practice session, query piece history, generate a practice routine, inspect the resulting zero-orphan notes in Obsidian, and check your practice stats.

**Before you begin:** Complete the [Full Installation Walkthrough](full-install-walkthrough.md) so Sentinel Core, the Discord bot, and Obsidian are running. All `/music` slash commands work with zero privileged intents.

---

## Step 1 — Start Sentinel with `--profile music`

From your `sentinel-deploy` directory, start the stack with the `music` profile active:

```bash
docker compose -f docker-compose.ghcr.yml --profile music up -d
```

Check that `sentinel-music` is running alongside `sentinel-core` and `sentinel-discord`:

```bash
docker compose -f docker-compose.ghcr.yml --profile music ps
```

**Expected output:**

```text
NAME               IMAGE                                                                   STATUS
sentinel-core      ghcr.io/the-artificer-of-ciphers-llc/sentinel-core:latest               Up (healthy)
sentinel-discord   ghcr.io/the-artificer-of-ciphers-llc/sentinel-discord:latest            Up
sentinel-music     ghcr.io/the-artificer-of-ciphers-llc/sentinel-music:latest              Up (healthy)
```

Wait until `sentinel-music` reports `Up (healthy)` before continuing.

---

## Step 2 — Check `/music status`

In an allowed Discord channel (or `#music`), run:

```text
/music status
```

**Expected output:**

```text
Music module status: `ok`
```

Notice that `/music` slash commands route directly to the Music module through Sentinel Core without requiring `MESSAGE_CONTENT`.

---

## Step 3 — Log a guitar practice session

In the same channel, log a 30-minute guitar session working on *Autumn Leaves* at 90 BPM toward a 110 BPM target:

```text
/music practice instrument:guitar minutes:30 pieces:Autumn Leaves@90/110 focus:repertoire
```

**Expected output:**

```text
Logged practice: **guitar** (30m) → `music/practice-log/YYYY-MM-DD-guitar.md`
```

*(Where `YYYY-MM-DD` is today's date.)*

---

## Step 4 — Query piece history

Check the recorded BPM progression and totals for *Autumn Leaves*:

```text
/music history piece:Autumn Leaves
```

**Expected output:**

```text
**Piece History: autumn-leaves**
Sessions: **1** | Total: **30m** | Last practiced: `YYYY-MM-DD`
**BPM Progression:**
- `YYYY-MM-DD`: 90 / 110 BPM
```

Notice how the module normalizes `"Autumn Leaves"` to the deterministic slug `autumn-leaves` and reads the structured practice log directly rather than guessing from chat history.

---

## Step 5 — Generate a 30-minute guitar routine

Generate and save a pedagogy-balanced 30-minute guitar routine:

```text
/music routine build instrument:guitar minutes:30
```

**Expected output:**

```text
**Practice Routine: Guitar 30m (intermediate)**
Instrument: **guitar** | Duration: **30m** | Level: `intermediate`
**Blocks:**
- **Warm-up & Technique** (6m) — ...
- **Core Repertoire** (15m) — ...
- **Ear Training / Improvisation** (6m) — ...
- **Cool-down & Review** (3m) — ...
Slug: `YYYY-MM-DD-guitar-30m`
Saved → `music/routines/YYYY-MM-DD-guitar-30m.md`
```

---

## Step 6 — Inspect the generated notes in Obsidian

Open your Obsidian vault and inspect the two new files:

1. Open `music/practice-log/YYYY-MM-DD-guitar.md`. Notice the YAML frontmatter (`instrument: guitar`, `duration_minutes: 30`), the `[[music/practice-log/practice-log-index]]` wikilink, the `Autumn Leaves` entry, and the trailing `_schema` block.
2. Open `music/routines/YYYY-MM-DD-guitar-30m.md`. Notice the `[[music/routines/routines-index]]` wikilink and the timed practice blocks.

Because every generated note links back to its subtree index (`practice-log-index.md` or `routines-index.md`), your `music/` tree stays zero-orphan automatically. For the full vault layout, see the [Obsidian Vault Reference](../reference/obsidian-vault.md).

---

## Step 7 — Check your practice stats

In Discord, check your practice totals and streak:

```text
/music stats
```

**Expected output:**

```text
**Practice Stats**
Sessions: **1** | Total: **30m** | Instruments: **guitar**
...
```

You have now started the Music module, logged a structured practice session, queried deterministic piece history, generated a saved routine, verified zero-orphan vault notes, and checked your practice stats.

---

## Next steps

- [How to configure Music integrations, audio tools, DAW linking, and practice goals](../how-to/use-music-integrations-and-tools.md) — connect ListenBrainz (`/music listens`, `/music enrich`), Discogs (`/music discogs`, `/music want`, `/music recs`), audio analysis, DAW projects, and goals (plus legacy thread-only `:music badges`)
- [Discord Command Reference](../reference/discord-commands.md) — full list of `:music` and `/music` commands and options
- [About the Music module architecture](../explanation/music-module-architecture.md) — understand why history is separated from ambient Recall
