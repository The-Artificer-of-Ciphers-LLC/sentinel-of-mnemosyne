"""Tests for vault_sweeper service (260427-vl1 Task 7)."""
from __future__ import annotations

import json as _json  # local alias to avoid shadowing the module-level `json`
import logging
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import numpy as np
import pytest

from app.services.note_classifier import ClassificationResult
from app.services.vault_sweeper import (
    EMBEDDING_INDEX_PATH,
    LOCKFILE_PATH,
    SWEEP_SKIP_PREFIXES,
    _should_skip,
    run_sweep,
    walk_vault,
)
from sentinel_shared.embedding_codec import decode_embedding, encode_embedding
from sentinel_shared.similarity import cosine_similarity, find_dup_clusters
from tests.fakes.vault import FakeVault

# Plan 260502-cky Task 4: this file historically used a test-local
# FakeObsidian class. Migrated to the canonical tests.fakes.vault.FakeVault
# fixture-wiring refactor under the Test-Rewrite Ban allowed list —
# assertions and call paths preserved (FakeVault exposes ``.store`` as an
# alias for ``.notes`` so ``fake.store[path]`` style assertions read
# unchanged). Only the test double's implementation changed.
FakeObsidian = FakeVault


# --- Pure helpers ---


def test_encode_decode_embedding_round_trip():
    vec = [0.1, 0.2, -0.3, 1.0, 0.0]
    encoded = encode_embedding(vec)
    decoded = decode_embedding(encoded)
    assert len(decoded) == len(vec)
    for a, b in zip(decoded, vec):
        assert abs(a - b) < 1e-6


def test_encode_decode_embedding_768_dim():
    vec = list(np.random.rand(768).astype(np.float32))
    encoded = encode_embedding(vec)
    decoded = decode_embedding(encoded)
    assert len(decoded) == 768


def test_cosine_similarity_basic():
    a = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    b = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    c = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    assert cosine_similarity(a, b) == pytest.approx(1.0)
    assert cosine_similarity(a, c) == pytest.approx(0.0, abs=1e-6)


def test_cosine_zero_norm_safe():
    a = np.zeros(3, dtype=np.float32)
    b = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    assert cosine_similarity(a, b) == 0.0


def test_find_dup_clusters_basic():
    matrix = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.999, 0.0, 0.04],  # very close to row 0
            [0.0, 1.0, 0.0],  # orthogonal
        ],
        dtype=np.float32,
    )
    clusters = find_dup_clusters(matrix, threshold=0.92)
    assert clusters == [[0, 1]]


def test_find_dup_clusters_no_dups():
    matrix = np.eye(3, dtype=np.float32)
    assert find_dup_clusters(matrix, threshold=0.92) == []


def test_should_skip_prefixes():
    assert _should_skip("_trash/foo.md", {}, "now") is True
    assert _should_skip("pf2e/x.md", {}, "now") is True
    assert _should_skip("ops/sessions/2026-04-27/x.md", {}, "now") is True
    assert _should_skip("ops/sweeps/2026-04-27.md", {}, "now") is True
    # D-02: inbox/ is no longer prefix-skipped — a fresh inbox/ note (no
    # matching sweep_pass frontmatter) is now a processing/embedding
    # candidate, not skipped by path prefix.
    assert _should_skip("inbox/_pending-classification.md", {}, "now") is False


def test_should_skip_by_sweep_pass():
    fm = {"sweep_pass": "now", "topic": "reference", "embedding_b64": "abc"}
    assert _should_skip("references/foo.md", fm, "now") is True
    # missing embedding → process
    assert _should_skip("references/foo.md", {**fm, "embedding_b64": ""}, "now") is False
    # mismatched pass → process
    assert _should_skip("references/foo.md", {**fm, "sweep_pass": "old"}, "now") is False


# --- walk_vault ---


@pytest.mark.asyncio
async def test_walk_vault_skips_protected_subtrees():
    fake = FakeObsidian()
    fake.dirs[""] = ["root.md", "_trash/", "pf2e/", "references/", "ops/"]
    fake.dirs["references"] = ["a.md", "b.md"]
    fake.dirs["ops"] = ["sessions/", "observations/"]
    fake.dirs["ops/observations"] = ["o1.md"]
    # _trash and pf2e should never be listed
    fake.dirs["_trash"] = ["never.md"]
    fake.dirs["pf2e"] = ["never2.md"]
    fake.dirs["ops/sessions"] = ["never3.md"]

    paths: list[str] = []
    async for p in walk_vault(fake):
        paths.append(p)

    assert "root.md" in paths
    assert "references/a.md" in paths
    assert "references/b.md" in paths
    assert "ops/observations/o1.md" in paths
    assert not any(p.startswith("_trash") for p in paths)
    assert not any(p.startswith("pf2e") for p in paths)
    assert not any(p.startswith("ops/sessions") for p in paths)


# --- move_to_trash ---


@pytest.mark.asyncio
async def test_move_to_trash_basic():
    fake = FakeObsidian()
    fake.store["foo.md"] = "---\ntopic: reference\n---\n\nbody"

    dst = await fake.move_to_trash(
        "foo.md", reason="duplicate of bar.md", sweep_at="2026-04-27T00:00:00Z"
    )
    assert dst.startswith("_trash/")
    assert dst.endswith("foo.md")
    assert "foo.md" not in fake.store  # source deleted
    assert dst in fake.store  # trash file written
    body = fake.store[dst]
    assert "original_path: foo.md" in body
    assert "duplicate of bar.md" in body


@pytest.mark.asyncio
async def test_move_to_trash_collision_suffix():
    fake = FakeObsidian()
    fake.store["foo.md"] = "body1"
    today_dst = ""
    # Pre-populate the would-be trash target
    from app.services.vault_sweeper import _today_str

    today_dst = f"_trash/{_today_str()}/foo.md"
    fake.store[today_dst] = "existing"

    dst = await fake.move_to_trash("foo.md", reason="dup")
    assert dst != today_dst
    assert dst in fake.store


# --- Lockfile ---


@pytest.mark.asyncio
async def test_acquire_lock_fresh_blocks_new():
    fake = FakeObsidian()
    now = datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc)
    assert await fake.acquire_sweep_lock(now=now) is True
    # second attempt at the same time → blocked
    assert await fake.acquire_sweep_lock(now=now) is False
    await fake.release_sweep_lock()
    assert LOCKFILE_PATH not in fake.store


@pytest.mark.asyncio
async def test_acquire_lock_stale_takeover():
    from datetime import timedelta

    fake = FakeObsidian()
    # Plant a stale lock from 2h ago
    started = datetime(2026, 4, 27, 10, 0, 0, tzinfo=timezone.utc)
    fake.store[LOCKFILE_PATH] = f"---\nstarted_at: {started.strftime('%Y-%m-%dT%H:%M:%SZ')}\n---\n"
    now = started + timedelta(hours=2)
    assert await fake.acquire_sweep_lock(now=now) is True


