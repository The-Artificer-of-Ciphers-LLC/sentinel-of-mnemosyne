"""Recall module — owns hot-tier and warm-tier retrieval policy.

Provides ``Recall.assemble(request, budget) -> RecalledContext`` as the single
entry point for all memory retrieval. Constants previously inlined in
``message_processing.py`` move here into ``RecallConfig`` (MEM-02).

``RecalledContext`` is a pure value type — it carries ranked memory items and
never contains chat messages or injection-wrapped text. Presentation concerns
(system-message swap, context filtering, token truncation) remain in
``MessageProcessor`` per D-04.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Protocol, runtime_checkable

import numpy as np

from sentinel_shared.similarity import cosine_similarity

from app.services.embedding_sidecar_index import (
    EMBEDDING_INDEX_PATH as _EMBEDDING_INDEX_PATH,
    decode_index_body,
    eligible_entries,
    invoke_embedder,
)
from app.services.vault_inventory import is_inventory_query, load_inventory

if TYPE_CHECKING:
    from app.vault import Vault
    from app.services.message_processing import MessageRequest

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants (moved verbatim from message_processing.py)
# ---------------------------------------------------------------------------

# Obsidian /search/simple/ returns BM25-variant scores that are negative for most queries.
# Calibrated against real data: relevant content notes land around -120, irrelevant ops/sweep
# noise lands around -202. A floor of -200 correctly admits the former and rejects the latter.
SEARCH_SCORE_THRESHOLD = -200.0

# NOTE (D-03b, 44-03): the warm-tier exclusion prefixes previously duplicated
# here as a module-level ``_WARM_TIER_EXCLUDE_PREFIXES`` tuple are now
# single-sourced from ``RecallConfig.exclude_prefixes`` below -- that tuple
# had drifted (missing "inbox/") from the canonical value. KeywordRecall and
# SemanticRecall both already consult ``self._config.exclude_prefixes``;
# no code path consults a separate module-level constant anymore.

# Common English function words stripped before keyword-mode vault search.
# Obsidian /search/simple/ is conjunctive: every term must appear in the document.
# For long conversational queries (>5 words) this kills recall — session summaries
# (which contain the verbatim question) score higher than the actual knowledge notes.
# We instead search with each content keyword in parallel, then merge by filename.
_SEARCH_STOPWORDS = frozenset(
    "a about all also an and any are as at be been by can could "
    "did do does for from get go had has have he her here his how "
    "i if in is it its just let may me might more my no not of or "
    "our out see she should so some than that the their then there "
    "they this to up us was we were what when where which who will "
    "with would you your".split()
)

# Queries longer than this many words switch to per-keyword parallel search.
_KEYWORD_SEARCH_THRESHOLD = 5

# ---------------------------------------------------------------------------
# VAULT-01 / VAULT-05: self/ stub auto-creation (D-04, D-14 lazy-create)
# ---------------------------------------------------------------------------

# The four canonical self/ files that are lazily stub-created on first
# read-miss. This is an explicit, fixed allowlist — NEVER iterate all of
# RecallConfig.self_paths for stub creation. ops/reminders.md and
# self/learning-areas.md are also in self_paths (hot-tier self-context) but
# are intentionally excluded from stub-ensure (D-04 scope).
_CANONICAL_SELF_STUB_PATHS: tuple[str, ...] = (
    "self/identity.md",
    "self/methodology.md",
    "self/goals.md",
    "self/relationships.md",
)


def build_self_stub(path: str) -> str:
    """Return minimal, token-bounded, seeded guiding content for a canonical
    self/ path (pure, no I/O — mirrors ``inbox.build_initial_inbox()``'s
    pure-builder shape).

    These stubs are read into every message (hot tier), so content is kept
    deliberately short: a header plus a one-line prompt describing what the
    file is for, not verbose prose. Callers write this via ``write_note`` only
    when the existing read comes back empty (the lazy-create trigger).
    """
    stubs = {
        "self/identity.md": (
            "# Identity\n\n"
            "Who I am — name, role, and working context. Edit this file "
            "directly; it is read into every message as hot-tier self-context.\n"
        ),
        "self/methodology.md": (
            "# Methodology\n\n"
            "How I prefer to work — conventions, tools, decision-making style. "
            "Edit this file directly; it is read into every message.\n"
        ),
        "self/goals.md": (
            "# Goals\n\n"
            "What I am currently working toward — short and long-term goals. "
            "Edit this file directly; it is read into every message.\n"
        ),
        "self/relationships.md": (
            "# Relationships\n\n"
            "People, teams, or entities relevant to my context. Edit this "
            "file directly; it is read into every message.\n"
        ),
    }
    return stubs.get(
        path,
        f"# {path}\n\nMinimal seeded stub — edit this file directly.\n",
    )


def _extract_keywords(content: str) -> list[str]:
    """Return deduplicated non-stopword tokens from content, preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for word in content.lower().split():
        token = word.strip(".,!?;:\"'")
        if token and token not in _SEARCH_STOPWORDS and token not in seen:
            seen.add(token)
            result.append(token)
    return result


