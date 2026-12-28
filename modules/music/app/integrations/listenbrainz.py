"""Fail-soft async ListenBrainz client, poller, and note enrichment (LBZ-01..03).

Reads optional configuration from environment variables or Docker secrets:
- ``MUSIC_LISTENBRAINZ_ENABLED``: optional boolean feature flag (``false``/``0`` disables).
- ``LISTENBRAINZ_USER``: ListenBrainz username whose listens/recommendations are queried.
- ``LISTENBRAINZ_TOKEN`` or ``/run/secrets/listenbrainz_token`` (or ``LISTENBRAINZ_TOKEN_FILE``):
  optional API token sent via ``Authorization: Token <token>``.

When disabled, unconfigured, or unreachable, all methods degrade gracefully to an
empty / unavailable response without raising or blocking core logging.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from pathlib import Path
from typing import Any, Optional

import httpx

from app.notes import mutate_note_document, parse_note_document

logger = logging.getLogger(__name__)

DEFAULT_LISTENBRAINZ_BASE_URL = "https://api.listenbrainz.org/1"
DEFAULT_LISTENBRAINZ_SECRET_PATH = "/run/secrets/listenbrainz_token"


def _parse_bool_env(env_var: str) -> Optional[bool]:
    """Parse an optional boolean environment variable, returning None if unset."""
    raw = os.environ.get(env_var)
    if raw is None:
        return None
    normalized = raw.strip().lower()
    if not normalized:
        return None
    if normalized in {"0", "false", "no", "off"}:
        return False
    if normalized in {"1", "true", "yes", "on"}:
        return True
    return None


def _read_secret_or_env(
    env_var: str,
    file_env_var: str,
    default_secret_path: str,
) -> str:
    """Resolve a secret from env var, explicit file env var, or Docker secret file."""
    direct = os.environ.get(env_var, "").strip()
    if direct:
        return direct

    secret_path = os.environ.get(file_env_var, "").strip() or default_secret_path
    try:
        path = Path(secret_path)
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.debug("Could not read secret file %s: %s", secret_path, exc)
    return ""


def _parse_rate_limit_headers(
    headers: httpx.Headers,
) -> tuple[Optional[int], Optional[float]]:
    """Extract X-RateLimit-Remaining and X-RateLimit-Reset-In headers safely."""
    remaining: Optional[int] = None
    reset_in: Optional[float] = None

    raw_remaining = headers.get("X-RateLimit-Remaining")
    if raw_remaining is not None:
        try:
            remaining = int(raw_remaining.strip())
        except ValueError:
            remaining = None

    raw_reset = headers.get("X-RateLimit-Reset-In")
    if raw_reset is not None:
        try:
            reset_in = float(raw_reset.strip())
        except ValueError:
            reset_in = None

    return remaining, reset_in


def _normalize_listen(raw: dict[str, Any]) -> dict[str, Any]:
    """Extract a clean summary dict from a raw ListenBrainz listen object."""
    meta = raw.get("track_metadata") or {}
    additional = meta.get("additional_info") or {}
    return {
        "listened_at": raw.get("listened_at"),
        "artist_name": meta.get("artist_name") or "",
        "track_name": meta.get("track_name") or "",
        "release_name": meta.get("release_name") or "",
        "recording_mbid": additional.get("recording_mbid") or raw.get("recording_msid"),
    }


def _normalize_recommendation(raw: dict[str, Any]) -> dict[str, Any]:
    """Extract a clean summary dict from a raw ListenBrainz cf/recommendation entry."""
    return {
        "recording_mbid": raw.get("recording_mbid") or "",
        "score": raw.get("score"),
        "latest_listened_at": raw.get("latest_listened_at"),
    }


def enrich_note_with_listens(
    note_content: str,
    listens: list[dict[str, Any]],
) -> str:
    """Update frontmatter and ``_schema`` ``listenbrainz_context`` without altering prose."""
    parsed = parse_note_document(note_content)
    normalized = [
        {
            "listened_at": item.get("listened_at"),
            "artist_name": item.get("artist_name") or "",
            "track_name": item.get("track_name") or "",
            "release_name": item.get("release_name") or "",
            "recording_mbid": item.get("recording_mbid"),
        }
        for item in listens
        if isinstance(item, dict)
    ]
    context = {
        "listen_count": len(normalized),
        "recent_listens": normalized[:10],
    }
    fm_updates: dict[str, Any] = {"listenbrainz_context": context}

    if "listenbrainz_recording_mbid" in parsed.frontmatter:
        first_mbid = next(
            (item["recording_mbid"] for item in normalized if item.get("recording_mbid")),
            None,
        )
        if first_mbid:
            fm_updates["listenbrainz_recording_mbid"] = first_mbid

    return mutate_note_document(
        note_content,
        frontmatter_updates=fm_updates,
        schema_updates={"listenbrainz_context": context} if parsed.has_schema else None,
    )


class ListenBrainzClient:
    """Async fail-soft client for the ListenBrainz v1 API."""

    def __init__(
        self,
        *,
        username: Optional[str] = None,
        token: Optional[str] = None,
        base_url: str = DEFAULT_LISTENBRAINZ_BASE_URL,
        http_client: Optional[httpx.AsyncClient] = None,
        timeout: float = 15.0,
        enabled: Optional[bool] = None,
        max_rate_limit_wait: float = 5.0,
    ) -> None:
        self.username = (
            username
            if username is not None
            else os.environ.get("LISTENBRAINZ_USER", "").strip()
        )
        self.token = (
            token
            if token is not None
            else _read_secret_or_env(
                "LISTENBRAINZ_TOKEN",
                "LISTENBRAINZ_TOKEN_FILE",
                DEFAULT_LISTENBRAINZ_SECRET_PATH,
            )
        )
        env_enabled = _parse_bool_env("MUSIC_LISTENBRAINZ_ENABLED")
        self.enabled: bool = (
            enabled
            if enabled is not None
            else (True if env_enabled is None else env_enabled)
        )
        self.base_url = base_url.rstrip("/")
        self._http_client = http_client
        self.timeout = timeout
        self.max_rate_limit_wait = max_rate_limit_wait
        self.rate_limit_remaining: Optional[int] = None
        self.rate_limit_reset_in: Optional[float] = None

    @property
    def is_configured(self) -> bool:
        """Return True when a ListenBrainz username is configured."""
        return bool(self.username)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
        return headers

    def _record_rate_limit(self, resp: httpx.Response) -> None:
        remaining, reset_in = _parse_rate_limit_headers(resp.headers)
        if remaining is not None:
            self.rate_limit_remaining = remaining
        if reset_in is not None:
            self.rate_limit_reset_in = reset_in

    async def _send_get(
        self,
        url: str,
        params: Optional[dict[str, Any]],
    ) -> httpx.Response:
        if self._http_client is not None:
            return await self._http_client.get(
                url,
                params=params,
                headers=self._headers(),
                timeout=self.timeout,
            )
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            return await client.get(
                url,
                params=params,
                headers=self._headers(),
            )

    async def _get_json(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        resp = await self._send_get(url, params)
        self._record_rate_limit(resp)

        if resp.status_code == 429:
            wait_s = min(
                max(self.rate_limit_reset_in if self.rate_limit_reset_in is not None else 0.0, 0.0),
                self.max_rate_limit_wait,
            )
            if wait_s > 0:
                await asyncio.sleep(wait_s)
            resp = await self._send_get(url, params)
            self._record_rate_limit(resp)

        if resp.status_code == 204:
            return {}
        resp.raise_for_status()
        return resp.json()

    async def get_recent_listens(
        self,
        count: int = 25,
        min_ts: Optional[int] = None,
    ) -> dict[str, Any]:
        """Fetch recent listens for the configured user, failing soft on any error."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "listens": [],
                "error": "ListenBrainz integration is disabled",
            }
        if not self.is_configured:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "listens": [],
                "error": "LISTENBRAINZ_USER is not configured",
            }
        try:
            params: dict[str, Any] = {"count": count}
            if min_ts is not None:
                params["min_ts"] = min_ts
            data = await self._get_json(
                f"user/{self.username}/listens",
                params=params,
            )
            raw_listens = (data.get("payload") or {}).get("listens") or []
            listens = [
                _normalize_listen(item)
                for item in raw_listens
                if isinstance(item, dict)
            ]
            return {
                "status": "ok",
                "configured": True,
                "username": self.username,
                "listens": listens,
                "error": None,
            }
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            err_msg = str(exc) or type(exc).__name__
            logger.warning("ListenBrainz recent listens failed for %s: %s", self.username, err_msg)
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "listens": [],
                "error": err_msg,
            }

    async def get_cf_recommendations(self, count: int = 25) -> dict[str, Any]:
        """Fetch collaborative-filtering recording recommendations, failing soft on error."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "recommendations": [],
                "error": "ListenBrainz integration is disabled",
            }
        if not self.is_configured:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "recommendations": [],
                "error": "LISTENBRAINZ_USER is not configured",
            }
        try:
            data = await self._get_json(
                f"cf/recommendation/user/{self.username}/recording",
                params={"count": count},
            )
            raw_mbids = (data.get("payload") or {}).get("mbids") or []
            recommendations = [
                _normalize_recommendation(item)
                for item in raw_mbids
                if isinstance(item, dict)
            ]
            return {
                "status": "ok",
                "configured": True,
                "username": self.username,
                "recommendations": recommendations,
                "error": None,
            }
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            err_msg = str(exc) or type(exc).__name__
            logger.warning("ListenBrainz cf/recommendation failed for %s: %s", self.username, err_msg)
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "recommendations": [],
                "error": err_msg,
            }

    async def get_discovery(
        self,
        count: int = 25,
        min_ts: Optional[int] = None,
    ) -> dict[str, Any]:
        """Fetch both recent listens and CF recommendations in parallel."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "listens": [],
                "recommendations": [],
                "error": "ListenBrainz integration is disabled",
            }
        if not self.is_configured:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "listens": [],
                "recommendations": [],
                "error": "LISTENBRAINZ_USER is not configured",
            }

        listens_res, recs_res = await asyncio.gather(
            self.get_recent_listens(count=count, min_ts=min_ts),
            self.get_cf_recommendations(count=count),
        )
        errors = [
            err for err in (listens_res.get("error"), recs_res.get("error")) if err
        ]
        statuses = {listens_res["status"], recs_res["status"]}
        if statuses == {"ok"}:
            overall_status = "ok"
        elif statuses == {"unavailable"}:
            overall_status = "unavailable"
        else:
            overall_status = "degraded"

        return {
            "status": overall_status,
            "configured": True,
            "username": self.username,
            "listens": listens_res["listens"],
            "recommendations": recs_res["recommendations"],
            "error": "; ".join(errors) if errors else None,
        }


