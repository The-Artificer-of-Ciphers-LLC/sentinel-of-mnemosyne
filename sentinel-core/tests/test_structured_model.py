"""Tests for app.services.structured_model (ADR-0009)."""
from __future__ import annotations

import pytest

from app.errors import ModelSetupError
from app.model_policy import CAPABILITY_TOOL_USE, PolicyConfig, WireCatalog, WireMetadata, WireModel
from app.model_runtime import ModelRuntime
from app.services.structured_model import (
    reset_structured_active_model,
    set_structured_active_model,
    structured_complete,
    structured_profile,
)


class _FakeStructuredWire:
    def __init__(self, models: list[str], *, metadata: dict | None = None) -> None:
        self.models = models
        self.metadata = metadata or {}
        self.list_calls = 0
        self.complete_calls = 0

    async def list_models(self) -> WireCatalog:
        self.list_calls += 1
        return WireCatalog(
            base_url="http://127.0.0.1:1234/v1",
            origin="configured",
            models=tuple(WireModel(id=m) for m in self.models),
            metadata=self.metadata,
            live=True,
        )

    async def chat_complete(self, **kwargs) -> str:
        self.complete_calls += 1
        return '{"ok": true}'

    async def create_embeddings(self, **kwargs):
        return []

    async def probe_structured_capable(self, model_id: str) -> bool:
        return True


@pytest.fixture(autouse=True)
def _reset_handle():
    reset_structured_active_model()
    yield
    reset_structured_active_model()


async def test_structured_complete_shares_one_ttl_across_stage_calls() -> None:
    wire = _FakeStructuredWire(
        ["qwen3-14b"],
        metadata={"qwen3-14b": WireMetadata(capabilities=frozenset({CAPABILITY_TOOL_USE}), capabilities_observed=True)},
    )
    runtime = ModelRuntime(wire, PolicyConfig(ttl_seconds=60.0))
    set_structured_active_model(runtime)

    for _ in range(4):
        out = await structured_complete([{"role": "user", "content": "hi"}])
        assert out == '{"ok": true}'

    assert wire.list_calls == 1
    assert wire.complete_calls == 4
    prof = await structured_profile()
    assert prof.model_id == "qwen3-14b"


async def test_structured_profile_raises_setup_error_when_no_chat_model() -> None:
    wire = _FakeStructuredWire(["nomic-embed-text-v1.5"])
    runtime = ModelRuntime(wire, PolicyConfig())
    set_structured_active_model(runtime)

    with pytest.raises(ModelSetupError):
        await structured_profile()
