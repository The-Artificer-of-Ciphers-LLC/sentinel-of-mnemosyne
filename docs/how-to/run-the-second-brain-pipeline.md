# How to run the second-brain pipeline

Use this guide to capture raw notes, triage `inbox/`, run the 6 Rs pipeline, and check vault graph health. For full command syntax, see [Discord Command Reference](../reference/discord-commands.md). For conceptual background, see [About second-brain memory](../explanation/second-brain-memory.md).

**Prerequisites:** Sentinel Core and the Discord interface are running, and your Discord user ID is listed in `SENTINEL_ADMIN_USER_IDS` in `.env` for admin-gated operations.

---

## Capture raw thoughts to `inbox/`

- **Slash command:** run `/vault note content:<text>` (optionally set `topic` to `learning`, `accomplishment`, `journal`, `reference`, `observation`, `noise`, or `unsure`).
- **Context menu:** right-click any Discord message and select **Apps → Capture to Vault**.
- **Legacy thread shorthand** *(when `MESSAGE_CONTENT` is enabled)*: `:seed <text>`, `:capture <text>`, or `:note <topic> <content>`.

---

## Triage pending `inbox/` items manually

Run `/vault inbox` to view pending entries and classify or discard them interactively.

If using legacy thread shorthand (`MESSAGE_CONTENT` enabled):

1. List pending entries with `:inbox`.
2. File an entry with `:inbox classify 1 learning`.
3. Discard noise with `:inbox discard 2`.

---

## Run the 6 Rs pipeline

The pipeline runs asynchronously in Sentinel Core via `VaultJobs`.

- **Process `inbox/` only (Reduce + Reflect):**

  ```text
  /vault ops pipeline mode:ralph
  ```

- **Run the full 6 Rs cycle (Record → Reduce → Reflect → Reweave → Verify → Rethink):**

  ```text
  /vault ops pipeline mode:full
  ```

- **Run a backward pass on older notes only:**

  ```text
  /vault ops pipeline mode:reweave
  ```

- **Triage accumulated observations and tensions:**

  ```text
  /vault ops pipeline mode:rethink
  ```

*(Legacy thread equivalents when `MESSAGE_CONTENT` is enabled: `:ralph`, `:pipeline`, `:reweave`, `:rethink`.)*

To poll progress over HTTP:

```bash
curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/vault/pipeline/status
```

---

## Run an admin vault sweep

1. Preview without modifying files:

   ```text
   /vault ops sweep dry_run:True
   ```

2. Run a live sweep:

   ```text
   /vault ops sweep dry_run:False
   ```

3. Check sweep progress via HTTP (`GET /vault/sweep/status`) or legacy `:vault-sweep status`.

---

## Verify schema compliance and graph health

- Run `/vault check` (or `:check`) to validate `_schema` blocks across `notes/`.
- Run `/vault stats` (or `:stats`) for note counts, orphan counts, and link density. `/vault stats` measures permanent notes inside `notes/`; captures in `inbox/` and `ops/journal/` do not increment `Notes:` until promoted.
- Run `/vault graph` (or `:graph`) for hub sizes, backlinks, and orphan/triangle analysis.