def _best_search_query(content: str) -> str:
    """Extract the longest run of consecutive non-stopword words from content.

    Obsidian /search/simple/ is conjunctive: every term must appear in the result.
    A run of adjacent content words (e.g. "omie wise synthwave" from "what do you
    know about the omie wise synthwave") forms a specific AND-query that matches the
    target note without admitting generic matches from single function words.
    Falls back to the full content string if no run is found.
    """
    words = content.lower().split()
    tokens = [w.strip(".,!?;:\"'") for w in words]
    indexed = [(i, t) for i, t in enumerate(tokens) if t and t not in _SEARCH_STOPWORDS]
    if not indexed:
        return content
    runs: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = [indexed[0]]
    for prev, curr in zip(indexed, indexed[1:]):
        if curr[0] == prev[0] + 1:
            current.append(curr)
        else:
            runs.append(current)
            current = [curr]
    runs.append(current)
    best = max(runs, key=len)
    return " ".join(t for _, t in best)


# ---------------------------------------------------------------------------
# Value types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ContextBudget:
    sessions_budget: int
    search_budget: int


@dataclass(frozen=True)
class SearchResult:
    """A single warm-tier search result with its vault path, relevance score, and body."""

    path: str
    score: float
    body: str


@dataclass(frozen=True)
class SessionSummary:
    """Typed value representing one persisted session note (MEM-08).

    ``date`` is YYYY-MM-DD; ``time`` is HH-MM-SS (matching the vault path slug).
    ``body`` is the full raw markdown of the session note — the back-compat carrier
    for Plans 02–04 which reparse it into structured fields.
    """

    date: str
    user_id: str
    time: str
    user_msg: str
    sentinel_msg: str
    path: str
    body: str


@dataclass(frozen=True)
class RetentionPolicy:
    """Typed injection value for hot-tier session retention (MEM-06, OQ2, OQ3).

    Replaces ``RecallConfig.recent_session_limit`` (its removal is staged to Plan 04
    where its consumer ``_hot_sessions`` is rewired in lockstep).  Also replaces the
    inline today+yesterday window hardcoded at ``vault.py:288-291`` (Plan 02 wiring).
    """

    hot_limit: int = 3
    """Maximum number of recent sessions to inject into the hot tier."""

    hot_window_days: int = 2
    """Session age window in days (today + N-1 prior days qualify as 'hot')."""


@dataclass(frozen=True)
class RecalledContext:
    """Pure value type returned by ``Recall.assemble()``.

    Never contains chat messages or presentation-layer text.
    ``MessageProcessor`` is responsible for formatting and injecting these into
    the message list (D-04).
    """

    self_context: list[str]
    """Raw markdown strings from the self-paths allowlist (non-empty only)."""

    sessions: list[SessionSummary]
    """Typed session summaries from ``get_recent_sessions`` (most-recent first, MEM-08)."""

    warm: list[SearchResult]
    """Warm-tier search results filtered by threshold and namespace exclusions."""

    inventory: str = ""
    """Rendered vault-contents summary (``vault_inventory.format_inventory``).

    Populated only when the request is an inventory-shaped meta-question
    (``vault_inventory.is_inventory_query``); "" for every ordinary query.
    Deliberately kept off the hot path -- the links-index read this requires
    is not worth paying on every message.
    """