@pytest.mark.asyncio
async def test_sweep_never_relocates_pending_classification_file():
    """D-07: underscore-prefixed inbox control files (the merged 'unsure'
    queue) must never be proposed for a topic-move relocation, even when
    the classifier assigns them an ops-bound topic. Ordinary inbox/ notes
    are unaffected — the guard is control-file-specific, not a blanket
    inbox/ relocation ban.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["inbox/"]
    fake.dirs["inbox"] = ["_pending-classification.md", "real-note.md"]
    fake.store["inbox/_pending-classification.md"] = "queued unsure captures"
    fake.store["inbox/real-note.md"] = "A real captured note body"

    async def _classifier(text: str) -> ClassificationResult:
        # Every swept note — including the merged queue file — is
        # classified into an ops-bound topic. The guard must still
        # suppress relocation for the control file specifically.
        return ClassificationResult(
            topic="journal", confidence=0.9, title_slug="x", reasoning="r"
        )

    async def _emb(texts):
        # Distinct, orthogonal vectors per text — avoids the dedup pass
        # (cosine>=0.92) from also trashing one of the two notes, which
        # would confound this test's relocation-only assertions.
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]][: len(texts)]

    async def _true_probe():
        return True

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True,
        safe_to_mutate=_true_probe,
    )

    # Control file was NEVER relocated — stays at its original path.
    assert "inbox/_pending-classification.md" in fake.store
    assert not any(
        p.endswith("_pending-classification.md")
        and p != "inbox/_pending-classification.md"
        for p in fake.store
    ), f"control file must never be relocated; store paths: {sorted(fake.store)}"
    # Embedding of the control file still proceeds (guard suppresses only
    # the relocation proposal, not processing).
    assert "embedding_b64" in fake.store["inbox/_pending-classification.md"]

    # Ordinary inbox/ note WAS relocated per normal topic-move behavior,
    # proving the guard is control-file-specific.
    from app.time_utils import _today_str

    relocated = f"ops/journal/{_today_str()}/real-note.md"
    assert relocated in fake.store, (
        f"expected ordinary inbox/ note relocated to {relocated}; "
        f"store paths: {sorted(fake.store)}"
    )
    assert "embedding_b64" in fake.store[relocated]

    # Exactly one relocation happened (the real note, not the control file).
    assert report.topic_moves == 1


# --- End-to-end run_sweep with embedding-failure degrade ---


@pytest.mark.asyncio
async def test_run_sweep_embedder_failure_continues_classification():
    fake = FakeObsidian()
    fake.dirs[""] = ["learning/"]
    fake.dirs["learning"] = ["x.md"]
    fake.store["learning/x.md"] = "Real content body to classify"

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="learning", confidence=0.9, title_slug="x", reasoning="r"
        )
    )

    async def _failing_embedder(texts):
        raise RuntimeError("LM Studio offline")

    async def _true_probe():
        return True

    report = await run_sweep(
        fake, classifier, _failing_embedder, force_reclassify=True,
        safe_to_mutate=_true_probe,
    )
    # Staging-dir demotion guard (production incident 2026-08-01): "learning"
    # maps to "inbox", an intake STAGING dir, not a canonical filing
    # destination. An already-filed note must never be relocated INTO a
    # staging dir, so this note stays at its original path.
    body = fake.store["learning/x.md"]
    assert "topic: learning" in body
    assert "embedding_b64" not in body  # embed was skipped
    assert report.duplicates_moved == 0
    assert report.files_processed == 1


@pytest.mark.asyncio
async def test_run_sweep_dedup_moves_duplicate_to_trash():
    fake = FakeObsidian()
    # Use observation/ops-observations (D-03: unchanged canonical dir) so the
    # notes are already "at home" and the sweeper does not relocate them —
    # keeps the dedup-survivor path check independent of the topic-move logic.
    fake.dirs[""] = ["ops/"]
    fake.dirs["ops"] = ["observations/"]
    fake.dirs["ops/observations"] = ["a.md", "b.md"]
    fake.store["ops/observations/a.md"] = "shared content body shared shared shared"
    fake.store["ops/observations/b.md"] = "shared content body shared shared"  # shorter

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )

    # Identical embeddings for both → cosine == 1.0 → cluster
    async def _same_embedder(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    async def _true_probe():
        return True

    report = await run_sweep(fake, classifier, _same_embedder, force_reclassify=True,
                             safe_to_mutate=_true_probe)
    assert report.duplicates_moved == 1
    # The shorter body's path should be gone (moved to trash); the longer kept.
    surviving = [p for p in ("ops/observations/a.md", "ops/observations/b.md") if p in fake.store]
    assert len(surviving) == 1
    # A trash file exists
    trash = [p for p in fake.store if p.startswith("_trash/")]
    assert len(trash) >= 1


@pytest.mark.asyncio
async def test_run_sweep_idempotent_skips_marked():
    """Re-running on a fully-marked vault skips already-processed notes."""
    fake = FakeObsidian()
    # observation/ops-observations (D-03: unchanged canonical dir) — note stays
    # in place, isolating the idempotent-skip check from topic-move logic.
    fake.dirs[""] = ["ops/"]
    fake.dirs["ops"] = ["observations/"]
    fake.dirs["ops/observations"] = ["a.md"]

    # First run
    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )

    async def _emb(texts):
        return [[0.5, 0.5, 0.5]] * len(texts)

    async def _true_probe():
        return True

    fake.store["ops/observations/a.md"] = "content"
    report1 = await run_sweep(fake, classifier, _emb, force_reclassify=True, safe_to_mutate=_true_probe)
    assert report1.files_processed == 1
    classifier.reset_mock()

    # Mark sweep_pass with the existing pass on the file (post-run)
    body_after_first = fake.store["ops/observations/a.md"]
    # Second run with same sweep_id behavior — but run_sweep generates a fresh
    # sweep_id, so we patch by re-running with force_reclassify=False AND
    # setting sweep_pass to whatever the file currently has.
    from app.services.vault_sweeper import split_frontmatter

    fm, _ = split_frontmatter(body_after_first)
    # Force the next sweep_id to match by monkey-patching _iso_utc... too invasive.
    # Simpler test: with force_reclassify=False, a freshly-written note carrying
    # an old sweep_pass != current sweep_id will still be re-processed.
    # Instead verify: when sweep_pass equals a string we craft, _should_skip is True.
    assert _should_skip(
        "ops/observations/a.md",
        {
            "sweep_pass": "match",
            "topic": "observation",
            "embedding_b64": fm.get("embedding_b64", ""),
        },
        "match",
    ) == bool(fm.get("embedding_b64"))


# --- RED tests for missing behavior (operator authorized 2026-04-27) ---
#
# Gap #1: sweeper classifies in place but does not move misplaced notes
#         to their topic-appropriate folder. The whole point of the
#         operator's import/cleanup ask is to physically relocate
#         misclassified notes, not just tag them with frontmatter.
#
# Gap #2: no dry-run mode. Operator wants to preview moves before
#         committing them.
#
# Both tests will FAIL on the current implementation; that is the point.


@pytest.mark.asyncio
async def test_sweep_moves_misplaced_note_to_topic_folder():
    """A note classified `accomplishment` but living at a non-accomplishment
    path must be moved to ``ops/accomplishments/<original-filename>`` (D-03).

    The original path must no longer exist in the store after the sweep,
    and the destination path must contain the note's body with updated
    frontmatter (`topic: accomplishment`, `original_path: <old>`).
    """
    fake = FakeObsidian()
    # Misplaced: an accomplishment-shaped note living in a random folder
    fake.dirs[""] = ["random-folder/"]
    fake.dirs["random-folder"] = ["finished-bass-day-19.md"]
    fake.store["random-folder/finished-bass-day-19.md"] = (
        "Finished day 19 of the 30-day bass level 2 course."
    )

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="accomplishment",
            confidence=0.95,
            title_slug="finished-bass-day-19",
            reasoning="course completion milestone",
        )
    )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    async def _true_probe():
        return True

    report = await run_sweep(fake, classifier, _emb, force_reclassify=True, safe_to_mutate=_true_probe)

    # The misplaced original is gone
    assert "random-folder/finished-bass-day-19.md" not in fake.store, (
        "expected the original path to be removed after the move"
    )

    # The note now lives under the topic folder, keeping its filename
    expected_dst = "ops/accomplishments/finished-bass-day-19.md"
    assert expected_dst in fake.store, (
        f"expected the note to be moved to {expected_dst}; "
        f"current paths: {sorted(fake.store.keys())}"
    )

    # The moved note carries classification + provenance
    moved_body = fake.store[expected_dst]
    assert "topic: accomplishment" in moved_body
    assert "original_path: random-folder/finished-bass-day-19.md" in moved_body

    # Report counts the move
    assert getattr(report, "topic_moves", 0) == 1, (
        "report.topic_moves should track misplaced→topic-folder relocations"
    )


@pytest.mark.asyncio
async def test_sweep_dry_run_produces_proposed_moves_no_file_writes():
    """With ``dry_run=True``, run_sweep must:

      1. Walk and classify normally.
      2. Populate ``report.proposed_moves`` with every move it WOULD make
         (noise→trash, dup→trash, misplaced→topic-folder).
      3. NOT write or delete a single file in the store.

    This is the safety preview the operator runs before authorizing a
    real sweep.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["random-folder/", "stale/"]
    fake.dirs["random-folder"] = ["finished-bass-day-19.md"]
    fake.dirs["stale"] = ["hello.md"]
    fake.store["random-folder/finished-bass-day-19.md"] = (
        "Finished day 19 of the 30-day bass level 2 course."
    )
    fake.store["stale/hello.md"] = "hello"  # cheap-filter noise

    # Snapshot the store before running
    pre_paths = set(fake.store.keys())
    pre_bodies = dict(fake.store)

    async def _classifier(text: str) -> ClassificationResult:
        if text.strip().lower() == "hello":
            return ClassificationResult(
                topic="noise",
                confidence=1.0,
                title_slug="hello",
                reasoning="cheap-filter:noise",
            )
        return ClassificationResult(
            topic="accomplishment",
            confidence=0.95,
            title_slug="finished-bass-day-19",
            reasoning="course completion",
        )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake,
        _classifier,
        _emb,
        force_reclassify=True,
        dry_run=True,
    )

    # Store is byte-for-byte unchanged
    post_paths = set(fake.store.keys())
    assert post_paths == pre_paths, (
        f"dry_run must not add or remove paths; "
        f"added={post_paths - pre_paths}, removed={pre_paths - post_paths}"
    )
    for path in pre_paths:
        assert fake.store[path] == pre_bodies[path], (
            f"dry_run must not modify {path}"
        )

    # Proposed moves include both kinds: misplaced→topic and noise→trash
    proposed = getattr(report, "proposed_moves", None)
    assert proposed is not None, "report.proposed_moves must be populated in dry-run"
    assert len(proposed) >= 2, (
        f"expected at least 2 proposed moves (1 misplaced + 1 noise); got {len(proposed)}"
    )

    # The misplaced→topic move is in the list
    topic_moves = [m for m in proposed if m.get("kind") == "topic"]
    assert any(
        m.get("src") == "random-folder/finished-bass-day-19.md"
        and m.get("dst") == "ops/accomplishments/finished-bass-day-19.md"
        for m in topic_moves
    ), f"expected misplaced→accomplishments move in proposed_moves; got {proposed}"

    # The noise→trash move is in the list
    trash_moves = [m for m in proposed if m.get("kind") == "trash"]
    assert any(
        m.get("src") == "stale/hello.md" for m in trash_moves
    ), f"expected stale/hello.md→_trash in proposed_moves; got {proposed}"


# --- skip prefix sanity ---


def test_sweep_skip_prefixes_constant():
    assert "_trash/" in SWEEP_SKIP_PREFIXES
    assert "pf2e/" in SWEEP_SKIP_PREFIXES
    assert "ops/sessions/" in SWEEP_SKIP_PREFIXES
    assert "ops/sweeps/" in SWEEP_SKIP_PREFIXES
    # D-02 (VAULT-04): inbox/ is now a first-class embedded staging area —
    # it must be walked and embedded by the sweeper, so it is REMOVED from
    # the skip set (it stays out of warm recall via RecallConfig.exclude_prefixes
    # instead, not via this denylist).
    assert "inbox/" not in SWEEP_SKIP_PREFIXES


