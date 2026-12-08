# Have your first conversation with Sentinel

In this tutorial, we will verify your running Sentinel stack, set up your persona and identity files in Obsidian, send your first `/sen` message in Discord, and confirm that Sentinel saved the session to your vault.

**Before you begin:** Complete the [Full Installation Walkthrough](full-install-walkthrough.md) (or [How to install and run Sentinel](../how-to/install.md)) so Sentinel Core, the Discord bot, your AI backend, and Obsidian are all running.

---

## Step 1 — Verify Sentinel Core and Obsidian are connected

Run the health and status checks from your repository root:

```bash
SENTINEL_KEY=$(cat secrets/sentinel_api_key)
curl -s http://localhost:8000/health
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
```

You should see `"status": "ok"` from both commands. If `/status` reports `"degraded"`, open Obsidian and confirm the Local REST API plugin is enabled before continuing.

---

## Step 2 — Check your persona file

Open your Obsidian vault and verify that `sentinel/persona.md` exists and contains a short system prompt (for example, the seed prompt from the [Full Installation Walkthrough](full-install-walkthrough.md)). Sentinel reads this file on every message so you can adjust its tone without restarting containers.

---

## Step 3 — Start a conversation in Discord

In an allowed Discord channel (listed in `DISCORD_ALLOWED_CHANNELS` in `.env`), run:

```text
/sen Hello Sentinel, I am testing my setup and working on a new campaign this week.
```

The bot creates a public thread named from the first 50 characters of your message and posts its reply inside that thread.

---

## Step 4 — Reply inside the thread

Post a follow-up message directly inside the newly created thread (no `/sen` command needed):

```text
What did I just say I am working on this week?
```

The bot replies inside the same thread, referencing your new campaign from the active session context.

---

## Step 5 — Complete your `self/` profile

Inside the same thread, run:

```text
:onboard
```

Answer the prompts the bot asks. When you finish, Sentinel writes your answers to your `self/` files in Obsidian (`self/identity.md`, `self/methodology.md`, `self/goals.md`, `self/relationships.md`) so future conversations start with your context loaded.

---

## Step 6 — Verify the session was saved in Obsidian

Open your Obsidian vault and look inside:

```text
ops/sessions/YYYY-MM-DD/
```

You will see a markdown file named `{your_discord_id}-{HH-MM-SS}.md` containing YAML frontmatter (`timestamp`, `user_id`, `model`) and both your `## User` message and Sentinel's `## Sentinel` reply.

---

## Next steps

- [Discord Command Reference](../reference/discord-commands.md) — explore all `:capture`, `:note`, and `:plugin:*` commands
- [How to run the second-brain pipeline](../how-to/run-the-second-brain-pipeline.md) — turn raw inbox captures into linked `notes/`
- [About second-brain memory](../explanation/second-brain-memory.md) — understand how Sentinel's recall tiers work