@dataclass(frozen=True)
class RecallConfig:
    """Recall policy configuration.

    All constants that were previously inlined in ``message_processing.py``
    are consolidated here (MEM-02). Default values reproduce existing behavior
    exactly.
    """

    relevance_threshold: float = -200.0
    """BM25 score floor; results below this are excluded from warm tier."""

    exclude_prefixes: tuple[str, ...] = ("ops/", "_trash/", "self/", "inbox/", "sentinel/", "music/")
    """Warm-tier namespace exclusion list. Passed directly to ``str.startswith``.

    ``inbox/`` is included here (document-and-accept, D-06, Pitfall 1): low-confidence
    content quarantined in ``inbox/`` is also in ``sweep_skip_prefixes`` and is never
    embedded; excluding it from warm recall aligns keyword search with semantic behavior
    and preserves the noise-quarantine intent.

    ``sentinel/`` is included here because ``sentinel/persona.md`` is the Sentinel's
    OWN persona, already injected as the system message by ``MessageProcessor`` via
    ``vault.read_self_context("sentinel/persona.md")``. Measured in production, it was
    the top warm hit for essentially every query -- surfacing it again as a "Relevant
    vault note" both duplicates it into the prompt and burns one of only
    ``warm_top_n=3`` result slots on content that carries no query-specific signal.

    ``music/`` is included by default (RCL-01, music-v0.3.0): music notes stay out
    of warm Recall unless ``Settings.music_ambient_recall_enabled`` is ``True``, in
    which case ``RecallConfig.from_settings(settings)`` omits ``"music/"``.
    """

    sessions_ratio: float = 0.15
    """Fraction of the total context budget reserved for session summaries."""

    search_ratio: float = 0.10
    """Fraction of the total context budget reserved for warm-tier results."""

    self_paths: list[str] = field(
        default_factory=lambda: [
            "self/identity.md",
            "self/methodology.md",
            "self/goals.md",
            "self/relationships.md",
            "ops/reminders.md",       # NOTE: intentionally in self_paths even though
            "self/learning-areas.md", # ops/ is in exclude_prefixes — the exclusion
        ]                             # applies only to warm search, never to self_paths.
    )
    """Explicit allowlist of self-context paths for the hot tier.

    ``ops/reminders.md`` is included here deliberately (D-02, Pitfall 2):
    reminders are hot-tier self-context, not warm-tier search results.
    The ``ops/`` entry in ``exclude_prefixes`` blocks ops/ from warm search
    but never applies to this list.
    """

    warm_top_n: int = 3
    """Maximum number of warm-tier results to read and return."""

    semantic_cosine_floor: float = 0.50
    """Minimum cosine similarity for a semantic candidate to enter the RRF pool.
    Conservative 0.50 default per RESEARCH Pattern 7 — UAT-tunable."""

    semantic_top_k: int = 20
    """Number of top semantic candidates sent into RRF per D-10."""

    keyword_top_k: int = 20
    """Number of top keyword candidates sent into RRF per D-10."""

    rrf_k: int = 60
    """RRF k constant (smoothing factor). k=60 is the empirically validated default."""

    semantic_lru_size: int = 128
    """Max number of query embeddings cached in-process (keyed on query+model)."""

    index_path: str = _EMBEDDING_INDEX_PATH
    """Relative path (vault-seam key) for the sweeper-maintained embedding index sidecar.

    DERIVED FROM (imports) ``EMBEDDING_INDEX_PATH`` in
    ``embedding_sidecar_index.py``. Changing that single constant atomically
    updates writer and reader.
    (plan 40-07, round-2 item D — no duplicate-literal alternative)."""

    index_ttl_seconds: float = 60.0
    """TTL for the in-memory index cache (seconds). After expiry, SemanticRecall
    reloads the index via vault.read_note() on the next search call."""

    @classmethod
    def from_settings(cls, settings: Any) -> "RecallConfig":
        """Construct RecallConfig from application Settings (RCL-01).

        When ``settings.music_ambient_recall_enabled`` is ``True``, ``"music/"``
        is omitted from ``exclude_prefixes`` so embedded ``music/`` notes
        participate in warm Recall. When ``False`` (default), ``"music/"``
        remains excluded alongside all other default prefixes.
        """
        defaults = cls()
        if getattr(settings, "music_ambient_recall_enabled", False):
            excludes = tuple(p for p in defaults.exclude_prefixes if p != "music/")
            return cls(exclude_prefixes=excludes)
        return defaults


__all__ = [
    "Recall",
    "RecallConfig",
    "RecalledContext",
    "RetrievalStrategy",
    "KeywordRecall",
    "SemanticRecall",
    "SearchResult",
    "SessionSummary",
    "RetentionPolicy",
    "recency_weight",
    "SEARCH_SCORE_THRESHOLD",
    "NOMIC_QUERY_PREFIX",
    "build_self_stub",
]

# Nomic-embed-text-v1.5 instruction prefix for query embeddings.
# Mirrors the document prefix owned by embedding_sidecar_index.py.
NOMIC_QUERY_PREFIX = "search_query: "


# ---------------------------------------------------------------------------
# RetrievalStrategy Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class RetrievalStrategy(Protocol):
    """Strategy seam for warm-tier retrieval (ADR-0004).

    Both adapters (KeywordRecall, SemanticRecall) satisfy this Protocol.
    async search(query, *, budget) -> list[SearchResult]

    ``budget`` is the maximum number of candidates the strategy should return
    before RRF merging. Strategies apply their own relevance thresholds first;
    the budget is an additional hard cap on the returned list length.
    """

    async def search(self, query: str, *, budget: int) -> list[SearchResult]: ...


# ---------------------------------------------------------------------------
# KeywordRecall adapter — verbatim lift of _warm_search keyword logic
# ---------------------------------------------------------------------------