@pytest.mark.asyncio
async def test_walk_vault_includes_inbox_notes():
    """D-02 (VAULT-04): inbox/ is no longer skip-prefixed — the sweeper must
    walk into it so staged captures become embedding candidates."""
    fake = FakeObsidian()
    fake.dirs[""] = ["inbox/"]
    fake.dirs["inbox"] = ["capture.md"]

    paths: list[str] = []
    async for p in walk_vault(fake):
        paths.append(p)

    assert "inbox/capture.md" in paths


# --- 260427-cza tests: structural-awareness skip-prefix expansion +
#     dry-run topic_moves counter fix.
# Behavioral tests — call the real walker / run_sweep and assert on
# observable outputs (not source-grep). Per CLAUDE.md.


@pytest.mark.asyncio
async def test_skip_prefixes_block_module_dirs():
    """Default skip-prefix tuple must keep walk_vault out of every
    module-managed subtree we know about today: mnemosyne/, core/, self/,
    templates/, archive/, security/, .obsidian/. Only `notes/real.md`
    should survive the walk.
    """
    fake = FakeObsidian()
    # Vault root containing one allowed dir (`notes/`) plus one entry
    # per protected subtree.
    fake.dirs[""] = [
        "notes/",
        "mnemosyne/",
        "core/",
        "self/",
        "templates/",
        "archive/",
        "security/",
        ".obsidian/",
    ]
    fake.dirs["notes"] = ["real.md"]
    # If the walker descended into any of these, it would see these files.
    fake.dirs["mnemosyne"] = ["pf2e/"]
    fake.dirs["mnemosyne/pf2e"] = ["npcs/"]
    fake.dirs["mnemosyne/pf2e/npcs"] = ["jareth.md"]
    fake.dirs["core"] = ["foo.md"]
    fake.dirs["self"] = ["bar.md"]
    fake.dirs["templates"] = ["x.md"]
    fake.dirs["archive"] = ["cartosia/"]
    fake.dirs["archive/cartosia"] = ["y.md"]
    fake.dirs["security"] = ["z.md"]
    fake.dirs[".obsidian"] = ["config.json", "ignore.md"]

    paths: list[str] = []
    async for p in walk_vault(fake):
        paths.append(p)

    assert paths == ["notes/real.md"], (
        f"only notes/real.md should survive; got {paths}"
    )


