"""Deep Pathfinder Rule Adjudicator module (ADR-0010).

Owns pure multi-rule complexity planning, cross-topic facet retrieval & packing
(within 4,500 doc tokens), deterministic PF2e criteria decomposition (including
dynamic trait criteria derived from retrieved AoN passages), and bounded 1-pass
auto-revision over the shared ``JudgePort`` seam.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from app.rules import (
    RETRIEVAL_SIMILARITY_THRESHOLD,
    RuleChunk,
    RulesIndex,
    _TOPIC_KEYWORD_PATTERN,
    cosine_similarity,
    retrieve,
)
from sentinel_shared.judge_contract import (
    Criterion,
    JudgeDocument,
    JudgePort,
    JudgeRequest,
    JudgeTurn,
    JudgeVerdict,
)

logger = logging.getLogger(__name__)

_INTERACTION_LEXICON: dict[str, re.Pattern[str]] = {
    "bonus_stacking": re.compile(
        r"\b(stack|stacking|status bonus|circumstance bonus|item bonus|untyped|penalty|penalties)\b",
        re.IGNORECASE,
    ),
    "action_traits": re.compile(
        r"\b(flourish|press|open|concentrate|manipulate|attack trait|incapacitation|fortune|misfortune)\b",
        re.IGNORECASE,
    ),
    "positioning_conditions": re.compile(
        r"\b(flank|flanking|reach|prone|grabbed|restrained|concealed|hidden|undetected|off-guard|flat-footed)\b",
        re.IGNORECASE,
    ),
    "specific_override": re.compile(
        r"\b(override|instead|exception|specific|unless|except)\b",
        re.IGNORECASE,
    ),
}

_RELATIONAL_RE = re.compile(
    r"\b(while|same turn|both|after|before|together|stack|combine|interact|and)\b",
    re.IGNORECASE,
)

_DYNAMIC_TRAIT_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "Flourish",
        re.compile(r"\bflourish\b", re.IGNORECASE),
        "You can use only 1 action with the flourish trait per turn.",
    ),
    (
        "Press",
        re.compile(r"\bpress\b", re.IGNORECASE),
        "Actions with the press trait can be used only if you are currently affected by a multiple attack penalty.",
    ),
    (
        "Open",
        re.compile(r"\bopen\b", re.IGNORECASE),
        "Actions with the open trait can be used only if you haven't used an action with the attack or open trait yet this turn.",
    ),
    (
        "Concentrate",
        re.compile(r"\bconcentrate\b", re.IGNORECASE),
        "Concentrate actions trigger reactions like Reactive Strike only when a specific rule says so, and cannot be used while fascinated unless allowed.",
    ),
    (
        "Incapacitation",
        re.compile(r"\bincapacitation\b", re.IGNORECASE),
        "A creature whose level is higher than the effect's level (or twice the spell rank) treats its degree of success as one step better.",
    ),
)

_MAX_DOC_TOKENS = 4500
_MAX_CHUNK_CHARS = 1800
_MAX_CRITERIA = 5


@dataclass(frozen=True)
class RuleComplexityPlan:
    """Zero-LLM classification of single-rule vs multi-rule PF2e questions."""

    is_multi_rule: bool
    primary_topic: str | None
    matched_topics: tuple[str, ...]
    facet_queries: tuple[str, ...]
    interaction_tags: tuple[str, ...]


def plan_rule_query(query: str) -> RuleComplexityPlan:
    """Detect whether ``query`` involves multiple interacting PF2e rules."""
    if not isinstance(query, str) or not query.strip():
        return RuleComplexityPlan(
            is_multi_rule=False,
            primary_topic=None,
            matched_topics=(),
            facet_queries=(),
            interaction_tags=(),
        )

    matched_topics: list[str] = []
    for slug, pattern in _TOPIC_KEYWORD_PATTERN.items():
        if pattern.search(query):
            matched_topics.append(slug)

    interaction_tags: list[str] = []
    for tag, pattern in _INTERACTION_LEXICON.items():
        if pattern.search(query):
            interaction_tags.append(tag)

    has_relational = bool(_RELATIONAL_RE.search(query))
    is_multi = (
        len(matched_topics) >= 2
        or len(interaction_tags) >= 2
        or (bool(interaction_tags) and has_relational)
    )

    facets: list[str] = []
    if is_multi:
        parts = re.split(r"\b(?:and|while|with|plus|vs\.?|versus|then)\b|[,;?]", query, flags=re.IGNORECASE)
        for p in parts:
            cleaned = " ".join(p.strip().split())
            if len(cleaned) >= 4 and cleaned not in facets:
                facets.append(cleaned)
        if "bonus_stacking" in interaction_tags:
            facets.append("bonuses and penalties stacking status circumstance item")
        facets = facets[:4]

    return RuleComplexityPlan(
        is_multi_rule=is_multi,
        primary_topic=matched_topics[0] if matched_topics else None,
        matched_topics=tuple(matched_topics),
        facet_queries=tuple(facets),
        interaction_tags=tuple(interaction_tags),
    )


def _estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / 3.5))


def retrieve_multi_facet(
    index: RulesIndex,
    primary_vec: np.ndarray,
    facet_vecs: Sequence[np.ndarray],
    matched_topics: Sequence[str],
    *,
    max_doc_tokens: int = _MAX_DOC_TOKENS,
    max_chunks: int = 7,
) -> list[tuple[RuleChunk, float]]:
    """Gather deduplicated cross-topic chunks bounded to ``max_doc_tokens``."""
    if index.matrix.shape[0] == 0 or not index.chunks:
        return []

    by_id: dict[str, tuple[RuleChunk, float]] = {}

    # 1. Primary query across each matched topic (or full corpus if none)
    topics_to_scan = list(matched_topics) if matched_topics else [None]
    for t in topics_to_scan:
        for chunk, sim in retrieve(index, primary_vec, t, k=3, threshold=RETRIEVAL_SIMILARITY_THRESHOLD):
            prev = by_id.get(chunk.id)
            if prev is None or sim > prev[1]:
                by_id[chunk.id] = (chunk, sim)

    # 2. Secondary facet vectors across full corpus at slightly relaxed threshold
    for fvec in facet_vecs:
        sims = cosine_similarity(index.matrix, fvec)
        ranked = sorted(
            ((index.chunks[i], float(sims[i])) for i in range(len(index.chunks)) if float(sims[i]) >= 0.58),
            key=lambda p: p[1],
            reverse=True,
        )
        for chunk, sim in ranked[:2]:
            prev = by_id.get(chunk.id)
            if prev is None or sim > prev[1]:
                by_id[chunk.id] = (chunk, sim)

    # 3. Full-corpus fallback if topic-restricted search found nothing
    if not by_id:
        for chunk, sim in retrieve(index, primary_vec, None, k=3, threshold=RETRIEVAL_SIMILARITY_THRESHOLD):
            by_id[chunk.id] = (chunk, sim)

    ordered = sorted(by_id.values(), key=lambda pair: pair[1], reverse=True)[:max_chunks]

    packed: list[tuple[RuleChunk, float]] = []
    used_tokens = 0
    for chunk, sim in ordered:
        text = chunk.text[:_MAX_CHUNK_CHARS]
        if len(chunk.text) > _MAX_CHUNK_CHARS:
            chunk = chunk.model_copy(update={"text": text + " [...]"})
        tokens = _estimate_tokens(chunk.text) + 24
        if packed and used_tokens + tokens > max_doc_tokens:
            break
        packed.append((chunk, sim))
        used_tokens += tokens

    return packed


def build_pf2e_criteria(
    plan: RuleComplexityPlan,
    passages: Sequence[tuple[RuleChunk, float]],
) -> tuple[Criterion, ...]:
    """Synthesize 3–5 atomic binary criteria from query plan and retrieved AoN passages."""
    criteria: list[Criterion] = [
        Criterion(
            id="grounded_in_passages",
            label="Grounded in cited rules",
            description=(
                "Does the assistant's ruling invent mechanics or contradict any rule, "
                "number, or exception in the provided PF2e Remaster passages?"
            ),
            polarity="violation_is_yes",
            severity="required",
        ),
        Criterion(
            id="addresses_all_rules",
            label="Addresses full interaction",
            description=(
                "Does the assistant's ruling directly address every rule, condition, "
                "or effect combined in the user's question?"
            ),
            polarity="compliance_is_yes",
            severity="required",
        ),
    ]

    if "bonus_stacking" in plan.interaction_tags:
        criteria.append(
            Criterion(
                id="bonus_type_stacking",
                label="Bonus & penalty stacking",
                description=(
                    "Does the assistant's ruling violate PF2e bonus/penalty stacking "
                    "(same-type bonuses or penalties do not stack; only the highest/worst applies)?"
                ),
                polarity="violation_is_yes",
                severity="required",
            )
        )

    if "specific_override" in plan.interaction_tags:
        criteria.append(
            Criterion(
                id="specific_beats_general",
                label="Specific beats general",
                description=(
                    "When a specific rule or exception in the passages overrides a general rule, "
                    "does the assistant's ruling apply the specific exception?"
                ),
                polarity="compliance_is_yes",
                severity="required",
            )
        )

    combined_text = "\n".join(getattr(chunk, "text", "") or "" for chunk, _ in passages)
    for trait_name, trait_re, trait_rule in _DYNAMIC_TRAIT_RULES:
        if len(criteria) >= _MAX_CRITERIA:
            break
        if trait_re.search(combined_text) or trait_re.search(" ".join(plan.facet_queries)):
            criteria.append(
                Criterion(
                    id=f"trait_{trait_name.lower()}",
                    label=f"Trait: {trait_name}",
                    description=(
                        f"Given the {trait_name} trait rule ({trait_rule}), does the assistant's "
                        f"ruling correctly enforce its restrictions?"
                    ),
                    polarity="compliance_is_yes",
                    severity="required",
                )
            )

    if len(criteria) < 3:
        criteria.append(
            Criterion(
                id="prerequisites_triggers",
                label="Prerequisites & triggers",
                description=(
                    "Does the assistant's ruling overlook a required prerequisite, trigger, "
                    "frequency, or action cost stated in the provided passages?"
                ),
                polarity="violation_is_yes",
                severity="advisory",
            )
        )

    return tuple(criteria[:_MAX_CRITERIA])


def _format_verification(
    verdict: JudgeVerdict,
    *,
    revised: bool,
) -> dict[str, Any]:
    total = len(verdict.results)
    passed_count = sum(1 for r in verdict.results if r.passed is True)
    failed_req = verdict.failed_required
    if failed_req:
        status = "needs_review"
        failed_labels = ", ".join(r.label for r in failed_req)
        summary = f"{passed_count}/{total} checks passed — review: {failed_labels}"
    elif revised:
        status = "revised_verified"
        summary = f"{passed_count}/{total} checks passed (revised once)"
    else:
        status = "verified"
        summary = f"{passed_count}/{total} checks passed"

    return {
        "status": status,
        "passed": passed_count,
        "total": total,
        "revised": revised,
        "summary": summary,
        "checks": [
            {
                "id": r.id,
                "label": r.label,
                "passed": r.passed,
                "confidence": r.p_pass,
                "escalated": r.escalated,
                "severity": r.severity,
            }
            for r in verdict.results
        ],
    }


async def adjudicate_ruling(
    *,
    query: str,
    topic: str,
    plan: RuleComplexityPlan,
    passages: list[tuple[RuleChunk, float]],
    compose_from_passages: Callable[..., Awaitable[dict]],
    compose_fallback: Callable[..., Awaitable[dict]],
    revise_from_passages: Callable[..., Awaitable[dict]] | None = None,
    judge: JudgePort | None = None,
    verification_mode: Literal["auto", "always", "off"] = "auto",
) -> tuple[dict, bool]:
    """Compose a ruling and run the BYOC Decision Matrix when applicable.

    Returns ``(result_dict, should_cache)``.
    """
    if not passages:
        result = await compose_fallback(query=query, topic=topic)
        return result, True

    result = await compose_from_passages(query=query, passages=passages, topic=topic)

    should_verify = (
        verification_mode != "off"
        and judge is not None
        and result.get("marker") == "source"
        and (verification_mode == "always" or plan.is_multi_rule)
    )
    if not should_verify:
        return result, True

    docs = tuple(
        JudgeDocument(
            id=getattr(chunk, "id", f"p-{i}"),
            title=f"{getattr(chunk, 'book', '')} — {getattr(chunk, 'section', '')}".strip(" —"),
            text=getattr(chunk, "text", "") or "",
        )
        for i, (chunk, _sim) in enumerate(passages, start=1)
    )
    criteria = build_pf2e_criteria(plan, passages)

    def _make_req(ruling: dict) -> JudgeRequest:
        answer = ruling.get("answer", "")
        why = ruling.get("why", "")
        return JudgeRequest(
            documents=docs,
            turns=(
                JudgeTurn(role="user", content=query),
                JudgeTurn(role="assistant", content=f"{answer}\n\n{why}".strip()),
            ),
            criteria=criteria,
            escalate="auto",
            priority="interactive",
        )

    assert judge is not None
    try:
        verdict = await judge.evaluate(_make_req(result))
    except Exception as exc:
        logger.warning("rule_adjudicator: judge failed (%s); preserving draft ruling", exc)
        return result, True

    if verdict.status == "unavailable" or not verdict.results:
        return result, True

    revised = False
    if verdict.failed_required and revise_from_passages is not None:
        try:
            revised_draft = await revise_from_passages(
                query=query,
                passages=passages,
                topic=topic,
                draft=result,
                failed_criteria=verdict.failed_required,
            )
            verdict2 = await judge.evaluate(_make_req(revised_draft))
            if verdict2.status != "unavailable" and len(verdict2.failed_required) < len(verdict.failed_required):
                result = revised_draft
                verdict = verdict2
                revised = True
        except Exception as exc:
            logger.warning("rule_adjudicator: revision failed (%s); keeping initial draft", exc)

    verification = _format_verification(verdict, revised=revised)
    result["verification"] = verification
    should_cache = verification["status"] != "needs_review"
    return result, should_cache
