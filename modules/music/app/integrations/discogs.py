"""Fail-soft async Discogs client, wantlist writer, and paired recommendations (DSC-01..03).

Reads optional configuration from environment variables or Docker secrets:
- ``MUSIC_DISCOGS_ENABLED``: optional boolean feature flag (``false``/``0`` disables).
- ``DISCOGS_USERNAME``: Discogs username for wantlist lookup/writes.
- ``DISCOGS_TOKEN`` or ``/run/secrets/discogs_token`` (or ``DISCOGS_TOKEN_FILE``):
  optional personal access token sent via ``Authorization: Discogs token=<token>``.

When disabled, unconfigured, or unreachable, all methods degrade gracefully to an
empty / unavailable response without raising or blocking core logging.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, Optional

import httpx

from app.integrations.listenbrainz import (
    ListenBrainzClient,
    _parse_bool_env,
    _read_secret_or_env,
)
from app.notes import mutate_note_document, parse_note_document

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
    normalized: dict[str, Any] = {
        "id": raw.get("id"),
        "title": raw.get("title") or "",
        "year": raw.get("year"),
        "genre": list(raw.get("genre") or []),
        "style": list(raw.get("style") or []),
        "format": list(raw.get("format") or []),
        "resource_url": raw.get("resource_url"),
    }
    if raw.get("master_id") is not None:
        normalized["master_id"] = raw.get("master_id")
    return normalized


_DISAMBIGUATOR_RE = re.compile(r"\s*\(\d+\)\s*$")
_EDITION_SUFFIX_RE = re.compile(
    r"\s*(?:\([^)]*(?:deluxe|remaster|expanded|special|anniversary|edition|bonus|reissue|mono|stereo|explicit|clean|lp|cd|vinyl)[^)]*\)|\[[^\]]+\])\s*$",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_MAX_PAIRED_SEEDS = 8


def _strip_discogs_disambiguator(text: str) -> str:
    """Strip Discogs numeric disambiguator suffixes such as ``(2)``."""
    return _DISAMBIGUATOR_RE.sub("", text).strip()


def _split_discogs_title(title: str) -> tuple[str, str]:
    """Split ``Artist - Album`` on the first separator, or return ``("", title)``."""
    for sep in (" - ", " – ", " — "):
        if sep in title:
            artist, album = title.split(sep, 1)
            return artist.strip(), album.strip()
    return "", title.strip()


def _normalize_artist(artist: str) -> str:
    """Normalize an artist name for deduplication and exclusion."""
    cleaned = _strip_discogs_disambiguator(artist).lower()
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _normalize_album_text(text: str) -> str:
    """Normalize an album title, stripping trailing edition/pressing suffixes."""
    cleaned = text.strip()
    while True:
        stripped = _EDITION_SUFFIX_RE.sub("", cleaned).strip()
        if stripped == cleaned:
            break
        cleaned = stripped
    cleaned = cleaned.replace("–", "-").replace("—", "-").lower()
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _normalize_album_key(title: str) -> str:
    """Normalize a Discogs ``Artist - Album`` title into a canonical dedupe key."""
    artist, album = _split_discogs_title(title)
    if artist:
        return f"{_normalize_artist(artist)} - {_normalize_album_text(album)}"
    return _normalize_album_text(title)


def _dedupe_releases(
    releases: list[dict[str, Any]],
    *,
    limit: int,
    exclude_release_ids: set[Any] | None = None,
    exclude_master_ids: set[Any] | None = None,
    exclude_album_keys: set[str] | None = None,
    exclude_album_titles: set[str] | None = None,
    exclude_artist_keys: set[str] | None = None,
    max_per_artist: int | None = None,
) -> list[dict[str, Any]]:
    """Collapse duplicate pressings/editions and filter out excluded releases/artists."""
    seen_ids: set[Any] = set(exclude_release_ids or ())
    seen_masters: set[Any] = {m for m in (exclude_master_ids or ()) if m}
    seen_albums: set[str] = {k for k in (exclude_album_keys or ()) if k}
    excluded_titles = {t for t in (exclude_album_titles or ()) if t}
    excluded_artists = {a for a in (exclude_artist_keys or ()) if a}
    artist_counts: dict[str, int] = {}
    out: list[dict[str, Any]] = []

    for item in releases:
        rel_id = item.get("id")
        master_id = item.get("master_id")
        title = str(item.get("title") or "")
        artist_raw, album_raw = _split_discogs_title(title)
        artist_key = _normalize_artist(artist_raw) if artist_raw else ""
        album_title_key = _normalize_album_text(album_raw or title)
        album_key = _normalize_album_key(title)

        if rel_id is not None and rel_id in seen_ids:
            continue
        if master_id and master_id in seen_masters:
            continue
        if album_key and album_key in seen_albums:
            continue
        if album_title_key and album_title_key in excluded_titles:
            continue
        if artist_key and artist_key in excluded_artists:
            continue
        if max_per_artist is not None and artist_key:
            if artist_counts.get(artist_key, 0) >= max_per_artist:
                continue

        if rel_id is not None:
            seen_ids.add(rel_id)
        if master_id:
            seen_masters.add(master_id)
        if album_key:
            seen_albums.add(album_key)
        if artist_key:
            artist_counts[artist_key] = artist_counts.get(artist_key, 0) + 1
        out.append(item)
        if len(out) >= limit:
            break

    return out


def _round_robin_merge(
    buckets: list[list[dict[str, Any]]],
    *,
    limit: int,
    max_per_artist: int | None = None,
) -> list[dict[str, Any]]:
    """Interleave items round-robin across buckets with global dedupe and artist cap."""
    seen_ids: set[Any] = set()
    seen_masters: set[Any] = set()
    seen_albums: set[str] = set()
    artist_counts: dict[str, int] = {}
    merged: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []

    if not buckets or limit <= 0:
        return []

    max_len = max((len(b) for b in buckets), default=0)
    for idx in range(max_len):
        for bucket in buckets:
            if idx >= len(bucket):
                continue
            item = bucket[idx]
            rel_id = item.get("id")
            master_id = item.get("master_id")
            title = str(item.get("title") or "")
            artist_raw, _ = _split_discogs_title(title)
            artist_key = _normalize_artist(artist_raw) if artist_raw else ""
            album_key = _normalize_album_key(title)

            if rel_id is not None and rel_id in seen_ids:
                continue
            if master_id and master_id in seen_masters:
                continue
            if album_key and album_key in seen_albums:
                continue
            if max_per_artist is not None and artist_key and artist_counts.get(artist_key, 0) >= max_per_artist:
                deferred.append(item)
                continue

            if rel_id is not None:
                seen_ids.add(rel_id)
            if master_id:
                seen_masters.add(master_id)
            if album_key:
                seen_albums.add(album_key)
            if artist_key:
                artist_counts[artist_key] = artist_counts.get(artist_key, 0) + 1
            merged.append(item)
            if len(merged) >= limit:
                return merged

    for item in deferred:
        rel_id = item.get("id")
        master_id = item.get("master_id")
        album_key = _normalize_album_key(str(item.get("title") or ""))
        if rel_id is not None and rel_id in seen_ids:
            continue
        if master_id and master_id in seen_masters:
            continue
        if album_key and album_key in seen_albums:
            continue
        if rel_id is not None:
            seen_ids.add(rel_id)
        if master_id:
            seen_masters.add(master_id)
        if album_key:
            seen_albums.add(album_key)
        merged.append(item)
        if len(merged) >= limit:
            break

    return merged


def enrich_idea_with_discogs(
    note_content: str,
    *,
    release_id: int,
    wantlist: bool = True,
    notes: Optional[str] = None,
) -> str:
    """Update frontmatter and ``_schema`` ``discogs_context`` on an idea note."""
    parsed = parse_note_document(note_content)
    context: dict[str, Any] = {
        "release_id": release_id,
        "wantlist": wantlist,
    }
    if notes is not None:
        context["notes"] = notes

    return mutate_note_document(
        note_content,
        frontmatter_updates={"discogs_context": context},
        schema_updates={"discogs_context": context} if parsed.has_schema else None,
    )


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
        timeout: float = 15.0,
        enabled: Optional[bool] = None,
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
        env_enabled = _parse_bool_env("MUSIC_DISCOGS_ENABLED")
        self.enabled: bool = (
            enabled
            if enabled is not None
            else (True if env_enabled is None else env_enabled)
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

    async def _put_json(
        self,
        path: str,
        payload: Optional[dict[str, Any]] = None,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if self._http_client is not None:
            resp = await self._http_client.put(
                url,
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            )
        else:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.put(
                    url,
                    json=payload,
                    headers=self._headers(),
                )
        resp.raise_for_status()
        return resp.json() if resp.content else {}

    async def get_wantlist(self, page: int = 1, per_page: int = 25) -> dict[str, Any]:
        """Fetch the configured user's Discogs wantlist, failing soft on error."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "wantlist": [],
                "error": "Discogs integration is disabled",
            }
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
                "error": str(exc) or type(exc).__name__,
            }

    async def add_to_wantlist(
        self,
        release_id: int,
        *,
        notes: Optional[str] = None,
        rating: Optional[int] = None,
    ) -> dict[str, Any]:
        """Idempotently add/update a release in the user's Discogs wantlist."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "release_id": release_id,
                "added": False,
                "error": "Discogs integration is disabled",
            }
        if not self.username or not self.token:
            return {
                "status": "unconfigured",
                "configured": False,
                "username": self.username or None,
                "release_id": release_id,
                "added": False,
                "error": "DISCOGS_USERNAME and DISCOGS_TOKEN are required",
            }
        payload: dict[str, Any] = {}
        if notes is not None:
            payload["notes"] = notes
        if rating is not None:
            payload["rating"] = rating
        try:
            want_data = await self._put_json(
                f"users/{self.username}/wants/{release_id}",
                payload=payload or None,
            )
            return {
                "status": "ok",
                "configured": True,
                "username": self.username,
                "release_id": release_id,
                "added": True,
                "want": want_data,
                "error": None,
            }
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            logger.warning(
                "Discogs wantlist PUT failed for %s release %s: %s",
                self.username,
                release_id,
                exc,
            )
            return {
                "status": "unavailable",
                "configured": True,
                "username": self.username,
                "release_id": release_id,
                "added": False,
                "error": str(exc) or type(exc).__name__,
            }

    async def find_similar_releases(
        self,
        *,
        query: Optional[str] = None,
        release_id: Optional[int] = None,
        style: Optional[str] = None,
        genre: Optional[str] = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Find similar releases by ``release_id``, ``style``/``genre``, or ``query``."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "similar_releases": [],
                "error": "Discogs integration is disabled",
            }
        if not self.token:
            return {
                "status": "unconfigured",
                "configured": False,
                "similar_releases": [],
                "error": "DISCOGS_TOKEN is not configured",
            }
        if (
            release_id is None
            and not (query and query.strip())
            and not (style and style.strip())
            and not (genre and genre.strip())
        ):
            return {
                "status": "ok",
                "configured": True,
                "similar_releases": [],
                "error": None,
            }
        try:
            per_page = min(max(limit * 3, 25), 100)
            search_params: dict[str, Any] = {"type": "release", "per_page": per_page}
            exclude_master_ids: set[Any] = set()
            exclude_album_keys: set[str] = set()

            if release_id is not None:
                release_data = await self._get_json(f"releases/{release_id}")
                genres = release_data.get("genres") or []
                styles = release_data.get("styles") or []
                artists = [
                    a.get("name", "")
                    for a in (release_data.get("artists") or [])
                    if isinstance(a, dict) and a.get("name")
                ]
                if release_data.get("master_id"):
                    exclude_master_ids.add(release_data["master_id"])
                if release_data.get("title"):
                    title_str = str(release_data["title"])
                    if artists:
                        exclude_album_keys.add(_normalize_album_key(f"{artists[0]} - {title_str}"))
                    else:
                        exclude_album_keys.add(_normalize_album_key(title_str))
                if styles:
                    search_params["style"] = styles[0]
                if genres:
                    search_params["genre"] = genres[0]
                if not styles and not genres and artists:
                    search_params["q"] = artists[0]
                elif not styles and not genres and release_data.get("title"):
                    search_params["q"] = release_data["title"]
            if style and style.strip():
                search_params["style"] = style.strip()
            if genre and genre.strip():
                search_params["genre"] = genre.strip()
            if query and query.strip():
                search_params["q"] = query.strip()
            if ("style" in search_params or "genre" in search_params) and "q" not in search_params:
                search_params["sort"] = "have"
                search_params["sort_order"] = "desc"

            data = await self._get_json("database/search", params=search_params)
            raw_results = data.get("results") or []
            normalized = [
                _normalize_search_release(item)
                for item in raw_results
                if isinstance(item, dict)
            ]
            similar = _dedupe_releases(
                normalized,
                limit=limit,
                exclude_release_ids={release_id} if release_id is not None else None,
                exclude_master_ids=exclude_master_ids,
                exclude_album_keys=exclude_album_keys,
            )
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
                "error": str(exc) or type(exc).__name__,
            }

    async def get_discovery(
        self,
        *,
        query: Optional[str] = None,
        release_id: Optional[int] = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Fetch wantlist and optional similar-release suggestions in parallel."""
        if not self.enabled:
            return {
                "status": "disabled",
                "configured": self.is_configured,
                "username": self.username or None,
                "wantlist": [],
                "similar_releases": [],
                "error": "Discogs integration is disabled",
            }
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


