"""External music discovery integrations (ListenBrainz & Discogs)."""
from app.integrations.discogs import (
    DiscogsClient,
    enrich_idea_with_discogs,
    find_paired_recommendations,
)
from app.integrations.listenbrainz import (
    ListenBrainzClient,
    ListenBrainzPoller,
    enrich_note_with_listens,
)

__all__ = [
    "ListenBrainzClient",
    "ListenBrainzPoller",
    "enrich_note_with_listens",
    "DiscogsClient",
    "enrich_idea_with_discogs",
    "find_paired_recommendations",
]