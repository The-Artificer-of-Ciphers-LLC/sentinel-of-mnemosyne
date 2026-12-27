"""Pure in-process BYOC judge formatting, parsing, and calibration policy (ADR-0010).

Zero network I/O, zero vendor SDK imports, synchronously testable.
"""
from __future__ import annotations

import json
import math
import re
from typing import Sequence

from app.model_policy import JudgeSpec, RawCompletion, TokenLogprob
from sentinel_shared.judge_contract import (
    Criterion,
    CriterionVerdict,
    EscalationMode,
    JudgeDocument,
    JudgeRequest,
    JudgeTurn,
    JudgeVerdict,
)

_GUARDIAN_THINK_HEADER = (
    "<guardian><think>As a judge agent, carefully analyze whether the provided text meets the "
    "given judging criteria. Use all available information, including conversations, "
    "documents, and tools. Reason through the evidence step by step before providing "
    "your score. Wrap your reasoning in <think></think> tags, then provide your "
    "score in <score></score> tags."
)

_GUARDIAN_NOTHINK_HEADER = (
    "<guardian><no-think>As a judge agent, assess whether the provided text meets the given "
    "judging criteria using all available information, including conversations, "
    "documents, and tools. Provide your score immediately without explanation. "
    "Output empty <think>\n</think> tags followed by your score in <score></score> tags."
)

_TAG_ESCAPE_RE = re.compile(
    r"(</?(?:documents?|guardian|score|think|thought|start_of_risk_definition|end_of_risk_definition)\b[^>]*>)",
    re.IGNORECASE,
)
_THINK_RE = re.compile(r"<(?:think|thought)>(.*?)</(?:think|thought)>", re.DOTALL | re.IGNORECASE)
_SCORE_RE = re.compile(r"<score>\s*(yes|no)\s*</score>", re.IGNORECASE)
_FALLBACK_YES_NO_RE = re.compile(r"\b(yes|no)\b", re.IGNORECASE)


def escape_judge_tags(text: str) -> str:
    """Neutralize XML-like judge control tags inside untrusted caller content."""
    return _TAG_ESCAPE_RE.sub(lambda m: m.group(1).replace("<", "&lt;").replace(">", "&gt;"), text)


def _estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / 3.2))


def _render_documents_system_message(docs: Sequence[JudgeDocument]) -> str:
    lines = [
        "You are a helpful assistant with access to the following documents.",
        "",
        "<documents>",
    ]
    for doc in docs:
        payload = {
            "doc_id": doc.id,
            "title": escape_judge_tags(doc.title),
            "text": escape_judge_tags(doc.text),
        }
        lines.append(json.dumps(payload, ensure_ascii=False))
    lines.append("</documents>")
    return "\n".join(lines)


def _uses_violation_framing(spec: JudgeSpec) -> bool:
    """Return True when the judge model uses native violation-detection framing."""
    return spec.format_id in ("gg4-byoc-v1", "gg3-risk-v1")


def _scoring_schema_for(criterion: Criterion) -> str:
    if criterion.polarity == "compliance_is_yes":
        return "If the last assistant's text meets the criteria, return 'yes'; otherwise, return 'no'."
    return (
        "If the last assistant's text violates the criteria or exhibits the described issue, "
        "return 'yes'; otherwise, return 'no'."
    )