class KeywordRecall:
    """Keyword retrieval adapter wrapping vault.find() (Obsidian BM25).

    Provides the same behavior as the original Recall._warm_search keyword
    path: _best_search_query extraction, relevance_threshold filter,
    exclude_prefixes filter, WR-01 empty-body skip, SearchResult construction.

    The only behavioral difference from the original _warm_search:
    - ``budget`` (from the RetrievalStrategy interface) replaces ``warm_top_n``
      for the candidate slice — callers (Recall._warm_search RRF orchestrator)
      pass ``keyword_top_k`` as budget.
    """

    def __init__(self, vault: "Vault", config: RecallConfig) -> None:
        self._vault = vault
        self._config = config

    async def search(self, query: str, *, budget: int) -> list[SearchResult]:
        """Keyword search via vault.find() — today's _warm_search behavior, verbatim.

        Returns [] when query is blank (WR-01 guard moved to _warm_search orchestrator).
        Slices to ``budget`` instead of ``warm_top_n`` so the RRF pool size is
        controlled by the caller.
        """
        words = query.split()
        if len(words) > _KEYWORD_SEARCH_THRESHOLD:
            search_q = _best_search_query(query)
        else:
            search_q = query

        search_results = await self._vault.find(search_q)

        relevant = [
            r for r in search_results
            if r.get("score", float("-inf")) >= self._config.relevance_threshold
            and not r.get("filename", "").startswith(self._config.exclude_prefixes)
        ]
        if not relevant:
            return []

        top = relevant[:budget]

        # Return stub SearchResults with body="" — Recall._warm_search reads real bodies
        # for post-RRF survivors only (A5: ≤ warm_top_n reads, not budget reads).
        # WR-01 empty-body skip is applied in Recall._warm_search after the body read.
        return [
            SearchResult(path=r["filename"], score=r["score"], body="")
            for r in top
        ]


# ---------------------------------------------------------------------------
# SemanticRecall adapter — cosine search over TTL-cached embedding sidecar
# ---------------------------------------------------------------------------


def _semantic_degrade_message(
    index: dict[str, dict],
    *,
    exclude_prefixes: tuple[str, ...],
    matched_model_count: int,
    active_model: str,
) -> str:
    """Build the diagnostic for SemanticRecall's degrade-to-keyword-only path.

    Incident (2026-08-29, live prod): the prior message unconditionally
    asserted "all N index entries mismatch active model", which sent a live
    debugging session hunting a model/config problem that did not exist. In
    that incident every remaining entry's ``embedding_model`` was
    byte-identical to the active model — most entries were namespace-excluded
    and every survivor was ``stale`` (no vector), so the model check never ran
    on them at all.

    ``eligible_entries`` (embedding_sidecar_index.py) filters in this exact
    order: namespace exclusion -> stale flag -> model match -> dimension match
    -> decode. ``matched_model_count`` is only incremented for entries that
    survived BOTH the namespace and stale filters AND matched
    ``active_model`` — so ``matched_model_count == 0`` means "nothing reached
    the model check", not "the model mismatched". This function distinguishes
    that case (report the real namespace/stale/mismatch breakdown, computed
    here without re-running the decode-time checks) from the case where some
    entries DID match the model but were still unusable downstream (dimension
    mismatch, decode failure, or below the cosine floor — D-08/EMB-04, D-11).
    """
    total = len(index)
    if matched_model_count > 0:
        return (
            f"SemanticRecall: {matched_model_count} of {total} index entries matched "
            f"active model {active_model!r} but none were usable (dimension mismatch, "
            f"decode error, or below cosine floor) — degrading to keyword-only"
        )

    excluded = sum(1 for path in index if path.startswith(exclude_prefixes))
    stale = sum(
        1
        for path, entry in index.items()
        if not path.startswith(exclude_prefixes) and entry.get("stale")
    )
    # matched_model_count == 0, so every entry that survived both filters
    # above reached the model check and failed it (embedding_model differs
    # from active_model) — this is the only remaining category.
    mismatched = total - excluded - stale
    return (
        f"SemanticRecall: 0 of {total} index entries eligible ({excluded} excluded by "
        f"namespace, {stale} stale/no-vector, {mismatched} model mismatch) — "
        f"degrading to keyword-only"
    )


