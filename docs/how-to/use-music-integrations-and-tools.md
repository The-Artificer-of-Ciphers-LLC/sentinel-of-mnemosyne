# How to configure Music integrations, audio tools, DAW linking, and practice goals

Use this guide to enable ListenBrainz and Discogs integrations, analyze and transcribe WAV recordings, parse and link DAW projects, manage practice goals, and opt into Core ambient recall. For full command syntax and environment variable defaults, see the [Discord Command Reference](../reference/discord-commands.md) and [Configuration Reference](../reference/configuration.md). For design rationale, see [About the Music module architecture](../explanation/music-module-architecture.md).

**Prerequisites:** Sentinel Core, the Discord bot, and the Music module (`--profile music`) are running. Use zero-intent `/music` slash commands in `#music` (or any allowed channel); legacy `:music` commands require `MESSAGE_CONTENT` and run inside `/sen` threads.

---

## Enable ListenBrainz polling and note enrichment

1. Configure your ListenBrainz user token and integration flags in `.env`:

   - **If using `docker-compose.ghcr.yml` (default):** set `LISTENBRAINZ_TOKEN` directly in `.env` (Compose loads `.env` into `music-module` automatically):

     ```dotenv
     MUSIC_LISTENBRAINZ_ENABLED=true
     LISTENBRAINZ_USER=<your_listenbrainz_username>
     LISTENBRAINZ_TOKEN=<your_listenbrainz_token>
     ```

   - **If using custom Docker secrets:** write `secrets/listenbrainz_token`, mount it under `music-module.secrets` in Compose, and set `MUSIC_LISTENBRAINZ_ENABLED=true` and `LISTENBRAINZ_USER=<your_listenbrainz_username>` in `.env`.

   If you want a custom polling cadence, also set `LISTENBRAINZ_POLL_INTERVAL_SECONDS` (default `300`).

2. Restart the Music module to load the updated environment:

   ```bash
   docker compose -f docker-compose.ghcr.yml --profile music up -d music-module
   ```

3. Verify recent listens directly in `#music`:

   ```text
   /music listens
   ```

   *(Legacy thread shorthand: `:music listens`.)*

4. Attach recent listens to an existing vault note:

   ```text
   /music enrich note_path:music/practice-log/2026-12-27-guitar.md count:5
   ```

---

## Enable Discogs wantlist and paired recommendations

1. Configure your Discogs personal access token and integration flags in `.env`:

   - **If using `docker-compose.ghcr.yml` (default):** set `DISCOGS_TOKEN` directly in `.env`:

     ```dotenv
     MUSIC_DISCOGS_ENABLED=true
     DISCOGS_USERNAME=<your_discogs_username>
     DISCOGS_TOKEN=<your_discogs_token>
     ```

   - **If using custom Docker secrets:** write `secrets/discogs_token`, mount it under `music-module.secrets` in Compose, and set `MUSIC_DISCOGS_ENABLED=true` and `DISCOGS_USERNAME=<your_discogs_username>` in `.env`.

2. Restart the Music module:

   ```bash
   docker compose -f docker-compose.ghcr.yml --profile music up -d music-module
   ```

3. Search Discogs releases or look up a specific release ID in `#music` (search results are deduplicated by release/master):

   - **By search query:** `/music discogs query:Kind of Blue limit:5`
   - **By release ID:** `/music discogs release:123456`

4. Add a release to your Discogs wantlist (optionally linking an idea note slug or path):

   ```text
   /music want release_id:123456 notes:Modal jazz voicing study idea:autumn-leaves-reharm
   ```

5. If both ListenBrainz and Discogs are enabled, fetch paired recommendations (uses two-stage Discogs `style`/`genre` related-artist discovery, round-robin seed selection, and album-title/`master_id` deduplication while excluding albums you have already listened to):

   ```text
   /music recs count:10 limit:8
   ```

---

## Analyze and transcribe a WAV recording

- **If you want pitch, loudness, clipping, and tempo metrics only:**

  ```text
  :music audio analyze /path/to/take.wav
  ```

- **If you want to attach those metrics to an existing vault note:**

  ```text
  :music audio analyze /path/to/take.wav | note=music/practice-log/2026-12-27-guitar.md
  ```

- **If you want to preview estimated key, chord grid, and ABC notation without saving a note:**

  ```text
  :music audio transcribe /path/to/take.wav
  ```

- **If you want to save the transcription as a new idea note:**

  ```text
  :music audio transcribe /path/to/take.wav | title=Chorus Sketch | instrument=guitar | save=true
  ```

  Add `| note=<path>` if you also want to attach the transcription to an existing note. If passing base64 audio instead of a file path, prefix it with `b64:`.

---

## Parse and link DAW projects

Supported formats are Ableton Live (`.als`), REAPER (`.rpp`), and JSON DAW exports.

- **If you want to inspect DAW project metadata (BPM, key, tracks, plugins) without creating a note:**

  ```text
  :music daw parse /path/to/project.als
  ```

- **If you want to create an idea note from the project:**

  ```text
  :music daw parse /path/to/project.als | create=idea | title=Midnight Sketch
  ```

- **If you want to log a practice session from the project:**

  ```text
  :music daw parse /path/to/project.rpp | create=practice | instrument=synth | minutes=45
  ```

- **If you want to link a DAW project to an existing vault note:**

  ```text
  :music daw link music/ideas/midnight-sketch.md | /path/to/project.als
  ```

  Add `| daw=ableton` (or `reaper`) if the file extension does not identify the DAW.

---

## Set and track practice goals

1. Create a practice goal:

   - **Instrument-wide goal:**

     ```text
     :music goal set 10 Hours of Guitar | total_minutes=600 | instrument=guitar | deadline=2027-01-31
     ```

   - **Piece-specific goal:**

     ```text
     :music goal set Autumn Leaves Tempo | piece_bpm=120 | piece=autumn-leaves
     ```

2. List active goals and current progress:

   ```text
   :music goals
   ```

3. Update a goal's status (`active`, `completed`, `paused`, or `archived`) or target using its `goal_id` from `:music goals`:

   ```text
   :music goal update <goal_id> | status=completed
   ```

---

## Opt into Core ambient recall

By default, `music/` notes are excluded from Sentinel Core's warm Recall so practice logs do not surface unprompted in general conversations.

- **If you want Core's warm Recall to include `music/` notes during `/sen` conversations:**

  1. Set `MUSIC_AMBIENT_RECALL_ENABLED=true` in `.env`.
  2. Restart `sentinel-core`:

     ```bash
     docker compose -f docker-compose.ghcr.yml --profile music up -d sentinel-core
     ```

- **If you want deterministic `/music history` (or `:music history`) queries only:** leave `MUSIC_AMBIENT_RECALL_ENABLED=false` (the default).
