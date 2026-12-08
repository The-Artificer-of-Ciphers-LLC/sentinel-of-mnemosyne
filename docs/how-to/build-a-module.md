# How to build a Sentinel module

Use this guide to create a new Path B module container that registers with Sentinel Core, exposes routes through the module gateway, and runs behind a Docker Compose profile. For the underlying contract, see [API and contracts reference](../reference/api-and-contracts.md).

---

## 1. Create the module directory and Python package

1. Create `modules/<name>/` with `pyproject.toml`, `Dockerfile`, `compose.yml`, `app/main.py`, `app/config.py`, and `tests/`.
2. Depend on `fastapi`, `uvicorn[standard]`, `httpx`, and `pydantic-settings`, plus `sentinel-shared` (copied via Docker additional context `shared: ../../shared`).

---

## 2. Implement startup registration and heartbeat

In `modules/<name>/app/main.py`:

1. Define `REGISTRATION_PAYLOAD` with your logical `name`, container `base_url` (for example, `http://<name>-module:8000`), and `routes` list.
2. In your FastAPI `lifespan` context manager:
   - `POST {SENTINEL_CORE_URL}/modules/register` with header `X-Sentinel-Key` and retry backoff.
   - Start a background 30-second heartbeat loop that re-posts `REGISTRATION_PAYLOAD` so a Sentinel Core restart self-heals.
3. Expose `GET /healthz` returning `{"status": "ok", "module": "<name>"}`.

For LLM completions, call Sentinel Core's `POST /provider/complete` via `SentinelCoreClient` rather than instantiating your own chat provider.

---

## 3. Add the Docker Compose fragment

1. Create `modules/<name>/compose.yml` with:
   - `profiles: ["<profile-name>"]` so the module remains opt-in.
   - `env_file: [../../.env]` and `secrets: [sentinel_api_key]`.
   - `depends_on: sentinel-core: condition: service_healthy`.
   - `healthcheck` targeting `http://localhost:8000/healthz`.
2. Add `- path: modules/<name>/compose.yml` to the root `docker-compose.yml` `include:` list.
3. Add a `--<profile-name>` flag to `sentinel.sh` and include `<profile-name>` in `ALL_KNOWN_PROFILES`.

---

## 4. Protect your vault namespace (if the module writes to Obsidian)

If your module writes notes under `<name>/` in Obsidian:

1. Add `<name>/` to `SWEEP_SKIP_PREFIXES` and `PROTECTED_NAMESPACES` (or provide a generator script like `modules/music/scripts/gen_sweep_protection_env.py`) so the vault sweeper never moves or trashes module notes.
2. Document your vault subtree in [Obsidian vault reference](../reference/obsidian-vault.md).

---

## 5. Add tests and verify

1. Add `pytest` unit tests under `modules/<name>/tests/` covering `/healthz`, registration payload, and route handlers.
2. Start the stack and verify registration:

   ```bash
   ./sentinel.sh --<profile-name> up -d --build
   curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/modules
   curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/modules/<name>/healthz
   ```
