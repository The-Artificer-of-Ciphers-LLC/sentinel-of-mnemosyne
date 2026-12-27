"""Deep JudgeRuntime module owning BYOC judge discovery, KV-prefix batching, and escalation (ADR-0010)."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable

from app.clients.openai_wire import OpenAIWirePort
from app.errors import BackendTimeoutError, BackendUnreachableError, ContextLengthError, ModelNotServedError
from app.judge_policy import (
    aggregate_verdict,
    format_judge_messages,
    parse_judge_completion,
    should_escalate,
)
from app.model_policy import (
    CURATED_JUDGE_PATTERNS,
    DECLARED_DEFAULT_CONTEXT_WINDOW,
    JudgeSpec,
    WireCatalog,
    WireModel,
    classify_model_kind,
    resolve_judge_spec,
)
from sentinel_shared.judge_contract import (
    CriterionVerdict,
    DegradeReason,
    JudgePort,
    JudgeRequest,
    JudgeVerdict,
)

logger = logging.getLogger(__name__)


class _PrioritySlotGate:
    """Single-slot (or N-slot) priority semaphore putting ``interactive`` ahead of ``background``."""

    def __init__(self) -> None:
        self._limit = 1
        self._in_flight = 0
        self._cond = asyncio.Condition()
        self._interactive_waiters = 0

    def set_limit(self, limit: int) -> None:
        self._limit = max(1, limit)

    async def __aenter__(self) -> "_PrioritySlotGate":
        await self.acquire("interactive")
        return self

    async def acquire(self, priority: str) -> None:
        async with self._cond:
            if priority == "interactive":
                self._interactive_waiters += 1
            try:
                while self._in_flight >= self._limit or (
                    priority != "interactive" and self._interactive_waiters > 0
                ):
                    await self._cond.wait()
                self._in_flight += 1
            finally:
                if priority == "interactive":
                    self._interactive_waiters -= 1

    async def release(self) -> None:
        async with self._cond:
            self._in_flight = max(0, self._in_flight - 1)
            self._cond.notify_all()


class JudgeRuntime(JudgePort):
    """Deep module owning BYOC judge execution over any ``OpenAIWirePort``."""

    def __init__(
        self,
        wire: OpenAIWirePort,
        *,
        dedicated: bool = True,
        model_pin: str | None = None,
        ttl_seconds: float = 60.0,
        negative_ttl: float = 15.0,
        max_auto_escalations: int = 1,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._wire = wire
        self._dedicated = dedicated
        self._model_pin = model_pin
        self._ttl_seconds = ttl_seconds
        self._negative_ttl = negative_ttl
        self._max_auto_escalations = max_auto_escalations
        self._clock = clock or time.monotonic

        self._gate = _PrioritySlotGate()
        self._discovery_lock = asyncio.Lock()
        self._catalog: WireCatalog | None = None
        self._fetched_at: float | None = None
        self._failed_at: float | None = None
        self._last_reason: DegradeReason = ""

    def invalidate(self) -> None:
        self._catalog = None
        self._fetched_at = None
        self._failed_at = None

    async def _discover(self, *, force: bool = False) -> tuple[WireCatalog | None, WireModel | None, DegradeReason]:
        now = self._clock()
        if not force and self._failed_at is not None and (now - self._failed_at) < self._negative_ttl:
            return None, None, self._last_reason or "unreachable"

        if not force and self._catalog is not None and self._fetched_at is not None and (now - self._fetched_at) < self._ttl_seconds:
            model = self._pick_model(self._catalog)
            return self._catalog, model, ("" if model else "no_judge_model")

        async with self._discovery_lock:
            now = self._clock()
            if not force and self._catalog is not None and self._fetched_at is not None and (now - self._fetched_at) < self._ttl_seconds:
                model = self._pick_model(self._catalog)
                return self._catalog, model, ("" if model else "no_judge_model")
            try:
                catalog = await self._wire.list_models()
            except BackendTimeoutError:
                self._failed_at = now
                self._last_reason = "timeout"
                return None, None, "timeout"
            except Exception as exc:
                logger.debug("Judge discovery failed (%s: %s)", type(exc).__name__, exc)
                self._failed_at = now
                self._last_reason = "unreachable"
                return None, None, "unreachable"

            self._failed_at = None
            self._last_reason = ""
            self._catalog = catalog
            self._fetched_at = now

            for meta in catalog.metadata.values():
                if meta.concurrency_slots:
                    self._gate.set_limit(meta.concurrency_slots)
                    break

            model = self._pick_model(catalog)
            return catalog, model, ("" if model else "no_judge_model")

    def _pick_model(self, catalog: WireCatalog) -> WireModel | None:
        if not catalog.models:
            return None
        if self._model_pin:
            for m in catalog.models:
                if m.id == self._model_pin:
                    return m
            return None

        candidates: list[WireModel] = []
        for m in catalog.models:
            meta = catalog.metadata.get(m.id)
            kind = classify_model_kind(m, meta)
            if self._dedicated or kind == "judge":
                candidates.append(m)

        if not candidates:
            return None

        def rank(m: WireModel) -> tuple[int, str]:
            low = m.id.lower()
            for idx, pat in enumerate(CURATED_JUDGE_PATTERNS):
                if pat in low:
                    return (idx, m.id)
            return (len(CURATED_JUDGE_PATTERNS), m.id)

        return min(candidates, key=rank)

    async def is_ready(self) -> bool:
        _cat, model, reason = await self._discover(force=True)
        return model is not None and not reason

    async def status_summary(self) -> dict[str, Any]:
        catalog, model, reason = await self._discover(force=False)
        if model is None:
            return {
                "available": False,
                "status": "unavailable" if reason in ("unreachable", "timeout") else "missing",
                "active_model": None,
                "reason": reason or "no_judge_model",
            }
        meta = catalog.metadata.get(model.id) if catalog else None
        spec = resolve_judge_spec(model.id, meta.family if meta else "")
        return {
            "available": True,
            "status": "ready",
            "active_model": model.id,
            "format_id": spec.format_id,
            "reason": "",
        }

    async def evaluate(self, request: JudgeRequest) -> JudgeVerdict:
        if not request.turns:
            raise ValueError("JudgeRequest.turns must be non-empty")
        if not request.criteria:
            raise ValueError("JudgeRequest.criteria must be non-empty")
        seen_ids: set[str] = set()
        for c in request.criteria:
            if c.id in seen_ids:
                raise ValueError(f"Duplicate criterion id: {c.id!r}")
            seen_ids.add(c.id)

        catalog, model, reason = await self._discover(force=False)
        if model is None or catalog is None:
            return JudgeVerdict(
                status="unavailable",
                passed=None,
                reason=reason or "no_judge_model",
            )

        meta = catalog.metadata.get(model.id)
        context_window = (
            (meta.loaded_context_length or meta.max_context_length)
            if meta is not None
            else None
        ) or DECLARED_DEFAULT_CONTEXT_WINDOW
        spec: JudgeSpec = resolve_judge_spec(model.id, meta.family if meta else "")

        results: list[CriterionVerdict] = []
        any_truncated = False
        partial_error = False

        await self._gate.acquire(request.priority)
        try:
            # Pass 1: fast <no-think> across shared KV prefix
            for criterion in request.criteria:
                think_pass1 = request.escalate == "always" and spec.supports_think
                messages, truncated = format_judge_messages(
                    request,
                    criterion,
                    spec,
                    think=think_pass1,
                    context_window=context_window,
                )
                any_truncated = any_truncated or truncated
                max_tokens = (
                    spec.default_max_tokens_think if think_pass1 else spec.default_max_tokens_fast
                )

                try:
                    raw = await self._wire.chat_complete_raw(
                        model_id=model.id,
                        messages=messages,
                        temperature=0.0,
                        max_tokens=max_tokens,
                        logprobs=spec.supports_logprobs,
                        top_logprobs=5 if spec.supports_logprobs else None,
                    )
                except ModelNotServedError:
                    catalog2, model2, reason2 = await self._discover(force=True)
                    if model2 is None or catalog2 is None:
                        return JudgeVerdict(
                            status="unavailable",
                            passed=None,
                            reason=reason2 or "model_not_served",
                        )
                    model = model2
                    meta2 = catalog2.metadata.get(model.id)
                    spec = resolve_judge_spec(model.id, meta2.family if meta2 else "")
                    messages, truncated = format_judge_messages(
                        request,
                        criterion,
                        spec,
                        think=think_pass1,
                        context_window=context_window,
                    )
                    any_truncated = any_truncated or truncated
                    try:
                        raw = await self._wire.chat_complete_raw(
                            model_id=model.id,
                            messages=messages,
                            temperature=0.0,
                            max_tokens=max_tokens,
                            logprobs=spec.supports_logprobs,
                            top_logprobs=5 if spec.supports_logprobs else None,
                        )
                    except Exception:
                        if not results:
                            return JudgeVerdict(
                                status="unavailable",
                                passed=None,
                                model=model.id,
                                format_id=spec.format_id,
                                reason="model_not_served",
                            )
                        partial_error = True
                        results.append(
                            CriterionVerdict(
                                id=criterion.id,
                                label=criterion.label,
                                polarity=criterion.polarity,
                                severity=criterion.severity,
                                passed=None,
                                error="model_not_served",
                            )
                        )
                        continue
                except ContextLengthError:
                    if not results:
                        return JudgeVerdict(
                            status="unavailable",
                            passed=None,
                            model=model.id,
                            format_id=spec.format_id,
                            reason="context_exceeded",
                        )
                    partial_error = True
                    results.append(
                        CriterionVerdict(
                            id=criterion.id,
                            label=criterion.label,
                            polarity=criterion.polarity,
                            severity=criterion.severity,
                            passed=None,
                            error="context_exceeded",
                        )
                    )
                    continue
                except BackendTimeoutError:
                    self._failed_at = self._clock()
                    self._last_reason = "timeout"
                    if not results:
                        return JudgeVerdict(
                            status="unavailable",
                            passed=None,
                            model=model.id,
                            format_id=spec.format_id,
                            reason="timeout",
                        )
                    partial_error = True
                    results.append(
                        CriterionVerdict(
                            id=criterion.id,
                            label=criterion.label,
                            polarity=criterion.polarity,
                            severity=criterion.severity,
                            passed=None,
                            error="timeout",
                        )
                    )
                    continue
                except BackendUnreachableError:
                    self._failed_at = self._clock()
                    self._last_reason = "unreachable"
                    if not results:
                        return JudgeVerdict(
                            status="unavailable",
                            passed=None,
                            model=model.id,
                            format_id=spec.format_id,
                            reason="unreachable",
                        )
                    partial_error = True
                    results.append(
                        CriterionVerdict(
                            id=criterion.id,
                            label=criterion.label,
                            polarity=criterion.polarity,
                            severity=criterion.severity,
                            passed=None,
                            error="unreachable",
                        )
                    )
                    continue

                results.append(
                    parse_judge_completion(raw, criterion, spec, escalated=think_pass1)
                )

            # Pass 2: selective <think> escalation (strictly diagnostic unless Pass 1 unparseable)
            if request.escalate == "auto" and spec.supports_think and not partial_error:
                used_escalations = 0
                for idx, (criterion, verdict) in enumerate(zip(request.criteria, results)):
                    if not should_escalate(
                        verdict,
                        request.escalate,
                        used_escalations=used_escalations,
                        max_escalations=self._max_auto_escalations,
                    ):
                        continue
                    used_escalations += 1
                    messages, _ = format_judge_messages(
                        request,
                        criterion,
                        spec,
                        think=True,
                        context_window=context_window,
                    )
                    try:
                        raw2 = await self._wire.chat_complete_raw(
                            model_id=model.id,
                            messages=messages,
                            temperature=0.0,
                            max_tokens=spec.default_max_tokens_think,
                            logprobs=False,
                        )
                        v2 = parse_judge_completion(raw2, criterion, spec, escalated=True)
                        # Keep Pass-1 calibrated score authoritative unless Pass-1 failed to parse.
                        results[idx] = CriterionVerdict(
                            id=verdict.id,
                            label=verdict.label,
                            polarity=verdict.polarity,
                            severity=verdict.severity,
                            passed=v2.passed if verdict.passed is None else verdict.passed,
                            p_pass=verdict.p_pass,
                            escalated=True,
                            diagnostic_trace=v2.diagnostic_trace,
                            error=v2.error if verdict.passed is None else verdict.error,
                        )
                    except Exception:
                        break
        finally:
            await self._gate.release()

        return aggregate_verdict(
            results,
            model=model.id,
            format_id=spec.format_id,
            truncated=any_truncated,
            partial_error=partial_error,
        )
