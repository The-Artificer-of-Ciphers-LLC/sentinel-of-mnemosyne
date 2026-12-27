"""Route contract tests for POST /provider/judge (ADR-0010)."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.judge import router as judge_router
from app.state import RouteContext
from app.vault import Vault
from sentinel_shared.judge_contract import DisabledJudgeAdapter, InMemoryJudgeAdapter


class _StubVault(Vault):  # type: ignore[misc]
    pass


def _make_app(judge) -> FastAPI:
    app = FastAPI()
    app.include_router(judge_router)
    app.state.route_ctx = RouteContext(vault=_StubVault.__new__(_StubVault), judge=judge)
    return app


def test_post_provider_judge_returns_ok_and_degrades_cleanly() -> None:
    payload = {
        "documents": [{"id": "d1", "title": "Rule", "text": "Bonuses don't stack."}],
        "turns": [
            {"role": "user", "content": "Do two status bonuses stack?"},
            {"role": "assistant", "content": "No."},
        ],
        "criteria": [
            {
                "id": "grounded",
                "label": "Grounded",
                "description": "Supported by doc?",
                "polarity": "compliance_is_yes",
            }
        ],
    }

    app = _make_app(InMemoryJudgeAdapter(default_passed=True))
    client = TestClient(app)
    resp = client.post("/provider/judge", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["passed"] is True
    assert body["results"][0]["id"] == "grounded"

    # Disabled judge returns 200 with status="unavailable"
    app_disabled = _make_app(DisabledJudgeAdapter())
    resp2 = TestClient(app_disabled).post("/provider/judge", json=payload)
    assert resp2.status_code == 200
    assert resp2.json()["status"] == "unavailable"
    assert resp2.json()["reason"] == "unconfigured"


def test_post_provider_judge_rejects_duplicate_criteria_with_422() -> None:
    app = _make_app(InMemoryJudgeAdapter())
    resp = TestClient(app).post(
        "/provider/judge",
        json={
            "turns": [{"role": "user", "content": "hi"}],
            "criteria": [
                {"id": "dup", "label": "A", "description": "A", "polarity": "compliance_is_yes"},
                {"id": "dup", "label": "B", "description": "B", "polarity": "compliance_is_yes"},
            ],
        },
    )
    assert resp.status_code == 422
