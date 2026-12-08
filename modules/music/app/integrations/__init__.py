"""External music discovery integrations (ListenBrainz & Discogs)."""
from app.integrations.discogs import DiscogsClient
from app.integrations.listenbrainz import ListenBrainzClient

__all__ = ["ListenBrainzClient", "DiscogsClient"]
