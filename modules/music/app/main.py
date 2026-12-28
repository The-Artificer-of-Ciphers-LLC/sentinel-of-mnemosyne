"""
music-module — Music Lesson Tracker FastAPI service (Phase 48 scaffold, MUS-01/MUS-02).

Endpoints:
  GET /healthz — module health check (proxied by sentinel-core at GET /modules/music/healthz)

Startup:
  lifespan calls POST /modules/register on sentinel-core with exponential backoff retry.
  If all 5 attempts fail, module exits with code 1 (Docker restart policy brings it back).
  lifespan also creates a persistent ObsidianClient on app.state (core-only, D-03/MUS-02)
  and starts a 30s re-registration heartbeat so a sentinel-core restart self-heals (D-12).

Phase-48 scope is deliberately minimal: only the healthz route is registered.
Real practice-logging / idea-capture / history-query / routine-builder routes
arrive in Phases 49+ — this module ships with zero Core code changes (MUS-01).
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.integrations.listenbrainz import ListenBrainzClient, ListenBrainzPoller
from app.obsidian import ObsidianClient
from app.routes import router as routes_router
from app.routes.idea import router as idea_router
from app.routes.lesson import router as lesson_router
from app.routes.practice import router as practice_router
from app.seed import seed_music_hub

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Registration payload (D-11, D-12).
# name: "music" — module registry name. Docker service name is also
# "music-module" (no pf2e-style profile/registry-name split — that split
# only exists because pf2e's Docker service predates its logical rename).
# base_url: "http://music-module:8000" — must match the compose service name.
# Minimal route set for Phase 48: healthz only.
REGISTRATION_PAYLOAD = {
    "name": "music",
    "base_url": "http://music-module:8000",
    "routes": [
        {"path": "healthz", "description": "music module health check"},
        {"path": "practice/log", "description": "log a music practice session"},
        {"path": "lesson/log", "description": "log a music lesson"},
        {"path": "idea/capture", "description": "capture a song or musical idea"},
        {"path": "history/piece", "description": "get practice history and BPM progression for a piece"},
        {"path": "history/window", "description": "get practice history within a date window"},
        {"path": "history/summary", "description": "get overall practice summary and streak metrics"},
        {"path": "routine/build", "description": "build a history-aware practice routine"},
        {"path": "routine/plan", "description": "generate a multi-week progressive practice plan"},
        {"path": "routine/list", "description": "list saved practice routines"},
        {"path": "routine/feedback", "description": "record feedback and rating for a practice routine"},
        {"path": "discovery/listenbrainz", "description": "get recent listens and recommendations from ListenBrainz"},
        {"path": "discovery/listenbrainz/enrich", "description": "enrich a vault note with ListenBrainz listens"},
        {"path": "discovery/discogs", "description": "get Discogs wantlist and similar release recommendations"},
        {"path": "discovery/discogs/wantlist", "description": "add a Discogs release to wantlist and enrich an idea note"},
        {"path": "discovery/recommendations", "description": "get paired ListenBrainz and Discogs recommendations"},
        {"path": "audio/metronome/grid", "description": "generate a deterministic metronome click grid"},
        {"path": "audio/metronome/tap", "description": "calculate BPM from tap-tempo timestamps"},
        {"path": "audio/tuner/analyze", "description": "analyze a pitch frequency against a tuning preset"},
        {"path": "audio/tuner/presets", "description": "list built-in instrument tuning presets"},
        {"path": "audio/analyze", "description": "analyze WAV audio DSP metrics and optionally attach to a note"},
        {"path": "audio/transcribe", "description": "transcribe WAV audio to key, chords, melody, and ABC notation"},
        {"path": "daw/parse", "description": "parse Ableton, FL Studio, or REAPER project metadata"},
        {"path": "daw/link", "description": "link parsed DAW project metadata to a vault note"},
        {"path": "gamification/report", "description": "get practice streak, XP, level, and challenge summary"},
        {"path": "gamification/badges", "description": "list earned and locked practice achievement badges"},
        {"path": "gamification/goals", "description": "list or create practice goals"},
        {"path": "gamification/goals/update", "description": "update status of an existing practice goal"},
    ],
}


async def _registration_heartbeat() -> None:
    """Re-register with Sentinel Core every 30 s so a sentinel-core restart self-heals.

    Non-fatal: a failed heartbeat logs a warning and retries on the next tick.
    Cancelled cleanly by the lifespan on shutdown.
    """
    while True:
        await asyncio.sleep(30)
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{settings.sentinel_core_url}/modules/register",
                    json=REGISTRATION_PAYLOAD,
                    headers={"X-Sentinel-Key": os.environ.get("SENTINEL_API_KEY") or settings.sentinel_api_key},
                    timeout=10.0,
                )
                resp.raise_for_status()
                logger.debug("Heartbeat: re-registered with Sentinel Core")
        except Exception as exc:
            logger.warning("Heartbeat: re-registration failed: %s", exc)


async def _register_with_retry(client: httpx.AsyncClient) -> None:
    """Register with Sentinel Core — 5 attempts, exponential backoff 1s->2s->4s->8s->16s.

    Exits with SystemExit(1) if all attempts fail so Docker restart policy can recover.
    """
    delays = [1, 2, 4, 8, 16]
    for attempt, delay in enumerate(delays, start=1):
        try:
            resp = await client.post(
                f"{settings.sentinel_core_url}/modules/register",
                json=REGISTRATION_PAYLOAD,
                headers={"X-Sentinel-Key": os.environ.get("SENTINEL_API_KEY") or settings.sentinel_api_key},
                timeout=10.0,
            )
            resp.raise_for_status()
            logger.info("Registered with Sentinel Core (attempt %d)", attempt)
            return
        except Exception as exc:
            logger.warning("Registration attempt %d/%d failed: %s", attempt, len(delays), exc)
            if attempt < len(delays):
                await asyncio.sleep(delay)
    logger.error("All %d registration attempts failed — exiting", len(delays))
    raise SystemExit(1)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup: register with Sentinel Core + create persistent core-only ObsidianClient."""
    # Registration uses a short-lived client (registration is a one-shot op)
    async with httpx.AsyncClient() as client:
        await _register_with_retry(client)

    # Persistent ObsidianClient (core-only, D-03/MUS-02) for future vault-write routes.
    # The client lives for the module's full lifetime — created once, shared across requests.
    async with httpx.AsyncClient() as obsidian_http_client:
        obsidian_client = ObsidianClient(
            http_client=obsidian_http_client,
            base_url=settings.obsidian_base_url,
            api_key=settings.obsidian_api_key,
        )
        app.state.obsidian_client = obsidian_client
        # Seed the music/ hub-mesh (MUS-05, D-08). Graceful: a vault outage at
        # startup is logged and swallowed, never crashes the module (mirrors
        # the degrade-gracefully shape of ObsidianClientCore's own methods).
        try:
            await seed_music_hub(obsidian_client)
        except Exception:
            logger.exception("Failed to seed music/ hub-mesh at startup")
        heartbeat_task = asyncio.create_task(_registration_heartbeat())
        poller_task: asyncio.Task[None] | None = None
        if settings.music_listenbrainz_enabled:
            poller = ListenBrainzPoller(
                ListenBrainzClient(
                    username=settings.listenbrainz_user or None,
                    token=settings.listenbrainz_token or None,
                    enabled=True,
                ),
                poll_interval=float(settings.listenbrainz_poll_interval_seconds),
            )
            app.state.listenbrainz_poller = poller
            poller_task = asyncio.create_task(poller.run_forever())
        else:
            app.state.listenbrainz_poller = None
        try:
            yield
        finally:
            if poller_task is not None:
                poller_task.cancel()
                try:
                    await poller_task
                except asyncio.CancelledError:
                    pass
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
    # obsidian_http_client closes when the async with block exits (on shutdown)


app = FastAPI(
    title="Music Module",
    version="0.7.0",
    description="Music Lesson Tracker module for Sentinel of Mnemosyne",
    lifespan=lifespan,
)

app.include_router(practice_router)
app.include_router(lesson_router)
app.include_router(idea_router)
app.include_router(routes_router)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Module health check — proxied by sentinel-core at GET /modules/music/healthz.

    Returns {"status": "ok", "module": "music"}.
    """
    return JSONResponse({"status": "ok", "module": "music"})