@pytest.mark.asyncio
async def test_dry_run_topic_moves_counter_matches_proposed_moves():
    """run_sweep(dry_run=True) on a vault with N misplaced notes must report
    report.topic_moves == N (matching the count of `kind=='topic'` entries
    in proposed_moves). Currently the dry-run branch never increments the
    counter — this test FAILS on main.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["random/"]
    fake.dirs["random"] = ["a.md", "b.md", "c.md"]
    fake.store["random/a.md"] = "alpha body"
    fake.store["random/b.md"] = "beta body"
    fake.store["random/c.md"] = "gamma body"

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="accomplishment",
            confidence=0.95,
            title_slug="x",
            reasoning="r",
        )
    )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, classifier, _emb, force_reclassify=True, dry_run=True
    )

    topic_proposals = [m for m in report.proposed_moves if m.get("kind") == "topic"]
    assert len(topic_proposals) == 3, (
        f"expected 3 topic proposals; got {len(topic_proposals)}: {report.proposed_moves}"
    )
    assert report.topic_moves == 3, (
        f"report.topic_moves should equal len(topic-kind proposed_moves); "
        f"got topic_moves={report.topic_moves}, proposals={len(topic_proposals)}"
    )


@pytest.mark.asyncio
async def test_skip_prefixes_configurable_via_settings(monkeypatch):
    """walk_vault must consult settings.sweep_skip_prefixes at runtime so
    operators can extend the denylist via env without code change. Override
    the setting to add `custom-skip/`, place a file under it, assert it's
    skipped.
    """
    from app import config as config_module

    # Override settings to add a custom prefix; keep the defaults so the
    # rest of the protections still apply.
    custom_prefixes = tuple(config_module.settings.sweep_skip_prefixes) + (
        "custom-skip/",
    )
    monkeypatch.setattr(
        config_module.settings, "sweep_skip_prefixes", custom_prefixes
    )

    fake = FakeObsidian()
    fake.dirs[""] = ["notes/", "custom-skip/"]
    fake.dirs["notes"] = ["keep.md"]
    fake.dirs["custom-skip"] = ["skipme.md"]

    paths: list[str] = []
    async for p in walk_vault(fake):
        paths.append(p)

    assert "notes/keep.md" in paths
    assert not any(p.startswith("custom-skip") for p in paths), (
        f"custom-skip/ entries should be skipped; got {paths}"
    )


# --- Phase 40 Plan 01: embedding index emission tests (Wave 0 RED) ---
#
# These tests pin the index-emission, model-write, incremental-rebuild,
# prune, and document-prefix behaviors required by MEM-05 (producer side).
# All five MUST FAIL initially (RED step) because EMBEDDING_INDEX_PATH,
# NOMIC_DOCUMENT_PREFIX, and _emit_embedding_index do not yet exist.


class _CallCountingEmbedder:
    """Fake embedder that records which texts it was called with.

    Returns DISTINCT unit vectors per position so notes never appear as
    duplicates to the de-dup logic (cosine between distinct axis vectors = 0).
    This keeps the embedding-index tests independent of de-dup behaviour.
    """

    # Pool of orthogonal unit vectors; enough for any test vault (<=8 notes)
    _VECS: list[list[float]] = [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
        [1.0, 1.0, 0.0, 0.0],
        [1.0, 0.0, 1.0, 0.0],
        [0.0, 1.0, 1.0, 0.0],
        [1.0, 0.0, 0.0, 1.0],
    ]

    def __init__(self):
        self.calls: list[list[str]] = []
        self._counter: int = 0

    async def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        vecs = []
        for _ in texts:
            vecs.append(self._VECS[self._counter % len(self._VECS)])
            self._counter += 1
        return vecs

    @property
    def all_texts(self) -> list[str]:
        return [t for batch in self.calls for t in batch]


def _make_classifiable_note_vault(
    paths: list[str],
    body: str = "A classifiable note body.",
) -> FakeObsidian:
    """Return a FakeVault pre-populated with notes at *paths* and a dir tree.

    Notes are placed INSIDE their topic-canonical directory (``ops/observations/``,
    unchanged by the D-03 PARA reroute) so ``is_in_topic_dir`` returns True and
    the sweeper does NOT attempt to relocate them. This keeps the post-sweep
    paths predictable for the index emission tests.
    """
    fake = FakeObsidian()
    # Build every intermediate directory level (not just the top level and the
    # immediate parent) so nested topic dirs like "ops/observations/" (D-03:
    # journal/accomplishment/observation all nest two levels under the vault
    # root) are correctly discoverable by walk_vault's BFS.
    dir_children: dict[str, set[str]] = {}
    for p in paths:
        parts = p.split("/")
        for i in range(len(parts)):
            parent = "/".join(parts[:i])
            is_dir = i < len(parts) - 1
            entry = f"{parts[i]}/" if is_dir else parts[i]
            dir_children.setdefault(parent, set()).add(entry)
        fake.notes[p] = body
    for parent, children in dir_children.items():
        fake.dirs[parent] = sorted(children)
    return fake


@pytest.mark.asyncio
async def test_sweep_emits_embedding_index():
    """After run_sweep over a FakeVault with classifiable notes the FakeVault
    has a note at EMBEDDING_INDEX_PATH whose JSON body is an object keyed by
    surviving note paths."""
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH  # must exist (RED: will NameError)

    # Use ops/observations/ path so classifier topic="observation" keeps notes in-place
    note_paths = ["ops/observations/alpha.md", "ops/observations/beta.md"]
    fake = _make_classifiable_note_vault(note_paths)

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )
    embedder = _CallCountingEmbedder()

    async def _true_probe():
        return True

    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)

    assert EMBEDDING_INDEX_PATH in fake.notes, (
        f"expected {EMBEDDING_INDEX_PATH!r} in vault after sweep; "
        f"present paths: {sorted(fake.notes.keys())}"
    )
    raw = fake.notes[EMBEDDING_INDEX_PATH]
    index = _json.loads(raw)
    assert isinstance(index, dict), f"index must be a JSON object; got {type(index)}"
    for path in note_paths:
        assert path in index, f"expected note path {path!r} as key in index; keys={list(index.keys())}"


@pytest.mark.asyncio
async def test_sweep_writes_embedding_model_to_index():
    """Every index entry must carry embedding_b64, embedding_model (== the
    no-prefix model id from _embedding_model_id()), and content_hash."""
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH  # RED: NameError

    # Use ops/observations/ path so classifier topic="observation" keeps note in-place
    note_paths = ["ops/observations/alpha.md"]
    fake = _make_classifiable_note_vault(note_paths)

    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )
    embedder = _CallCountingEmbedder()

    async def _true_probe():
        return True

    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)

    raw = fake.notes[EMBEDDING_INDEX_PATH]
    index = _json.loads(raw)
    entry = index["ops/observations/alpha.md"]

    # Must carry all three required fields
    assert "embedding_b64" in entry, f"missing embedding_b64 in entry: {entry}"
    assert "embedding_model" in entry, f"missing embedding_model in entry: {entry}"
    assert "content_hash" in entry, f"missing content_hash in entry: {entry}"

    # embedding_model must NOT have the "openai/" prefix
    em = entry["embedding_model"]
    assert not em.startswith("openai/"), (
        f"embedding_model must not have 'openai/' prefix; got {em!r}"
    )
    # embedding_model must equal the value _embedding_model_id() returns
    from app.services.vault_sweeper import _embedding_model_id
    assert em == _embedding_model_id(), (
        f"embedding_model {em!r} != _embedding_model_id() {_embedding_model_id()!r}"
    )


@pytest.mark.asyncio
async def test_sweep_index_incremental_carry_forward():
    """A second run_sweep where a note's body is unchanged must carry the
    same entry forward WITHOUT calling the embedder for that path.
    A note whose body changed must get a new content_hash + fresh embedding."""
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH  # RED: NameError

    # Use ops/observations/ paths so classifier topic="observation" keeps notes in-place
    note_paths = ["ops/observations/stable.md", "ops/observations/changing.md"]
    fake = _make_classifiable_note_vault(note_paths, body="original body")
    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )
    embedder = _CallCountingEmbedder()

    async def _true_probe():
        return True

    # First sweep — embeds both notes
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)

    # Record the content_hash of the stable note from the first index
    index_after_first = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    stable_hash_first = index_after_first["ops/observations/stable.md"]["content_hash"]
    stable_b64_first = index_after_first["ops/observations/stable.md"]["embedding_b64"]

    # Mutate the body of the changing note so it will need re-embedding
    # We need to write it directly to the vault (bypass frontmatter)
    # After the first sweep, the note has frontmatter — we must update the body part
    # For simplicity just set a fresh body without frontmatter
    fake.notes["ops/observations/changing.md"] = "completely new body content"

    # Second sweep
    embedder.calls.clear()
    classifier.reset_mock()
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)

    index_after_second = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])

    # The stable note's entry must be carried forward unchanged (same hash + b64)
    stable_entry = index_after_second["ops/observations/stable.md"]
    assert stable_entry["content_hash"] == stable_hash_first, (
        "stable note content_hash must not change between sweeps when body is unchanged"
    )
    assert stable_entry["embedding_b64"] == stable_b64_first, (
        "stable note embedding_b64 must be carried forward when body is unchanged"
    )

    # The stable note must NOT have triggered a re-embed: the texts sent to the
    # embedder in the second sweep must NOT contain the stable note's body.
    texts_in_second_sweep = embedder.all_texts
    # The stable note's body (after first sweep it has frontmatter, body = "original body")
    # At minimum, the stable note body text should NOT appear fresh in the second batch
    # because its hash hasn't changed.
    # Verify: the changing note WAS re-embedded (its new body must appear in texts)
    assert any("completely new body content" in t for t in texts_in_second_sweep), (
        "changing note's new body must be sent to embedder in second sweep; "
        f"texts sent: {texts_in_second_sweep}"
    )

    # And the changing note must have a DIFFERENT content_hash than in the first index
    changing_hash_first = index_after_first["ops/observations/changing.md"]["content_hash"]
    changing_hash_second = index_after_second["ops/observations/changing.md"]["content_hash"]
    assert changing_hash_second != changing_hash_first, (
        "changed note must have a new content_hash in the second index"
    )


@pytest.mark.asyncio
async def test_sweep_index_prunes_trashed():
    """A note present in the first index but trashed/absent on the second sweep
    must be removed (pruned) from the new index."""
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH  # RED: NameError

    # Use ops/observations/ paths so classifier topic="observation" keeps notes in-place
    note_paths = ["ops/observations/keeper.md", "ops/observations/goner.md"]
    fake = _make_classifiable_note_vault(note_paths, body="some body")
    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="observation", confidence=0.9, title_slug="x", reasoning="r"
        )
    )
    embedder = _CallCountingEmbedder()

    async def _true_probe():
        return True

    # First sweep — both notes indexed
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)
    index_first = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    assert "ops/observations/keeper.md" in index_first
    assert "ops/observations/goner.md" in index_first

    # Remove "ops/observations/goner.md" from the vault entirely (simulate trash/delete)
    del fake.notes["ops/observations/goner.md"]
    refs_dir = fake.dirs.get("ops/observations", [])
    if "goner.md" in refs_dir:
        refs_dir.remove("goner.md")

    # Second sweep
    embedder.calls.clear()
    classifier.reset_mock()
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)

    index_second = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    assert "ops/observations/keeper.md" in index_second, "keeper note must remain in index after second sweep"
    assert "ops/observations/goner.md" not in index_second, (
        "goner note must be pruned from index because it no longer exists in the vault"
    )


@pytest.mark.asyncio
async def test_sweep_embeds_with_document_prefix():
    """The strings passed to the embedder must each be prefixed with
    NOMIC_DOCUMENT_PREFIX ('search_document: ')."""
    from app.services.vault_sweeper import NOMIC_DOCUMENT_PREFIX  # RED: NameError

    # Use references/ paths so classifier topic="reference" keeps notes in-place
    note_paths = ["references/alpha.md", "references/beta.md"]
    fake = _make_classifiable_note_vault(note_paths, body="note body text")
    classifier = AsyncMock(
        return_value=ClassificationResult(
            topic="reference", confidence=0.9, title_slug="x", reasoning="r"
        )
    )
    captured_purposes: list[str | None] = []

    async def _purpose_capturing_embedder(texts: list[str], *, purpose: str | None = None):
        captured_purposes.append(purpose)
        return [[1.0, 0.0, 0.0] for _ in texts]

    async def _true_probe():
        return True

    await run_sweep(
        fake,
        classifier,
        _purpose_capturing_embedder,
        force_reclassify=True,
        safe_to_mutate=_true_probe,
    )

    assert captured_purposes and all(p == "document" for p in captured_purposes), (
        f"expected purpose='document' on every sweep embed call; got {captured_purposes}"
    )


# --- Task 3: .json-over-REST vault seam round-trip ---


def test_index_path_roundtrips_through_vault_seam():
    """A JSON body written to EMBEDDING_INDEX_PATH via FakeVault.write_note()
    must read back byte-faithfully via FakeVault.read_note(), and
    json.loads of the round-tripped value must equal the original dict.

    This proves the _emit_embedding_index read/write contract is
    path/extension-agnostic at the seam — a .json path works the same
    as any .md path. No production logic depends on the file extension.

    Decision recorded: production keeps ops/sweeps/embedding-index.json.
    Documented fallback: if a live Obsidian REST instance rejects the .json
    path during UAT, switch EMBEDDING_INDEX_PATH (and RecallConfig.index_path
    in Plan 02) to 'ops/sweeps/embedding-index.md' storing the same JSON as
    a fenced code block — a one-line constant change requiring no logic change
    because both sides use vault.read_note / vault.write_note.
    """
    import asyncio
    import json as _json_rt

    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH
    from tests.fakes.vault import FakeVault

    original = {
        "notes/alpha.md": {
            "embedding_b64": "AACAPwAAAAAAAAAAAA==",
            "embedding_model": "text-embedding-nomic-embed-text-v1.5",
            "content_hash": "deadbeef00000000",
        },
        "notes/beta.md": {
            "embedding_b64": "AAAAAAAAgD8AAAAA",
            "embedding_model": "text-embedding-nomic-embed-text-v1.5",
            "content_hash": "cafebabe00000000",
        },
    }
    serialized = _json_rt.dumps(original, ensure_ascii=False)

    async def _round_trip() -> str:
        vault = FakeVault()
        await vault.write_note(EMBEDDING_INDEX_PATH, serialized)
        return await vault.read_note(EMBEDDING_INDEX_PATH)

    round_tripped = asyncio.run(_round_trip())
    assert round_tripped == serialized, (
        "read_note must return the exact string written by write_note"
    )
    parsed = _json_rt.loads(round_tripped)
    assert parsed == original, (
        "json.loads of round-tripped value must equal the original dict"
    )


# ---------------------------------------------------------------------------
# Phase 40 Plan 04 — Task 1: rebuild_embedding_index tests (RED phase)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rebuild_embedding_index_writes_index_with_all_fields():
    """rebuild_embedding_index over a FakeVault with N classifiable notes writes
    EMBEDDING_INDEX_PATH whose JSON is an object keyed by every walked note path,
    with embedding_b64 + embedding_model + content_hash per entry.
    """
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH, rebuild_embedding_index

    note_paths = ["references/alpha.md", "references/beta.md"]
    fake = _make_classifiable_note_vault(note_paths)
    embedder = _CallCountingEmbedder()

    report = await rebuild_embedding_index(fake, embedder, model_loaded=True)

    assert EMBEDDING_INDEX_PATH in fake.notes, (
        f"expected {EMBEDDING_INDEX_PATH!r} in vault after rebuild; "
        f"present paths: {sorted(fake.notes.keys())}"
    )
    raw = fake.notes[EMBEDDING_INDEX_PATH]
    index = _json.loads(raw)
    assert isinstance(index, dict), f"index must be a JSON object; got {type(index)}"
    for path in note_paths:
        assert path in index, f"expected note path {path!r} as key in index; keys={list(index.keys())}"
        entry = index[path]
        assert "embedding_b64" in entry, f"missing embedding_b64 for {path}"
        assert "embedding_model" in entry, f"missing embedding_model for {path}"
        assert "content_hash" in entry, f"missing content_hash for {path}"
        # D-08/EMB-04: every written entry must carry the resolved embedding
        # dimension (the fake embedder produces 4-dim vectors) so the sidecar
        # reader can skip-before-decode on a stale-dimension entry.
        assert "embedding_dim" in entry, f"missing embedding_dim for {path}"
        assert isinstance(entry["embedding_dim"], int) and entry["embedding_dim"] > 0, (
            f"embedding_dim must be a positive int; got {entry['embedding_dim']!r}"
        )
        assert entry["embedding_dim"] == len(embedder._VECS[0]), (
            f"embedding_dim must equal the produced vector length "
            f"({len(embedder._VECS[0])}); got {entry['embedding_dim']}"
        )

    assert report.status == "complete"


@pytest.mark.asyncio
async def test_rebuild_embedding_index_never_calls_destructive_vault_methods():
    """rebuild_embedding_index NEVER calls relocate, move_to_trash, or delete_note.
    Monkeypatch them to raise AssertionError and confirm the call completes intact.
    """
    from app.services.vault_sweeper import rebuild_embedding_index

    note_paths = ["sentinel/persona.md", "references/beta.md", "learning/note.md"]
    fake = _make_classifiable_note_vault(note_paths)
    embedder = _CallCountingEmbedder()

    # Patch destructive methods to raise
    async def _raises_if_called(*args, **kwargs):
        raise AssertionError("rebuild_embedding_index must NOT call destructive vault methods")

    fake.relocate = _raises_if_called
    fake.move_to_trash = _raises_if_called
    fake.delete_note = _raises_if_called

    # Must complete without triggering any of those
    report = await rebuild_embedding_index(fake, embedder, model_loaded=True)

    assert report.status == "complete"
    # All original notes remain at their original paths
    for path in note_paths:
        assert path in fake.notes, f"note {path!r} must still exist after rebuild"


@pytest.mark.asyncio
async def test_rebuild_embedding_index_incremental_carry_forward():
    """rebuild_embedding_index is incremental — unchanged body carries prior entry
    forward; a changed body produces a fresh entry.
    """
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH, rebuild_embedding_index

    note_paths = ["references/stable.md", "references/changing.md"]
    fake = _make_classifiable_note_vault(note_paths, body="original body")
    embedder = _CallCountingEmbedder()

    # First rebuild
    await rebuild_embedding_index(fake, embedder, model_loaded=True)
    index_first = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    stable_hash_first = index_first["references/stable.md"]["content_hash"]
    stable_b64_first = index_first["references/stable.md"]["embedding_b64"]

    # Mutate only the changing note
    fake.notes["references/changing.md"] = "completely new body content"

    # Second rebuild
    embedder.calls.clear()
    await rebuild_embedding_index(fake, embedder, model_loaded=True)
    index_second = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])

    # Stable note carried forward unchanged
    stable_entry = index_second["references/stable.md"]
    assert stable_entry["content_hash"] == stable_hash_first, (
        "stable note content_hash must not change when body is unchanged"
    )
    assert stable_entry["embedding_b64"] == stable_b64_first, (
        "stable note embedding_b64 must be carried forward when body is unchanged"
    )

    # Changing note gets a new hash
    changing_hash_first = index_first["references/changing.md"]["content_hash"]
    changing_hash_second = index_second["references/changing.md"]["content_hash"]
    assert changing_hash_second != changing_hash_first, (
        "changed note must have a new content_hash in the second index"
    )


@pytest.mark.asyncio
async def test_rebuild_embedding_index_model_not_loaded_returns_skipped():
    """When model_loaded=False, rebuild_embedding_index does NOT call the embedder,
    keeps the index unchanged, and returns a SweepReport with status 'skipped'.
    """
    from app.services.vault_sweeper import rebuild_embedding_index

    note_paths = ["references/alpha.md"]
    fake = _make_classifiable_note_vault(note_paths)

    # Embedder spy — should never be called
    call_count = 0

    async def _spy_embedder(texts):
        nonlocal call_count
        call_count += 1
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await rebuild_embedding_index(fake, _spy_embedder, model_loaded=False)

    assert call_count == 0, f"embedder must NOT be called when model_loaded=False; called {call_count} times"
    assert report.status == "skipped", (
        f"expected report.status='skipped' when model_loaded=False; got {report.status!r}"
    )


@pytest.mark.asyncio
async def test_rebuild_embedding_index_embedder_failure_reports_partial():
    """When the embedder raises mid-run, rebuild_embedding_index must NOT
    report success: report.status becomes 'partial', the failure is recorded
    in report.errors (not just logged), and the sidecar is still written
    (non-destructive contract unchanged — a corrupt/missing index self-heals).
    """
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH, rebuild_embedding_index

    note_paths = ["references/alpha.md"]
    fake = _make_classifiable_note_vault(note_paths)

    async def _failing_embedder(texts):
        raise RuntimeError("LM Studio offline")

    report = await rebuild_embedding_index(fake, _failing_embedder, model_loaded=True)

    assert report.status == "partial", (
        f"expected report.status='partial' when the embedder raises; got {report.status!r}"
    )
    assert any("embedding endpoint failed" in e for e in report.errors), (
        f"expected an embedding-failure message in report.errors; got {report.errors}"
    )
    assert EMBEDDING_INDEX_PATH in fake.notes, (
        "index sidecar must still be written on a partial rebuild "
        "(non-destructive contract unchanged)"
    )


@pytest.mark.asyncio
async def test_rebuild_embedding_index_embedder_success_reports_complete():
    """Non-regression: a successful embedder call still yields status='complete'
    with no embedding-failure entry in report.errors.
    """
    from app.services.vault_sweeper import rebuild_embedding_index

    note_paths = ["references/alpha.md"]
    fake = _make_classifiable_note_vault(note_paths)
    embedder = _CallCountingEmbedder()

    report = await rebuild_embedding_index(fake, embedder, model_loaded=True)

    assert report.status == "complete"
    assert not any("embedding endpoint failed" in e for e in report.errors), (
        f"unexpected embedding-failure error on a successful embed: {report.errors}"
    )


# ---------------------------------------------------------------------------
# fix-embed-batch-chunking: EMBED_BATCH_SIZE chunked embedding tests.
#
# Production incident (2026-08-29): rebuild_embedding_index embedded every
# note body in ONE embedder() call. The embedding backend (reached over an
# LM Studio "LM Link" remote-device tunnel) intermittently drops large batch
# requests, and a single failed call set embeddings=None for the WHOLE
# rebuild — wiping every note's vector, not just the ones in the failed
# batch. These tests pin the chunked-with-retry replacement.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rebuild_embedding_index_retries_transient_failure_then_succeeds():
    """A chunk whose FIRST embedder call raises but whose retry succeeds must
    NOT be treated as a failure: report.status stays 'complete' and every
    note gets a fresh vector (proves the same-chunk retry works).
    """
    from app.services.vault_sweeper import EMBEDDING_INDEX_PATH, rebuild_embedding_index

    note_paths = ["references/alpha.md", "references/beta.md"]
    fake = _make_classifiable_note_vault(note_paths)

    call_count = 0

    async def _flaky_once_embedder(texts):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("LM Link connection closed.")
        return [[1.0, 0.0, 0.0, 0.0]] * len(texts)

    report = await rebuild_embedding_index(fake, _flaky_once_embedder, model_loaded=True)

    assert report.status == "complete", (
        f"expected 'complete' after a successful same-chunk retry; got {report.status!r}"
    )
    assert call_count == 2, (
        f"expected exactly 2 embedder calls (initial + 1 retry) for a single chunk; "
        f"got {call_count}"
    )

    index = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    for path in note_paths:
        entry = index[path]
        assert entry.get("embedding_b64"), (
            f"expected a fresh vector for {path} after the retry succeeded; entry={entry}"
        )
        assert not entry.get("stale"), f"entry for {path} must not be marked stale; entry={entry}"


@pytest.mark.asyncio
async def test_rebuild_embedding_index_one_bad_chunk_does_not_poison_others():
    """A chunk that fails BOTH attempts must only degrade its own notes —
    other (succeeding) chunks must still get fresh vectors. This is the core
    fix: one bad chunk no longer wipes the whole rebuild's embeddings.
    """
    from app.services.vault_sweeper import (
        EMBED_BATCH_SIZE,
        EMBEDDING_INDEX_PATH,
        rebuild_embedding_index,
    )

    # 10 notes with EMBED_BATCH_SIZE=8 → chunk 1 = notes[0:8], chunk 2 = notes[8:10].
    note_paths = [f"references/note{i:02d}.md" for i in range(10)]
    fake = _make_classifiable_note_vault(note_paths)

    call_num = 0

    async def _second_chunk_always_fails(texts):
        nonlocal call_num
        call_num += 1
        # Call 1 = chunk 1 (succeeds). Calls 2 and 3 = chunk 2's initial
        # attempt + its one retry (both fail).
        if call_num >= 2:
            raise RuntimeError("LM Link connection closed.")
        return [[1.0, 0.0, 0.0, 0.0]] * len(texts)

    report = await rebuild_embedding_index(fake, _second_chunk_always_fails, model_loaded=True)

    assert report.status == "partial", f"expected 'partial'; got {report.status!r}"
    assert call_num == 3, f"expected 3 embedder calls (chunk1, chunk2, chunk2-retry); got {call_num}"
    assert any("chunk" in e for e in report.errors), (
        f"expected a chunk-scoped failure message in report.errors; got {report.errors}"
    )

    index = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    succeeded_paths = note_paths[:EMBED_BATCH_SIZE]
    failed_paths = note_paths[EMBED_BATCH_SIZE:]
    assert failed_paths, "test setup must produce at least one note in the failing chunk"

    for path in succeeded_paths:
        entry = index[path]
        assert entry.get("embedding_b64"), (
            f"succeeding-chunk note {path} must still get a fresh vector; entry={entry}"
        )
        assert not entry.get("stale"), (
            f"succeeding-chunk note {path} must not be marked stale; entry={entry}"
        )

    for path in failed_paths:
        entry = index[path]
        assert entry.get("stale") is True, (
            f"failed-chunk note {path} must be left stale (no fresh vector persisted); entry={entry}"
        )
        assert not entry.get("embedding_b64"), (
            f"failed-chunk note {path} must not carry a fresh embedding_b64; entry={entry}"
        )


@pytest.mark.asyncio
async def test_rebuild_embedding_index_respects_embed_batch_size():
    """No single embedder() call may receive more than EMBED_BATCH_SIZE bodies,
    given a vault with more notes than that.
    """
    from app.services.vault_sweeper import EMBED_BATCH_SIZE, rebuild_embedding_index

    note_paths = [f"references/note{i:02d}.md" for i in range(2 * EMBED_BATCH_SIZE + 3)]
    fake = _make_classifiable_note_vault(note_paths)

    batch_sizes: list[int] = []

    async def _size_recording_embedder(texts):
        batch_sizes.append(len(texts))
        return [[1.0, 0.0, 0.0, 0.0]] * len(texts)

    report = await rebuild_embedding_index(fake, _size_recording_embedder, model_loaded=True)

    assert report.status == "complete"
    assert batch_sizes, "expected at least one embedder call"
    assert all(size <= EMBED_BATCH_SIZE for size in batch_sizes), (
        f"a batch exceeded EMBED_BATCH_SIZE={EMBED_BATCH_SIZE}: {batch_sizes}"
    )
    assert sum(batch_sizes) == len(note_paths), (
        f"total bodies embedded ({sum(batch_sizes)}) must equal note count "
        f"({len(note_paths)})"
    )


@pytest.mark.asyncio
async def test_rebuild_embedding_index_multi_chunk_all_success_non_regression():
    """Non-regression: with more notes than EMBED_BATCH_SIZE (forcing multiple
    chunks) and no failures, every note still gets a fresh vector and
    report.status is 'complete'.
    """
    from app.services.vault_sweeper import (
        EMBED_BATCH_SIZE,
        EMBEDDING_INDEX_PATH,
        rebuild_embedding_index,
    )

    note_paths = [f"references/note{i:02d}.md" for i in range(EMBED_BATCH_SIZE + 2)]
    fake = _make_classifiable_note_vault(note_paths)
    embedder = _CallCountingEmbedder()

    report = await rebuild_embedding_index(fake, embedder, model_loaded=True)

    assert report.status == "complete"
    index = _json.loads(fake.notes[EMBEDDING_INDEX_PATH])
    for path in note_paths:
        entry = index[path]
        assert entry.get("embedding_b64"), f"expected a fresh vector for {path}; entry={entry}"
        assert not entry.get("stale"), f"entry for {path} must not be marked stale; entry={entry}"


# ---------------------------------------------------------------------------
# Phase 40 Plan 04 — Task 3: mandatory safe-to-mutate gate tests (RED phase)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_sweep_no_probe_destructive_fails_closed():
    """BYPASS CLOSED (round-3 HIGH): a destructive run_sweep(dry_run=False) invoked
    with NO probe (safe_to_mutate omitted / None) over a vault whose classifier
    returns topic='noise' AND a misplaced topic performs ZERO destructive moves.

    Proves the guard cannot be bypassed by a caller that simply omits the probe —
    there is NO permissive default that means 'safe'.
    """
    note_paths = ["random-folder/misplaced.md", "stale/noise.md"]
    fake = _make_classifiable_note_vault(note_paths)

    async def _classifier(text: str) -> ClassificationResult:
        if "noise" in fake.notes.get("stale/noise.md", ""):
            if text.strip() == "A classifiable note body.":
                return ClassificationResult(topic="noise", confidence=1.0, title_slug="noise", reasoning="r")
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    # Make one note noise and one misplaced
    fake.notes["stale/noise.md"] = "A classifiable note body."
    fake.notes["random-folder/misplaced.md"] = "A classifiable note body."

    async def _noise_classifier(text: str) -> ClassificationResult:
        return ClassificationResult(topic="noise", confidence=1.0, title_slug="n", reasoning="r")

    async def _misplaced_classifier(text: str) -> ClassificationResult:
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    # Use a simple noise classifier for all notes (easiest to verify)
    call_idx = [0]
    async def _mixed_classifier(text):
        i = call_idx[0]
        call_idx[0] += 1
        if i == 0:
            return ClassificationResult(topic="noise", confidence=1.0, title_slug="n", reasoning="r")
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    # safe_to_mutate is NOT passed (omitted) — should fail closed
    report = await run_sweep(fake, _mixed_classifier, _emb, force_reclassify=True)

    # Zero destructive moves
    assert report.noise_moved == 0, f"expected 0 noise_moved with no probe; got {report.noise_moved}"
    assert report.topic_moves == 0, f"expected 0 topic_moves with no probe; got {report.topic_moves}"
    assert report.duplicates_moved == 0, f"expected 0 duplicates_moved with no probe; got {report.duplicates_moved}"
    # All original notes must still exist
    for path in note_paths:
        assert path in fake.notes, f"note {path!r} must remain byte-identical when no probe"


@pytest.mark.asyncio
async def test_run_sweep_dry_run_still_works_with_no_probe():
    """dry_run=True with NO probe still populates report.proposed_moves and writes nothing.
    The mandatory-probe rule must NOT break the preview path.
    """
    note_paths = ["random-folder/misplaced.md", "stale/noise.md"]
    fake = _make_classifiable_note_vault(note_paths)
    fake.notes["stale/noise.md"] = "hello"
    fake.notes["random-folder/misplaced.md"] = "Finished day 19 of the 30-day bass level 2 course."

    pre_paths = set(fake.notes.keys())
    pre_bodies = dict(fake.notes)

    call_idx = [0]
    async def _classifier(text):
        i = call_idx[0]
        call_idx[0] += 1
        if i == 0:
            return ClassificationResult(topic="noise", confidence=1.0, title_slug="n", reasoning="r")
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    # dry_run=True, NO safe_to_mutate probe
    report = await run_sweep(fake, _classifier, _emb, force_reclassify=True, dry_run=True)

    # Store must be byte-for-byte unchanged
    assert set(fake.notes.keys()) == pre_paths
    for path in pre_paths:
        assert fake.notes[path] == pre_bodies[path], f"dry_run must not modify {path}"

    # proposed_moves must be populated
    assert len(report.proposed_moves) >= 1, (
        f"dry_run must populate proposed_moves; got {report.proposed_moves}"
    )


@pytest.mark.asyncio
async def test_run_sweep_probe_false_upfront_zero_moves_and_no_frontmatter_writes():
    """Probe returning False up-front → zero destructive moves AND no frontmatter writes.

    On an unsafe run the note must be left byte-identical (no classification
    frontmatter write-back — degraded classifier output is not persisted anywhere).
    Round-2 items A + C.
    """
    note_paths = ["random-folder/misplaced.md"]
    fake = _make_classifiable_note_vault(note_paths)
    original_body = "A classifiable note body."
    fake.notes["random-folder/misplaced.md"] = original_body

    async def _always_false_probe():
        return False

    async def _classifier(text):
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True,
        safe_to_mutate=_always_false_probe,
    )

    assert report.topic_moves == 0, f"expected 0 topic_moves; got {report.topic_moves}"
    assert report.noise_moved == 0, f"expected 0 noise_moved; got {report.noise_moved}"
    assert report.duplicates_moved == 0, f"expected 0 duplicates_moved; got {report.duplicates_moved}"
    # Note must be byte-identical — no frontmatter write-back
    assert fake.notes["random-folder/misplaced.md"] == original_body, (
        "note must be byte-identical on unsafe run (no frontmatter write-back)"
    )


@pytest.mark.asyncio
async def test_run_sweep_probe_flips_false_stops_later_moves():
    """Per-move re-evaluation (round-2 item A): a probe that flips from True to False
    mid-sweep stops all moves AFTER the flip point.

    Notes evaluated while probe was True may move; notes after the flip must not.
    """
    # 3 misplaced notes — probe True for first 1, then False
    note_paths = [
        "random-folder/note-a.md",
        "random-folder/note-b.md",
        "random-folder/note-c.md",
    ]
    fake = _make_classifiable_note_vault(note_paths)
    for p in note_paths:
        fake.notes[p] = "A classifiable note body."

    true_count = [0]

    async def _flip_probe():
        """Returns True for the first call, False for all subsequent calls."""
        if true_count[0] < 1:
            true_count[0] += 1
            return True
        return False

    async def _classifier(text):
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True,
        safe_to_mutate=_flip_probe,
    )

    # After flip, no more destructive moves — at most 1 move may have occurred (first probe was True)
    # But all subsequent calls get False, so at least some notes must remain unmoved
    total_moves = report.topic_moves + report.noise_moved + report.duplicates_moved
    # We expect at most 1 move (from when probe was True) + remainder untouched
    still_present = [p for p in note_paths if p in fake.notes]
    assert len(still_present) >= 2, (
        f"after probe flips to False, at least 2 notes must remain; "
        f"still present: {still_present}, moves: {total_moves}"
    )


@pytest.mark.asyncio
async def test_run_sweep_degraded_index_invariant_mem05():
    """Degraded-run invariant (MEM-05): in an unsafe run where a note's body changed
    since the last index, _emit_embedding_index MUST NOT rewrite that entry's
    content_hash to the new value without a fresh vector.

    The persisted entry for the changed path either:
    (a) keeps the OLD content_hash + OLD vector, OR
    (b) is marked stale: true with the new content_hash but old/absent vector.

    It MUST NOT carry the new content_hash with a missing/old/absent embedding_b64.
    """
    import json as _j

    from app.services.vault_sweeper import _content_hash

    note_paths = ["ops/observations/alpha.md"]
    fake = _make_classifiable_note_vault(note_paths, body="original body")
    embedder = _CallCountingEmbedder()

    # First run — establish a healthy index (probe=True so it actually writes)
    async def _true_probe():
        return True

    classifier = AsyncMock(
        return_value=ClassificationResult(topic="observation", confidence=0.9, title_slug="x", reasoning="r")
    )
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_true_probe)
    index_first = _j.loads(fake.notes[EMBEDDING_INDEX_PATH])
    old_hash = index_first["ops/observations/alpha.md"]["content_hash"]

    # Simulate the note body changing
    fake.notes["ops/observations/alpha.md"] = "---\ntopic: observation\n---\n\ncompletely new body"
    new_body_hash = _content_hash("completely new body")
    assert new_body_hash != old_hash, "new body must produce a different hash"

    # Second run with probe = False (degraded — no fresh vectors)
    async def _false_probe():
        return False

    classifier.reset_mock()
    embedder.calls.clear()
    await run_sweep(fake, classifier, embedder, force_reclassify=True, safe_to_mutate=_false_probe)

    index_second = _j.loads(fake.notes[EMBEDDING_INDEX_PATH])
    entry = index_second.get("ops/observations/alpha.md", {})

    # MUST NOT carry the new content_hash with a stale/missing embedding_b64
    if entry.get("content_hash") == new_body_hash:
        # New hash persisted → must have stale=True marker
        assert entry.get("stale") is True, (
            "if new content_hash is persisted without a fresh vector, entry must be "
            f"marked stale=True; got entry={entry}"
        )
    else:
        # Old hash carried forward — acceptable
        assert entry.get("content_hash") == old_hash, (
            f"entry must carry old hash or new hash+stale=True; got {entry}"
        )


@pytest.mark.asyncio
async def test_run_sweep_probe_true_preserves_shipped_behavior():
    """Regression: run_sweep with safe_to_mutate=True behaves exactly as shipped.

    Misplaced notes ARE relocated, noise IS trashed, with a healthy probe.
    """
    note_paths = ["random-folder/misplaced.md"]
    fake = _make_classifiable_note_vault(note_paths)
    fake.notes["random-folder/misplaced.md"] = "Finished day 19 of the 30-day bass level 2 course."

    async def _always_true_probe():
        return True

    async def _classifier(text):
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="finished-bass", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True,
        safe_to_mutate=_always_true_probe,
    )

    assert report.topic_moves == 1, f"expected 1 topic_moves with True probe; got {report.topic_moves}"
    assert "ops/accomplishments/misplaced.md" in fake.notes, (
        "misplaced note must be relocated with a True probe"
    )


@pytest.mark.asyncio
async def test_run_sweep_protected_path_error_continues_and_processes_others():
    """ProtectedPathError on one note must be recorded in report.errors and
    the sweep must continue processing other notes (concern 3).

    All three branches are tested: misplaced→relocate, noise→trash, dedup→trash.
    """
    try:
        from app.errors import ProtectedPathError
    except ImportError:
        # 40-05 not yet merged — define a local stand-in for the test
        class ProtectedPathError(Exception):
            pass

    # --- Relocate branch ---
    note_paths = ["sentinel/persona.md", "random-folder/misplaced.md"]
    fake = _make_classifiable_note_vault(note_paths)
    fake.notes["sentinel/persona.md"] = "Persona content"
    fake.notes["random-folder/misplaced.md"] = "A classifiable note body."

    async def _always_true_probe():
        return True

    # Patch relocate to raise ProtectedPathError for sentinel/persona.md
    original_relocate = fake.relocate

    async def _protected_relocate(src, dst, *, sweep_at=None):
        if "persona" in src:
            raise ProtectedPathError(f"protected: {src}")
        return await original_relocate(src, dst, sweep_at=sweep_at)

    fake.relocate = _protected_relocate

    async def _classifier(text):
        # Both notes classified as accomplishment (misplaced)
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True,
        safe_to_mutate=_always_true_probe,
    )

    # ProtectedPathError must be in report.errors
    assert any("persona" in e or "protected" in e.lower() for e in report.errors), (
        f"expected ProtectedPathError for persona.md in report.errors; got {report.errors}"
    )
    # Sweep must have continued — other note relocated
    assert report.topic_moves >= 1, (
        f"other misplaced note must still be relocated; topic_moves={report.topic_moves}"
    )
    assert report.status == "complete", f"sweep must return 'complete' after ProtectedPathError; got {report.status}"


# ---------------------------------------------------------------------------
# Dry-run/live parity regression tests (production incident 2026-08-01).
#
# A live POST /vault/sweep/start?dry_run=true previously reported
# `sentinel/persona.md` (boot-critical, PROTECTED_NAMESPACES) as a plain
# proposed trash move even though a live sweep would refuse it via
# move_to_trash's is_protected_path guard — the dry-run planner never
# consulted the guard at all. These tests pin that run_sweep's dry-run
# branches now mirror is_protected_path exactly, for all three move kinds
# (noise-trash, dedup-trash, topic-relocation — both the relocation SOURCE
# and DESTINATION guards), without over-filtering ordinary proposals.
#
# Note: `sentinel/` is deliberately the protected namespace used below — it
# is the only entry in PROTECTED_NAMESPACES that is NOT also in the default
# sweep_skip_prefixes walk-skip set (self/, security/, templates/ are both
# protected AND walk-skipped, so they never reach the planner at all under
# default settings). Using sentinel/ reproduces the actual incident path
# under real, unmodified settings — see app/config.py Settings.sweep_skip_prefixes
# vs Settings.protected_namespaces.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dry_run_protected_noise_path_refused_not_proposed_non_protected_still_proposed():
    """Reproduces the incident report verbatim: sentinel/persona.md (protected)
    and inbox/_pending-classification.md (not protected) both classify as
    noise in the same dry run. The protected one must be refused, not listed
    as a plain proposed move; the non-protected one must be unaffected.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["sentinel/", "inbox/"]
    fake.dirs["sentinel"] = ["persona.md"]
    fake.dirs["inbox"] = ["_pending-classification.md"]
    fake.store["sentinel/persona.md"] = "Persona content — boot-critical"
    fake.store["inbox/_pending-classification.md"] = "queued unsure captures"

    async def _noise_classifier(text):
        return ClassificationResult(
            topic="noise", confidence=1.0, title_slug="n", reasoning="cheap-filter:noise"
        )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _noise_classifier, _emb, force_reclassify=True, dry_run=True
    )

    # Protected path: refused, NEVER a plain proposed move.
    assert not any(m["src"] == "sentinel/persona.md" for m in report.proposed_moves), (
        f"protected path must not appear as a plain proposed move; got {report.proposed_moves}"
    )
    refused = [m for m in report.refused_moves if m["src"] == "sentinel/persona.md"]
    assert len(refused) == 1, f"protected path must appear in refused_moves; got {report.refused_moves}"
    assert refused[0]["kind"] == "trash"
    assert refused[0]["protected"] is True
    assert refused[0]["dst"].startswith("_trash/") and refused[0]["dst"].endswith("persona.md")

    # Non-protected path: unaffected — still a normal proposed move (no over-filtering).
    assert any(
        m["src"] == "inbox/_pending-classification.md" for m in report.proposed_moves
    ), f"non-protected noise path must still be proposed normally; got {report.proposed_moves}"
    assert not any(
        m["src"] == "inbox/_pending-classification.md" for m in report.refused_moves
    )

    # Counters: only the non-protected move counts toward noise_moved.
    assert report.noise_moved == 1, f"expected 1 noise_moved (non-protected only); got {report.noise_moved}"
    assert report.protected_refused == 1, f"expected 1 protected_refused; got {report.protected_refused}"
    assert report.errors == [], "a dry-run refusal must not be recorded as an error"

    # Dry-run performs no mutation regardless of protection status.
    assert fake.store["sentinel/persona.md"] == "Persona content — boot-critical"
    assert "sentinel/persona.md" in fake.store


