"""Pure synchronous tests for app.model_policy (Category 1, zero I/O)."""
from __future__ import annotations

import pytest

from app.errors import EmbeddingModelDriftError, ModelSelectorError, ModelSetupError
from app.model_policy import (
    CAPABILITY_TOOL_USE,
    CURATED_CHAT_PATTERNS,
    CURATED_EMBEDDING_PATTERNS,
    DECLARED_DEFAULT_CONTEXT_WINDOW,
    PolicyConfig,
    WireCatalog,
    WireMetadata,
    WireModel,
    assign_role,
    build_inventory,
    build_setup_report,
    evaluate_readiness,
    normalize_openai_base_url,
    strip_provider_prefix,
)


def _catalog(
    *model_ids: str,
    metadata: dict[str, WireMetadata] | None = None,
    raw_extras: dict[str, dict] | None = None,
    live: bool = True,
) -> WireCatalog:
    extras = raw_extras or {}
    return WireCatalog(
        base_url="http://127.0.0.1:1234/v1",
        origin="configured",
        models=tuple(WireModel(id=mid, raw_extra=extras.get(mid, {})) for mid in model_ids),
        metadata=metadata or {},
        live=live,
    )


def test_normalize_and_strip_preserves_hf_namespaces() -> None:
    assert normalize_openai_base_url("http://host.docker.internal:11434") == "http://host.docker.internal:11434/v1"
    assert normalize_openai_base_url("http://host.docker.internal:11434/v1/") == "http://host.docker.internal:11434/v1"
    assert strip_provider_prefix("openai/qwen/qwen3.8-27b") == "qwen/qwen3.8-27b"
    assert strip_provider_prefix("qwen/qwen3.8-27b") == "qwen/qwen3.8-27b"


def test_partitions_chat_and_embedding_models_without_collision() -> None:
    cat = _catalog(
        "qwen3:14b",
        "nomic-embed-text:latest",
    )
    inv = build_inventory(cat)
    policy = PolicyConfig()

    chat = assign_role(inv, "chat", policy)
    emb = assign_role(inv, "embedding", policy)

    assert chat.model_id == "qwen3:14b"
    assert chat.kind == "chat"
    assert emb.model_id == "nomic-embed-text:latest"
    assert emb.kind == "embedding"


def test_plug_and_play_prefers_curated_models_when_multiple_installed() -> None:
    cat = _catalog("llama-3.2-3b", "qwen3-14b-instruct", "phi-4")
    inv = build_inventory(cat)

    chosen = assign_role(inv, "chat", PolicyConfig())
    assert chosen.model_id == "qwen3-14b-instruct"


def test_strict_disambiguation_raises_when_multiple_unpinned() -> None:
    cat = _catalog("qwen3-14b", "gemma-4-12b")
    inv = build_inventory(cat)

    with pytest.raises(ModelSelectorError):
        assign_role(inv, "chat", PolicyConfig(strict_disambiguation=True))


def test_never_invents_phantom_model_from_config() -> None:
    cat = _catalog("qwen3-14b")
    inv = build_inventory(cat)

    chosen = assign_role(
        inv,
        "chat",
        PolicyConfig(preferred_model="nonexistent/model-x"),
    )
    assert chosen.model_id == "qwen3-14b"


def test_loaded_tier_wins_over_not_loaded_and_falls_back_to_jit() -> None:
    cat = _catalog(
        "qwen3-32b",
        "gemma-4-12b",
        metadata={
            "qwen3-32b": WireMetadata(loaded=False),
            "gemma-4-12b": WireMetadata(loaded=True),
        },
    )
    inv = build_inventory(cat)
    assert assign_role(inv, "chat", PolicyConfig()).model_id == "gemma-4-12b"

    cat_jit = _catalog(
        "qwen3-32b",
        metadata={"qwen3-32b": WireMetadata(loaded=False)},
    )
    inv_jit = build_inventory(cat_jit)
    assert assign_role(inv_jit, "chat", PolicyConfig()).model_id == "qwen3-32b"


def test_context_window_ladder_and_cap() -> None:
    cat = _catalog(
        "m-loaded",
        "m-max",
        "m-default",
        metadata={
            "m-loaded": WireMetadata(loaded_context_length=32768, max_context_length=131072),
            "m-max": WireMetadata(max_context_length=65536),
        },
    )
    inv = build_inventory(cat)
    by_id = {p.model_id: p for p in inv}
    assert by_id["m-loaded"].context_window == 32768
    assert by_id["m-max"].context_window == 65536
    assert by_id["m-default"].context_window == DECLARED_DEFAULT_CONTEXT_WINDOW

    capped = assign_role(inv, "chat", PolicyConfig(preferred_model="m-max", context_cap=16384))
    assert capped.context_window == 16384


def test_embedding_lock_refuses_silent_drift() -> None:
    cat = _catalog("mxbai-embed-large")
    inv = build_inventory(cat)

    with pytest.raises(EmbeddingModelDriftError) as exc:
        assign_role(
            inv,
            "embedding",
            PolicyConfig(),
            locked_embedding="nomic-embed-text-v1.5",
        )
    assert exc.value.expected_model == "nomic-embed-text-v1.5"
    assert exc.value.available_models == ("mxbai-embed-large",)
    assert exc.value.issue.code == "embedding_model_drift"


