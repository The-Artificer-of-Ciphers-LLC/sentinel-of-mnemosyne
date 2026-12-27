"""Unit tests for JudgeRuntime discovery, KV-prefix batching, escalation, and degradation."""
from __future__ import annotations

import math

from app.errors import BackendUnreachableError, ModelNotServedError
from app.judge_runtime import JudgeRuntime
from app.model_policy import RawCompletion, TokenLogprob, WireCatalog, WireMetadata, WireModel
from sentinel_shared.judge_contract import Criterion, JudgeDocument, JudgeRequest, JudgeTurn


class FakeJudgeWire:
    def __init__(self, models: list[str], *, fail_list: bool = False) -> None:
        self.models = models
        self.fail_list = fail_list
        self.fail_404_once = False
        self.list_calls = 0
        self.raw_calls: list[dict] = []
        self.metadata: dict[str, WireMetadata] = {}

    async def list_models(self) -> WireCatalog:
        self.list_calls += 1
        if self.fail_list:
            raise BackendUnreachableError("judge down")
        return WireCatalog(
            base_url="http://judge.test:8000/v1",
            origin="configured",
            models=tuple(WireModel(id=m) for m in self.models),
            metadata=self.metadata,
        )

    async def chat_complete(self, **_kwargs) -> str:
        return ""

    async def chat_complete_raw(
        self,
        *,
        model_id: str,
        messages,
        stop=(),
        temperature=None,
        max_tokens=None,
        response_format=None,
        logprobs=False,
        top_logprobs=None,
        timeout=120.0,
    ) -> RawCompletion:
        if self.fail_404_once:
            self.fail_404_once = False
            raise ModelNotServedError("404 swapped")
        self.raw_calls.append({"model_id": model_id, "messages": list(messages), "max_tokens": max_tokens})
        user_last = messages[-1]["content"]
        is_guardian = "<guardian>" in user_last
        score_tok = "no" if is_guardian else "yes"
        other_tok = "yes" if is_guardian else "no"
        if "<guardian><think>" in user_last:
            return RawCompletion(content=f"<think>Checked rule carefully.</think>\n<score> {score_tok} </score>")
        if "Borderline" in user_last:
            return RawCompletion(
                content=f"<think>\n</think>\n<score> {score_tok} </score>",
                logprobs=(
                    TokenLogprob(
                        token=f" {score_tok}",
                        logprob=math.log(0.55),
                        top_logprobs=((f" {score_tok}", math.log(0.55)), (f" {other_tok}", math.log(0.45))),
                    ),
                ),
            )
        return RawCompletion(
            content=f"<think>\n</think>\n<score> {score_tok} </score>",
            logprobs=(
                TokenLogprob(
                    token=f" {score_tok}",
                    logprob=-0.01,
                    top_logprobs=((f" {score_tok}", -0.01), (f" {other_tok}", -8.0)),
                ),
            ),
        )

    async def create_embeddings(self, **_kwargs):
        return []

    async def probe_structured_capable(self, model_id: str) -> bool:
        return False


def _req() -> JudgeRequest:
    return JudgeRequest(
        documents=(JudgeDocument(id="d1", title="Rule", text="Flanking requires opposite sides."),),
        turns=(
            JudgeTurn(role="user", content="Can I flank?"),
            JudgeTurn(role="assistant", content="Yes."),
        ),
        criteria=(
            Criterion(
                id="c1",
                label="Clear",
                description="Clear grounding",
                polarity="compliance_is_yes",
            ),
            Criterion(
                id="c2",
                label="Borderline",
                description="Borderline check",
                polarity="compliance_is_yes",
            ),
        ),
        escalate="auto",
    )


async def test_judge_runtime_evaluates_and_escalates_borderline_criterion() -> None:
    wire = FakeJudgeWire(["granite-guardian-4.1-8b"])
    wire.metadata["granite-guardian-4.1-8b"] = WireMetadata(
        loaded=True,
        loaded_context_length=8192,
        concurrency_slots=1,
    )
    runtime = JudgeRuntime(wire, dedicated=True, max_auto_escalations=1)

    verdict = await runtime.evaluate(_req())
    assert verdict.status == "ok"
    assert verdict.passed is True
    assert verdict.model == "granite-guardian-4.1-8b"
    assert verdict.format_id == "gg4-byoc-v1"
    # 2 Pass-1 fast calls + 1 Pass-2 <think> escalation on c2
    assert len(wire.raw_calls) == 3
    assert verdict.results[0].escalated is False
    assert verdict.results[1].escalated is True
    assert verdict.results[1].diagnostic_trace == "Checked rule carefully."
    # Pass-1 calibrated p_pass stays authoritative even after Pass-2 escalation
    assert verdict.results[1].p_pass == 0.55


async def test_judge_runtime_negative_cache_and_shared_wire_filtering() -> None:
    now = 100.0
    wire = FakeJudgeWire(["qwen3-14b"], fail_list=True)
    runtime = JudgeRuntime(wire, dedicated=True, negative_ttl=15.0, clock=lambda: now)

    v1 = await runtime.evaluate(_req())
    assert v1.status == "unavailable"
    assert v1.passed is None
    assert v1.reason == "unreachable"
    assert wire.list_calls == 1

    # Negative cache prevents re-probing within 15s
    now += 5.0
    v2 = await runtime.evaluate(_req())
    assert v2.status == "unavailable"
    assert wire.list_calls == 1

    # Shared wire (dedicated=False) ignores chat-only models
    now += 20.0
    wire.fail_list = False
    shared_rt = JudgeRuntime(wire, dedicated=False)
    v3 = await shared_rt.evaluate(_req())
    assert v3.status == "unavailable"
    assert v3.reason == "no_judge_model"


async def test_judge_runtime_generic_binary_compliance_is_yes() -> None:
    wire = FakeJudgeWire(["qwen3-14b"])
    runtime = JudgeRuntime(wire, dedicated=True)
    verdict = await runtime.evaluate(_req())
    assert verdict.status == "ok"
    assert verdict.passed is True
    assert verdict.format_id == "instruct-v1"
    assert all(r.passed is True for r in verdict.results)
