"""Unit tests for shared BYOC judge contract and SentinelCoreClient.judge."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from sentinel_client import RemoteJudgeAdapter, SentinelCoreClient
from sentinel_shared.judge_contract import (
    Criterion,
    CriterionVerdict,
    DisabledJudgeAdapter,
    InMemoryJudgeAdapter,
    JudgeDocument,
    JudgeRequest,
    JudgeTurn,
    JudgeVerdict,
)


def _sample_request() -> JudgeRequest:
    return JudgeRequest(
        documents=(JudgeDocument(id="d1", title="Flanking", text="Opposite sides."),),
        turns=(
            JudgeTurn(role="user", content="Can I flank with reach?"),
            JudgeTurn(role="assistant", content="Yes."),
        ),
        criteria=(
            Criterion(
                id="grounded",
                label="Grounded",
                description="Supported by docs?",
                polarity="compliance_is_yes",
                severity="required",
            ),
            Criterion(
                id="style",
                label="Concise",
                description="Under 3 sentences?",
                polarity="compliance_is_yes",
                severity="advisory",
            ),
        ),
    )


def test_judge_request_and_verdict_round_trip() -> None:
    req = _sample_request()
    restored_req = JudgeRequest.from_dict(req.to_dict())
    assert restored_req == req

    verdict = JudgeVerdict(
        status="ok",
        passed=False,
        results=(
            CriterionVerdict(
                id="grounded",
                label="Grounded",
                polarity="compliance_is_yes",
                severity="required",
                passed=False,
                p_pass=0.12,
                escalated=True,
                diagnostic_trace="Missing rule.",
            ),
            CriterionVerdict(
                id="style",
                label="Concise",
                polarity="compliance_is_yes",
                severity="advisory",
                passed=True,
                p_pass=0.98,
            ),
        ),
        model="granite-guardian-4.1-8b",
        format_id="gg4-byoc-v1",
    )
    restored_verdict = JudgeVerdict.from_dict(verdict.to_dict())
    assert restored_verdict == verdict
    assert [v.id for v in restored_verdict.failed_required] == ["grounded"]
    assert restored_verdict.failed_advisory == ()


async def test_disabled_and_in_memory_judge_adapters() -> None:
    req = _sample_request()
    disabled = DisabledJudgeAdapter()
    d_verdict = await disabled.evaluate(req)
    assert d_verdict.status == "unavailable"
    assert d_verdict.passed is None
    assert d_verdict.reason == "unconfigured"

    mem = InMemoryJudgeAdapter(default_passed=True)
    m_verdict = await mem.evaluate(req)
    assert m_verdict.status == "ok"
    assert m_verdict.passed is True
    assert len(mem.requests) == 1


async def test_sentinel_client_judge_success_and_degradation() -> None:
    client = SentinelCoreClient("http://sentinel-core:8000", "secret")
    req = _sample_request()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "status": "ok",
        "passed": True,
        "results": [],
        "model": "granite-guardian-4.1-8b",
        "format_id": "gg4-byoc-v1",
        "truncated": False,
        "reason": "",
    }
    mock_resp.raise_for_status = MagicMock()
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    v = await client.judge(req, mock_http)
    assert v.status == "ok"
    assert v.passed is True
    assert mock_http.post.call_args.args == ("http://sentinel-core:8000/provider/judge",)

    # ConnectError degrades cleanly
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("down"))
    v_conn = await client.judge(req, mock_http)
    assert v_conn.status == "unavailable"
    assert v_conn.passed is None
    assert v_conn.reason == "core_unreachable"

    # Timeout degrades cleanly
    mock_http.post = AsyncMock(side_effect=httpx.ReadTimeout("slow"))
    v_to = await client.judge(req, mock_http)
    assert v_to.status == "unavailable"
    assert v_to.reason == "timeout"

    # 422 raises
    bad_resp = MagicMock()
    bad_resp.status_code = 422
    bad_resp.raise_for_status = MagicMock(
        side_effect=httpx.HTTPStatusError("422", request=MagicMock(), response=bad_resp)
    )
    mock_http.post = AsyncMock(return_value=bad_resp)
    with pytest.raises(httpx.HTTPStatusError):
        await client.judge(req, mock_http)
