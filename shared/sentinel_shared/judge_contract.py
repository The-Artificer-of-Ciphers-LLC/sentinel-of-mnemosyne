"""Shared BYOC Judge contract across sentinel-core and domain modules (ADR-0010).

Zero external dependencies beyond stdlib — safe to import from any module.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol, Sequence

Polarity = Literal["violation_is_yes", "compliance_is_yes"]
CriterionSeverity = Literal["required", "advisory"]
EscalationMode = Literal["auto", "never", "always"]
JudgePriority = Literal["interactive", "background"]
JudgeStatus = Literal["ok", "partial", "unavailable"]
DegradeReason = Literal[
    "",
    "unconfigured",
    "unreachable",
    "timeout",
    "no_judge_model",
    "model_not_served",
    "context_exceeded",
    "core_unreachable",
    "partial_error",
]


@dataclass(frozen=True)
class JudgeDocument:
    """Reference evidence rendered into the judge prompt's ``<documents>`` block."""

    id: str
    text: str
    title: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "text": self.text, "title": self.title}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JudgeDocument":
        return cls(
            id=str(data.get("id", "")),
            text=str(data.get("text", "")),
            title=str(data.get("title", "")),
        )


@dataclass(frozen=True)
class JudgeTurn:
    """Ordered conversation or artifact turn to evaluate."""

    role: Literal["user", "assistant"]
    content: str

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "content": self.content}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JudgeTurn":
        role: Literal["user", "assistant"] = (
            "assistant" if data.get("role") == "assistant" else "user"
        )
        return cls(role=role, content=str(data.get("content", "")))


@dataclass(frozen=True)
class Criterion:
    """Single binary rubric check with mandatory explicit polarity."""

    id: str
    label: str
    description: str
    polarity: Polarity
    severity: CriterionSeverity = "required"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "polarity": self.polarity,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Criterion":
        polarity: Polarity = (
            "compliance_is_yes"
            if data.get("polarity") == "compliance_is_yes"
            else "violation_is_yes"
        )
        severity: CriterionSeverity = (
            "advisory" if data.get("severity") == "advisory" else "required"
        )
        return cls(
            id=str(data.get("id", "")),
            label=str(data.get("label", "")),
            description=str(data.get("description", "")),
            polarity=polarity,
            severity=severity,
        )