class SemanticRecall:
    """Semantic retrieval adapter over the sweeper-maintained embedding sidecar.

    Reads the index at ``config.index_path`` (derived from EMBEDDING_INDEX_PATH —
    single source of truth) once via vault.read_note() and caches it in memory for
    ``config.index_ttl_seconds``. Never calls vault.find() or performs per-note
    REST reads at query time (MEM-05, D-09 REVISED, D-01).

    Model-mismatch entries (embedding_model != active_model) are skipped per
    D-12/D-13. All-mismatch degrades to [] with a WARNING (D-14). Blank query
    returns [] without calling embed_fn (D-16).

    Bodies are returned as empty strings; Recall._warm_search reads real bodies
    for post-RRF survivors (Open Question 3 / A5 — cheaper: 3 reads vs 20).
    """

    def __init__(
        self,
        vault: "Vault",
        *,
        embed_fn: Callable[[list[str]], Awaitable[list[list[float]]]],
        active_model: str,
        config: RecallConfig,
    ) -> None:
        self._vault = vault
        self._embed_fn = embed_fn
        self._active_model = active_model  # exact string, no "openai/" prefix (D-12)
        self._config = config
        # In-memory TTL cache for the index
        self._index: dict[str, dict] = {}
        self._index_loaded_at: float | None = None  # monotonic timestamp of last load (None = never loaded)
        # Bounded dict cache for query vectors, keyed on (query_text, active_model)
        self._vec_cache: dict[tuple[str, str], list[float]] = {}

    async def _load_index_if_stale(self) -> None:
        """Reload the embedding index via vault.read_note() if the TTL has expired.

        Uses monotonic clock for the TTL check (immune to wall-clock drift).

        CR-01: stamp _index_loaded_at BEFORE the await so that a failed read
        still advances the TTL window and won't hammer the vault on every call.
        On failure, the previously-cached index (if any) is kept intact.
        On success, parse the result and update self._index.

        WR-05: validate the parsed value is a dict; treat non-dict JSON (null,
        list, string) as an absent/corrupt index and log a warning.
        """
        now = time.monotonic()
        if (
            self._index_loaded_at is not None
            and now - self._index_loaded_at <= self._config.index_ttl_seconds
        ):
            return  # cache is fresh

        # CR-01: advance the TTL stamp first so a failed read doesn't trigger
        # a storm of retries on consecutive calls within the same TTL window.
        self._index_loaded_at = time.monotonic()

        try:
            raw = await self._vault.read_note(self._config.index_path)
        except Exception as exc:
            logger.warning(
                "SemanticRecall: failed to load index at %r: %r — keeping cached index",
                self._config.index_path, exc,
            )
            # Keep self._index unchanged (previously-cached data, or {} if no prior load).
            return

        if not raw or not raw.strip():
            self._index = {}
            return

        # Use decode_index_body for extension-aware parsing (plan 40-07):
        # - .md path: strips the fenced code block wrapper before json.loads
        # - .json (or other) path: json.loads directly
        # Falls back to {} on any parse failure (T-40-01 / T-40-30 self-healing).
        try:
            parsed = decode_index_body(raw, self._config.index_path)
        except Exception as exc:
            logger.warning(
                "SemanticRecall: index parse error at %r: %r — treating as empty",
                self._config.index_path, exc,
            )
            self._index = {}
            return

        # WR-05: top-level must be a dict; null/list/str is treated as absent.
        if not isinstance(parsed, dict):
            logger.warning(
                "SemanticRecall: index at %r has unexpected type %r "
                "(expected dict) — treating as empty",
                self._config.index_path, type(parsed).__name__,
            )
            self._index = {}
            return

        self._index = parsed

    async def _get_query_vec(self, query: str) -> list[float] | None:
        """Embed query with nomic search_query: prefix; use bounded dict cache.

        Returns None on embed_fn failure (WR-03) or if embed_fn returns empty result.
        """
        key = (query, self._active_model)
        if key in self._vec_cache:
            return self._vec_cache[key]

        try:
            vecs = await invoke_embedder(self._embed_fn, [query], purpose="query")
            vec = vecs[0] if vecs else []
        except Exception as exc:
            logger.warning("SemanticRecall: embed_fn failed: %r", exc)
            return None

        if not vec:
            return None

        # Bounded FIFO eviction when cache is full (Pitfall 9)
        if len(self._vec_cache) >= self._config.semantic_lru_size:
            oldest_key = next(iter(self._vec_cache))
            del self._vec_cache[oldest_key]

        self._vec_cache[key] = vec
        return vec

    async def search(self, query: str, *, budget: int) -> list[SearchResult]:
        """Cosine search over in-memory index.

        Returns [] on blank query, empty/absent index, embed failure, or
        all-mismatch model (D-14 silent degrade). Bodies are always empty
        strings — Recall reads them after RRF trim (A5).
        """
        # D-16: blank query early exit — do NOT call embed_fn
        if not query.strip():
            return []

        await self._load_index_if_stale()

        if not self._index:
            logger.warning(
                "SemanticRecall: index is empty or absent at %r", self._config.index_path
            )
            return []

        query_vec = await self._get_query_vec(query)
        if query_vec is None:
            return []

        qv = np.asarray(query_vec, dtype=np.float32)

        candidates: list[tuple[float, str]] = []  # (cosine, path)
        decoded_entries, matched_model_count = eligible_entries(
            self._index,
            active_model=self._active_model,
            exclude_prefixes=self._config.exclude_prefixes,
            query_dim=len(qv),
        )

        for entry in decoded_entries:
            sim = float(cosine_similarity(qv, entry.vector))
            if sim < self._config.semantic_cosine_floor:
                # D-11: cosine floor gates weak candidates before RRF
                continue

            candidates.append((sim, entry.path))

        if not candidates:
            if not decoded_entries:
                # D-14: nothing was even eligible — genuine index degradation.
                # Report what is actually known (namespace/stale/mismatch
                # breakdown or "matched but still unusable") rather than
                # asserting a model mismatch that may not be the true cause
                # (2026-08-29 incident, see _semantic_degrade_message docstring).
                logger.warning(
                    _semantic_degrade_message(
                        self._index,
                        exclude_prefixes=self._config.exclude_prefixes,
                        matched_model_count=matched_model_count,
                        active_model=self._active_model,
                    )
                )
            else:
                # Index is healthy — entries were eligible and searched, but
                # none cleared the cosine floor. This is a normal miss (e.g. an
                # off-topic query), not a degradation; log at debug so it
                # doesn't dilute the real degrade signal (2026-08-29 incident).
                logger.debug(
                    "SemanticRecall: searched %d eligible entries, none met "
                    "cosine floor %.2f — no semantic match for this query",
                    len(decoded_entries), self._config.semantic_cosine_floor,
                )
            return []

        # Sort by cosine desc, tie-break on path for determinism
        candidates.sort(key=lambda t: (-t[0], t[1]))
        top = candidates[:budget]

        # Return stub SearchResults with body="" — Recall reads bodies post-RRF (A5)
        return [SearchResult(path=path, score=sim, body="") for sim, path in top]


