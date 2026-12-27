"""POST /provider/judge — narrow BYOC binary criteria evaluation gateway (ADR-0010)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, model_validator

from app.state import get_route_context
from sentinel_shared.judge_contract import (
    Criterion,
    DisabledJudgeAdapter,
    JudgeDocument,
    JudgeRequest,
    JudgeTurn,
)

router = APIRouter()

_MAX_DOCUMENTS = 20
_MAX_TURNS = 20
_MAX_CRITERIA = 16
_MAX_TEXT_CHARS = 16_000
_MAX_DESC_CHARS = 1_000


class JudgeDocumentIn(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    text: str = Field(max_length=_MAX_TEXT_CHARS)
    title: str = Field(default="", max_length=256)


class JudgeTurnIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=_MAX_TEXT_CHARS)


class JudgeCriterionIn(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=_MAX_DESC_CHARS)
    polarity: Literal["violation_is_yes", "compliance_is_yes"]
    severity: Literal["required", "advisory"] = "required"


class ProviderJudgeRequest(BaseModel):
    documents: list[JudgeDocumentIn] = Field(default_factory=list, max_length=_MAX_DOCUMENTS)
    turns: list[JudgeTurnIn] = Field(min_length=1, max_length=_MAX_TURNS)
    criteria: list[JudgeCriterionIn] = Field(min_length=1, max_length=_MAX_CRITERIA)
    escalate: Literal["auto", "never", "always"] = "auto"
    priority: Literal["interactive", "background"] = "interactive"

    @model_validator(mode="after")
    def _unique_criteria_ids(self) -> "ProviderJudgeRequest":
        seen: set[str] = set()
        for c in self.criteria:
            if c.id in seen:
                raise ValueError(f"Duplicate criterion id: {c.id!r}")
            seen.add(c.id)
        return self


@router.post("/provider/judge")
async def post_provider_judge(body: ProviderJudgeRequest, request: Request) -> dict:
    """Evaluate binary criteria over shared context; degrades cleanly when judge unavailable."""
    ctx = get_route_context(request)
    judge = ctx.judge if ctx.judge is not None else DisabledJudgeAdapter()
    req = JudgeRequest(
        documents=tuple(JudgeDocument(id=d.id, text=d.text, title=d.title) for d in body.documents),
        turns=tuple(JudgeTurn(role=t.role, content=t.content) for t in body.turns),
        criteria=tuple(
            Criterion(
                id=c.id,
                label=c.label,
                description=c.description,
                polarity=c.polarity,
                severity=c.severity,
            )
            for c in body.criteria
        ),
        escalate=body.escalate,
        priority=body.priority,
    )
    verdict = await judge.evaluate(req)
    return verdict.to_dict()
