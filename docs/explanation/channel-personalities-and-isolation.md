# About channel-scoped personalities and 2nd-brain isolation

**Type:** Explanation (Diataxis)
**Related:** [ADR-0011](../adr/0011-channel-scoped-personalities-and-second-brain-isolation.md) · [ADR-0012](../adr/0012-discord-surface-decomposition-and-persona-delivery.md) · [Architecture](architecture.md) · [About the Discord interaction model](discord-interaction-model.md) · [API and contracts reference](../reference/api-and-contracts.md)

Sentinel of Mnemosyne serves two distinct roles that used to share a single undifferentiated runtime path: a multi-channel conversational gateway (Discord guilds, threads, direct messages, and Apple Messages) and the owner's private `arscontexta` second brain. Separating those concerns inside `sentinel-core` and `interfaces/discord` ensures that public or domain-specific channels can adopt rich, channel-scoped personas without ever reading or polluting private vault memory.

---

## Separating gateway routing from the private 2nd brain via `SpaceScope`

Previously, `sentinel-core` treated every incoming `POST /message` as if it belonged to the owner's personal second brain. Interface adapters dropped channel and workspace identity at the `CorePort` seam, `MessageProcessor` loaded a single global `sentinel/persona.md`, `Recall` unconditionally assembled `self/*`, `ops/sessions/*`, and `notes/*` semantic recall, and every exchange scheduled session summaries and note filing into the owner's vault. In a shared Discord server, that meant Pathfinder roleplay, music practice chatter, and casual server messages could both surface private vault notes and write unwanted captures into `inbox/` or `ops/sessions/`.

Putting privacy isolation inside `sentinel-core` rather than inside individual interface containers means every transport—Discord, Apple Messages, or future adapters—inherits the same guarantee across one shared seam. `MessageEnvelope` now carries `ChannelAddress` (`source`, `channel_id`, `workspace_id`, `thread_id`), and `ChannelGateway` resolves each request into a `ChannelBinding` paired with a `SpaceScope`.

`SpaceScope` enforces Three-Space separation (`self/`, `notes/`, `ops/`) at both recall and write time. Only `second_brain` scopes load the owner's `self/*` files, `ops/reminders.md` (separated cleanly from `self_paths`), `ops/sessions/*`, and `notes/*` semantic recall, and only `second_brain` scopes trigger session-summary and note-intake writes. Domain scopes such as `pathfinder` (`mnemosyne/pf2e/*`) and `music` (`music/*`) see only their own vault subtrees, while `general` carries an empty memory scope.

---

## Why unbound guild channels fail safe to stateless `general`

In a multi-user Discord server, new channels and threads appear continuously, and forgetting to configure a channel must never expose private data. `ChannelGateway` therefore treats guild channels and owner direct messages asymmetrically. Owner direct messages (`workspace_id is None` for an `AccessPolicy.admin_ids` actor) resolve to `second_brain` with `memory_scope="owner_private"`. By contrast, any unbound guild channel fails closed to `domain_id="general"` with `memory_scope="ephemeral"`—performing zero owner vault reads and zero `inbox/` or `ops/` writes.

Explicitly binding a guild channel to `second_brain` is restricted to `SENTINEL_ADMIN_USER_IDS` and forces `owner_only=True` (`access_mode="owner_only"`), so non-owner guild members cannot dispatch to a `second_brain` channel even if one is bound in a shared server.

---

## Why "Personality never contradicts methodology"

A channel-scoped assistant needs more than a display name; it needs a consistent voice across domains such as *Amiri, Chronicler* in `#pathfinder`, *Luthier* in `#music`, or *Sentinel* in `#second-brain`. However, letting free-form persona prompts override system instructions creates fragile behavior—for example, a playful persona telling the model to skip Pathfinder 2e rules verification or ignore the 6 Rs vault schema.

`PersonalityEngine` prevents this by separating machine-readable personality parameters from natural-prose realization and enforcing structural prompt ordering. Each persona's four `arscontexta` dimensions (`warmth`, `opinionatedness`, `formality`, `emotional_awareness`) and their rationale live in `ops/derivation/{persona_id}.md`, while `self/identities/{persona_id}.md` holds the compiled natural-prose identity (never raw configuration keys or numeric scores). At request time, `MessageProcessor` always composes `system_prompt = [DomainMethodology] + [PersonaIdentityProse]` and validates the methodology invariant: personality shapes tone and voice, but never disables or contradicts domain methodology.

---

## Why single-bot + `SurfaceRouter` + Webhooks over multi-bot containers

An alternative to channel-scoped routing inside one Discord container would be running separate Discord bot containers—one bot per domain or persona—each with its own token, Gateway WebSocket connection, and command tree. That approach fragments operational state and user ergonomics: operators must manage N bot tokens and N container lifecycles, global slash commands multiply across bots, and stateless `ActionToken` buttons (`Reply`, `Reply in Scene`) cannot share a unified interaction loop.

Keeping a single Discord bot container and decomposing its internals behind `SurfaceRouter` and `DiscordWebhookDeliveryAdapter` avoids that operational multiplication. `SurfaceRouter` resolves the active `ChannelBinding` on every slash command, Message Context Menu, `@mention`, DM, and `ActionToken` callback, blocking cross-domain commands (such as `/vault` in a `pathfinder` channel) with an ephemeral redirect card. For outbound presentation, `DiscordWebhookDeliveryAdapter` posts guild channel replies through a channel-cached Discord Webhook using the `ResponseEnvelope`'s `display_name` and `avatar_url`, giving each channel its own visible persona. Whenever Webhooks are unavailable—in DMs, user-installed contexts, ephemeral responses, or channels without `Manage Webhooks`—delivery falls back cleanly to `ui.LayoutView` Components V2.
