"""Fail-soft async ListenBrainz client (LBZ-01..03).

Reads optional configuration from environment variables or Docker secrets:
- ``LISTENBRAINZ_USER``: ListenBrainz username whose listens/recommendations are queried.
- ``LISTENBRAINZ_TOKEN`` or ``/run/secrets/listenbrainz_token`` (or ``LISTENBRAINZ_TOKEN_FILE``):
  optional API token sent via ``Authorization: Token <token>``.

When unconfigured or unreachable, all methods degrade gracefully to an empty /
unavailable response without raising or blocking core logging.
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

DEFAULT_LISTENBRAINZ_BASE_URL = "https://api.listenbrainz.org/1"
DEFAULT_LISTENBRAINZ_SECRET_PATH = "/run/secrets/listenbrainz_token"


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


class ListenBrainzClient:
    """Async fail-soft client for the ListenBrainz v1 API."""

    def __init__(
        self,
        *,
        username: Optional[str] = None,
        token: Optional[str] = None,
        base_url: str = DEFAULT_LISTENBRAINZ_BASE_URL,
        http_client: Optional[httpx.AsyncClient] = None,
        timeout: float = 5.0,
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
        self.base_url = base_url.rstrip("/")
        self._http_client = http_client
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        """Return True when a ListenBrainz username is configured."""
        return bool(self.username)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
        return headers

    async def _get_json(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if self._http_client is not None:
            resp = await self._http_client.get(
                url,
                params=params,
                headers=self._headers(),
                timeout=self.timeout,
            )
        else:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(
                    url,
                    params=params,
                    headers=self._headers(),
                )
        if resp.status_code == 204:
            return {}
        resp.raise_for_status()
        return resp.json()

    async def get_recent_listens(self, count: int = 25) -> dict[str, Any]:
        """Fetch recent listens for the configured user, failing soft on any error."""
        if not self.is_configured:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "listens": [],
                "error": "LISTENBRAINZ_USER is not configured",
            }
        try:
            data = await self._get_json(
                f"user/{self.username}/listens",
                params={"count": count},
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
            logger.warning("ListenBrainz recent listens failed for %s: %s", self.username, exc)
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "listens": [],
                "error": str(exc),
            }

    async def get_cf_recommendations(self, count: int = 25) -> dict[str, Any]:
        """Fetch collaborative-filtering recording recommendations, failing soft on error."""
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
            logger.warning("ListenBrainz cf/recommendation failed for %s: %s", self.username, exc)
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "recommendations": [],
                "error": str(exc),
            }

    async def get_discovery(self, count: int = 25) -> dict[str, Any]:
        """Fetch both recent listens and CF recommendations in parallel."""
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
            self.get_recent_listens(count=count),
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