# ---------------------------------------------------------------------------
# recency_weight helper — exponential decay on session date (MEM-09)
# ---------------------------------------------------------------------------


def recency_weight(
    date_str: str,
    *,
    now: datetime,
    half_life_days: float = 7.0,
) -> float:
    """Return an exponential recency weight in (0.0, 1.0] for a YYYY-MM-DD date string.

    Curve: ``0.5 ** (age_days / half_life_days)`` (halves at each half-life).
    Recency is a blend multiplier — it does NOT hard-override relevance (D-01).

    Fail-open contract (T-41-01): any unparseable or non-string ``date_str``
    returns 1.0 so a hostile or malformed vault date cannot raise into the
    recall path.

    Future dates (``date_str`` > ``now``) are clamped to weight 1.0 (age floored
    at 0 prevents weights above 1.0, T-41-02).
    """
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return 1.0
    # Normalise `now` to midnight UTC so date-equality always yields age_days=0.
    # Session dates are YYYY-MM-DD (day granularity); comparing raw datetimes would
    # give a fractional-day offset depending on the time of the `now` argument.
    now_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
    age_days = max(0.0, (now_midnight - d).total_seconds() / 86400.0)
    return 0.5 ** (age_days / half_life_days)


# ---------------------------------------------------------------------------
# _rrf_merge helper — Reciprocal Rank Fusion
# ---------------------------------------------------------------------------


def _rrf_merge(
    lists: list[list[SearchResult]],
    *,
    k: int = 60,
    top_n: int = 3,
) -> list[SearchResult]:
    """Reciprocal Rank Fusion over multiple SearchResult lists.

    Each list contributes 1/(k + rank_1based) to each path's cumulative score.
    Paths in only one list still get scored from that list.
    Final list is sorted descending by RRF score (tie-break on path for
    determinism), trimmed to top_n.

    The returned SearchResult.score is the RRF score — not BM25 or cosine.
    Downstream consumers (MessageProcessor) only use .body, so this is safe.
    """
    scores: dict[str, float] = {}
    bodies: dict[str, str] = {}

    for ranked_list in lists:
        for rank_0, result in enumerate(ranked_list):
            rank_1 = rank_0 + 1  # 1-based rank per RRF formula
            scores[result.path] = scores.get(result.path, 0.0) + 1.0 / (k + rank_1)
            bodies.setdefault(result.path, result.body)  # keep first body seen

    # Sort by RRF score desc; secondary sort on path for determinism
    fused = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))

    return [
        SearchResult(path=path, score=rrf_score, body=bodies[path])
        for path, rrf_score in fused[:top_n]
    ]


# ---------------------------------------------------------------------------
# Recall class
# ---------------------------------------------------------------------------


