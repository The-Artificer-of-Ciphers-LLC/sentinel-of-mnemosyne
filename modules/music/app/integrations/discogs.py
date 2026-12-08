"""Fail-soft async Discogs client (DSC-01..03).

Reads optional configuration from environment variables or Docker secrets:
- ``DISCOGS_USERNAME``: Discogs username for wantlist lookup.
- ``DISCOGS_TOKEN`` or ``/run/secrets/discogs_token`` (or ``DISCOGS_TOKEN_FILE``):
  optional personal access token sent via ``Authorization: Discogs token=<token>``.

When unconfigured or unreachable, all methods degrade gracefully to an empty /
unavailable response without raising or blocking core logging.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Optional

import httpx

from app.integrations.listenbrainz import _read_secret_or_env

logger = logging.getLogger(__name__)

DEFAULT_DISCOGS_BASE_URL = "https://api.discogs.com"
DEFAULT_DISCOGS_SECRET_PATH = "/run/secrets/discogs_token"
DEFAULT_USER_AGENT = "SentinelOfMnemosyneMusic/0.4.0"


def _normalize_wantlist_item(raw: dict[str, Any]) -> dict[str, Any]:
    """Extract a clean summary dict from a raw Discogs wantlist entry."""
    info = raw.get("basic_information") or {}
    artists = [
        a.get("name", "")
        for a in (info.get("artists") or [])
        if isinstance(a, dict) and a.get("name")
    ]
    return {
        "id": raw.get("id") or info.get("id"),
        "title": info.get("title") or "",
        "artists": artists,
        "year": info.get("year"),
        "genres": list(info.get("genres") or []),
        "styles": list(info.get("styles") or []),
        "notes": raw.get("notes"),
    }


def _normalize_search_release(raw: dict[str, Any]) -> dict[str, Any]:
    """Extract a clean summary dict from a Discogs database search result."""
    return {
        "id": raw.get("id"),
        "title": raw.get("title") or "",
        "year": raw.get("year"),
        "genre": list(raw.get("genre") or []),
        "style": list(raw.get("style") or []),
        "format": list(raw.get("format") or []),
        "resource_url": raw.get("resource_url"),
    }


class DiscogsClient:
    """Async fail-soft client for the Discogs API."""

    def __init__(
        self,
        *,
        username: Optional[str] = None,
        token: Optional[str] = None,
        base_url: str = DEFAULT_DISCOGS_BASE_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        http_client: Optional[httpx.AsyncClient] = None,
        timeout: float = 5.0,
    ) -> None:
        self.username = (
            username
            if username is not None
            else os.environ.get("DISCOGS_USERNAME", "").strip()
        )
        self.token = (
            token
            if token is not None
            else _read_secret_or_env(
                "DISCOGS_TOKEN",
                "DISCOGS_TOKEN_FILE",
                DEFAULT_DISCOGS_SECRET_PATH,
            )
        )
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent
        self._http_client = http_client
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        """Return True when a Discogs token or username is configured."""
        return bool(self.token or self.username)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.token:
            headers["Authorization"] = f"Discogs token={self.token}"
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
        resp.raise_for_status()
        return resp.json()

    async def get_wantlist(self, page: int = 1, per_page: int = 25) -> dict[str, Any]:
        """Fetch the configured user's Discogs wantlist, failing soft on error."""
        if not self.username:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "wantlist": [],
                "error": "DISCOGS_USERNAME is not configured",
            }
        try:
            data = await self._get_json(
                f"users/{self.username}/wants",
                params={"page": page, "per_page": per_page},
            )
            raw_wants = data.get("wants") or []
            wantlist = [
                _normalize_wantlist_item(item)
                for item in raw_wants
                if isinstance(item, dict)
            ]
            return {
                "status": "ok",
                "configured": True,
                "username": self.username,
                "wantlist": wantlist,
                "error": None,
            }
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            logger.warning("Discogs wantlist lookup failed for %s: %s", self.username, exc)
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "wantlist": [],
                "error": str(exc),
            }

    async def find_similar_releases(
        self,
        *,
        query: Optional[str] = None,
        release_id: Optional[int] = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Find similar releases by ``release_id`` metadata or free-text ``query``."""
        if not self.token:
            return {
                "status": "unconfigured",
                "configured": False,
                "similar_releases": [],
                "error": "DISCOGS_TOKEN is not configured",
            }
        if release_id is None and not (query and query.strip()):
            return {
                "status": "ok",
                "configured": True,
                "similar_releases": [],
                "error": None,
            }
        try:
            search_params: dict[str, Any] = {"type": "release", "per_page": limit}
            if release_id is not None:
                release_data = await self._get_json(f"releases/{release_id}")
                genres = release_data.get("genres") or []
                styles = release_data.get("styles") or []
                artists = [
                    a.get("name", "")
                    for a in (release_data.get("artists") or [])
                    if isinstance(a, dict) and a.get("name")
                ]
                if styles:
                    search_params["style"] = styles[0]
                if genres:
                    search_params["genre"] = genres[0]
                if not styles and not genres and artists:
                    search_params["q"] = artists[0]
                elif not styles and not genres and release_data.get("title"):
                    search_params["q"] = release_data["title"]
            if query and query.strip():
                search_params["q"] = query.strip()

            data = await self._get_json("database/search", params=search_params)
            raw_results = data.get("results") or []
            similar = [
                _normalize_search_release(item)
                for item in raw_results
                if isinstance(item, dict) and item.get("id") != release_id
            ][:limit]
            return {
                "status": "ok",
                "configured": True,
                "similar_releases": similar,
                "error": None,
            }
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            logger.warning("Discogs similarity lookup failed: %s", exc)
            return {
                "status": "unavailable",
                "configured": True,
                "similar_releases": [],
                "error": str(exc),
            }

    async def get_discovery(
        self,
        *,
        query: Optional[str] = None,
        release_id: Optional[int] = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Fetch wantlist and optional similar-release suggestions in parallel."""
        if not self.is_configured:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": None,
                "wantlist": [],
                "similar_releases": [],
                "error": "DISCOGS_USERNAME and DISCOGS_TOKEN are not configured",
            }

        wantlist_res, similar_res = await asyncio.gather(
            self.get_wantlist(per_page=limit),
            self.find_similar_releases(query=query, release_id=release_id, limit=limit),
        )
        errors = [
            err for err in (wantlist_res.get("error"), similar_res.get("error")) if err
        ]
        statuses = {wantlist_res["status"], similar_res["status"]}
        if statuses == {"ok"}:
            overall_status = "ok"
        elif statuses == {"unavailable"}:
            overall_status = "unavailable"
        elif statuses == {"unconfigured"}:
            overall_status = "unconfigured"
        else:
            overall_status = "degraded"

        return {
            "status": overall_status,
            "configured": True,
            "username": self.username or None,
            "wantlist": wantlist_res["wantlist"],
            "similar_releases": similar_res["similar_releases"],
            "error": "; ".join(errors) if errors else None,
        }
