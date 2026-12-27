"""Direct tests for the deep Rule Query module."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.rule_query import (
    RuleQueryDependencies,
    RuleQueryNotInitialized,
    execute_rule_query,
)


def _deps(**overrides):
    deps = {
        # A recording stand-in, not a bare object(): ADR-0007 step 4 removed the
        # `resolve_model` dependency, and with it the
        # `AsyncMock(side_effect=AssertionError("must not resolve model"))` guard
        # that was one of five assertions pinning the same property — the PF1
        # decline must precede EVERY avoidable cost. The vault read was the one
        # cost that property never actually covered, because `obsidian` was an
        # inert object with nothing to assert on. Asserting it here re-expresses
        # the removed guard against something the path still does, and does it
        # earlier in the sequence than the deleted call sat.
        "obsidian": SimpleNamespace(get_note=AsyncMock(), put_note=AsyncMock()),
        "rules_index": object(),
        "aon_url_map": {},
        "settings": SimpleNamespace(
            litellm_api_base=None,
            rules_embedding_model="test-embed",
        ),
        "keyword_classify_topic": lambda _query: None,
        "classify_rule_topic": AsyncMock(),
        "embed_texts": AsyncMock(),
        "generate_ruling_from_passages": AsyncMock(),
        "generate_ruling_fallback": AsyncMock(),
    }
    deps.update(overrides)
    return RuleQueryDependencies(**deps)


async def test_pf1_decline_is_before_cache_embedding_and_llm_cost():
    deps = _deps()

    result = await execute_rule_query(
        query="What is THAC0?",
        user_id="u1",
        deps=deps,
    )

    assert result["marker"] == "declined"
    assert result["reused"] is False
    assert "THAC0" in result["answer"]
    deps.obsidian.get_note.assert_not_awaited()
    deps.classify_rule_topic.assert_not_awaited()
    deps.embed_texts.assert_not_awaited()
    deps.generate_ruling_from_passages.assert_not_awaited()
    deps.generate_ruling_fallback.assert_not_awaited()


async def test_missing_runtime_dependency_raises_not_initialized():
    deps = _deps(obsidian=None)

    with pytest.raises(RuleQueryNotInitialized):
        await execute_rule_query(
            query="How does flanking work?",
            user_id="u1",
            deps=deps,
        )


async def test_rule_query_uses_core_returned_model_instead_of_static_setting():
    import numpy as np
    from app.rules import RuleChunk, RulesIndex

    idx = RulesIndex(
        chunks=[RuleChunk(id="c1", book="Player Core", section="Combat", text="Flanking rules", topics=["combat"])],
        matrix=np.asarray([[1.0, 0.0]], dtype=np.float32),
        norms=np.asarray([1.0], dtype=np.float32),
        topic_index={"combat": [0]},
        embedding_model="qwen3-embedding:0.6b",
    )
    obsidian = SimpleNamespace(
        get_note=AsyncMock(return_value=None),
        list_directory=AsyncMock(return_value=[]),
        put_note=AsyncMock(),
    )
    embed_fn = AsyncMock(return_value=([[1.0, 0.0]], "qwen3-embedding:0.6b"))
    deps = _deps(
        obsidian=obsidian,
        rules_index=idx,
        keyword_classify_topic=lambda _q: "combat",
        embed_texts=embed_fn,
        generate_ruling_from_passages=AsyncMock(
            return_value={"answer": "Flank gives off-guard.", "marker": "source", "citations": []}
        ),
    )

    res = await execute_rule_query(query="How does flanking work?", user_id="u1", deps=deps)
    embed_fn.assert_awaited_once_with(["how does flanking work?"], purpose="query")
    assert res["marker"] == "source"
    written_md = obsidian.put_note.await_args.args[1]
    assert "qwen3-embedding:0.6b" in written_md


async def test_rule_query_route_lazy_builds_and_caches_rules_index(monkeypatch):
    import numpy as np
    from httpx import ASGITransport, AsyncClient

    import app.routes.rule as rule_route
    from app.main import app
    from app.rules import RuleChunk, RulesIndex

    idx = RulesIndex(
        chunks=[RuleChunk(id="c1", book="Player Core", section="Combat", text="Flanking rules", topics=["combat"])],
        matrix=np.asarray([[1.0, 0.0]], dtype=np.float32),
        norms=np.asarray([1.0], dtype=np.float32),
        topic_index={"combat": [0]},
        embedding_model="qwen3-embedding:0.6b",
    )
    obsidian = SimpleNamespace(
        get_note=AsyncMock(return_value=None),
        list_directory=AsyncMock(return_value=[]),
        put_note=AsyncMock(),
    )
    builder = AsyncMock(return_value=idx)
    monkeypatch.setattr(rule_route, "obsidian", obsidian)
    monkeypatch.setattr(rule_route, "rules_index", None)
    monkeypatch.setattr(rule_route, "rules_index_builder", builder)
    monkeypatch.setattr(rule_route, "aon_url_map", {})
    monkeypatch.setattr(rule_route, "embed_texts", AsyncMock(return_value=([[1.0, 0.0]], "qwen3-embedding:0.6b")))
    monkeypatch.setattr(
        rule_route,
        "generate_ruling_from_passages",
        AsyncMock(return_value={"answer": "Flank gives off-guard.", "marker": "source", "citations": []}),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post("/rule/query", json={"query": "How does flanking work?", "user_id": "u1"})
        r2 = await client.post("/rule/query", json={"query": "How does flanking work?", "user_id": "u1"})

    assert r1.status_code == 200
    assert r2.status_code == 200
    builder.assert_awaited_once()
    assert rule_route.rules_index is idx


async def test_rule_query_route_returns_503_when_lazy_builder_returns_none(monkeypatch):
    from httpx import ASGITransport, AsyncClient

    import app.routes.rule as rule_route
    from app.main import app

    obsidian = SimpleNamespace(
        get_note=AsyncMock(return_value=None),
        list_directory=AsyncMock(return_value=[]),
        put_note=AsyncMock(),
    )
    builder = AsyncMock(return_value=None)
    monkeypatch.setattr(rule_route, "obsidian", obsidian)
    monkeypatch.setattr(rule_route, "rules_index", None)
    monkeypatch.setattr(rule_route, "rules_index_builder", builder)
    monkeypatch.setattr(rule_route, "aon_url_map", {})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/rule/query", json={"query": "How does flanking work?", "user_id": "u1"})

    assert resp.status_code == 503
    builder.assert_awaited_once()
    assert rule_route.rules_index is None
