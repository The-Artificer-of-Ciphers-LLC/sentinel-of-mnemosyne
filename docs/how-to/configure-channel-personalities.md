# How to configure channel personalities and isolate your 2nd brain

Use these recipes to bind guild channels and threads to isolated domains, deliver replies under per-persona names and avatars, customize persona prose and dimensions in your vault, audit active bindings, and resolve authorization or domain-mismatch errors.

For API schemas and preset IDs, see [API and Contracts Reference](../reference/api-and-contracts.md) and [Discord Command Reference](../reference/discord-commands.md). For architectural rationale, see [About channel personalities and isolation](../explanation/channel-personalities-and-isolation.md).

---

## Bind a guild channel via `/channel bind`

Ensure your Discord user ID is in `SENTINEL_ADMIN_USER_IDS`, and ensure `DISCORD_ALLOWED_CHANNELS=` in `.env` is blank (or lists every channel ID you plan to bind). In the target guild channel, run:

```text
/channel bind
```

In the **Bind Channel Domain & Persona** Modals V2 form:

1. Select **Domain**:
   - If you want private vault access (`self/`, `notes/`, `ops/`), choose `Second Brain (Private)` (`second_brain`). This enforces `owner_only` access automatically.
   - If you want isolated Pathfinder 2e campaign state (`mnemosyne/pf2e/`), choose `Pathfinder 2e` (`pathfinder`).
   - If you want isolated music practice state (`music/`), choose `Music` (`music`).
   - If you want stateless assistant chat with no vault reads or writes, choose `General` (`general`).
2. Enter **Persona ID / Preset** (for example `sentinel-default`, `pf-chronicler`, `pf-rules-sage`, `pf-tavern-keeper`, or `music-coach`) or a custom slug. Leave blank to auto-select the domain's default preset (`sentinel-default`, `pf-chronicler`, `music-coach`, or `general-assistant`).
3. Optionally override **Display Name**, **Warmth** (`low`, `medium`, `high`), and **Formality** (`casual`, `conversational`, `formal`), then submit.

Sentinel replies with an ephemeral **Channel Bound** card confirming the channel, domain, persona, and access mode.

- **If you want to inspect the effective binding of the current channel or thread** without admin privileges, run `/channel status` to view the **Channel Binding Status** card.

---

## Bind a thread-level persona override

Thread bindings override the parent channel's persona while inheriting or specializing the thread's routing.

1. Open the target Discord thread (for example, a tavern roleplay thread or a rules-lookup thread inside `#pathfinder`).
2. Run `/channel bind` inside that thread.
3. Set **Domain** to match the parent channel (`Pathfinder 2e`), then set the thread-specific persona:
   - If you want an in-character tavern NPC voice in a roleplay thread, set **Persona ID / Preset** to `pf-tavern-keeper` and **Display Name** to `Tavern Keeper`.
   - If you want terse, formal rules adjudication in a rules thread, set **Persona ID / Preset** to `pf-rules-sage` and **Display Name** to `Rules Sage`.

Parent channel messages continue using the channel's binding (`pf-chronicler`), while messages and `/sen` prompts inside the thread use the thread's override.

---

## Enable Discord `Manage Webhooks` for persona names and avatars

In guild text channels, Sentinel's `DiscordWebhookDeliveryAdapter` creates and caches a channel webhook (`Sentinel Persona Relay`) so non-ephemeral replies appear under each persona's `display_name` and `avatar_url`.

1. In Discord **Server Settings → Roles** (or channel permission overrides), grant the bot **Manage Webhooks**.
2. Send a non-ephemeral `/sen` prompt in a bound guild channel to verify the reply renders with the persona's `display_name` and `avatar_url`.

**What happens when Webhooks are unavailable:**

- In DMs, user-installed contexts, ephemeral responses (`/sen private:True`), or channels where **Manage Webhooks** is missing or revoked, Sentinel falls back cleanly to standard bot delivery (`ui.LayoutView` Components V2) with no failed requests.
- If a cached webhook is deleted externally, Sentinel evicts the stale cache entry on the next send and falls back to `channel.send` for that message.

---

## Customize `self/identities/<persona_id>.md` and `ops/derivation/<persona_id>.md`

Sentinel separates machine-readable personality parameters from natural-prose identity prompts:

- **Edit tone and voice:** Open `self/identities/<persona_id>.md` in your vault and update the natural-prose description for that persona. Keep domain rules out of identity prose; methodology constraints are composed ahead of persona prose and cannot be overridden by identity text.
- **Edit or inspect trait derivation:** Open `ops/derivation/<persona_id>.md` to adjust the four `arscontexta` dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) and their rationale.

If you want to update dimensions from Discord without editing vault files directly, re-run `/channel bind` in the bound channel and submit the updated **Warmth** and **Formality** values. For the full dimension schema, see [API and Contracts Reference](../reference/api-and-contracts.md).

---

## Audit and unbind channels

- **Audit all bindings in the server:** Run `/channel list` in any channel. Sentinel returns an ephemeral **Channel Bindings** card listing every bound channel, its `domain_id`, `persona_id`, and `display_name`.
- **Remove a channel or thread binding:** Open the channel or thread and run `/channel unbind`.
  - If an explicit binding existed, Sentinel removes it and returns **Channel Unbound**; guild channels revert to unbound `general` (stateless, ephemeral memory), and threads revert to their parent channel's binding.
  - If no binding existed, Sentinel returns **No Binding Found**.

---

## Troubleshoot `403 OwnerPrivilegeError` and `Domain Mismatch` cards

| Symptom | Cause | Fix |
|---|---|---|
| Ephemeral **Admin Only** card (`Set SENTINEL_ADMIN_USER_IDS to authorize this command.`) | Caller is not in `SENTINEL_ADMIN_USER_IDS` | Add your Discord user ID to `SENTINEL_ADMIN_USER_IDS` in `.env` and restart `discord-bot`. |
| Ephemeral **Channel Request Failed** / HTTP `403 OwnerPrivilegeError` | Non-owner attempted to bind or dispatch to a `second_brain` channel | Only an owner in `SENTINEL_ADMIN_USER_IDS` may bind or use `second_brain` channels; use your own DM or a `general`/`pathfinder`/`music` channel for other users. |
| Ephemeral **2nd-Brain Channel Required**, **Pathfinder Channel Required**, or **Music Channel Required** card (`Domain Mismatch`) | A domain command (`/vault`, `/pf`, or `/music`) was run in a channel bound to a different domain (or in `general` when a dedicated channel exists) | Run the command in the channel named in the redirect card, or rebind the current channel with `/channel bind`. |
| Bot ignores commands in newly created `#second-brain`, `#pathfinder`, or `#music` channels | `DISCORD_ALLOWED_CHANNELS` in `.env` is still locked to an older channel ID | Clear `DISCORD_ALLOWED_CHANNELS=` (or add all new channel IDs) in `.env` and restart `discord-bot`. |
