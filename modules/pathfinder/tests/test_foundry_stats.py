"""Tests for Foundry v12+ classification, 3-layer stats extraction, ledger rebuild, and Bard's Tally."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.foundry_chat_import import import_nedb_chatlogs_from_inbox
from app.foundry_stats import (
    CampaignStats,
    classify_foundry_record,
    is_importable_foundry_record,
)


class InMemoryVault:
    def __init__(self) -> None:
        self.notes: dict[str, str] = {}

    async def get_note(self, path: str) -> str | None:
        return self.notes.get(path)

    async def put_note(self, path: str, content: str) -> None:
        self.notes[path] = content


class FakeCompletion:
    def __init__(self, text: str = "Hark! The heroes rolled true!", *, fail: bool = False) -> None:
        self.text = text
        self.fail = fail
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages, *, task: str = "chat") -> str:
        self.calls.append(list(messages))
        if self.fail:
            raise RuntimeError("LLM offline")
        return self.text


def _v12_roll_record(
    rec_id: str,
    ts: int,
    *,
    actor_id: str = "actor-1",
    alias: str = "Valeros",
    d20_result: int = 20,
    outcome: str = "criticalSuccess",
    item_slug: str = "longsword",
    ctx_type: str = "attack-roll",
    damage_total: int | None = None,
    self_type: str = "character",
    token_id: str | None = None,
    flavor: str = "Longsword Strike",
    extra_options: list[str] | None = None,
) -> dict:
    roll_obj: dict
    if damage_total is not None:
        roll_obj = {"class": "DamageRoll", "total": damage_total, "terms": []}
    else:
        roll_obj = {
            "class": "CheckRoll",
            "total": d20_result + 10,
            "options": {"degreeOfSuccess": {"criticalFailure": 0, "failure": 1, "success": 2, "criticalSuccess": 3}.get(outcome, 2)},
            "terms": [{"class": "Die", "faces": 20, "results": [{"result": d20_result, "active": True}]}],
        }
    options = [f"self:type:{self_type}", f"item:slug:{item_slug}", *(extra_options or [])]
    return {
        "_id": rec_id,
        "type": "base",
        "style": 0,
        "timestamp": ts,
        "content": str(roll_obj["total"]),
        "flavor": f"<h4>{flavor}</h4>",
        "speaker": {"actor": actor_id, "alias": alias, "token": token_id},
        # Store as JSON string to mirror real Foundry LevelDB/NeDB serialization.
        "rolls": [json.dumps(roll_obj)],
        "flags": {
            "pf2e": {
                "context": {
                    "type": ctx_type,
                    "outcome": outcome if damage_total is None else None,
                    "options": options,
                }
            }
        },
    }


def test_foundry_v12_classification_and_empty_content_records():
    # v12+ IC dialogue mentioning "roll" must still classify as "ic"
    ic_rec = {
        "_id": "m-ic",
        "type": "base",
        "style": 2,
        "timestamp": 1700000000000,
        "content": "<p>Let's roll out at dawn!</p>",
        "speaker": {"alias": "Seoni"},
    }
    assert classify_foundry_record(ic_rec) == "ic"

    # v12+ OOC
    ooc_rec = {
        "_id": "m-ooc",
        "type": "base",
        "style": 1,
        "timestamp": 1700000001000,
        "content": "brb grabbing water",
    }
    assert classify_foundry_record(ooc_rec) == "ooc"

    # v12+ roll with type="base", style=0, rolls=[...]
    roll_rec = _v12_roll_record("m-roll", 1700000002000)
    assert classify_foundry_record(roll_rec) == "roll"

    # Empty-content monks-combat-details round marker must be importable
    round_rec = {
        "_id": "m-round",
        "type": "base",
        "style": 0,
        "timestamp": 1700000003000,
        "content": "",
        "flags": {"monks-combat-details": {"roundmarker": True}},
    }
    assert is_importable_foundry_record(round_rec) is True


async def test_campaign_stats_extracts_3_layers_unifies_actors_and_excludes_reverted():
    vault = InMemoryVault()
    completion = FakeCompletion("Valeros struck true for 42 damage!")
    stats = CampaignStats(vault=vault, completion=completion)

    records = [
        # Session 1
        _v12_roll_record("r1", 1700000000000, actor_id="act-v", alias="Val", d20_result=20, outcome="criticalSuccess"),
        _v12_roll_record("r2", 1700000010000, actor_id="act-v", alias="Valeros", ctx_type="damage-roll", damage_total=42),
        # Same actor renamed, natural 1 + dying recovery
        _v12_roll_record(
            "r3",
            1700000020000,
            actor_id="act-v",
            alias="Valeros",
            d20_result=1,
            outcome="criticalFailure",
            ctx_type="saving-throw",
            extra_options=["self:condition:dying", "check:statistic:dying-recovery"],
        ),
        # Applied damage (non-reverted 18 + reverted 99 that MUST be excluded)
        {
            "_id": "d1",
            "type": "base",
            "style": 0,
            "timestamp": 1700000030000,
            "content": "takes 18 damage",
            "speaker": {"actor": "act-v", "alias": "Valeros"},
            "flags": {
                "pf2e": {
                    "appliedDamage": {
                        "isHealing": False,
                        "isReverted": False,
                        "updates": [{"path": "system.attributes.hp.value", "value": -18}],
                    }
                }
            },
        },
        {
            "_id": "d2",
            "type": "base",
            "style": 0,
            "timestamp": 1700000035000,
            "content": "takes 99 damage",
            "speaker": {"actor": "act-v", "alias": "Valeros"},
            "flags": {
                "pf2e": {
                    "appliedDamage": {
                        "isHealing": False,
                        "isReverted": True,
                        "updates": [{"path": "system.attributes.hp.value", "value": -99}],
                    }
                }
            },
        },
        # Enemy NPC token in combat
        _v12_roll_record(
            "n1",
            1700000040000,
            actor_id="npc-goblin",
            alias="Goblin Pyro",
            d20_result=12,
            outcome="failure",
            self_type="npc",
            token_id="tok-g1",
        ),
        # monks-tokenbar XP award (per-PC xp=80, pool=160) + round marker
        {
            "_id": "xp1",
            "type": "base",
            "style": 0,
            "timestamp": 1700000050000,
            "content": "XP awarded",
            "flags": {
                "monks-tokenbar": {
                    "xp": 160,
                    "reason": "Goblin Ambush",
                    "actors": [
                        {"id": "act-v", "name": "Valeros", "xp": 80},
                        {"id": "act-s", "name": "Seoni", "xp": 80},
                    ],
                }
            },
        },
        {
            "_id": "rnd1",
            "type": "base",
            "style": 0,
            "timestamp": 1700000060000,
            "content": "",
            "flags": {"monks-combat-details": {"roundmarker": True}},
        },
        # Session 2 (> 6h later) + native PF2E Award Exp
        {
            "_id": "xp2",
            "type": "base",
            "style": 0,
            "timestamp": 1700030000000,
            "content": "Party has been awarded 120 XP for Encounter (Moderate).",
            "speaker": {"alias": "Gamemaster"},
        },
    ]

    res1 = await stats.ingest(records)
    assert res1["newly_processed"] == len(records)
    assert res1["sessions"] == 2

    # Idempotency: re-ingesting same records changes nothing
    res2 = await stats.ingest(records)
    assert res2["newly_processed"] == 0
    assert res2["total_processed"] == len(records)

    # Query Valeros by old alias "Val" + Bard's Tally
    q_val = await stats.query(player="Val", narrative=True)
    assert q_val["status"] == "ok"
    p = q_val["player"]
    assert p is not None
    assert p["display_name"] == "Valeros"
    assert set(p["aliases"]) == {"Val", "Valeros"}
    assert p["nat20"] == 1
    assert p["nat1"] == 1
    assert p["damage_rolled"] == 42
    assert p["damage_taken"] == 18  # reverted 99 excluded
    assert p["xp_earned"] == 200  # 80 (monks-tokenbar) + 120 (native Award Exp)
    assert p["dying_count"] == 1
    assert p["dying_recovery_checks"] == 1
    assert q_val["enemy_combatants_faced"] == 1
    assert q_val["narrative"] == "Valeros struck true for 42 damage!"
    # Verify WR-07 untrusted-data framing in prompt
    assert "<untrusted_chat_highlights>" in completion.calls[0][1]["content"]


async def test_campaign_stats_rebuild_from_imported_nedb_inbox(tmp_path: Path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    nedb = inbox / "messages.db_imported"
    records = [
        _v12_roll_record("r1", 1700000000000, actor_id="act-1", alias="Seoni", d20_result=20),
        {"_id": "ic1", "type": "base", "style": 2, "timestamp": 1700000005000, "content": "For the Pathfinder Society!", "speaker": {"actor": "act-1", "alias": "Seoni"}},
    ]
    nedb.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    vault = InMemoryVault()
    stats = CampaignStats(vault=vault)
    res = await stats.rebuild(
        str(inbox),
        include_imported=True,
        allowed_roots=(tmp_path,),
    )
    assert res["newly_processed"] == 2
    assert res["record_count"] == 2
    assert "mnemosyne/pf2e/stats/campaign-ledger.md" in vault.notes

    q = await stats.query()
    assert q["totals"]["nat20"] == 1
    assert q["totals"]["ic_messages"] == 1


async def test_generic_ruleset_universal_stats_and_bard_degrades_gracefully():
    vault = InMemoryVault()
    stats = CampaignStats(vault=vault, completion=FakeCompletion(fail=True))
    await stats.ingest(
        [
            {
                "_id": "g1",
                "type": "base",
                "style": 0,
                "timestamp": 1700000000000,
                "content": "19",
                "speaker": {"actor": "pc-1", "alias": "Alice"},
                "rolls": [json.dumps({"class": "Die", "faces": 20, "results": [{"result": 1, "active": True}]})],
            }
        ],
        ruleset_id="generic",
    )
    q = await stats.query(ruleset_id="generic", narrative=True)
    assert q["ruleset_id"] == "generic"
    assert q["totals"]["nat1"] == 1
    assert q["narrative"] is None
    assert "LLM offline" in (q["narrative_error"] or "")


async def test_foundry_import_populates_stats_ledger(tmp_path: Path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "messages.db").write_text(
        json.dumps(_v12_roll_record("r1", 1700000000000, actor_id="act-1", alias="Amiri", d20_result=20)) + "\n",
        encoding="utf-8",
    )
    vault = InMemoryVault()
    res = await import_nedb_chatlogs_from_inbox(
        inbox_dir=str(inbox),
        dry_run=False,
        limit=None,
        obsidian_client=vault,
        allowed_roots=(tmp_path,),
    )
    assert res["class_counts"]["roll"] == 1
    assert res["stats"]["newly_processed"] == 1
    assert "mnemosyne/pf2e/stats/campaign-ledger.md" in vault.notes


async def test_foundry_stats_routes_return_200_and_400_on_bad_ruleset():
    import app.routes.foundry as foundry_route

    vault = InMemoryVault()
    stats = CampaignStats(vault=vault)
    await stats.ingest(
        [_v12_roll_record("r1", 1700000000000, actor_id="act-1", alias="Kyra", d20_result=20)]
    )

    with patch("app.main._register_with_retry", new=AsyncMock(return_value=None)):
        from app.main import app

        orig_obs = foundry_route.obsidian
        foundry_route.obsidian = vault
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                ok_resp = await client.post(
                    "/foundry/stats",
                    json={"player": "Kyra"},
                    headers={"X-Sentinel-Key": foundry_route._SENTINEL_API_KEY},
                )
                bad_resp = await client.post(
                    "/foundry/stats",
                    json={"ruleset_id": "unknown-sys"},
                    headers={"X-Sentinel-Key": foundry_route._SENTINEL_API_KEY},
                )
        finally:
            foundry_route.obsidian = orig_obs

    assert ok_resp.status_code == 200
    assert ok_resp.json()["player"]["nat20"] == 1
    assert bad_resp.status_code == 400


async def test_sentinel_core_completion_adapter_extracts_dict_content():
    from app.foundry_stats import SentinelCoreCompletionAdapter

    mock_complete = AsyncMock(
        return_value={"content": "A stirring ballad of Valeros.", "model": "local-chat"}
    )
    with patch("app.llm._core_client.complete", new=mock_complete):
        out = await SentinelCoreCompletionAdapter().complete(
            [{"role": "user", "content": "hi"}],
            task="chat",
        )

    assert out == "A stirring ballad of Valeros."