def test_missing_chat_or_embedding_raises_setup_error_with_recommendations() -> None:
    emb_only = build_inventory(_catalog("nomic-embed-text-v1.5"))
    with pytest.raises(ModelSetupError) as exc:
        assign_role(emb_only, "chat", PolicyConfig())
    assert exc.value.issue.code == "no_chat_model"
    assert exc.value.issue.recommended_models == CURATED_CHAT_PATTERNS

    chat_only = build_inventory(_catalog("qwen3-14b"))
    with pytest.raises(ModelSetupError) as exc2:
        assign_role(chat_only, "embedding", PolicyConfig())
    assert exc2.value.issue.code == "no_embedding_model"
    assert exc2.value.issue.recommended_models == CURATED_EMBEDDING_PATTERNS


def test_evaluate_readiness_structured_requires_observed_tool_use_or_canary() -> None:
    bare = build_inventory(_catalog("qwen3-14b"))
    assert evaluate_readiness(bare, "structured", PolicyConfig()).ready is False
    assert evaluate_readiness(bare, "structured", PolicyConfig(), canary_ok=True).ready is True

    observed_ok = build_inventory(
        _catalog(
            "qwen3-14b",
            metadata={"qwen3-14b": WireMetadata(capabilities=frozenset({CAPABILITY_TOOL_USE}), capabilities_observed=True)},
        )
    )
    assert evaluate_readiness(observed_ok, "structured", PolicyConfig()).ready is True

    observed_no = build_inventory(
        _catalog(
            "tiny-chat",
            metadata={"tiny-chat": WireMetadata(capabilities=frozenset(), capabilities_observed=True)},
        )
    )
    assert evaluate_readiness(observed_no, "structured", PolicyConfig(), canary_ok=True).ready is False


def test_build_setup_report_surfaces_actionable_issues() -> None:
    report = build_setup_report(
        chat_catalog=None,
        chat_inventory=(),
        embed_catalog=None,
        embed_inventory=(),
        policy=PolicyConfig(),
        locked_embedding=None,
        cloud_configured=False,
        cloud_only=False,
        sweep_verdict=evaluate_readiness(None, "structured", PolicyConfig()),
    )
    assert report.ready is False
    assert report.chat.status == "unreachable"
    assert report.issues[0].code == "no_local_server"


def test_resolve_embedding_spec_and_format_across_all_families() -> None:
    from app.model_policy import format_embedding_inputs, resolve_embedding_spec

    nomic = resolve_embedding_spec("text-embedding-nomic-embed-text-v1.5")
    assert nomic.family == "nomic"
    assert format_embedding_inputs(["hello"], nomic, purpose="document") == ["search_document: hello"]
    assert format_embedding_inputs(["hello"], nomic, purpose="query") == ["search_query: hello"]
    assert format_embedding_inputs(["search_query: hello"], nomic, purpose="query") == ["search_query: hello"]
    assert format_embedding_inputs(["hello"], nomic, purpose="raw") == ["hello"]

    qwen3 = resolve_embedding_spec("mlx-community/Qwen3-Embedding-0.6B-4bit-DWQ")
    assert qwen3.family == "qwen3-embedding"
    assert qwen3.default_max_tokens == 32768
    assert format_embedding_inputs(["doc"], qwen3, purpose="document") == ["doc"]
    assert format_embedding_inputs(["flank"], qwen3, purpose="query")[0].startswith("Instruct:")

    gemma = resolve_embedding_spec("embeddinggemma:latest")
    assert gemma.family == "embeddinggemma"
    assert format_embedding_inputs(["doc"], gemma, purpose="document") == ["title: none | text: doc"]
    assert format_embedding_inputs(["q"], gemma, purpose="query") == ["task: search result | query: q"]

    bge = resolve_embedding_spec("bge-m3:latest")
    assert bge.family == "bge-m3"
    assert format_embedding_inputs(["x"], bge, purpose="query") == ["x"]

    mxbai = resolve_embedding_spec("mxbai-embed-large")
    assert mxbai.family == "mxbai"
    assert format_embedding_inputs(["q"], mxbai, purpose="query")[0].startswith("Represent this sentence")

    e5_inst = resolve_embedding_spec("intfloat/multilingual-e5-large-instruct")
    assert e5_inst.family == "e5-instruct"
    assert format_embedding_inputs(["q"], e5_inst, purpose="query")[0].startswith("Instruct:")

    e5 = resolve_embedding_spec("intfloat/e5-large-v2")
    assert e5.family == "e5"
    assert format_embedding_inputs(["d"], e5, purpose="document") == ["passage: d"]
    assert format_embedding_inputs(["q"], e5, purpose="query") == ["query: q"]

    plain = resolve_embedding_spec("custom-embedder-v1")
    assert plain.family == "plain"
    assert format_embedding_inputs(["x"], plain, purpose="query") == ["x"]