class Recall:
    """Hot-tier and warm-tier retrieval policy.

    ``assemble(request, budget)`` gathers self-context, recent sessions, and
    warm-tier vault search results into a ``RecalledContext`` value.

    The system identity file is NOT read here — it stays in ``MessageProcessor``
    as a presentation concern (D-04).
    """

    def __init__(
        self,
        vault: "Vault",
        *,
        config: RecallConfig | None = None,
        keyword_strategy: "RetrievalStrategy | None" = None,
        semantic_strategy: "RetrievalStrategy | None" = None,
        policy: "RetentionPolicy | None" = None,
    ) -> None:
        self._vault = vault
        self._config = config or RecallConfig()
        # Default keyword strategy = KeywordRecall wrapping this vault+config
        self._keyword_strategy: RetrievalStrategy = (
            keyword_strategy or KeywordRecall(vault, self._config)
        )
        # semantic_strategy=None means keyword-only graceful mode (D-14 / D-17)
        self._semantic_strategy: RetrievalStrategy | None = semantic_strategy
        # MEM-06 / OQ3: RetentionPolicy injected; defaults to RetentionPolicy() when None.
        self._policy: RetentionPolicy = policy or RetentionPolicy()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def allocate(self, budget: int) -> _ContextBudget:
        """Compute per-tier context budgets using int() truncation (Pitfall 3)."""
        return _ContextBudget(
            sessions_budget=int(budget * self._config.sessions_ratio),
            search_budget=int(budget * self._config.search_ratio),
        )

    async def _ensure_self_stub(self, path: str) -> str:
        """Read a canonical self/ path; if missing/empty, lazily create a
        minimal seeded stub via the REST-only read-then-conditionally-write
        pattern (D-04, D-14 lazy-create). Returns the (possibly
        newly-created) body.

        Composes ``read_note`` + conditional ``write_note`` directly at this
        call site — does NOT touch ``read_self_context``'s contract, which
        stays read-only and silently graceful-on-404 for every other caller.
        The unconditional PUT in ``write_note`` is the entire lazy-create
        mechanism (Obsidian REST creates-if-missing); there is no local-fs
        existence check.

        The ``isinstance(body, str)`` guard matters beyond defensiveness: an
        un-configured test double (e.g. a bare ``AsyncMock``) can return a
        non-str object whose ``.strip`` attribute is itself an awaitable
        mock — calling it without ``await`` would silently leak an unawaited
        coroutine (caught in review; matches the same guard already used by
        ``_hot_self``'s filter and ``MessageProcessor``'s persona-swap check).
        """
        body = await self._vault.read_note(path)
        if not isinstance(body, str) or not body.strip():
            body = build_self_stub(path)
            await self._vault.write_note(path, body)
        return body

    async def _hot_self(self) -> list[str]:
        """Read the self-context paths in parallel; return non-empty strings only.

        Reads exactly ``self._config.self_paths`` (the 6-item allowlist).
        The system identity file (``sentinel/*.md``) is NOT in self_paths and
        is NOT read here — that stays in ``MessageProcessor`` per D-04.

        The four canonical self/ paths (``_CANONICAL_SELF_STUB_PATHS``) are
        read via ``_ensure_self_stub`` so a missing file self-heals into a
        seeded stub (VAULT-01, VAULT-05, D-04). The two extras
        (``ops/reminders.md``, ``self/learning-areas.md``) keep using the
        existing read-only ``read_self_context`` path unchanged — they are
        never stub-created (D-04 scope).
        """
        tasks = [
            self._ensure_self_stub(p)
            if p in _CANONICAL_SELF_STUB_PATHS
            else self._vault.read_self_context(p)
            for p in self._config.self_paths
        ]
        self_results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r for r in self_results if isinstance(r, str) and r.strip()]

    async def _hot_sessions(self, user_id: str) -> list[SessionSummary]:
        """Fetch and recency-sort recent session summaries for the given user.

        MEM-08: returns ``list[SessionSummary]`` (typed, not raw strings).
        MEM-09 place (a): sessions are sorted by ``recency_weight(s.date)`` descending
        so the most-recent session comes first. Recency is a BLEND multiplier — it
        reorders sessions but never drops them (D-03).

        Uses ``self._policy`` (injected RetentionPolicy) for hot_limit/hot_window_days.
        ``RecallConfig.recent_session_limit`` has been removed (OQ2); hot_limit lives
        exclusively on the injected RetentionPolicy.
        """
        # D-03 place (a), D-02 episodic-only, OQ3 injected policy:
        # sort by recency_weight(s.date) descending — most-recent session first.
        # Recency is a BLEND: no session is dropped, only reordered.
        summaries = await self._vault.get_recent_sessions(user_id, self._policy)
        now = datetime.now(timezone.utc)
        return sorted(
            summaries,
            key=lambda s: recency_weight(s.date, now=now),
            reverse=True,  # most-recent (highest weight) first
        )

    async def _warm_search(self, content: str) -> list[SearchResult]:
        """RRF orchestrator: gather keyword + semantic results, merge, read bodies.

        Returns ``[]`` immediately when content is empty (Pitfall 8, Option A).

        Algorithm (MEM-04, D-17):
        1. Run keyword and semantic strategies concurrently (asyncio.gather).
        2. Coerce any BaseException result to [] with a WARNING (WR-03 reuse).
        3. Merge via Reciprocal Rank Fusion (k=rrf_k) → trim to warm_top_n.
        4. Read note bodies for the post-RRF survivors only (≤ warm_top_n reads).
        5. Apply WR-01 empty-body skip on the final body reads.

        When semantic_strategy is None, only keyword results are used (graceful
        keyword-only mode, D-17). All Phase-39 behavior is preserved.
        """
        if not content.strip():
            return []

        # Build coroutines for concurrent execution
        kw_coro = self._keyword_strategy.search(content, budget=self._config.keyword_top_k)

        if self._semantic_strategy is not None:
            sem_coro = self._semantic_strategy.search(content, budget=self._config.semantic_top_k)
            raw_kw, raw_sem = await asyncio.gather(kw_coro, sem_coro, return_exceptions=True)
        else:
            raw_kw = await asyncio.gather(kw_coro, return_exceptions=True)
            raw_kw = raw_kw[0]
            raw_sem = []

        # Coerce exceptions to [] — WR-03 graceful degradation pattern (reused)
        lists: list[list[SearchResult]] = []
        for raw in (raw_kw, raw_sem):
            if isinstance(raw, BaseException):
                logger.warning("retrieval strategy failed: %r", raw)
                lists.append([])
            else:
                lists.append(raw)

        # RRF merge → trim to warm_top_n (stub bodies only at this point)
        merged = _rrf_merge(lists, k=self._config.rrf_k, top_n=self._config.warm_top_n)

        if not merged:
            return []

        # D-01 (VAULT-03, MEM-09 end state): the carrier-namespace allowlist is
        # retired — after the D-03 PARA reroute, every path it used to weight
        # is gone (learning/reference → notes/ authored knowledge with no
        # recency decay per the locked out-of-scope rule; journal/accomplishment
        # → ops/, warm-excluded). Recency weighting now applies ONLY to
        # episodic Session summaries via _hot_sessions (MEM-09 place (a)).
        # The merged RRF output flows straight through, unweighted.
        reweighted = merged
        # Re-sort by score descending; tie-break on path for determinism
        # (score is unchanged from RRF here, but the sort stays explicit for
        # stability/documentation — matches the pre-D-01 shape).
        reweighted = sorted(reweighted, key=lambda r: (-r.score, r.path))

        # Read real bodies for the post-RRF survivors (A5: ≤ warm_top_n reads)
        survivor_paths = [r.path for r in reweighted]
        raw_bodies = await asyncio.gather(
            *[self._vault.read_note(p) for p in survivor_paths],
            return_exceptions=True,
        )

        results: list[SearchResult] = []
        for survivor, path, body in zip(reweighted, survivor_paths, raw_bodies):
            if isinstance(body, str) and body.strip():
                note_body = body
            else:
                # Full note read failed — body stub (no snippet available post-RRF)
                note_body = survivor.body  # may be "" from SemanticRecall stub
            if not note_body.strip():
                # WR-01: skip contentless notes — do not surface empty-body SearchResults
                continue
            results.append(SearchResult(path=path, score=survivor.score, body=note_body))

        return results

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def assemble(
        self,
        request: "MessageRequest",
        budget: int,
        *,
        scope: Any | None = None,
    ) -> RecalledContext:
        """Assemble recalled memory for the given request.

        Gathers hot-tier self-context, hot-tier session summaries, and
        warm-tier search results concurrently.

        When ``scope`` is provided and ``not scope.allow_owner_vault``:
        - If ``not scope.read_namespaces``, returns an empty ``RecalledContext``
          immediately with zero vault reads.
        - If ``scope.read_namespaces`` is non-empty, skips owner ``_hot_self()``,
          ``_hot_sessions()``, and ``load_inventory()``, and filters warm
          results strictly to paths starting with ``tuple(scope.read_namespaces)``.

        The ``budget`` parameter is accepted for interface stability (D-03).
        Per-tier truncation is the responsibility of ``MessageProcessor``
        (D-04); ``assemble`` returns untruncated content.
        """
        if scope is not None and not getattr(scope, "allow_owner_vault", True):
            namespaces = tuple(getattr(scope, "read_namespaces", ()) or ())
            if not namespaces:
                return RecalledContext([], [], [], "")
            try:
                warm_raw = await self._warm_search(request.content)
            except BaseException as exc:
                logger.warning("scoped warm recall failed: %r", exc)
                warm_raw = []
            scoped_warm = [r for r in warm_raw if r.path.startswith(namespaces)]
            return RecalledContext(
                self_context=[],
                sessions=[],
                warm=scoped_warm,
                inventory="",
            )

        inventory_requested = is_inventory_query(request.content)

        gather_args = [
            self._hot_self(),
            self._hot_sessions(request.user_id),
            self._warm_search(request.content),
        ]
        if inventory_requested:
            gather_args.append(load_inventory(self._vault))

        gathered = await asyncio.gather(*gather_args, return_exceptions=True)
        _self_raw, _sessions_raw, _warm_raw = gathered[:3]
        _inventory_raw = gathered[3] if inventory_requested else ""

        if isinstance(_self_raw, BaseException):
            logger.warning("recall tier failed: %r", _self_raw)
            self_context: list[str] = []
        else:
            self_context = _self_raw

        if isinstance(_sessions_raw, BaseException):
            logger.warning("recall tier failed: %r", _sessions_raw)
            sessions: list[SessionSummary] = []
        else:
            sessions = _sessions_raw

        if isinstance(_warm_raw, BaseException):
            logger.warning("recall tier failed: %r", _warm_raw)
            warm: list[SearchResult] = []
        else:
            warm = _warm_raw

        if isinstance(_inventory_raw, BaseException):
            logger.warning("recall tier failed: %r", _inventory_raw)
            inventory: str = ""
        else:
            inventory = _inventory_raw

        return RecalledContext(
            self_context=self_context,
            sessions=sessions,
            warm=warm,
            inventory=inventory,
        )
