# How to configure Music integrations, audio tools, DAW linking, and practice goals

Use this guide to enable ListenBrainz and Discogs integrations, analyze and transcribe WAV recordings, parse and link DAW projects, manage practice goals, and opt into Core ambient recall. For full command syntax and environment variable defaults, see the [Discord Command Reference](../reference/discord-commands.md) and [Configuration Reference](../reference/configuration.md). For design rationale, see [About the Music module architecture](../explanation/music-module-architecture.md).

**Prerequisites:** Sentinel Core, the Discord bot, and the Music module (`--profile music`) are running. Run `:music` commands inside a `/sen` Discord thread.

---

## Enable ListenBrainz polling and note enrichment

1. Create the Docker secret file with your ListenBrainz user token:

   ```bash
   echo -n "<your_listenbrainz_token>" > secrets/listenbrainz_token
   ```

   If you are not using Docker secrets, set `LISTENBRAINZ_TOKEN=<your_listenbrainz_token>` in `.env` instead.

2. Add the integration flags to `.env`:

   ```dotenv
   MUSIC_LISTENBRAINZ_ENABLED=true
   LISTENBRAINZ_USER=<your_listenbrainz_username>
   ```

   If you want a custom polling cadence, also set `LISTENBRAINZ_POLL_INTERVAL_SECONDS` (default `300`).

3. Restart the Music module to load the updated environment and secret:

   ```bash
   docker compose -f docker-compose.ghcr.yml --profile music up -d music-module
   ```

4. Verify recent listens from Discord:

   ```text
   :music listens
   ```

5. Attach recent listens to an existing vault note:

   ```text
   :music enrich music/practice-log/2026-12-27-guitar.md 5
   ```

---

## Enable Discogs wantlist and paired recommendations

1. Create the Docker secret file with your Discogs personal access token:

   ```bash
   echo -n "<your_discogs_token>" > secrets/discogs_token
   ```

   If you are not using Docker secrets, set `DISCOGS_TOKEN=<your_discogs_token>` in `.env` instead.

2. Add the Discogs flags to `.env`:

   ```dotenv
   MUSIC_DISCOGS_ENABLED=true
   DISCOGS_USERNAME=<your_discogs_username>
   ```

3. Restart the Music module:

   ```bash
   docker compose -f docker-compose.ghcr.yml --profile music up -d music-module
   ```

4. Search Discogs releases or look up a specific release ID:

   - **By search query:** `:music discogs query=Kind of Blue limit=5`
   - **By release ID:** `:music discogs release=123456`

5. Add a release to your Discogs wantlist (optionally linking an idea note slug or path):

   ```text
   :music want 123456 | notes=Modal jazz voicing study | idea=autumn-leaves-reharm
   ```

6. If both ListenBrainz and Discogs are enabled, fetch paired recommendations:

   ```text
   :music recs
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

- **If you want deterministic `:music history` queries only:** leave `MUSIC_AMBIENT_RECALL_ENABLED=false` (the default).
