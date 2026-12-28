# How to import a Foundry / Forge world export into Sentinel

Use this guide to import a full Foundry VTT or Forge world export (`data/messages/`, `data/actors/`, and `data/folders/`) into your Pathfinder 2e Obsidian vault with per-NPC dialogue histories and per-player chat timelines. For live roll/chat webhooks, see [Set up Sentinel Connector for the first time](../tutorial/foundry-first-setup.md); for vault layout, see [Obsidian vault reference](../reference/obsidian-vault.md).

**Prerequisites:** Sentinel Core, Obsidian Local REST API, and `pf2e-module` are running with `OBSIDIAN_VAULT_PATH` mounted at `/vault`, `SENTINEL_ADMIN_USER_IDS` is set in `.env`, and you have an unzipped Foundry/Forge world export containing `data/messages/` (LevelDB `CURRENT` / `MANIFEST-*` / `*.ldb` or legacy NeDB `messages.db`) and `data/actors/`.

---

## Stage the world export into the vault host directory

1. Copy the exported chat database into `vault/inbox/` on the Docker host (mounted inside `pf2e-module` at `/vault/inbox`):

   ```bash
   mkdir -p ./vault/inbox
   rsync -av /path/to/world-export/data/messages/ ./vault/inbox/
   ```

2. If you are also extracting NPCs and player characters from the world's `data/actors/` LevelDB, stage it temporarily alongside `inbox/`:

   ```bash
   mkdir -p ./vault/inbox-actors
   rsync -av /path/to/world-export/data/actors/ ./vault/inbox-actors/
   chmod -R a+rX ./vault/inbox ./vault/inbox-actors
   ```

---

## Import NPCs before chat logs

Importing NPC notes first lets the chat memory projector match speakers to existing NPCs and append `## Foundry Chat History` rows automatically.

1. Extract your `npc` actor records (plus any PC-sheet NPCs) from `data/actors/` as a JSON array and send them to `POST /modules/pathfinder/npc/import`:

   ```bash
   curl -sS -X POST http://localhost:8000/modules/pathfinder/npc/import \
     -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" \
     -H "Content-Type: application/json" \
     -d '{"actors_json":"[...]","user_id":"<your_discord_user_id>"}'
   ```

   - Duplicate actor names (such as multiple `Boar` or `Bandit` tokens) are skipped automatically by slug.
   - If you only have individual Foundry Actor JSON files, use `/pf npc import` in `#pathfinder` instead.

---

## Create player profiles and `_aliases.json` (optional)

If you want imported chat lines attributed to party characters under `mnemosyne/pf2e/players/{slug}.md`, create a profile and alias map before running the chat import:

1. Create `mnemosyne/pf2e/players/{slug}/profile.md` for each PC with frontmatter (`character_name`, `slug`, `level`, `ancestry`, `class`, `imported_from: foundry`).
2. Write `mnemosyne/pf2e/players/_aliases.json` mapping character names and any Foundry chat aliases to `{slug}`:

   ```json
   {
     "discord_id_to_slug": {
       "Alice": "alice",
       "Valeros (Val)": "valeros",
       "Valeros": "valeros"
     },
     "foundry_actor_to_discord_id": {}
   }
   ```

> [!WARNING]
> When writing `_aliases.json` through the Obsidian Local REST API (`PUT /vault/mnemosyne/pf2e/players/_aliases.json`), send `Content-Type: text/markdown` instead of `application/json`. Obsidian Local REST API rejects parsed JSON objects on `PUT /vault/...` with HTTP `500`.

---

## Refresh the NPC roster cache

Restart `pf2e-module` so its startup roster cache indexes all newly imported NPC notes:

```bash
docker compose -f docker-compose.ghcr.yml restart pf2e-module
docker compose -f docker-compose.ghcr.yml logs --tail=20 pf2e-module
```

Confirm `NPC roster cache loaded` appears in the logs before running the chat import.

---

## Preview and run the chat import

1. In your `#pathfinder` Discord channel (or over HTTP), run a dry-run preview first:

   ```text
   /pf admin foundry-import inbox_dir:/vault/inbox dry_run:true
   ```

   Or over HTTP:

   ```bash
   curl -sS --max-time 120 -X POST http://localhost:8000/modules/pathfinder/foundry/messages/import \
     -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" \
     -H "Content-Type: application/json" \
     -d '{"inbox_dir":"/vault/inbox","dry_run":true,"project_player_maps":true,"project_npc_history":true}'
   ```

2. Review the message counts (`ic`, `roll`, `ooc`, `system`) and `projection.unmatched_speakers`. Foundry v12+ `type="base"` / `style` messages and `rolls[]` arrays are classified automatically, and live imports populate `mnemosyne/pf2e/stats/campaign-ledger.md`.
3. Run the live import:

   ```text
   /pf admin foundry-import inbox_dir:/vault/inbox dry_run:false
   ```

---

## Rebuild campaign stats for existing imports

If you already imported a Foundry export before `pf2e-module` `v1.4.0` (or updated `_aliases.json` after importing), rebuild `mnemosyne/pf2e/stats/campaign-ledger.md` without re-writing chat transcripts:

```bash
curl -sS --max-time 120 -X POST http://localhost:8000/modules/pathfinder/foundry/stats/rebuild \
  -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" \
  -H "Content-Type: application/json" \
  -d '{"inbox_dir":"/vault/inbox","include_imported":true}'
```

---

## Verify and keep `vault/inbox/` for future exports

- Verify the archived chat transcript in `mnemosyne/pf2e/sessions/foundry-chat/<date>/`, NPC `## Foundry Chat History` sections in `mnemosyne/pf2e/npcs/`, player chat timelines in `mnemosyne/pf2e/players/`, and the campaign ledger at `mnemosyne/pf2e/stats/campaign-ledger.md`.
- Remove any temporary `vault/inbox-actors/` folder once actors are imported, **but keep `vault/inbox/` intact** — `.foundry_chat_import_state.json` and the `*_imported` file markers prevent duplicate writes when you drop in a newer cumulative Forge export later.
- Search, summarize, or inspect campaign stats anytime in `#pathfinder` with `/pf foundry search query:<query>`, `/pf foundry summarize query:<query>`, and `/pf stats` (add `bard:true` for a Bard's Tally narrative summary).