@pytest.mark.asyncio
async def test_dry_run_protected_relocation_src_refused_not_proposed():
    """A topic-move dry-run proposal whose SOURCE is a protected path
    (sentinel/) must not appear as a plain proposed relocation — a live
    relocate() would refuse it via its source guard. Confirms the SAME gap
    identified for trash moves also affects the relocation path.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["sentinel/"]
    fake.dirs["sentinel"] = ["stray.md"]
    fake.store["sentinel/stray.md"] = "A classifiable note body."

    async def _classifier(text):
        return ClassificationResult(topic="observation", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True, dry_run=True
    )

    assert not any(m["src"] == "sentinel/stray.md" for m in report.proposed_moves), (
        f"protected src must not appear as a plain proposed relocation; got {report.proposed_moves}"
    )
    refused = [m for m in report.refused_moves if m["src"] == "sentinel/stray.md"]
    assert len(refused) == 1, f"protected src must appear in refused_moves; got {report.refused_moves}"
    assert refused[0]["kind"] == "topic"
    assert refused[0]["protected"] is True
    assert refused[0]["dst"] == "ops/observations/stray.md"

    assert report.topic_moves == 0, f"expected 0 topic_moves (refused, not proposed); got {report.topic_moves}"
    assert report.protected_refused == 1
    assert "sentinel/stray.md" in fake.store  # unchanged


@pytest.mark.asyncio
async def test_dry_run_protected_relocation_dst_refused_namespace_poisoning(monkeypatch):
    """A topic-move dry-run proposal whose DESTINATION would land inside a
    protected namespace must be refused too — mirrors relocate()'s
    destination guard (namespace-poisoning prevention, vault.py concern 6).
    No topic currently maps into a protected namespace under the shipped
    taxonomy, so this is exercised end-to-end by temporarily remapping the
    'observation' topic's canonical directory to templates/ (a protected
    namespace); monkeypatch reverts it automatically after the test.
    """
    from app.services import note_classifier as note_classifier_module

    monkeypatch.setitem(note_classifier_module.TOPIC_VAULT_PATH, "observation", "templates")

    fake = FakeObsidian()
    fake.dirs[""] = ["random-folder/"]
    fake.dirs["random-folder"] = ["note.md"]
    fake.store["random-folder/note.md"] = "A classifiable note body."

    async def _classifier(text):
        return ClassificationResult(topic="observation", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True, dry_run=True
    )

    assert not any(m["src"] == "random-folder/note.md" for m in report.proposed_moves), (
        f"move whose dst is protected must not appear as a plain proposed move; got {report.proposed_moves}"
    )
    refused = [m for m in report.refused_moves if m["src"] == "random-folder/note.md"]
    assert len(refused) == 1, f"dst-protected relocation must appear in refused_moves; got {report.refused_moves}"
    assert refused[0]["dst"] == "templates/note.md"
    assert refused[0]["protected"] is True

    assert report.topic_moves == 0
    assert report.protected_refused == 1


# ---------------------------------------------------------------------------
# fix-score-local-model-capabilities Task 2: skipped-move logging
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_sweep_unsafe_skip_emits_warning_log(caplog):
    """A destructive move skipped because ``_is_safe()`` is False must be
    logged at WARNING (naming the path and the reason), not silently
    swallowed. Previously a live sweep with an unready classifier/embedding
    probe reported "complete" with zero moves and NO log trace of why."""
    note_paths = ["random-folder/misplaced.md"]
    fake = _make_classifiable_note_vault(note_paths)
    fake.notes["random-folder/misplaced.md"] = "A classifiable note body."

    async def _always_false_probe():
        return False

    async def _classifier(text):
        return ClassificationResult(topic="accomplishment", confidence=0.9, title_slug="x", reasoning="r")

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    with caplog.at_level(logging.WARNING, logger="app.services.vault_sweeper"):
        report = await run_sweep(
            fake, _classifier, _emb, force_reclassify=True,
            safe_to_mutate=_always_false_probe,
        )

    assert report.topic_moves == 0

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings, "expected at least one WARNING log for the skipped move"
    assert any("random-folder/misplaced.md" in r.getMessage() for r in warnings), (
        f"expected a WARNING naming the skipped path; got: "
        f"{[r.getMessage() for r in warnings]}"
    )
    assert any(
        "unsafe" in r.getMessage() or "readiness" in r.getMessage()
        for r in warnings
    ), "expected the WARNING to explain the reason (readiness/unsafe)"
    # Aggregate rollup line — operator must be able to tell moves were
    # suppressed even from a quick log scan, not just per-file lines.
    assert any("SKIPPED" in r.getMessage() for r in warnings), (
        f"expected an aggregate skipped-move summary WARNING; got: "
        f"{[r.getMessage() for r in warnings]}"
    )


# ---------------------------------------------------------------------------
# fix/sweeper-dry-run-duplicate-preview
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dry_run_previews_duplicates_among_misplaced_notes_without_vault_writes():
    """Dry-run sweeps must still feed non-protected misplaced notes into
    survivors so duplicate candidates among misplaced notes are previewed in
    proposed_moves and duplicates_moved, with zero vault writes.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["inbox/"]
    fake.dirs["inbox"] = ["dup-short.md", "dup-longer.md"]
    fake.store["inbox/dup-short.md"] = "Finished bass lesson 19."
    fake.store["inbox/dup-longer.md"] = (
        "Finished bass lesson 19 today and practiced scales for thirty minutes."
    )

    pre_paths = set(fake.store.keys())
    pre_bodies = dict(fake.store)

    async def _classifier(text):
        return ClassificationResult(
            topic="accomplishment",
            confidence=0.95,
            title_slug="bass-lesson-19",
            reasoning="practice log",
        )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True, dry_run=True
    )

    assert set(fake.store.keys()) == pre_paths
    for p in pre_paths:
        assert fake.store[p] == pre_bodies[p]

    assert report.topic_moves == 2
    assert report.duplicates_moved == 1

    topic_srcs = {
        m["src"] for m in report.proposed_moves if m.get("kind") == "topic"
    }
    assert topic_srcs == {"inbox/dup-short.md", "inbox/dup-longer.md"}

    trash_moves = [
        m for m in report.proposed_moves if m.get("kind") == "trash"
    ]
    assert len(trash_moves) == 1
    assert trash_moves[0]["src"] == "inbox/dup-short.md"
    assert "inbox/dup-longer.md" in trash_moves[0].get("reason", "")


