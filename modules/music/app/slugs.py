"""Deterministic slugging utilities for the music module (LOG-07)."""
from __future__ import annotations

import re
import unicodedata


def slugify(name: str) -> str:
    """Convert ``name`` into a deterministic lowercase ASCII hyphenated slug.

    Normalizes Unicode to ASCII, lowercases, collapses non-alphanumeric runs to
    single hyphens, strips leading/trailing hyphens, and rejects empty results.
    """
    normalized = (
        unicodedata.normalize("NFKD", name)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    if not slug:
        raise ValueError(f"Cannot derive a non-empty slug from {name!r}")
    return slug
