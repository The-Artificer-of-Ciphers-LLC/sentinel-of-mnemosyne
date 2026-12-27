# Your first Music practice workflow

In this tutorial, we will start Sentinel with the Music module enabled, verify its health from Discord, log a guitar practice session, query piece history, generate a practice routine, inspect the resulting zero-orphan notes in Obsidian, and check your earned practice badges.

**Before you begin:** Complete the [Full Installation Walkthrough](full-install-walkthrough.md) so Sentinel Core, the Discord bot, and Obsidian are running, and ensure `MESSAGE_CONTENT` is enabled (`DISCORD_MESSAGE_CONTENT=auto` or `true` in `.env`) so `:music` commands work inside `/sen` threads.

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

## Step 2 — Check `:music status`

In an allowed Discord channel, start a `/sen` conversation (for example, `/sen prompt:Ready for music practice`) to open a thread, then post:

```text
:music status
```

**Expected output:**

```text
Music module status: `ok`
```

Notice that `:music` commands run inside `/sen` threads and route directly to the Music module through Sentinel Core.

---

## Step 3 — Log a guitar practice session

In the same `/sen` thread, log a 30-minute guitar session working on *Autumn Leaves* at 90 BPM toward a 110 BPM target:

```text
:music log guitar | 30 | pieces=Autumn Leaves@90/110 | focus=repertoire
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
:music history Autumn Leaves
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
:music routine guitar minutes=30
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

## Step 7 — Check your practice badges

Back in your `/sen` thread, check your deterministic achievement badges:

```text
:music badges
```

**Expected output:**

```text
**Practice Badges (1/18 earned)**
**Earned:**
- **Downbeat** — Complete your first practice session.
**In Progress:**
- Double Digits (10%)
...
```

You have now started the Music module, logged a structured practice session, queried deterministic piece history, generated a saved routine, verified zero-orphan vault notes, and unlocked your first badge.

---

## Next steps

- [How to configure Music integrations, audio tools, DAW linking, and practice goals](../how-to/use-music-integrations-and-tools.md) — connect ListenBrainz, Discogs, audio analysis, DAW projects, and goals
- [Discord Command Reference](../reference/discord-commands.md) — full list of `:music` and `/music` commands and options
- [About the Music module architecture](../explanation/music-module-architecture.md) — understand why history is separated from ambient Recall
