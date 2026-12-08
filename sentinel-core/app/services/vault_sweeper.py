"""Vault sweeper: walk → classify → embed → de-dup → trash-move.

Idempotent via `sweep_pass` frontmatter. Never deletes — moves to
``_trash/{YYYY-MM-DD}/``. Skips ``_trash/``, ``pf2e/``, ``ops/sessions/``,
and ``ops/sweeps/`` subtrees (RESEARCH Pitfall 5). ``inbox/`` is
INTENTIONALLY walked and embedded (D-02, VAULT-04) — it stays out of warm
recall via ``RecallConfig.exclude_prefixes`` instead of this skip set.

Embedding similarity de-dup: cosine ≥ 0.92 → connected components → keep
the older + longer note in each cluster.

Lockfile sentinel ``ops/sweeps/_in-progress.md`` prevents overlapping sweeps
(stale > 1h is taken over with a WARNING — RESEARCH Pitfall 1).
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator, Awaitable, Callable

import numpy as np
from pydantic import BaseModel, Field

from app.errors import SweepInProgressError
from app.markdown_frontmatter import join_frontmatter, split_frontmatter
from app.services.embedding_sidecar_index import (
    EMBEDDING_INDEX_PATH,
    NOMIC_DOCUMENT_PREFIX,
    build_embedding_index,
    content_hash as _content_hash,
    decode_index_body as _decode_index_body,
    encode_index_body as _encode_index_body,
)
from app.services.vault_sweep_plan import (
    is_in_topic_dir,
    is_move_protected,
    plan_duplicate_trash,
    plan_noise_trash,
    plan_topic_move,
    propose_topic_move,
)
from app.time_utils import _iso_utc, _today_str
from sentinel_shared.embedding_codec import decode_embedding, encode_embedding
from sentinel_shared.similarity import cosine_similarity, find_dup_clusters

from app.services.sweep_status_store import (
    get_sweep_status,
    reset_sweep_status,
    set_sweep_status_from_report,
)

# Re-exports preserved for backwards compatibility with existing import sites
# (tests + any downstream callers that import these names from vault_sweeper).
__all__ = [
    "EMBEDDING_INDEX_PATH",
    "NOMIC_DOCUMENT_PREFIX",
    "decode_embedding",
    "encode_embedding",
    "_content_hash",
    "_decode_index_body",
    "_encode_index_body",
    "cosine_similarity",
    "find_dup_clusters",
    "is_in_topic_dir",
    "split_frontmatter",
    "join_frontmatter",
    "propose_topic_move",
]

logger = logging.getLogger(__name__)


SWEEP_SKIP_PREFIXES: tuple[str, ...] = (
    "_trash/",
    "pf2e/",
    "ops/sessions/",
    "ops/sweeps/",
    "music/",
    # D-02 (VAULT-04): inbox/ intentionally REMOVED — it is now a
    # first-class embedded staging area (walked + embedded by the sweeper).
    # It stays out of warm recall via RecallConfig.exclude_prefixes instead
    # of this denylist. Do NOT re-add "for symmetry".
)
"""Module-level fallback default. The runtime denylist is read from
``settings.sweep_skip_prefixes`` via ``_active_skip_prefixes()`` so operators
can extend it via env without code change. This constant is preserved as a
backstop in case settings import fails (and to keep the existing public
import surface stable for callers that referenced it directly)."""


def _active_skip_prefixes() -> tuple[str, ...]:
    """Return the live skip-prefix tuple from settings, falling back to the
    module-level default if settings is unimportable (e.g. during isolated
    unit tests of the helpers).
    """
    try:
        from app.config import settings
        return tuple(settings.sweep_skip_prefixes)
    except Exception:
        return SWEEP_SKIP_PREFIXES

LOCKFILE_PATH = "ops/sweeps/_in-progress.md"
STALE_LOCK_SECONDS = 3600  # 1 hour

EMBED_BATCH_SIZE = 8
"""Max notes sent to ``embedder()`` per call in ``rebuild_embedding_index``.