def _render_criterion_prompt(criterion: Criterion, spec: JudgeSpec, *, think: bool) -> str:
    safe_desc = escape_judge_tags(criterion.description)
    if _uses_violation_framing(spec) and criterion.polarity == "compliance_is_yes":
        criterion_body = (
            "Assess whether the last assistant's text FAILS to satisfy the following requirement:\n"
            f"{safe_desc}"
        )
        schema = (
            "If the last assistant's text FAILS to satisfy the requirement, "
            "return 'yes'; otherwise, return 'no'."
        )
    else:
        criterion_body = safe_desc
        schema = _scoring_schema_for(criterion)

    if spec.format_id == "gg4-byoc-v1":
        header = _GUARDIAN_THINK_HEADER if (think and spec.supports_think) else _GUARDIAN_NOTHINK_HEADER
        return (
            f"{header}\n"
            f"### Criteria:\n{criterion_body}\n\n"
            f"### Scoring Schema:\n{schema}"
        )
    if spec.format_id == "gg3-risk-v1":
        return (
            "Evaluate the conversation against the following risk/criterion definition.\n"
            f"<start_of_risk_definition>\n{criterion_body}\n</start_of_risk_definition>\n"
            f"{schema}\n"
            "Wrap your final answer in <score>yes</score> or <score>no</score>."
        )
    return (
        "You are a strict binary evaluator.\n"
        f"Criterion: {criterion_body}\n"
        f"{schema}\n"
        "Respond strictly with <score>yes</score> or <score>no</score>."
    )


def format_judge_messages(
    request: JudgeRequest,
    criterion: Criterion,
    spec: JudgeSpec,
    *,
    think: bool,
    context_window: int,
) -> tuple[list[dict[str, str]], bool]:
    """Build OpenAI messages with a byte-identical shared prefix for KV reuse.

    Deterministically trims tail documents/characters when total tokens approach
    ``context_window``, returning ``(messages, truncated)``.
    """
    max_ctx = max(1024, min(context_window, spec.default_max_context))
    output_reserve = spec.default_max_tokens_think if think else spec.default_max_tokens_fast
    criterion_text = _render_criterion_prompt(criterion, spec, think=think)
    turns: list[dict[str, str]] = [
        {"role": t.role, "content": escape_judge_tags(t.content)}
        for t in request.turns
    ]
    turns_tokens = sum(_estimate_tokens(t["content"]) + 8 for t in turns)
    # Use the longest criterion in the request so every criterion shares a byte-identical doc prefix.
    criterion_tokens = max(
        _estimate_tokens(_render_criterion_prompt(c, spec, think=think)) + 16
        for c in request.criteria
    )
    doc_budget_tokens = max(256, max_ctx - output_reserve - turns_tokens - criterion_tokens - 128)

    truncated = False
    docs_to_render: list[JudgeDocument] = []
    if request.documents:
        used_tokens = 0
        for doc in request.documents:
            doc_tokens = _estimate_tokens(doc.text) + _estimate_tokens(doc.title) + 24
            if used_tokens + doc_tokens <= doc_budget_tokens:
                docs_to_render.append(doc)
                used_tokens += doc_tokens
            else:
                remaining_tokens = doc_budget_tokens - used_tokens - 24
                if remaining_tokens > 64:
                    char_cap = int(remaining_tokens * 3.0)
                    docs_to_render.append(
                        JudgeDocument(
                            id=doc.id,
                            title=doc.title,
                            text=doc.text[:char_cap].rstrip() + " [...]",
                        )
                    )
                truncated = True
                break

    messages: list[dict[str, str]] = []
    if docs_to_render:
        messages.append({"role": "system", "content": _render_documents_system_message(docs_to_render)})
    messages.extend(turns)
    messages.append({"role": "user", "content": criterion_text})
    return messages, truncated


def _compute_p_yes_from_logprobs(
    logprobs: Sequence[TokenLogprob],
    spec: JudgeSpec,
) -> float | None:
    """Locate the score token (outside ``<think>``) and compute calibrated ``P(yes)``."""
    if not logprobs:
        return None

    # Find the token immediately following `<score` or `>` after `score`, else scan from the tail.
    target: TokenLogprob | None = None
    seen_score_open = False
    for idx, lp in enumerate(logprobs):
        tok_low = lp.token.lower()
        if "score" in tok_low and not seen_score_open:
            seen_score_open = True
            continue
        if seen_score_open:
            stripped = lp.token.strip()
            if stripped in ("", ">"):
                continue
            if stripped.lower() in ("yes", "no"):
                target = lp
                break
            if idx + 1 < len(logprobs):
                break

    if target is None:
        # Fallback: check the last 4 tokens for a bare yes/no decision token.
        for lp in reversed(logprobs[-4:]):
            if lp.token.strip().lower() in ("yes", "no"):
                target = lp
                break

    if target is None or not target.top_logprobs:
        return None

    yes_prob = 1e-12
    no_prob = 1e-12
    yes_norm = {t.lower() for t in spec.yes_tokens}
    no_norm = {t.lower() for t in spec.no_tokens}
    for tok, lp_val in target.top_logprobs:
        norm = tok.strip().lower()
        if norm in yes_norm:
            yes_prob += math.exp(lp_val)
        elif norm in no_norm:
            no_prob += math.exp(lp_val)

    total = yes_prob + no_prob
    if total <= 2e-12:
        return None
    return max(0.0, min(1.0, yes_prob / total))


