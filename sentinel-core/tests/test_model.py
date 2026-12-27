"""Tests for app.model compatibility facade and ADR-0009 integration."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.errors import ModelSelectorError
from app.model import (
    DECLARED_DEFAULT_CONTEXT_WINDOW,
    ActiveModel,
    ModelProfile,
    StaticModelSource,
)


async def test_active_model_ttl_and_invalidate() -> None:
    now = 100.0
    calls = 0

    class CountingSource:
        async def candidates(self):
            nonlocal calls
            calls += 1
            p = ModelProfile(
                model_id=f"model-{calls}",
                litellm_model=f"openai/model-{calls}",
                context_window=8192,
                capabilities_observed=True,
            )
            from app.model import ModelCandidates

            return ModelCandidates(loaded=(p,), reported=(p,))

    seam = ActiveModel([CountingSource()], SimpleNamespace(), clock=lambda: now, ttl_seconds=60.0)
    assert (await seam.for_task("chat")).model_id == "model-1"
    assert (await seam.for_task("chat")).model_id == "model-1"
    assert calls == 1

    seam.invalidate()
    assert (await seam.for_task("chat")).model_id == "model-2"
    assert calls == 2


async def test_active_model_refuses_empty_candidates() -> None:
    seam = ActiveModel([StaticModelSource([])], SimpleNamespace(model_name="configured-only"))
    with pytest.raises(ModelSelectorError):
        await seam.for_task("chat")


async def test_active_model_applies_context_cap() -> None:
    p = ModelProfile(
        model_id="big-model",
        litellm_model="openai/big-model",
        context_window=131072,
    )
    seam = ActiveModel([StaticModelSource([p])], SimpleNamespace(model_context_cap=16384))
    resolved = await seam.for_task("chat")
    assert resolved.context_window == 16384
    assert DECLARED_DEFAULT_CONTEXT_WINDOW == 4096