async def find_paired_recommendations(
    listenbrainz_client: ListenBrainzClient,
    discogs_client: DiscogsClient,
    *,
    count: int = 10,
    limit: int = 10,
) -> dict[str, Any]:
    """Pair ListenBrainz listens with style/genre-matched Discogs albums by other artists."""
    lbz_res = await listenbrainz_client.get_discovery(count=count)
    listens = lbz_res.get("listens") or []
    recommendations = lbz_res.get("recommendations") or []

    listened_artist_keys: set[str] = set()
    listened_album_keys: set[str] = set()
    listened_album_titles: set[str] = set()
    raw_seeds: list[tuple[str, str, str]] = []
    seen_seed_pairs: set[tuple[str, str]] = set()

    for listen in listens:
        artist = (listen.get("artist_name") or "").strip()
        release = (listen.get("release_name") or "").strip()
        artist_key = _normalize_artist(artist) if artist else ""
        if artist_key:
            listened_artist_keys.add(artist_key)
        if artist and release:
            listened_album_keys.add(_normalize_album_key(f"{artist} - {release}"))
        if release:
            listened_album_titles.add(_normalize_album_text(release))

        seed_query = f"{artist} {release}".strip() if artist and release else artist or release
        if not seed_query:
            continue
        pair = (artist.lower(), release.lower())
        if pair in seen_seed_pairs:
            continue
        seen_seed_pairs.add(pair)
        raw_seeds.append((seed_query, seed_query, artist_key))

    # Prefer distinct artists first, then fill up to _MAX_PAIRED_SEEDS.
    seeds: list[tuple[str, str]] = []
    seen_primary_artists: set[str] = set()
    overflow_seeds: list[tuple[str, str]] = []
    for seed_label, seed_query, artist_key in raw_seeds:
        if artist_key and artist_key not in seen_primary_artists:
            seen_primary_artists.add(artist_key)
            seeds.append((seed_label, seed_query))
        else:
            overflow_seeds.append((seed_label, seed_query))
    for item in overflow_seeds:
        if len(seeds) >= _MAX_PAIRED_SEEDS:
            break
        seeds.append(item)
    seeds = seeds[:_MAX_PAIRED_SEEDS]

    seen_seed_queries = {q.lower() for _, q in seeds}
    for rec in recommendations:
        mbid = (rec.get("recording_mbid") or "").strip()
        if mbid and mbid.lower() not in seen_seed_queries and len(seeds) < 3:
            seen_seed_queries.add(mbid.lower())
            seeds.append((mbid, mbid))

    paired_releases: list[dict[str, Any]] = []
    errors: list[str] = []
    if lbz_res.get("error"):
        errors.append(lbz_res["error"])

    dsc_status = "ok"
    if not discogs_client.enabled:
        dsc_status = "disabled"
        errors.append("Discogs integration is disabled")
    elif not discogs_client.token:
        dsc_status = "unconfigured"
        errors.append("DISCOGS_TOKEN is not configured")
    elif seeds:
        sem = asyncio.Semaphore(4)

        async def _bounded_search(**kwargs: Any) -> dict[str, Any]:
            async with sem:
                return await discogs_client.find_similar_releases(**kwargs)

        stage1_results = await asyncio.gather(
            *[_bounded_search(query=seed_query, limit=5) for _, seed_query in seeds]
        )
        stage1_statuses = {res["status"] for res in stage1_results}
        if stage1_statuses == {"unavailable"}:
            dsc_status = "unavailable"
        elif "unavailable" in stage1_statuses:
            dsc_status = "degraded"

        seed_master_ids: set[Any] = set()
        fallback_buckets: list[list[dict[str, Any]]] = []
        style_specs: list[tuple[Optional[str], Optional[str], str]] = []
        seen_style_pairs: set[tuple[str, str]] = set()

        for (seed_label, _), res in zip(seeds, stage1_results):
            if res.get("error"):
                errors.append(res["error"])
            matches = res.get("similar_releases") or []
            bucket: list[dict[str, Any]] = []
            extracted_style = False
            for rel in matches:
                if rel.get("master_id"):
                    seed_master_ids.add(rel["master_id"])
                bucket.append(
                    {
                        **rel,
                        "paired_from": seed_label,
                        "recommendation_type": "direct_match",
                    }
                )
                if not extracted_style:
                    styles = rel.get("style") or []
                    genres = rel.get("genre") or []
                    if styles or genres:
                        style_val = str(styles[0]).strip() if styles else None
                        genre_val = str(genres[0]).strip() if genres else None
                        if style_val or genre_val:
                            style_key = ((style_val or "").lower(), (genre_val or "").lower())
                            if style_key not in seen_style_pairs:
                                seen_style_pairs.add(style_key)
                                style_specs.append((style_val, genre_val, seed_label))
                            extracted_style = True
            if bucket:
                fallback_buckets.append(bucket)

        if style_specs:
            stage2_limit = max(limit * 3, 25)
            stage2_results = await asyncio.gather(
                *[
                    _bounded_search(style=style_val, genre=genre_val, limit=stage2_limit)
                    for style_val, genre_val, _ in style_specs
                ]
            )
            excluded_artists = listened_artist_keys | {"various", "various artists"}
            related_buckets: list[list[dict[str, Any]]] = []
            for (style_val, genre_val, seed_label), res in zip(style_specs, stage2_results):
                if res.get("error"):
                    errors.append(res["error"])
                elif res.get("status") == "unavailable" and dsc_status == "ok":
                    dsc_status = "degraded"
                filtered = _dedupe_releases(
                    res.get("similar_releases") or [],
                    limit=stage2_limit,
                    exclude_master_ids=seed_master_ids,
                    exclude_album_keys=listened_album_keys,
                    exclude_album_titles=listened_album_titles,
                    exclude_artist_keys=excluded_artists,
                )
                if filtered:
                    related_buckets.append(
                        [
                            {
                                **rel,
                                "paired_from": seed_label,
                                "matched_style": style_val,
                                "matched_genre": genre_val,
                                "recommendation_type": "related_style",
                            }
                            for rel in filtered
                        ]
                    )

            paired_releases = _round_robin_merge(
                related_buckets,
                limit=limit,
                max_per_artist=2,
            )

        if not paired_releases and fallback_buckets:
            paired_releases = _round_robin_merge(
                fallback_buckets,
                limit=limit,
                max_per_artist=2,
            )

    lbz_status = lbz_res.get("status", "unavailable")
    if lbz_status == "disabled" and dsc_status == "disabled":
        overall_status = "disabled"
    elif lbz_status == "ok" and dsc_status == "ok":
        overall_status = "ok"
    elif lbz_status in {"unavailable", "unconfigured", "disabled"} and dsc_status in {
        "unavailable",
        "unconfigured",
        "disabled",
    }:
        overall_status = dsc_status if lbz_status == dsc_status else "degraded"
    else:
        overall_status = "degraded"

    return {
        "status": overall_status,
        "listenbrainz_status": lbz_status,
        "discogs_status": dsc_status,
        "listens": listens,
        "recommendations": recommendations,
        "paired_releases": paired_releases,
        "error": "; ".join(dict.fromkeys(errors)) if errors else None,
    }