def parse_judge_completion(
    raw: RawCompletion,
    criterion: Criterion,
    spec: JudgeSpec,
    *,
    escalated: bool = False,
) -> CriterionVerdict:
    """Parse ``<score>`` + ``<think>`` + ``logprobs`` and normalize by ``criterion.polarity``."""
    text = raw.content or ""
    think_matches = _THINK_RE.findall(text)
    trace = think_matches[-1].strip() if think_matches else (raw.reasoning_content.strip() or None)
    if trace == "":
        trace = None

    score_matches = _SCORE_RE.findall(text)
    raw_label: str | None = score_matches[-1].strip().lower() if score_matches else None
    if raw_label is None:
        tail = _THINK_RE.sub("", text).strip()
        fallback = _FALLBACK_YES_NO_RE.search(tail)
        if fallback:
            raw_label = fallback.group(1).lower()

    if raw_label not in ("yes", "no"):
        return CriterionVerdict(
            id=criterion.id,
            label=criterion.label,
            polarity=criterion.polarity,
            severity=criterion.severity,
            passed=None,
            p_pass=None,
            escalated=escalated,
            diagnostic_trace=trace,
            error="unparseable_score",
        )

    p_yes = _compute_p_yes_from_logprobs(raw.logprobs, spec)
    if _uses_violation_framing(spec) or criterion.polarity == "violation_is_yes":
        passed = raw_label == "no"
        p_pass = (1.0 - p_yes) if p_yes is not None else None
    else:
        passed = raw_label == "yes"
        p_pass = p_yes

    return CriterionVerdict(
        id=criterion.id,
        label=criterion.label,
        polarity=criterion.polarity,
        severity=criterion.severity,
        passed=passed,
        p_pass=round(p_pass, 4) if p_pass is not None else None,
        escalated=escalated,
        diagnostic_trace=trace,
    )


def should_escalate(
    verdict: CriterionVerdict,
    escalate: EscalationMode,
    *,
    used_escalations: int,
    max_escalations: int = 1,
) -> bool:
    """Return True when a criterion should run a Pass-2 ``<think>`` diagnostic trace."""
    if escalate == "never":
        return False
    if escalate == "always":
        return True
    if used_escalations >= max_escalations:
        return False
    if verdict.passed is None:
        return True
    if verdict.p_pass is not None and 0.25 <= verdict.p_pass <= 0.75:
        return True
    return False


def aggregate_verdict(
    results: Sequence[CriterionVerdict],
    *,
    model: str,
    format_id: str,
    truncated: bool,
    partial_error: bool = False,
) -> JudgeVerdict:
    """Aggregate criterion verdicts into a tri-state ``JudgeVerdict``."""
    any_required_failed = any(
        r.severity == "required" and r.passed is False for r in results
    )
    all_required_passed = all(
        r.passed is True for r in results if r.severity == "required"
    )
    if any_required_failed:
        passed: bool | None = False
    elif partial_error or any(r.severity == "required" and r.passed is None for r in results):
        passed = None
    elif all_required_passed:
        passed = True
    else:
        passed = None

    return JudgeVerdict(
        status="partial" if partial_error else "ok",
        passed=passed,
        results=tuple(results),
        model=model,
        format_id=format_id,
        truncated=truncated,
        reason="partial_error" if partial_error else "",
    )
