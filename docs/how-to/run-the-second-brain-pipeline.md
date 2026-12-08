# How to run the second-brain pipeline

Use this guide to capture raw notes, triage `inbox/`, run the 6 Rs pipeline, and check vault graph health. For full command syntax, see [Discord Command Reference](../reference/discord-commands.md). For conceptual background, see [About second-brain memory](../explanation/second-brain-memory.md).

**Prerequisites:** Sentinel Core and the Discord interface are running, and your Discord user ID is listed in `SENTINEL_ADMIN_USER_IDS` in `.env` for admin-gated operations.

---

## Capture raw thoughts to `inbox/`

Inside any `/sen` thread:

- **Zero-friction drop:** run `:seed <text>` to write raw content straight to `inbox/`.
- **AI-extracted capture:** run `:capture <text>` to extract insights and route them to `inbox/`.
- **Direct classification:** run `:note <topic> <content>` with one of `learning`, `accomplishment`, `journal`, `reference`, `observation`, `noise`, or `unsure`.

---

## Triage pending `inbox/` items manually

1. List pending entries:

   ```text
   :inbox
   ```

2. File an entry under a topic:

   ```text
   :inbox classify 1 learning
   ```

3. Or discard noise:

   ```text
   :inbox discard 2
   ```

---

## Run the 6 Rs pipeline

The pipeline runs asynchronously in Sentinel Core.

- **Process `inbox/` only (Reduce + Reflect):**

  ```text
  :ralph
  ```

- **Run the full 6 Rs cycle (Record → Reduce → Reflect → Reweave → Verify → Rethink):**

  ```text
  :pipeline
  ```

- **Run a backward pass on older notes only:**

  ```text
  :reweave
  ```

- **Triage accumulated observations and tensions:**

  ```text
  :rethink
  ```

To poll progress over HTTP:

```bash
curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/vault/pipeline/status
```

---

## Run an admin vault sweep

1. Preview without modifying files:

   ```text
   :vault-sweep dry-run
   ```

2. Run a live sweep:

   ```text
   :vault-sweep
   ```

3. Check sweep progress:

   ```text
   :vault-sweep status
   ```

---

## Verify schema compliance and graph health

- Run `:check` to validate `_schema` blocks across `notes/`.
- Run `:stats` for note counts, orphan counts, and link density.
- Run `:graph` for hub sizes, backlinks, and orphan/triangle analysis.
