"""Unit tests for NPC attribution hardening (P3)."""
from __future__ import annotations

from unittest.mock import AsyncMock

from app.npc_attribution import (
    REVIEW_QUEUE_NOTE_PATH,
    ReviewQueueEntry,
    attribute_npc_speaker,
    attribute_speakers_batch,
    build_review_queue_markdown,
    detect_alias_collisions,
    record_attribution_review_queue,
)


def test_detect_alias_collisions_finds_shared_normalized_aliases():
    roster = {
        "Guard": "city-guard-1",
        "guard!": "city-guard-2",
        "Mayor": "mayor-aldric",
    }
    collisions = detect_alias_collisions(roster)
    assert collisions == {"guard": ["city-guard-1", "city-guard-2"]}


async def test_attribution_confidence_tiers():
    roster = {
        "Captain Thorne": "captain-thorne",
        "Innkeeper Mira": "innkeeper-mira",
    }

    exact = await attribute_npc_speaker("Captain Thorne", npc_roster=roster)
    assert exact.status == "resolved"
    assert exact.npc_slug == "captain-thorne"
    assert exact.confidence == 1.0
    assert not exact.collision_detected

    ci = await attribute_npc_speaker("captain thorne", npc_roster=roster)
    assert ci.status == "resolved"
    assert ci.npc_slug == "captain-thorne"
    assert ci.confidence == 0.95

    norm = await attribute_npc_speaker("Captain-Thorne!", npc_roster=roster)
    assert norm.status == "resolved"
    assert norm.npc_slug == "captain-thorne"
    assert norm.confidence == 0.90


async def test_attribution_collision_marks_ambiguous_instead_of_guessing():
    roster = {
        "Goblin Scout": "goblin-scout-a",
        "Goblin Archer": "goblin-archer-b",
    }
    # Both share "goblin" token with identical confidence -> collision!
    res = await attribute_npc_speaker("Goblin", npc_roster=roster)
    assert res.status == "ambiguous"
    assert res.npc_slug is None
    assert res.collision_detected is True
    assert len(res.candidates) == 2


async def test_attribution_vault_probe_and_unresolved_non_npc():
    obs = AsyncMock()
    obs.get_note = AsyncMock(
        side_effect=lambda p: "# Lady Vael" if p.endswith("/lady-vael.md") else None
    )

    probed = await attribute_npc_speaker(
        "Lady Vael", npc_roster={}, obsidian_client=obs
    )
    assert probed.status == "resolved"
    assert probed.npc_slug == "lady-vael"
    assert probed.confidence == 0.85

    unknown = await attribute_npc_speaker(
        "Unknown", npc_roster={"Unknown": "should-not-match"}, obsidian_client=obs
    )
    assert unknown.status == "unresolved"
    assert unknown.npc_slug is None
    assert unknown.confidence == 0.0

    missing = await attribute_npc_speaker(
        "Mysterious Stranger", npc_roster={}, obsidian_client=obs
    )
    assert missing.status == "unresolved"
    assert missing.npc_slug is None


async def test_review_queue_capture_is_idempotent_and_respects_dry_run():
    storage: dict[str, str] = {}
    obs = AsyncMock()
    obs.get_note = AsyncMock(side_effect=lambda p: storage.get(p))

    async def _put(path: str, content: str) -> None:
        storage[path] = content

    obs.put_note = AsyncMock(side_effect=_put)

    entries = [
        ReviewQueueEntry(
            speaker="Goblin",
            status="ambiguous",
            candidates=(),
            sample_content="Attack!",
            source="session-1.db",
            reason="alias collision",
        ),
        ReviewQueueEntry(
            speaker="Mystery Voice",
            status="unresolved",
            candidates=(),
            sample_content="Who goes there?",
            source="session-1.db",
            reason="no matching NPC candidate",
        ),
    ]

    dry = await record_attribution_review_queue(
        entries, obsidian_client=obs, dry_run=True
    )
    assert dry["added_count"] == 2
    assert dry["dry_run"] is True
    assert REVIEW_QUEUE_NOTE_PATH not in storage

    live = await record_attribution_review_queue(
        entries, obsidian_client=obs, dry_run=False
    )
    assert live["added_count"] == 2
    assert live["total_count"] == 2
    assert REVIEW_QUEUE_NOTE_PATH in storage

    # Re-run with identical entries -> 0 added (idempotent)
    rerun = await record_attribution_review_queue(
        entries, obsidian_client=obs, dry_run=False
    )
    assert rerun["added_count"] == 0
    assert rerun["total_count"] == 2


async def test_attribute_speakers_batch_writes_review_queue():
    storage: dict[str, str] = {}
    obs = AsyncMock()
    obs.get_note = AsyncMock(side_effect=lambda p: storage.get(p))
    obs.put_note = AsyncMock(
        side_effect=lambda p, c: storage.__setitem__(p, c)
    )

    roster = {
        "Valeros": "valeros",
        "Guard North": "guard-north",
        "Guard South": "guard-south",
    }
    records = [
        {"speaker": "Valeros", "content": "Hold the line!", "source": "s1"},
        {"speaker": "Guard", "content": "Halt!", "source": "s1"},
        {"speaker": "Shadowy Figure", "content": "Soon...", "source": "s1"},
    ]

    batch = await attribute_speakers_batch(
        records,
        npc_roster=roster,
        obsidian_client=obs,
        write_review_queue=True,
        dry_run=False,
    )

    assert len(batch["attributions"]) == 3
    assert batch["attributions"][0].status == "resolved"
    assert batch["attributions"][1].status == "ambiguous"
    assert batch["attributions"][2].status == "unresolved"
    assert len(batch["review_entries"]) == 2
    assert batch["review_queue"]["added_count"] == 2
    assert REVIEW_QUEUE_NOTE_PATH in storage
