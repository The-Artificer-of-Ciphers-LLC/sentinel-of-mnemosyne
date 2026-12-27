"""Deep seam tests for app.model_runtime.ModelRuntime using in-memory ports."""
from __future__ import annotations

import asyncio

import pytest

from app.errors import EmbeddingModelDriftError, ModelNotServedError
from app.model_policy import (
    CAPABILITY_TOOL_USE,
    PolicyConfig,
    WireCatalog,
    WireMetadata,
    WireModel,
)
from app.model_runtime import ModelRuntime


class FakeWire:
    def __init__(self, models: list[str], *, metadata: dict[str, WireMetadata] | None = None) -> None:
        self.models = list(models)
        self.metadata = dict(metadata or {})
        self.list_calls = 0
        self.canary_result = True
        self.canary_calls = 0
        self.fail_list = False
        self.fail_embed_404_once = False

    async def list_models(self) -> WireCatalog:
        self.list_calls += 1
        if self.fail_list:
            raise ConnectionError("offline")
        return WireCatalog(
            base_url="http://127.0.0.1:1234/v1",
            origin="configured",
            models=tuple(WireModel(id=m) for m in self.models),
            metadata=self.metadata,
            live=True,
        )

    async def chat_complete(self, **kwargs) -> str:
        return f"reply:{kwargs['model_id']}"

    async def create_embeddings(self, *, model_id: str, texts, timeout: float = 60.0):
        if self.fail_embed_404_once:
            self.fail_embed_404_once = False
            raise ModelNotServedError("404")
        return [[0.5, 0.5] for _ in texts]

    async def probe_structured_capable(self, model_id: str) -> bool:
        self.canary_calls += 1
        return self.canary_result


class InMemoryEmbeddingLock:
    def __init__(self, initial: str | None = None) -> None:
        self.locked: str | None = initial
        self.recorded_dims: int | None = None

    async def read_locked_model(self) -> str | None:
        return self.locked

    async def record_locked_model(self, model_id: str, dimensions: int) -> None:
        self.locked = model_id
        self.recorded_dims = dimensions


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


async def test_ttl_coalesces_concurrent_calls_and_refreshes_on_expiry() -> None:
    wire = FakeWire(["qwen3-14b", "nomic-embed-text"])
    clock = FakeClock()
    runtime = ModelRuntime(wire, PolicyConfig(ttl_seconds=60.0), clock=clock)

    results = await asyncio.gather(*(runtime.resolve("chat") for _ in range(5)))
    assert all(p.model_id == "qwen3-14b" for p in results)
    assert wire.list_calls == 1

    wire.models = ["gemma-4-12b", "nomic-embed-text"]
    assert (await runtime.resolve("chat")).model_id == "qwen3-14b"

    clock.now += 61.0
    assert (await runtime.resolve("chat")).model_id == "gemma-4-12b"
    assert wire.list_calls == 2


async def test_transient_outage_serves_last_known_good() -> None:
    wire = FakeWire(["qwen3-14b"])
    clock = FakeClock()
    runtime = ModelRuntime(wire, PolicyConfig(ttl_seconds=60.0), clock=clock)

    first = await runtime.resolve("chat")
    assert first.model_id == "qwen3-14b"

    clock.now += 61.0
    wire.fail_list = True
    served = await runtime.resolve("chat")
    assert served.model_id == "qwen3-14b"


async def test_fresh_vault_auto_locks_embedding_and_detects_drift() -> None:
    wire = FakeWire(["qwen3-14b", "nomic-embed-text-v1.5"])
    lock = InMemoryEmbeddingLock()
    runtime = ModelRuntime(wire, PolicyConfig(), embedding_lock=lock)

    vecs = await runtime.embed(["hello"])
    assert vecs == [[0.5, 0.5]]
    assert lock.locked == "nomic-embed-text-v1.5"
    assert lock.recorded_dims == 2

    # Swap embedding model on server -> drift must refuse loudly
    wire.models = ["qwen3-14b", "mxbai-embed-large"]
    runtime.invalidate()
    with pytest.raises(EmbeddingModelDriftError) as exc:
        await runtime.embed(["hello"])
    assert exc.value.expected_model == "nomic-embed-text-v1.5"


async def test_is_ready_structured_bypasses_ttl_and_uses_canary_when_unobserved() -> None:
    wire = FakeWire(["qwen3-14b"])
    runtime = ModelRuntime(wire, PolicyConfig(ttl_seconds=60.0))

    # Populate TTL first
    await runtime.resolve("chat")
    assert wire.list_calls == 1

    # is_ready always bypasses TTL and triggers canary on bare /v1/models
    verdict = await runtime.is_ready("structured")
    assert wire.list_calls == 2
    assert wire.canary_calls == 1
    assert verdict.ready is True

    # When observed capabilities report tool_use, canary is not needed
    wire.metadata["qwen3-14b"] = WireMetadata(
        capabilities=frozenset({CAPABILITY_TOOL_USE}),
        capabilities_observed=True,
    )
    verdict2 = await runtime.is_ready("structured")
    assert verdict2.ready is True
    assert wire.canary_calls == 1


async def test_embed_with_metadata_formats_per_family_and_reformats_on_404() -> None:
    seen_inputs: list[list[str]] = []

    class RecordingWire(FakeWire):
        async def create_embeddings(self, *, model_id: str, texts, timeout: float = 60.0):
            seen_inputs.append(list(texts))
            return await super().create_embeddings(model_id=model_id, texts=texts, timeout=timeout)

    wire = RecordingWire(["qwen3-14b", "nomic-embed-text-v1.5"])
    runtime = ModelRuntime(wire, PolicyConfig())

    res = await runtime.embed_with_metadata(["my note"], purpose="document")
    assert res.model_id == "nomic-embed-text-v1.5"
    assert res.family == "nomic"
    assert res.dimensions == 2
    assert seen_inputs[-1] == ["search_document: my note"]

    # Simulate hot-swap to qwen3-embedding and 404 retry
    wire.models = ["qwen3-14b", "qwen3-embedding:0.6b"]
    wire.fail_embed_404_once = True
    res2 = await runtime.embed_with_metadata(["flanking"], purpose="query")
    assert res2.model_id == "qwen3-embedding:0.6b"
    assert res2.family == "qwen3-embedding"
    assert seen_inputs[-1][0].startswith("Instruct:")