class ListenBrainzPoller:
    """Fail-soft incremental poller for ListenBrainz recent listens."""

    def __init__(
        self,
        client: ListenBrainzClient,
        *,
        poll_interval: float = 300.0,
        count: int = 25,
        cache_limit: int = 100,
        high_water_mark: Optional[int] = None,
    ) -> None:
        self.client = client
        self.poll_interval = poll_interval
        self.count = count
        self.cache_limit = cache_limit
        self.high_water_mark: Optional[int] = high_water_mark
        self.recent_listens: list[dict[str, Any]] = []
        self.last_status: Optional[str] = None
        self.last_error: Optional[str] = None

    async def poll_once(self) -> dict[str, Any]:
        """Execute a single incremental poll and update cache + high-water-mark."""
        try:
            result = await self.client.get_recent_listens(
                count=self.count,
                min_ts=self.high_water_mark,
            )
        except Exception as exc:  # pragma: no cover - defensive fail-soft guard
            logger.warning("ListenBrainzPoller poll_once failed unexpectedly: %s", exc)
            self.last_status = "unavailable"
            self.last_error = str(exc)
            return {
                "status": "unavailable",
                "listens": [],
                "new_listens": [],
                "high_water_mark": self.high_water_mark,
                "cached_count": len(self.recent_listens),
                "error": str(exc),
            }

        self.last_status = result.get("status")
        self.last_error = result.get("error")
        fetched = result.get("listens") or []

        new_listens: list[dict[str, Any]] = []
        for item in fetched:
            ts = item.get("listened_at")
            if (
                self.high_water_mark is not None
                and isinstance(ts, int)
                and ts <= self.high_water_mark
            ):
                continue
            new_listens.append(item)

        if new_listens:
            timestamps = [
                item["listened_at"]
                for item in new_listens
                if isinstance(item.get("listened_at"), int)
            ]
            if timestamps:
                max_ts = max(timestamps)
                self.high_water_mark = (
                    max_ts
                    if self.high_water_mark is None
                    else max(self.high_water_mark, max_ts)
                )

            seen_keys = {
                (
                    entry.get("listened_at"),
                    entry.get("artist_name"),
                    entry.get("track_name"),
                )
                for entry in self.recent_listens
            }
            merged = list(self.recent_listens)
            for item in new_listens:
                key = (
                    item.get("listened_at"),
                    item.get("artist_name"),
                    item.get("track_name"),
                )
                if key not in seen_keys:
                    seen_keys.add(key)
                    merged.append(item)

            merged.sort(
                key=lambda entry: entry.get("listened_at") or 0,
                reverse=True,
            )
            self.recent_listens = merged[: self.cache_limit]

        return {
            "status": result.get("status", "unavailable"),
            "listens": new_listens,
            "new_listens": new_listens,
            "high_water_mark": self.high_water_mark,
            "cached_count": len(self.recent_listens),
            "error": result.get("error"),
        }

    async def run_forever(
        self,
        *,
        stop_event: Optional[asyncio.Event] = None,
        max_iterations: Optional[int] = None,
    ) -> None:
        """Continuously poll ListenBrainz until stopped or ``max_iterations`` reached."""
        iterations = 0
        while True:
            if stop_event is not None and stop_event.is_set():
                return
            await self.poll_once()
            iterations += 1
            if max_iterations is not None and iterations >= max_iterations:
                return

            wait_s = self.poll_interval
            if (
                self.client.rate_limit_remaining == 0
                and self.client.rate_limit_reset_in is not None
            ):
                wait_s = max(wait_s, float(self.client.rate_limit_reset_in))

            if stop_event is not None:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=wait_s)
                    return
                except asyncio.TimeoutError:
                    continue
            else:
                await asyncio.sleep(wait_s)
