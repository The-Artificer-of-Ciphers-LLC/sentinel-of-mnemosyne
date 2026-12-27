# Set up channel personalities and 2nd-brain isolation

In this tutorial, we will bind three Discord channels to separate domains and personas using `/channel bind`, verify that your private 2nd-brain commands stay isolated to `#second-brain`, and send a `/sen` message in each channel to see its persona respond.

**Before you begin:** Ensure Sentinel Core and the Discord bot are running, your Discord user ID is listed in `SENTINEL_ADMIN_USER_IDS` in `.env`, `DISCORD_ALLOWED_CHANNELS=` is blank (or includes those three channels), the bot has **Manage Webhooks** permission, and your server has three text channels named `#second-brain`, `#pathfinder`, and `#music`.

---

## Step 1 — Bind `#second-brain` to your private 2nd brain

Open `#second-brain` in Discord and run:

```text
/channel bind
```

Discord opens the **Bind Channel Domain & Persona** modal. Fill in the fields as follows and submit:

- **Domain:** `Second Brain (Private)` (`second_brain`)
- **Persona ID / Preset:** `sentinel-default`
- **Display Name:** `Sentinel`
- **Warmth:** `Medium`
- **Formality:** `Conversational`

You will see an ephemeral **Channel Bound** card showing:

- **Channel:** `#second-brain`
- **Domain:** `second_brain`
- **Persona:** `Sentinel (sentinel-default)`
- **Access Mode:** `owner_only`

---

## Step 2 — Bind `#pathfinder` to the Pathfinder chronicler

Open `#pathfinder` and run:

```text
/channel bind
```

In the **Bind Channel Domain & Persona** modal, enter:

- **Domain:** `Pathfinder 2e` (`pathfinder`)
- **Persona ID / Preset:** `pf-chronicler`
- **Display Name:** `Amiri, Chronicler`
- **Warmth:** `High`
- **Formality:** `Conversational`

You will see an ephemeral **Channel Bound** card showing `#pathfinder` bound to `pathfinder` with persona `Amiri, Chronicler (pf-chronicler)`.

---

## Step 3 — Bind `#music` to the Music coach

Open `#music` and run:

```text
/channel bind
```

In the **Bind Channel Domain & Persona** modal, enter:

- **Domain:** `Music` (`music`)
- **Persona ID / Preset:** `music-coach`
- **Display Name:** `Luthier`
- **Warmth:** `High`
- **Formality:** `Conversational`

You will see an ephemeral **Channel Bound** card showing `#music` bound to `music` with persona `Luthier (music-coach)`.

---

## Step 4 — Verify 2nd-brain isolation with `/vault stats`

First, run `/vault stats` inside `#pathfinder`:

```text
/vault stats
```

Sentinel blocks the command and returns an ephemeral **2nd-Brain Channel Required** card stating that `vault.*` commands only run in a `second_brain` channel or DM and pointing you to `#second-brain`.

Now switch to `#second-brain` and run the same command:

```text
/vault stats
```

This time Sentinel runs the command and posts your vault note, orphan, and link-density counts (`/vault stats` measures permanent notes inside `notes/`, so `Notes: 0` is expected on a fresh vault). We keep domain memory separated at the gateway so private vault notes never leak into game or music channels; see [About channel personalities and isolation](../explanation/channel-personalities-and-isolation.md) for how that boundary works.

---

## Step 5 — Talk to each persona with `/sen`

Send a `/sen` prompt in `#pathfinder`:

```text
/sen prompt:Give me a quick recap check-in before tonight's session.
```

You will see a reply from **Amiri, Chronicler** in `#pathfinder`.

Next, send a `/sen` prompt in `#music`:

```text
/sen prompt:What should I focus on in a 20-minute warm-up today?
```

You will see a reply from **Luthier** in `#music`.

You now have three isolated channels, each with its own domain boundary and persona, and your private 2nd brain stays locked to `#second-brain` and your DMs.

---

## Next steps

- [How to configure channel personalities and isolate your 2nd brain](../how-to/configure-channel-personalities.md) — bind thread overrides, enable persona webhooks, and customize persona files
- [Discord Command Reference](../reference/discord-commands.md) — full list of `/channel`, `/vault`, `/pf`, `/music`, and `/sen` commands
- [About channel personalities and isolation](../explanation/channel-personalities-and-isolation.md) — understand `ChannelGateway`, `SpaceScope`, and the methodology invariant