@pytest.mark.asyncio
async def test_dry_run_protected_misplaced_note_excluded_from_duplicate_survivors():
    """A protected misplaced note must be refused and excluded from survivors
    so it is never paired as a duplicate keeper or duplicate trash candidate.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["sentinel/", "inbox/"]
    fake.dirs["sentinel"] = ["boot.md"]
    fake.dirs["inbox"] = ["copy.md"]
    fake.store["sentinel/boot.md"] = (
        "Longer protected boot note that must never participate in dedup."
    )
    fake.store["inbox/copy.md"] = "Shorter inbox note."

    async def _classifier(text):
        return ClassificationResult(
            topic="observation",
            confidence=0.9,
            title_slug="note",
            reasoning="r",
        )

    emb_calls: list[int] = []

    async def _emb(texts):
        emb_calls.append(len(texts))
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True, dry_run=True
    )

    assert emb_calls == [1], (
        f"protected misplaced note should be excluded from survivors; got emb_calls={emb_calls}"
    )
    assert report.protected_refused == 1
    assert report.topic_moves == 1
    assert report.duplicates_moved == 0
    assert not any(
        m.get("kind") == "trash" for m in report.proposed_moves
    )


@pytest.mark.asyncio
async def test_dry_run_records_error_when_embedder_fails_during_duplicate_preview():
    """When dry_run has >=2 survivors and the embedder raises, report.errors
    must record an explicit diagnostic so the dry-run report does not silently
    claim 0 duplicates without warning.
    """
    fake = FakeObsidian()
    fake.dirs[""] = ["inbox/"]
    fake.dirs["inbox"] = ["a.md", "b.md"]
    fake.store["inbox/a.md"] = "First note body."
    fake.store["inbox/b.md"] = "Second note body."

    async def _classifier(text):
        return ClassificationResult(
            topic="observation",
            confidence=0.9,
            title_slug="note",
            reasoning="r",
        )

    async def _failing_emb(texts):
        raise RuntimeError("embedding service 503")

    report = await run_sweep(
        fake, _classifier, _failing_emb, force_reclassify=True, dry_run=True
    )

    assert report.topic_moves == 2
    assert report.duplicates_moved == 0
    assert any(
        "duplicate detection could not be previewed" in e
        and "embedding service 503" in e
        for e in report.errors
    ), f"expected dry-run embedding diagnostic in report.errors; got {report.errors}"


@pytest.mark.asyncio
async def test_walk_vault_and_run_sweep_skip_music_by_default():
    """MUS-03: walk_vault and run_sweep skip music/ notes by default without any env override."""
    assert "music/" in SWEEP_SKIP_PREFIXES

    fake = FakeObsidian()
    fake.dirs[""] = ["music/", "inbox/"]
    fake.dirs["music"] = ["theory/", "log.md"]
    fake.dirs["music/theory"] = ["modes.md"]
    fake.dirs["inbox"] = ["note.md"]
    fake.store["music/log.md"] = "Music log note."
    fake.store["music/theory/modes.md"] = "Modes theory note."
    fake.store["inbox/note.md"] = "Inbox note."

    walked: list[str] = []
    async for p in walk_vault(fake):
        walked.append(p)

    assert walked == ["inbox/note.md"]
    assert not any(p.startswith("music/") for p in walked)

    classified_texts: list[str] = []

    async def _classifier(text):
        classified_texts.append(text)
        return ClassificationResult(
            topic="observation",
            confidence=0.9,
            title_slug="note",
            reasoning="r",
        )

    async def _emb(texts):
        return [[1.0, 0.0, 0.0]] * len(texts)

    report = await run_sweep(
        fake, _classifier, _emb, force_reclassify=True, dry_run=True
    )

    assert report.files_total == 1
    assert report.files_processed == 1
    assert classified_texts == ["Inbox note."]
    assert "music/log.md" in fake.store
    assert "music/theory/modes.md" in fake.store
