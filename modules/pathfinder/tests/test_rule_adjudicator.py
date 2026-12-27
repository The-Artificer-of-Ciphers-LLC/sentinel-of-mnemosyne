"""Tests for Pathfinder multi-rule adjudicator, facet retrieval, and bounded revision."""
from __future__ import annotations

import numpy as np

from app.rule_adjudicator import (
    adjudicate_ruling,
    build_pf2e_criteria,
    plan_rule_query,
    retrieve_multi_facet,
)
from app.rules import RuleChunk, RulesIndex
from sentinel_shared.judge_contract import (
    CriterionVerdict,
    DisabledJudgeAdapter,
    InMemoryJudgeAdapter,
    JudgeVerdict,
)


def _chunk(cid: str, topic: str, section: str, text: str) -> RuleChunk:
    return RuleChunk(
        id=cid,
        book="Player Core",
        page="100",
        section=section,
        text=text,
        topic=topic,
        aon_url=f"https://2e.aonprd.com/{cid}",
    )


def test_plan_rule_query_single_vs_multi_rule() -> None:
    single = plan_rule_query("How does Stealth work?")
    assert single.is_multi_rule is False

    multi = plan_rule_query(
        "Do Bless and Heroism stack with Courageous Anthem on attack rolls?"
    )
    assert multi.is_multi_rule is True
    assert "bonus_stacking" in multi.interaction_tags
    assert len(multi.facet_queries) >= 2


def test_retrieve_multi_facet_crosses_topics_and_caps_budget() -> None:
    chunks = [
        _chunk("c1", "combat", "Flanking", "Flanking makes the foe off-guard. " * 20),
        _chunk("c2", "spellcasting", "Bless", "Bless gives a +1 status bonus. " * 20),
        _chunk("c3", "combat", "Large", "Huge text " * 1000),
    ]
    mat = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.9, 0.1, 0.0],
        ],
        dtype=np.float32,
    )
    idx = RulesIndex(
        chunks=chunks,
        matrix=mat,
        norms=np.ones(len(chunks), dtype=np.float32),
        topic_index={"combat": [0, 2], "spellcasting": [1]},
        embedding_model="nomic-embed-text-v1.5",
    )
    packed = retrieve_multi_facet(
        idx,
        np.array([1.0, 0.0, 0.0], dtype=np.float32),
        [np.array([0.0, 1.0, 0.0], dtype=np.float32)],
        ["combat", "spellcasting"],
        max_doc_tokens=500,
    )
    ids = [c.id for c, _ in packed]
    assert "c1" in ids and "c2" in ids


def test_build_pf2e_criteria_includes_dynamic_traits() -> None:
    plan = plan_rule_query("Can I use two Flourish actions in the same turn?")
    passages = [
        (_chunk("c1", "combat", "Flourish", "An action with the flourish trait can be used once per turn."), 0.9),
    ]
    criteria = build_pf2e_criteria(plan, passages)
    ids = [c.id for c in criteria]
    assert "grounded_in_passages" in ids
    assert "trait_flourish" in ids
    assert len(criteria) <= 5
    assert all(c.polarity == "violation_is_yes" for c in criteria)


def test_build_pf2e_criteria_all_criteria_use_violation_is_yes_polarity() -> None:
    plan = plan_rule_query(
        "Do Bless and Heroism stack unless a specific override applies while using Flourish and Press?"
    )
    passages = [
        (
            _chunk(
                "c1",
                "combat",
                "Traits",
                "Flourish, Press, Open, Concentrate, and Incapacitation trait rules.",
            ),
            0.9,
        ),
    ]
    criteria = build_pf2e_criteria(plan, passages)
    assert criteria
    assert all(c.polarity == "violation_is_yes" for c in criteria)


async def test_adjudicate_ruling_skips_single_rule_and_revises_failing_multi_rule() -> None:
    single_plan = plan_rule_query("How does Stealth work?")
    judge = InMemoryJudgeAdapter(default_passed=True)
    passages = [(_chunk("c1", "conditions", "Prone", "You are off-guard."), 0.9)]

    async def compose(**_kwargs):
        return {
            "question": "What does Prone do?",
            "answer": "Prone makes you off-guard.",
            "why": "Player Core states you are off-guard.",
            "source": "Player Core",
            "citations": [],
            "marker": "source",
            "topic": "conditions",
        }

    async def fallback(**_kwargs):
        return {}

    r_single, cache_single = await adjudicate_ruling(
        query="What does Prone do?",
        topic="conditions",
        plan=single_plan,
        passages=passages,
        compose_from_passages=compose,
        compose_fallback=fallback,
        judge=judge,
        verification_mode="auto",
    )
    assert cache_single is True
    assert "verification" not in r_single
    assert len(judge.requests) == 0

    # Multi-rule failing once -> revises once -> revised_verified
    multi_plan = plan_rule_query("Do Bless and Heroism stack on attack rolls?")
    criteria = build_pf2e_criteria(multi_plan, passages)
    fail_verdict = JudgeVerdict(
        status="ok",
        passed=False,
        results=tuple(
            CriterionVerdict(
                id=c.id,
                label=c.label,
                polarity=c.polarity,
                severity=c.severity,
                passed=(c.id != "bonus_type_stacking"),
                p_pass=0.1 if c.id == "bonus_type_stacking" else 0.95,
            )
            for c in criteria
        ),
    )
    pass_verdict = JudgeVerdict(
        status="ok",
        passed=True,
        results=tuple(
            CriterionVerdict(
                id=c.id,
                label=c.label,
                polarity=c.polarity,
                severity=c.severity,
                passed=True,
                p_pass=0.95,
            )
            for c in criteria
        ),
    )
    revising_judge = InMemoryJudgeAdapter(verdicts=[fail_verdict, pass_verdict])

    async def revise(**_kwargs):
        return {
            "question": "Do Bless and Heroism stack on attack rolls?",
            "answer": "No, only the highest status bonus applies.",
            "why": "Status bonuses do not stack.",
            "source": "Player Core",
            "citations": [],
            "marker": "source",
            "topic": "spellcasting",
        }

    r_multi, cache_multi = await adjudicate_ruling(
        query="Do Bless and Heroism stack on attack rolls?",
        topic="spellcasting",
        plan=multi_plan,
        passages=passages,
        compose_from_passages=compose,
        compose_fallback=fallback,
        revise_from_passages=revise,
        judge=revising_judge,
        verification_mode="auto",
    )
    assert cache_multi is True
    assert r_multi["answer"] == "No, only the highest status bonus applies."
    assert r_multi["verification"]["status"] == "revised_verified"
    assert r_multi["verification"]["revised"] is True

    # Unavailable judge degrades cleanly without breaking ruling
    r_unavail, cache_unavail = await adjudicate_ruling(
        query="Do Bless and Heroism stack on attack rolls?",
        topic="spellcasting",
        plan=multi_plan,
        passages=passages,
        compose_from_passages=compose,
        compose_fallback=fallback,
        revise_from_passages=revise,
        judge=DisabledJudgeAdapter(),
        verification_mode="auto",
    )
    assert cache_unavail is True
    assert "verification" not in r_unavail