@dataclass(frozen=True)
class JudgeRequest:
    """Batch of binary criteria evaluated against one shared ``(documents, turns)`` prefix."""

    turns: tuple[JudgeTurn, ...]
    criteria: tuple[Criterion, ...]
    documents: tuple[JudgeDocument, ...] = ()
    escalate: EscalationMode = "auto"
    priority: JudgePriority = "interactive"

    def to_dict(self) -> dict[str, Any]:
        return {
            "documents": [d.to_dict() for d in self.documents],
            "turns": [t.to_dict() for t in self.turns],
            "criteria": [c.to_dict() for c in self.criteria],
            "escalate": self.escalate,
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JudgeRequest":
        escalate_raw = data.get("escalate", "auto")
        escalate: EscalationMode = (
            escalate_raw if escalate_raw in ("auto", "never", "always") else "auto"  # type: ignore[assignment]
        )
        priority_raw = data.get("priority", "interactive")
        priority: JudgePriority = (
            "background" if priority_raw == "background" else "interactive"
        )
        return cls(
            documents=tuple(JudgeDocument.from_dict(d) for d in data.get("documents", ())),
            turns=tuple(JudgeTurn.from_dict(t) for t in data.get("turns", ())),
            criteria=tuple(Criterion.from_dict(c) for c in data.get("criteria", ())),
            escalate=escalate,
            priority=priority,
        )


@dataclass(frozen=True)
class CriterionVerdict:
    """Normalized outcome for one ``Criterion``."""

    id: str
    label: str
    polarity: Polarity
    severity: CriterionSeverity
    passed: bool | None
    p_pass: float | None = None
    escalated: bool = False
    diagnostic_trace: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "polarity": self.polarity,
            "severity": self.severity,
            "passed": self.passed,
            "p_pass": self.p_pass,
            "escalated": self.escalated,
            "diagnostic_trace": self.diagnostic_trace,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CriterionVerdict":
        polarity: Polarity = (
            "compliance_is_yes"
            if data.get("polarity") == "compliance_is_yes"
            else "violation_is_yes"
        )
        severity: CriterionSeverity = (
            "advisory" if data.get("severity") == "advisory" else "required"
        )
        raw_p = data.get("p_pass")
        return cls(
            id=str(data.get("id", "")),
            label=str(data.get("label", "")),
            polarity=polarity,
            severity=severity,
            passed=data.get("passed"),
            p_pass=float(raw_p) if raw_p is not None else None,
            escalated=bool(data.get("escalated", False)),
            diagnostic_trace=data.get("diagnostic_trace"),
            error=data.get("error"),
        )


@dataclass(frozen=True)
class JudgeVerdict:
    """Aggregated outcome of one ``JudgeRequest``."""

    status: JudgeStatus
    passed: bool | None
    results: tuple[CriterionVerdict, ...] = ()
    model: str = ""
    format_id: str = ""
    truncated: bool = False
    reason: DegradeReason = ""

    @property
    def failed_required(self) -> tuple[CriterionVerdict, ...]:
        return tuple(r for r in self.results if r.severity == "required" and r.passed is False)

    @property
    def failed_advisory(self) -> tuple[CriterionVerdict, ...]:
        return tuple(r for r in self.results if r.severity == "advisory" and r.passed is False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "passed": self.passed,
            "results": [r.to_dict() for r in self.results],
            "model": self.model,
            "format_id": self.format_id,
            "truncated": self.truncated,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JudgeVerdict":
        status_raw = data.get("status", "unavailable")
        status: JudgeStatus = (
            status_raw if status_raw in ("ok", "partial", "unavailable") else "unavailable"  # type: ignore[assignment]
        )
        return cls(
            status=status,
            passed=data.get("passed"),
            results=tuple(CriterionVerdict.from_dict(r) for r in data.get("results", ())),
            model=str(data.get("model", "")),
            format_id=str(data.get("format_id", "")),
            truncated=bool(data.get("truncated", False)),
            reason=str(data.get("reason", "")),  # type: ignore[arg-type]
        )


class JudgePort(Protocol):
    """Single domain entry point across Core and module seams."""

    async def evaluate(self, request: JudgeRequest) -> JudgeVerdict: ...


class DisabledJudgeAdapter:
    """Zero-I/O adapter used when no judge endpoint is configured."""

    def __init__(self, reason: DegradeReason = "unconfigured") -> None:
        self._reason: DegradeReason = reason

    async def evaluate(self, request: JudgeRequest) -> JudgeVerdict:
        del request
        return JudgeVerdict(status="unavailable", passed=None, reason=self._reason)


class InMemoryJudgeAdapter:
    """Deterministic in-memory ``JudgePort`` adapter for module and Core tests."""

    def __init__(
        self,
        verdicts: Sequence[JudgeVerdict] | None = None,
        *,
        default_passed: bool = True,
    ) -> None:
        self._queue: list[JudgeVerdict] = list(verdicts or ())
        self._default_passed = default_passed
        self.requests: list[JudgeRequest] = []

    async def evaluate(self, request: JudgeRequest) -> JudgeVerdict:
        self.requests.append(request)
        if self._queue:
            return self._queue.pop(0)
        results = tuple(
            CriterionVerdict(
                id=c.id,
                label=c.label,
                polarity=c.polarity,
                severity=c.severity,
                passed=self._default_passed,
                p_pass=0.95 if self._default_passed else 0.05,
            )
            for c in request.criteria
        )
        return JudgeVerdict(
            status="ok",
            passed=self._default_passed,
            results=results,
            model="fake-judge",
            format_id="gg4-byoc-v1",
        )