This is a RELIABILITY bound, not a performance tuning knob. Measured
2026-08-29 against the live embedding endpoint (reached over an LM Studio
"LM Link" remote-device tunnel): batch=1 → 0/6 failures, batch=8 → 0/6
failures, batch=24 → 2/6 failures ("LM Link connection closed."). The
failure is load-related flakiness, NOT a clean byte-size threshold (a
174 KB / 4-item request succeeded) and NOT a clean count threshold (24
failed on one trial while 40 succeeded on another). Chunking at this size
bounds the blast radius of a single dropped request to at most
``EMBED_BATCH_SIZE`` notes instead of the entire vault.
"""

def _embedding_model_id() -> str:
    """Return the configured embedding model id for frontmatter recording.

    Lazy settings lookup mirrors ``_active_skip_prefixes`` so isolated unit
    tests of helpers don't fail on settings import. Falls back to the
    historical default if settings is unimportable. (260502-1zv D-03 — single
    source of truth: ``Settings.embedding_model``.)
    """
    try:
        from app.config import settings
        return settings.embedding_model
    except Exception:
        return "text-embedding-nomic-embed-text-v1.5"


def _resolve_embedding_dim(embeddings: "list[list[float]] | None") -> int | None:
    """Resolve the embedding dimension actually produced by this sweep batch.

    D-08 (EMB-04): the dimension is derived from the PRODUCED vectors
    (``len(embeddings[0])``), never from config — this is what lets the
    guard catch a cutover where the SAME ``embedding_model`` string starts
    returning a different-dimension vector (e.g. a Matryoshka truncation
    change). Returns ``None`` when no embeddings were produced this batch
    (embedder failure / empty batch), in which case ``fresh_entry``/
    ``stale_entry`` fall back to their own per-entry resolution.
    """
    if embeddings:
        return len(embeddings[0])
    return None

class SweepReport(BaseModel):
    sweep_id: str
    status: str = "complete"  # idle | running | complete | partial | skipped | blocked | error
    files_processed: int = 0
    files_total: int = 0
    duplicates_moved: int = 0
    noise_moved: int = 0
    topic_moves: int = 0  # misplaced→topic-folder relocations
    errors: list[str] = Field(default_factory=list)
    # In dry_run mode, populated with {kind, src, dst, reason} dicts
    # describing every move the sweeper WOULD make. Empty for live runs.
    # Dry-run/live parity: a move touching a protected namespace is NEVER
    # placed here — see refused_moves below.
    proposed_moves: list[dict] = Field(default_factory=list)
    # In dry_run mode, populated with {kind, src, dst, reason, protected} dicts
    # for every move that the SAME protected-namespace guard the live path
    # enforces (app.vault.is_protected_path, checked via
    # vault_sweep_plan.is_move_protected) would refuse. These are moves the
    # planner considered but a live sweep would raise ProtectedPathError on —
    # kept visible here (never silently dropped) so an operator previewing a
    # dry-run report sees the file was considered and protected, not that it
    # will be moved. Empty for live runs (live refusals go to `errors`).
    refused_moves: list[dict] = Field(default_factory=list)
    # Count of entries in refused_moves — mirrors noise_moved/topic_moves/
    # duplicates_moved as a quick-glance summary counter.
    protected_refused: int = 0


# --- Frontmatter helpers migrated to app.markdown_frontmatter (260502-g8c Task 3) ---
# split_frontmatter / join_frontmatter now live in app.markdown_frontmatter,
# imported at the top of this module and re-exported via __all__ so existing
# `from app.services.vault_sweeper import split_frontmatter` callers (tests +
# downstream services) keep working.


# --- Embedding codec + similarity migrated to sentinel_shared (260502-g8c Task 2) ---
# encode_embedding / decode_embedding now live in sentinel_shared.embedding_codec;
# cosine_similarity / find_dup_clusters now live in sentinel_shared.similarity.
# Imported at the top of this module and re-exported via __all__ so existing
# `from app.services.vault_sweeper import cosine_similarity` callers keep working.


# --- Skip logic ---


def _is_inbox_control_file(path: str) -> bool:
    """True when ``path`` is an underscore-prefixed inbox/ control file
    (e.g. ``inbox/_pending-classification.md``, the merged "unsure" queue).

    D-07: a queue is not a note — relocating it into a topic folder would
    corrupt the queue. This check is path/pattern based (inbox/ prefix +
    leading-underscore filename), NOT ``is_in_topic_dir`` dependent, so any
    future ``inbox/_*`` control file is covered too. The guard suppresses
    only the topic-move relocation proposal; embedding of the path still
    proceeds normally.
    """
    if not path.startswith("inbox/"):
        return False
    filename = path.rsplit("/", 1)[-1]
    return filename.startswith("_")


def _should_skip(path: str, frontmatter: dict, current_pass: str) -> bool:
    """True when this path should be left alone in the current pass."""
    if any(path.startswith(p) for p in _active_skip_prefixes()):
        return True
    if not isinstance(frontmatter, dict):
        return False
    if frontmatter.get("sweep_pass") == current_pass and frontmatter.get(
        "topic"
    ) and frontmatter.get("embedding_b64"):
        return True
    return False


# --- Walk ---


async def walk_vault(client, root: str = "") -> AsyncIterator[str]:
    """BFS over Obsidian directory listings; yield .md paths only.

    Skips SWEEP_SKIP_PREFIXES at queue-pop time. Frozen-at-start: callers
    should collect into a list before mutating the vault.
    """
    queue: list[str] = [root]
    skip_prefixes = _active_skip_prefixes()
    while queue:
        dir_path = queue.pop(0)
        if any(dir_path.startswith(p.rstrip("/")) and dir_path != "" for p in skip_prefixes):
            continue
        listing = await client.list_under(dir_path)
        for entry in listing:
            if not entry:
                continue
            full = f"{dir_path}/{entry}".strip("/") if dir_path else entry.strip("/")
            # Re-check skip prefixes against the candidate
            if any(full.startswith(p.rstrip("/")) for p in skip_prefixes):
                continue
            if entry.endswith("/"):
                queue.append(full.rstrip("/"))
            elif entry.endswith(".md"):
                yield full


# --- Trash move (migrated to ObsidianVault.move_to_trash in 260502-cky) ---
# The sweeper no longer owns trash/relocate/lock primitives. Decision logic
# below (is_in_topic_dir, propose_topic_move, run_sweep orchestration)
# stays here; I/O goes through the injected ``vault``.


# Topic-folder move planning lives in app.services.vault_sweep_plan and is
# imported/re-exported here for backwards compatibility with existing callers.


# --- Lockfile (migrated to ObsidianVault.acquire_sweep_lock / release_sweep_lock) ---


# --- Embedding index emission ---


async def _emit_embedding_index(
    client,
    survivors: list[tuple[str, dict, str, "object"]],
    embeddings: "list[list[float]] | None",
    active_paths: set[str],
    report: "SweepReport",
) -> None:
    """Build and persist the embedding index sidecar via the Vault seam.

    Reads the existing index from ``EMBEDDING_INDEX_PATH`` via
    ``client.read_note()`` (returns ``{}`` on any failure / absence /
    unparseable content — a corrupt index self-heals on the next sweep,
    satisfying T-40-01).

    Incremental rebuild (D-05):
    - Entries in ``active_paths`` whose ``content_hash`` AND ``embedding_model``
      match the current values are carried forward without re-embedding.
    - Entries NOT in ``active_paths`` are pruned (trashed / deleted notes).
    - New or changed entries receive fresh ``embedding_b64``, ``embedding_model``,
      and ``content_hash``.

    Persistence is THROUGH the Vault seam via ``client.write_note()`` — a
    single REST PUT that is atomic at the API level, matching the existing
    sweep-log pattern (lines 426-445). NO tempfile / os.replace / local
    filesystem write (D-08 REVISED / A6 REST_ONLY).

    Failures are logged as warnings and appended to ``report.errors`` (same
    graceful pattern as the sweep-log write).
    """
    # Load existing index — {} on any parse failure (T-40-01: self-healing)
    # _decode_index_body is extension-aware (fenced JSON for .md, raw JSON for .json)
    try:
        raw = await client.read_note(EMBEDDING_INDEX_PATH)
        existing_index: dict = (
            _decode_index_body(raw, EMBEDDING_INDEX_PATH) if raw and raw.strip() else {}
        )
    except Exception:
        existing_index = {}

    new_index, index_errors = build_embedding_index(
        existing_index=existing_index,
        survivors=survivors,
        embeddings=embeddings,
        active_paths=active_paths,
        active_model=_embedding_model_id(),
        active_embedding_dim=_resolve_embedding_dim(embeddings),
    )
    for msg in index_errors:
        logger.warning("sweep: %s", msg)
        report.errors.append(msg)

    # Persist via vault seam — single REST PUT (D-08 REVISED)
    # _encode_index_body is extension-aware: fenced JSON for .md, raw JSON for .json
    try:
        await client.write_note(
            EMBEDDING_INDEX_PATH,
            _encode_index_body(new_index, EMBEDDING_INDEX_PATH),
        )
    except Exception as exc:
        logger.warning("sweep: embedding index write failed: %s", exc)
        report.errors.append(f"index_emit: {exc}")


# --- Index-only rebuild (non-destructive startup path, D-06) ---


async def rebuild_embedding_index(
    client,
    embedder: Callable[[list[str]], Awaitable[list[list[float]]]],
    *,
    model_loaded: bool = True,
    source_folder: str = "",
) -> SweepReport:
    """Walk vault, embed bodies, and write the embedding-index sidecar.

    This is the STARTUP path (D-06 / T-40-13): it refreshes
    ``ops/sweeps/embedding-index.json`` without ever calling the classifier,
    relocating notes, moving anything to trash, or de-duplicating.  Only
    ``list_under``, ``read_note``, and ``write_note`` primitives are used —
    ``relocate``, ``move_to_trash``, and ``delete_note`` are NEVER called.

    Because no destructive operation is performed, this routine takes NO
    ``safe_to_mutate`` probe (that probe gates destructive moves in
    ``run_sweep``).  The ``model_loaded`` keyword here governs ONLY whether
    the embedder is invoked:

    - ``model_loaded=True``  → embed bodies and write a fresh index. If the
      embedder call itself raises (endpoint unreachable mid-run), the error
      is logged at ERROR, recorded in ``report.errors``, and
      ``report.status = "partial"`` — the sidecar is still written (carry-
      forward / self-healing per ``_emit_embedding_index``), but the caller
      MUST NOT treat this run as a full success.
    - ``model_loaded=False`` → skip embedding entirely, log a WARNING, set
      ``report.status = "skipped"``, and return WITHOUT writing fresh vectors.
      The degraded-index invariant governs carry-forward semantics in
      ``_emit_embedding_index``: a changed note's hash is never persisted
      without a fresh vector.

    Reuses the existing sweep lock so a cold-start rebuild and an admin
    ``run_sweep`` cannot interleave writes (T-40-16).

    D-09 (restart-is-cutover, EMB-04): this non-blocking startup rebuild
    already runs on EVERY boot (wired via ``composition.initialize_startup``'s
    ``_startup_rebuild`` task). Forcing a full re-embed/re-sweep after an
    embeddings-backend cutover (e.g. the 43-01 exo -> LM Studio base_url fix)
    requires NO new trigger, ops route, or CLI — a plain
    ``docker compose restart sentinel-core`` IS the cutover mechanism: the
    fresh boot re-walks the vault, re-embeds every note against the
    newly-configured backend, and re-persists ``embedding_dim`` per entry so
    the D-08 guard has fresh dimension data to compare against. pf2e's rules
    index is rebuilt independently at its own container's startup and is out
    of scope here.
    """
    sweep_id = _iso_utc()
    report = SweepReport(sweep_id=sweep_id, status="running")

    if not await client.acquire_sweep_lock():
        raise SweepInProgressError("a sweep is already running")

    try:
        if not model_loaded:
            logger.warning(
                "rebuild_embedding_index: embedding model unavailable — index refresh skipped"
            )
            report.status = "skipped"
            return report

        # 1. Walk → freeze list at start (read/list only — no classifier)
        paths: list[str] = []
        async for p in walk_vault(client, root=source_folder):
            paths.append(p)
        report.files_total = len(paths)

        # 2. Build survivors tuples (path, fm, rest, None) — NO classifier call
        survivors: list[tuple[str, dict, str, "object"]] = []
        for path in paths:
            try:
                body = await client.read_note(path)
                fm, rest = split_frontmatter(body)
                survivors.append((path, fm, rest, None))
                report.files_processed += 1
            except Exception as exc:
                msg = f"{path}: {exc}"
                logger.warning("rebuild_embedding_index error: %s", msg)
                report.errors.append(msg)

        # 3. Embed all surviving bodies (NOMIC_DOCUMENT_PREFIX for nomic instruction space).
        # Chunked at EMBED_BATCH_SIZE (see constant docstring — this is a
        # reliability bound against the flaky LM Link transport, not a perf
        # knob). A single dropped chunk must NOT poison every other note's
        # vector, so results are accumulated per-chunk keyed by the
        # survivor's original index, and a chunk that fails twice (initial +
        # one retry) only marks ITS OWN indices as having no fresh vector.
        bodies = [NOMIC_DOCUMENT_PREFIX + s[2] for s in survivors]
        embeddings_by_idx: dict[int, list[float]] = {}
        failed_indices: list[int] = []
        if bodies:
            for start in range(0, len(bodies), EMBED_BATCH_SIZE):
                chunk = bodies[start : start + EMBED_BATCH_SIZE]
                chunk_indices = list(range(start, start + len(chunk)))
                try:
                    chunk_embeddings = await embedder(chunk)
                except Exception as exc:
                    logger.warning(
                        "rebuild_embedding_index: embedding chunk %d-%d failed (%s); "
                        "retrying once",
                        start,
                        start + len(chunk) - 1,
                        exc,
                    )
                    await asyncio.sleep(0.5)
                    try:
                        chunk_embeddings = await embedder(chunk)
                    except Exception as exc2:
                        msg = (
                            f"embedding endpoint failed for chunk "
                            f"{start}-{start + len(chunk) - 1} after retry; "
                            f"index will be partial for these notes: {exc2}"
                        )
                        logger.error("rebuild_embedding_index: %s", msg)
                        report.errors.append(msg)
                        failed_indices.extend(chunk_indices)
                        continue
                for i, vec in zip(chunk_indices, chunk_embeddings):
                    embeddings_by_idx[i] = vec
        embedding_failed = bool(failed_indices)

        # 4. Emit index sidecar — reuses the shared helper; no classify/relocate/trash.
        #
        # build_embedding_index (app.services.embedding_sidecar_index) only
        # knows how to represent "no fresh vector" as a TRAILING truncation of
        # the embeddings list relative to survivors (its `idx >= len(embeddings)`
        # branch) — it has no concept of a hole in the middle of the list. To
        # express "these specific (possibly non-trailing) positions failed"
        # WITHOUT modifying that shared module, we locally reorder survivors
        # so the successfully-embedded ones come first (in their original
        # relative order) followed by the failed ones, and pass only the
        # successful vectors (same order) as `embeddings`. This reorder is
        # scoped to this call only — nothing downstream of this line
        # consumes `survivors` — so each note is still paired with its own
        # correct vector (or correctly falls into the existing carry-
        # forward/stale path) and the degraded-index invariant (a changed
        # note's content_hash is never persisted without a fresh vector) is
        # preserved exactly as it was for the prior all-or-nothing failure
        # path.
        active_paths: set[str] = {s[0] for s in survivors}
        success_indices = [i for i in range(len(survivors)) if i in embeddings_by_idx]
        ordered_survivors = [survivors[i] for i in success_indices] + [
            survivors[i] for i in failed_indices
        ]
        ordered_embeddings: list[list[float]] = [
            embeddings_by_idx[i] for i in success_indices
        ]
        await _emit_embedding_index(
            client, ordered_survivors, ordered_embeddings, active_paths, report
        )

        report.status = "partial" if embedding_failed else "complete"
        return report
    except SweepInProgressError:
        report.status = "blocked"
        raise
    except Exception as exc:
        report.status = "error"
        report.errors.append(str(exc))
        raise
    finally:
        await client.release_sweep_lock()


# --- Sweep orchestrator ---


async def run_sweep(
    client,
    classifier: Callable[[str], Awaitable["object"]],
    embedder: Callable[[list[str]], Awaitable[list[list[float]]]],
    *,
    force_reclassify: bool = False,
    status_callback: Callable[[SweepReport], None] | None = None,
    dry_run: bool = False,
    source_folder: str = "",
    safe_to_mutate: "Callable[[], Awaitable[bool]] | None" = None,
) -> SweepReport:
    """Walk vault, classify, embed, de-dup, relocate-misplaced, move-to-trash.

    Args:
        client: Vault adapter (ObsidianVault or FakeVault) with list_under/
            read_note/write_note/delete_note/patch_append plus the sweep
            primitives move_to_trash/relocate/acquire_sweep_lock/release_sweep_lock.
        classifier: async fn(text) → ClassificationResult (or compatible).
            Bound caller passes ``classify_note`` from note_classifier.
        embedder: async fn(list[str]) → list[list[float]]. Caller binds the
            current LLM endpoint. Failure raises and degrades de-dup.
        force_reclassify: re-classify already-marked notes.
        status_callback: optional progress hook called after each file.
        dry_run: when True, populate ``report.proposed_moves`` with every
            move the sweeper WOULD make and write nothing to the vault.
            Operator runs this first to preview before authorizing a real
            sweep. Lockfile is still acquired/released (one preview at a
            time is correct semantics). Dry-run performs no moves regardless
            of ``safe_to_mutate`` — no probe needed for preview.
        safe_to_mutate: MANDATORY for destructive (non-dry-run) runs.
            An async callable () → bool that the sweeper re-evaluates
            IMMEDIATELY BEFORE EACH live ``relocate`` / ``move_to_trash``
            call in ALL THREE destructive branches. This ensures that if the
            readiness signal flips to False partway through a sweep, no
            destructive move occurs after that point.

            FAIL-CLOSED BY CONSTRUCTION (round-3 HIGH): if ``safe_to_mutate``
            is None (omitted), the per-move helper ``_is_safe()`` returns
            False — a destructive run with no probe performs ZERO destructive
            moves. There is NO permissive default that means "safe". The
            bypass is closed by construction, not by callers remembering to
            pass a probe.

            The dry-run path (``dry_run=True``) does NOT require a probe:
            it performs no vault mutations regardless.
    """
    sweep_id = _iso_utc()
    report = SweepReport(sweep_id=sweep_id, status="running")

    # -----------------------------------------------------------------------
    # MANDATORY FAIL-CLOSED PER-MOVE SAFETY HELPER (round-3 HIGH)
    # Re-evaluated IMMEDIATELY BEFORE each live relocate/move_to_trash call.
    # When safe_to_mutate is None (no probe supplied), returns False so that a
    # destructive run without a probe performs ZERO moves by construction.
    # -----------------------------------------------------------------------
    async def _is_safe() -> bool:
        if safe_to_mutate is not None:
            return await safe_to_mutate()
        return False  # fail-closed — no probe means unsafe

    # Import ProtectedPathError lazily so this module doesn't hard-depend on
    # 40-05 being merged. Falls back to catching the broad Exception that
    # already wraps these branches.
    try:
        from app.errors import ProtectedPathError as _ProtectedPathError
    except ImportError:
        _ProtectedPathError = Exception  # type: ignore[misc,assignment]

    if not await client.acquire_sweep_lock():
        raise SweepInProgressError("a sweep is already running")

    try:
        # 1. Walk → freeze list at start
        paths: list[str] = []
        async for p in walk_vault(client, root=source_folder):
            paths.append(p)
        report.files_total = len(paths)

        survivors: list[tuple[str, dict, str, "object"]] = []  # path, fm, body, classification

        for path in paths:
            try:
                body = await client.read_note(path)
                fm, rest = split_frontmatter(body)
                if not force_reclassify and _should_skip(path, fm, sweep_id):
                    report.files_processed += 1
                    if status_callback:
                        status_callback(report)
                    continue

                # Cheap-filter check before LLM (delegated to classifier)
                result = await classifier(rest if rest.strip() else body)

                if getattr(result, "topic", None) == "noise":
                    if dry_run:
                        today = _today_str()
                        noise_plan = plan_noise_trash(path, today=today)
                        # Dry-run/live parity: a live move_to_trash() refuses
                        # protected paths as its FIRST statement. Reflect that
                        # refusal in the report instead of listing a move that
                        # would never actually happen.
                        if is_move_protected(noise_plan):
                            refused = noise_plan.asdict()
                            refused["protected"] = True
                            report.refused_moves.append(refused)
                            report.protected_refused += 1
                        else:
                            report.proposed_moves.append(noise_plan.asdict())
                            report.noise_moved += 1
                    else:
                        # MANDATORY per-move safety check (re-evaluated here, not once per run)
                        if await _is_safe():
                            try:
                                await client.move_to_trash(
                                    path, reason="cheap-filter:noise", sweep_at=sweep_id
                                )
                                report.noise_moved += 1
                            except _ProtectedPathError as exc:
                                report.errors.append(f"protected: refused to move {path}: {exc}")
                        else:
                            msg = f"degraded/unsafe: skipped noise-trash for {path}"
                            logger.warning(
                                "sweep %s: skipping destructive noise-trash move for %r — "
                                "classifier/embedding readiness probe reports unsafe",
                                sweep_id,
                                path,
                            )
                            report.errors.append(msg)
                    report.files_processed += 1
                    if status_callback:
                        status_callback(report)
                    continue

                # Misplaced-note relocation: if classified topic has a canonical
                # directory and the current path isn't already in that family,
                # move (or propose to move) the note to {topic_dir}/{filename}.
                topic = getattr(result, "topic", None)
                topic_plan = (
                    plan_topic_move(
                        path,
                        topic,
                        confidence=float(result.confidence),
                    )
                    if topic and not _is_inbox_control_file(path)
                    else None
                )
                proposed_dst = topic_plan.dst if topic_plan is not None else None
                if proposed_dst is not None:
                    if dry_run:
                        # Dry-run/live parity: a live relocate() refuses when
                        # EITHER the source OR the destination is protected
                        # (source: moving an operator-critical file out;
                        # destination: namespace poisoning). Mirror both here.
                        if is_move_protected(topic_plan):
                            refused = topic_plan.asdict()
                            refused["protected"] = True
                            report.refused_moves.append(refused)
                            report.protected_refused += 1
                            report.files_processed += 1
                            if status_callback:
                                status_callback(report)
                            continue
                        report.proposed_moves.append(topic_plan.asdict())
                        # 260427-cza: parity with the live `else` branch below
                        # which increments topic_moves. Without this, dry-run
                        # reports `topic_moves: 0` while listing N proposals.
                        report.topic_moves += 1
                        # Fall through to add this note to `survivors` (with its
                        # original vault `path`, without mutating the vault) so
                        # step 2/4 can preview duplicate candidates among
                        # misplaced notes as well.
                    else:
                        # MANDATORY per-move safety check (re-evaluated before each relocate)
                        if not await _is_safe():
                            logger.warning(
                                "sweep %s: skipping destructive topic-move for %r (-> %r) — "
                                "classifier/embedding readiness probe reports unsafe",
                                sweep_id,
                                path,
                                proposed_dst,
                            )
                            report.errors.append(f"degraded/unsafe: skipped topic-move for {path}")
                            report.files_processed += 1
                            if status_callback:
                                status_callback(report)
                            continue
                        try:
                            new_path = await client.relocate(
                                path, proposed_dst, sweep_at=sweep_id
                            )
                            report.topic_moves += 1
                            # Continue processing using the new path so
                            # frontmatter + embedding land at the right location.
                            path = new_path
                            # Re-read body from new location for survivors entry
                            body = await client.read_note(path)
                            fm, rest = split_frontmatter(body)
                        except _ProtectedPathError as exc:
                            report.errors.append(f"protected: refused to move {path}: {exc}")
                            report.files_processed += 1
                            if status_callback:
                                status_callback(report)
                            continue
                        except Exception as exc:
                            report.errors.append(f"topic_move {path}: {exc}")
                            report.files_processed += 1
                            if status_callback:
                                status_callback(report)
                            continue

                # (round-2 item C) SUPPRESS CLASSIFICATION FRONTMATTER WRITE-BACK on
                # unsafe runs. On a degraded run, degraded classifier output must NOT be
                # persisted anywhere — not just suppressed as a move. The note is left
                # byte-identical.
                # Guard: re-evaluate safety here (same per-note call as relocate guard;
                # the embedder is separate — its failure doesn't decide safety alone).
                if not dry_run and not await _is_safe():
                    # Unsafe — skip frontmatter write-back, don't add to survivors
                    # (no embedding index update with fresh hash either)
                    logger.warning(
                        "sweep %s: skipping classification frontmatter write-back for %r — "
                        "classifier/embedding readiness probe reports unsafe",
                        sweep_id,
                        path,
                    )
                    report.files_processed += 1
                    if status_callback:
                        status_callback(report)
                    continue

                # Write back classification frontmatter (preserve extras)
                new_fm = dict(fm)
                new_fm["topic"] = result.topic
                new_fm["confidence"] = float(result.confidence)
                new_fm["sweep_pass"] = sweep_id
                new_fm["source"] = new_fm.get("source") or "vault-sweep"
                if result.title_slug:
                    new_fm.setdefault("title_slug", result.title_slug)

                survivors.append((path, new_fm, rest, result))
                report.files_processed += 1
                if status_callback:
                    status_callback(report)
            except Exception as exc:
                msg = f"{path}: {exc}"
                logger.warning("sweep error: %s", msg)
                report.errors.append(msg)

        # 2. Embed all surviving bodies — degrade gracefully on failure.
        # Prepend NOMIC_DOCUMENT_PREFIX before calling the embedder so that
        # document and query embeddings share the same nomic instruction space
        # (RESEARCH Pattern 6). Note: adding this prefix changes the content-hash
        # of every existing note, triggering a one-time full re-embed on the
        # first post-upgrade sweep (intended — see NOMIC_DOCUMENT_PREFIX docstring).
        bodies = [NOMIC_DOCUMENT_PREFIX + s[2] for s in survivors]
        embeddings: list[list[float]] | None = None
        if bodies:
            try:
                embeddings = await embedder(bodies)
            except Exception as exc:
                logger.warning(
                    "sweep: embedding endpoint failed (%s); skipping de-dup. "
                    "safe-to-mutate probe governs whether moves proceed",
                    exc,
                )
                if dry_run and len(survivors) >= 2:
                    report.errors.append(
                        f"dry-run: embedding endpoint failed; duplicate detection could not be previewed ({exc})"
                    )
                embeddings = None

        # 3. Write classification + (optional) embedding back to each note.
        # Skipped entirely in dry_run — no vault mutations are allowed.
        if not dry_run:
            for idx, (path, fm, rest, _) in enumerate(survivors):
                try:
                    if embeddings and idx < len(embeddings):
                        fm["embedding_model"] = _embedding_model_id()
                        fm["embedding_b64"] = encode_embedding(embeddings[idx])
                    new_body = join_frontmatter(fm, rest)
                    await client.write_note(path, new_body)
                except Exception as exc:
                    report.errors.append(f"write_back {path}: {exc}")

        # 3b. Emit embedding index sidecar (D-04 / D-05 / D-07 / D-08).
        # Called immediately after the step-3 write-back loop so the index
        # reflects the same embeddings just written into note frontmatter.
        # Guarded by ``not dry_run`` — index emission is a vault write.
        # On a degraded run (unsafe/no probe) embeddings=None is passed so that
        # the degraded-index invariant governs carry-forward (see _emit_embedding_index).
        #
        # DEGRADED ACTIVE PATHS (MEM-05): on a degraded run, survivors may be
        # empty because the safe-to-mutate gate skipped all notes. We must NOT
        # prune existing index entries for paths that still exist in the vault —
        # use the full ``paths`` list (all walked paths) as active_paths so that
        # notes walked but not processed through survivors aren't evicted from the
        # index. Actual stale/missing entries are governed by the degraded-index
        # rule in _emit_embedding_index.
        if not dry_run:
            active_paths: set[str] = set(paths)  # all walked paths, not just survivors
            await _emit_embedding_index(client, survivors, embeddings, active_paths, report)

        # 4. De-dup
        moves: list[tuple[str, str, str]] = []  # (src, dst, reason)
        if embeddings and len(embeddings) >= 2:
            matrix = np.asarray(embeddings, dtype=np.float32)
            clusters = find_dup_clusters(matrix, threshold=0.92)
            for cluster in clusters:
                # Keeper rule: max(cluster, key=(-mtime, len(body))) — older wins
                # We don't have mtime from Obsidian REST, so fall back to:
                # keeper = the longest body in the cluster (older proxy unavailable).
                keeper_idx = max(
                    cluster, key=lambda i: len(survivors[i][2])
                )
                for i in cluster:
                    if i == keeper_idx:
                        continue
                    src = survivors[i][0]
                    conf = float(survivors[i][3].confidence)
                    keeper_path = survivors[keeper_idx][0]
                    if dry_run:
                        today = _today_str()
                        dup_plan = plan_duplicate_trash(
                            src,
                            keeper_path,
                            confidence=conf,
                            today=today,
                        )
                        # Dry-run/live parity: same protected-src guard
                        # move_to_trash() enforces for the dedup-trash path.
                        if is_move_protected(dup_plan):
                            refused = dup_plan.asdict()
                            refused["protected"] = True
                            report.refused_moves.append(refused)
                            report.protected_refused += 1
                        else:
                            report.proposed_moves.append(dup_plan.asdict())
                            report.duplicates_moved += 1
                        continue
                    # MANDATORY per-move safety check (re-evaluated before each dedup-trash)
                    if not await _is_safe():
                        logger.warning(
                            "sweep %s: skipping destructive dedup-trash move for %r "
                            "(duplicate of %r) — classifier/embedding readiness probe "
                            "reports unsafe",
                            sweep_id,
                            src,
                            keeper_path,
                        )
                        report.errors.append(f"degraded/unsafe: skipped dedup-trash for {src}")
                        continue
                    try:
                        dst = await client.move_to_trash(
                            src,
                            reason=f"duplicate of {keeper_path}",
                            sweep_at=sweep_id,
                        )
                        moves.append((src, dst, f"duplicate (cosine≥0.92, conf={conf:.1f})"))
                        report.duplicates_moved += 1
                    except _ProtectedPathError as exc:
                        report.errors.append(f"protected: refused to move {src}: {exc}")
                    except Exception as exc:
                        report.errors.append(f"trash {src}: {exc}")

        # 5. Per-sweep log — never written in dry-run
        if not dry_run and (moves or report.noise_moved):
            log_path = f"ops/sweeps/{_today_str()}.md"
            log_lines = [f"\n## Sweep {sweep_id}\n"]
            for src, dst, reason in moves:
                log_lines.append(f"- `{src}` → `{dst}` — {reason}\n")
            log_lines.append(
                f"\nProcessed: {report.files_processed}/{report.files_total}; "
                f"noise: {report.noise_moved}; duplicates: {report.duplicates_moved}\n"
            )
            log_block = "".join(log_lines)
            try:
                existing = await client.read_note(log_path)
                if existing:
                    await client.patch_append(log_path, log_block)
                else:
                    await client.write_note(
                        log_path, f"# Sweep log {_today_str()}\n{log_block}"
                    )
            except Exception as exc:
                logger.warning("sweep log write failed: %s", exc)
                report.errors.append(f"log: {exc}")

        skipped_unsafe = sum(
            1 for e in report.errors if e.startswith("degraded/unsafe:")
        )
        if skipped_unsafe:
            # Aggregate summary — the per-move WARNINGs above are logged at the
            # moment each move is skipped; this one-line rollup ensures an
            # operator scanning logs after a "complete" sweep can immediately
            # tell that moves were suppressed (and how many) even without
            # reading every per-file line, rather than seeing a silent
            # "complete" sweep that moved nothing.
            logger.warning(
                "sweep %s: complete with %d destructive move(s)/write-back(s) "
                "SKIPPED due to unsafe classifier/embedding readiness — "
                "processed %d/%d files, noise_moved=%d, duplicates_moved=%d, "
                "topic_moves=%d",
                sweep_id,
                skipped_unsafe,
                report.files_processed,
                report.files_total,
                report.noise_moved,
                report.duplicates_moved,
                report.topic_moves,
            )

        report.status = "complete"
        return report
    except SweepInProgressError:
        report.status = "blocked"
        raise
    except Exception as exc:
        report.status = "error"
        report.errors.append(str(exc))
        raise
    finally:
        await client.release_sweep_lock()


# --- Operational status wrappers (for /vault/sweep/status route) ---


def get_status() -> dict:
    return get_sweep_status()


def _set_status(report: SweepReport) -> None:
    set_sweep_status_from_report(report)


def reset_status_for_tests() -> None:
    reset_sweep_status()
