"""Pure in-process model policy, classification, role assignment, and setup reporting (ADR-0009).

Category 1 module: zero I/O, zero HTTP/SDK imports, deterministic and
synchronously testable.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterable, Literal, Mapping, Sequence

from app.errors import (
    EmbeddingModelDriftError,
    ModelSelectorError,
    ModelSetupError,
)

logger = logging.getLogger(__name__)

ModelRole = Literal["chat", "structured", "fast", "embedding"]
ModelKind = Literal["chat", "embedding", "judge"]
EmbeddingPurpose = Literal["document", "query", "raw"]
ContextSource = Literal["loaded_context_length", "max_context_length", "declared_default"]
EndpointOrigin = Literal["configured", "auto_discovered", "static", "cloud", "none"]
RuntimeMode = Literal["local", "local_with_cloud_fallback", "cloud_only", "unconfigured"]

DECLARED_DEFAULT_CONTEXT_WINDOW = 4096
DEFAULT_TTL_SECONDS = 60.0
DECLARED_TOKENIZER_ENCODING = "cl100k_base"

CAPABILITY_TOOL_USE = "tool_use"
CAPABILITY_VISION = "vision"

CONTEXT_SOURCE_LOADED = "loaded_context_length"
CONTEXT_SOURCE_MAX = "max_context_length"
CONTEXT_SOURCE_DECLARED = "declared_default"

CURATED_CHAT_PATTERNS: tuple[str, ...] = (
    "qwen3",
    "gemma-4",
    "qwen2.5",
    "llama-3",
)

CURATED_JUDGE_PATTERNS: tuple[str, ...] = (
    "granite-guardian-4",
    "granite-guardian-3",
    "granite-guardian",
)

JUDGE_NAME_MARKERS: tuple[str, ...] = (
    "granite-guardian",
    "guardian-",
    "llama-guard",
    "shieldgemma",
)

CURATED_EMBEDDING_PATTERNS: tuple[str, ...] = (
    "nomic-embed-text-v1.5",
    "nomic-embed-text",
    "qwen3-embedding",
    "bge-m3",
    "embeddinggemma",
    "mxbai-embed-large",
)

EMBEDDING_NAME_MARKERS: tuple[str, ...] = (
    "embed",
    "bge-",
    "e5-",
    "gte-",
    "minilm",
    "mxbai",
    "nomic-embed",
    "snowflake-arctic-embed",
    "jina-embeddings",
)

EMBEDDING_TYPES: frozenset[str] = frozenset({"embedding", "embeddings"})

_LITELLM_PROVIDER_PREFIXES: tuple[str, ...] = (
    "openai/",
    "ollama/",
    "anthropic/",
    "azure/",
    "bedrock/",
    "cohere/",
    "gemini/",
    "groq/",
    "huggingface/",
    "mistral/",
    "perplexity/",
    "replicate/",
    "together_ai/",
    "vertex_ai/",
)

TASK_CAPABILITY_REQUIREMENTS: dict[str, frozenset[str]] = {
    "chat": frozenset(),
    "structured": frozenset({CAPABILITY_TOOL_USE}),
    "fast": frozenset(),
    "embedding": frozenset(),
}


def normalize_openai_base_url(base_url: str) -> str:
    """Return ``base_url`` normalized to end with ``/v1`` (no trailing slash)."""
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        return cleaned
    if not cleaned.endswith("/v1"):
        cleaned = f"{cleaned}/v1"
    return cleaned


def strip_provider_prefix(model_id: str) -> str:
    """Strip a leading provider tag while preserving HuggingFace ``org/model`` namespaces."""
    for prefix in _LITELLM_PROVIDER_PREFIXES:
        if model_id.startswith(prefix):
            return model_id[len(prefix):]
    return model_id


def prefix_openai_model(model_id: str) -> str:
    """Ensure an ``openai/`` prefix for LiteLLM compatibility without mangling HF IDs."""
    if not model_id:
        return model_id
    if model_id.startswith(_LITELLM_PROVIDER_PREFIXES):
        return model_id
    return f"openai/{model_id}"


def positive_int(value: Any) -> int | None:
    """Return ``value`` as a positive int, or None. Booleans are not ints here."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value > 0 else None


def resolve_context_window(
    loaded_window: Any, max_window: Any, *, model_id: str
) -> tuple[int, ContextSource]:
    """Three-rung context window ladder: loaded -> max -> declared 4096."""
    resolved = positive_int(loaded_window)
    if resolved is not None:
        return resolved, CONTEXT_SOURCE_LOADED
    resolved = positive_int(max_window)
    if resolved is not None:
        return resolved, CONTEXT_SOURCE_MAX
    logger.debug(
        "Context window for %s: %d tokens (resolved from %s)",
        model_id,
        DECLARED_DEFAULT_CONTEXT_WINDOW,
        CONTEXT_SOURCE_DECLARED,
    )
    return DECLARED_DEFAULT_CONTEXT_WINDOW, CONTEXT_SOURCE_DECLARED


@dataclass(frozen=True)
class WireModel:
    """Normalized record from standard ``GET /v1/models``."""

    id: str
    owned_by: str = ""
    raw_extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WireMetadata:
    """Optional enrichment facts for a discovered model (never required)."""

    loaded: bool | None = None
    kind: ModelKind | None = None
    loaded_context_length: int | None = None
    max_context_length: int | None = None
    capabilities: frozenset[str] = frozenset()
    capabilities_observed: bool = False
    reasoning: Any | None = None
    family: str = ""
    concurrency_slots: int | None = None


@dataclass(frozen=True)
class WireCatalog:
    """Snapshot returned by an ``OpenAIWirePort.list_models()`` call."""

    base_url: str | None
    origin: EndpointOrigin
    models: tuple[WireModel, ...] = ()
    metadata: Mapping[str, WireMetadata] = field(default_factory=dict)
    live: bool = True


@dataclass(frozen=True)
class TokenLogprob:
    """Single generated token with optional top-K logprob alternatives."""

    token: str
    logprob: float
    top_logprobs: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class RawCompletion:
    """Server-agnostic completion payload returned by ``chat_complete_raw``."""

    content: str
    reasoning_content: str = ""
    logprobs: tuple[TokenLogprob, ...] = ()
    finish_reason: str | None = None


@dataclass(frozen=True)
class JudgeSpec:
    """Pure family-level BYOC judge prompt, sampling, and score-parsing contract."""

    family: str
    format_id: str
    supports_think: bool
    supports_logprobs: bool
    supports_documents: bool
    yes_tokens: frozenset[str]
    no_tokens: frozenset[str]
    default_max_tokens_fast: int
    default_max_tokens_think: int
    default_max_context: int


def resolve_judge_spec(model_id: str, family_hint: str = "") -> JudgeSpec:
    """Resolve the family-level ``JudgeSpec`` for a judge model."""
    haystack = f"{model_id} {family_hint}".lower()
    if "granite-guardian-4" in haystack or "granite4" in haystack:
        return JudgeSpec(
            family="granite-guardian-4",
            format_id="gg4-byoc-v1",
            supports_think=True,
            supports_logprobs=True,
            supports_documents=True,
            yes_tokens=frozenset({"yes", "Yes", "YES"}),
            no_tokens=frozenset({"no", "No", "NO"}),
            default_max_tokens_fast=24,
            default_max_tokens_think=768,
            default_max_context=8192,
        )
    if "granite-guardian-3" in haystack or "granite-guardian" in haystack or "guardian" in haystack:
        return JudgeSpec(
            family="granite-guardian-3",
            format_id="gg3-risk-v1",
            supports_think="3.3" in haystack,
            supports_logprobs=True,
            supports_documents=True,
            yes_tokens=frozenset({"yes", "Yes", "YES"}),
            no_tokens=frozenset({"no", "No", "NO"}),
            default_max_tokens_fast=24,
            default_max_tokens_think=768,
            default_max_context=8192,
        )
    return JudgeSpec(
        family="instruct-judge",
        format_id="instruct-v1",
        supports_think=False,
        supports_logprobs=True,
        supports_documents=False,
        yes_tokens=frozenset({"yes", "Yes", "YES"}),
        no_tokens=frozenset({"no", "No", "NO"}),
        default_max_tokens_fast=32,
        default_max_tokens_think=512,
        default_max_context=8192,
    )


@dataclass(frozen=True)
class EmbeddingSpec:
    """Pure family-level embedding formatting contract."""

    family: str
    format_id: str
    document_prefix: str
    query_prefix: str
    default_max_tokens: int


@dataclass(frozen=True)
class EmbeddingResult:
    """Atomic result of one ``embed_with_metadata()`` call."""

    vectors: list[list[float]]
    model_id: str
    dimensions: int
    family: str
    format_id: str


def resolve_embedding_spec(model_id: str, family_hint: str = "") -> EmbeddingSpec:
    """Resolve the instruction-prefix & context spec for an embedding model."""
    target = f"{family_hint} {strip_provider_prefix(model_id)}".lower()
    if "nomic-embed" in target:
        return EmbeddingSpec(
            family="nomic",
            format_id="nomic-search-v1",
            document_prefix="search_document: ",
            query_prefix="search_query: ",
            default_max_tokens=8192,
        )
    if "qwen3-embedding" in target:
        return EmbeddingSpec(
            family="qwen3-embedding",
            format_id="qwen3-instruct-v1",
            document_prefix="",
            query_prefix=(
                "Instruct: Given a web search query, retrieve relevant passages that answer the query\n"
                "Query:"
            ),
            default_max_tokens=32768,
        )
    if "embeddinggemma" in target:
        return EmbeddingSpec(
            family="embeddinggemma",
            format_id="embeddinggemma-v1",
            document_prefix="title: none | text: ",
            query_prefix="task: search result | query: ",
            default_max_tokens=2048,
        )
    if "bge-m3" in target:
        return EmbeddingSpec(
            family="bge-m3",
            format_id="plain-v1",
            document_prefix="",
            query_prefix="",
            default_max_tokens=8192,
        )
    if "mxbai" in target:
        return EmbeddingSpec(
            family="mxbai",
            format_id="mxbai-v1",
            document_prefix="",
            query_prefix="Represent this sentence for searching relevant passages: ",
            default_max_tokens=512,
        )
    if "e5-" in target and "instruct" in target:
        return EmbeddingSpec(
            family="e5-instruct",
            format_id="e5-instruct-v1",
            document_prefix="",
            query_prefix=(
                "Instruct: Given a web search query, retrieve relevant passages that answer the query\n"
                "Query: "
            ),
            default_max_tokens=512,
        )
    if "e5-" in target:
        return EmbeddingSpec(
            family="e5",
            format_id="e5-v1",
            document_prefix="passage: ",
            query_prefix="query: ",
            default_max_tokens=512,
        )
    return EmbeddingSpec(
        family="plain",
        format_id="plain-v1",
        document_prefix="",
        query_prefix="",
        default_max_tokens=512,
    )


def format_embedding_inputs(
    texts: Sequence[str],
    spec: EmbeddingSpec,
    *,
    purpose: EmbeddingPurpose,
) -> list[str]:
    """Apply family-specific document/query formatting idempotently."""
    if purpose == "raw":
        return list(texts)
    prefix = spec.document_prefix if purpose == "document" else spec.query_prefix
    if not prefix:
        return list(texts)
    return [t if t.startswith(prefix) else f"{prefix}{t}" for t in texts]


@dataclass(frozen=True)
class ModelProfile:
    """Immutable resolved profile for a single completion or embedding call."""

    model_id: str
    litellm_model: str
    api_base: str | None = None
    context_window: int = DECLARED_DEFAULT_CONTEXT_WINDOW
    stop_sequences: tuple[str, ...] = ()
    capabilities: frozenset[str] = frozenset()
    reasoning: Any | None = None
    family: str = ""
    task_kind: str = ""
    context_window_source: str = CONTEXT_SOURCE_DECLARED
    loaded: bool = True
    capabilities_observed: bool = False
    tokenizer_encoding: str = DECLARED_TOKENIZER_ENCODING
    kind: ModelKind = "chat"
    live: bool = True
    embedding_spec: EmbeddingSpec | None = None

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities


@dataclass(frozen=True)
class SetupIssue:
    """Plain-English actionable setup or drift diagnostic."""

    code: Literal[
        "no_local_server",
        "no_chat_model",
        "no_embedding_model",
        "embedding_model_drift",
        "sweep_model_unverified",
    ]
    severity: Literal["error", "warning"]
    summary: str
    recommended_models: tuple[str, ...]
    next_step: str


@dataclass(frozen=True)
class CapabilityStatus:
    """Readiness summary for either chat or embedding capability."""

    status: Literal["ready", "missing", "drift", "unreachable"]
    active_model: str | None = None
    locked_model: str | None = None
    available_models: tuple[str, ...] = ()
    context_window: int | None = None


@dataclass(frozen=True)
class SetupReport:
    """Unified onboarding and runtime health snapshot."""

    ready: bool
    mode: RuntimeMode
    endpoint_url: str | None
    endpoint_origin: EndpointOrigin
    chat: CapabilityStatus
    embeddings: CapabilityStatus
    sweep_ready: bool
    issues: tuple[SetupIssue, ...] = ()


@dataclass(frozen=True)
class ReadinessVerdict:
    """Result of a live fail-closed ``is_ready(role)`` check."""

    ready: bool
    role: ModelRole
    profile: ModelProfile | None = None
    reason: str = ""


@dataclass(frozen=True)
class PolicyConfig:
    """Pure configuration for model selection and safety gates."""

    preferred_model: str | None = None
    task_pins: Mapping[str, str] = field(default_factory=dict)
    embedding_pin: str | None = None
    context_cap: int | None = None
    ttl_seconds: float = DEFAULT_TTL_SECONDS
    offline_fallback_model: str | None = None
    strict_disambiguation: bool = False


def classify_model_kind(
    wire_model: WireModel,
    meta: WireMetadata | None = None,
    *,
    force_embedding: bool = False,
) -> ModelKind:
    """Classify a model as ``chat``, ``embedding``, or ``judge``."""
    if force_embedding:
        return "embedding"
    if meta is not None and meta.kind is not None:
        return meta.kind

    extra = wire_model.raw_extra
    entry_type = str(extra.get("type") or "").lower()
    if entry_type in EMBEDDING_TYPES:
        return "embedding"
    if str(extra.get("object") or "").lower() == "embedding":
        return "embedding"
    if "embedding" in str(extra.get("pipeline") or "").lower():
        return "embedding"

    lowered = wire_model.id.lower()
    if any(marker in lowered for marker in EMBEDDING_NAME_MARKERS):
        return "embedding"
    family_lowered = meta.family.lower() if meta is not None and meta.family else ""
    if any(marker in lowered or marker in family_lowered for marker in JUDGE_NAME_MARKERS):
        return "judge"
    return "chat"


def _extract_inline_metadata(wire_model: WireModel) -> WireMetadata:
    """Extract optional metadata already present on a ``/v1/models`` entry."""
    extra = wire_model.raw_extra
    if not extra:
        return WireMetadata()

    loaded: bool | None = None
    if isinstance(extra.get("loaded"), bool):
        loaded = extra["loaded"]
    elif "state" in extra:
        loaded = extra.get("state") == "loaded"
    elif isinstance(extra.get("loaded_instances"), list):
        loaded = len(extra["loaded_instances"]) > 0

    meta_block = extra.get("meta")
    loaded_win = (
        extra.get("loaded_context_length")
        or extra.get("context_length")
    )
    max_win = (
        (meta_block.get("n_ctx_train") if isinstance(meta_block, Mapping) else None)
        or extra.get("max_context_length")
        or extra.get("max_model_len")
    )

    caps: set[str] = set()
    caps_observed = False
    raw_caps = extra.get("capabilities")
    if isinstance(raw_caps, Mapping):
        caps_observed = True
        if any(raw_caps.get(k) for k in ("trained_for_tool_use", "tool_use", "tools", "function_calling")):
            caps.add(CAPABILITY_TOOL_USE)
        if raw_caps.get("vision"):
            caps.add(CAPABILITY_VISION)
    elif isinstance(raw_caps, list):
        caps_observed = True
        if CAPABILITY_TOOL_USE in raw_caps:
            caps.add(CAPABILITY_TOOL_USE)
        if CAPABILITY_VISION in raw_caps:
            caps.add(CAPABILITY_VISION)

    family = extra.get("architecture") or extra.get("arch") or extra.get("family") or ""
    return WireMetadata(
        loaded=loaded,
        loaded_context_length=positive_int(loaded_win),
        max_context_length=positive_int(max_win),
        capabilities=frozenset(caps),
        capabilities_observed=caps_observed,
        reasoning=raw_caps.get("reasoning") if isinstance(raw_caps, Mapping) else None,
        family=family if isinstance(family, str) else "",
    )


def _merge_metadata(inline: WireMetadata, enriched: WireMetadata | None) -> WireMetadata:
    if enriched is None:
        return inline
    return WireMetadata(
        loaded=enriched.loaded if enriched.loaded is not None else inline.loaded,
        kind=enriched.kind if enriched.kind is not None else inline.kind,
        loaded_context_length=(
            enriched.loaded_context_length
            if enriched.loaded_context_length is not None
            else inline.loaded_context_length
        ),
        max_context_length=(
            enriched.max_context_length
            if enriched.max_context_length is not None
            else inline.max_context_length
        ),
        capabilities=enriched.capabilities or inline.capabilities,
        capabilities_observed=enriched.capabilities_observed or inline.capabilities_observed,
        reasoning=enriched.reasoning if enriched.reasoning is not None else inline.reasoning,
        family=enriched.family or inline.family,
    )


def build_inventory(
    catalog: WireCatalog,
    *,
    stop_lookup: Callable[[str, str], tuple[str, ...]] = lambda _fam, _id: (),
    force_embedding: bool = False,
) -> tuple[ModelProfile, ...]:
    """Build a deduplicated tuple of ``ModelProfile`` values from a ``WireCatalog``."""
    by_id: dict[str, ModelProfile] = {}
    order: list[str] = []

    for wire_model in catalog.models:
        if not wire_model.id:
            continue
        meta = _merge_metadata(
            _extract_inline_metadata(wire_model),
            catalog.metadata.get(wire_model.id),
        )
        kind = classify_model_kind(wire_model, meta, force_embedding=force_embedding)
        loaded = True if meta.loaded is None else bool(meta.loaded)
        window, source = resolve_context_window(
            meta.loaded_context_length,
            meta.max_context_length,
            model_id=wire_model.id,
        )
        stops = () if kind == "embedding" else stop_lookup(meta.family, wire_model.id)
        emb_spec = resolve_embedding_spec(wire_model.id, meta.family) if kind == "embedding" else None
        profile = ModelProfile(
            model_id=wire_model.id,
            litellm_model=prefix_openai_model(wire_model.id),
            api_base=catalog.base_url,
            context_window=window,
            stop_sequences=stops,
            capabilities=meta.capabilities,
            reasoning=meta.reasoning,
            family=meta.family,
            context_window_source=source,
            loaded=loaded,
            capabilities_observed=meta.capabilities_observed,
            kind=kind,
            live=catalog.live,
            embedding_spec=emb_spec,
        )

        existing = by_id.get(profile.model_id)
        if existing is None:
            by_id[profile.model_id] = profile
            order.append(profile.model_id)
        elif profile.loaded and not existing.loaded:
            by_id[profile.model_id] = profile

    return tuple(by_id[mid] for mid in order)


def _curated_rank(model_id: str, patterns: tuple[str, ...]) -> int:
    lowered = strip_provider_prefix(model_id).lower()
    for idx, pat in enumerate(patterns):
        if pat in lowered:
            return idx
    return len(patterns)


def _apply_context_cap(profile: ModelProfile, context_cap: int | None) -> ModelProfile:
    cap = positive_int(context_cap)
    if cap is None or profile.context_window <= cap:
        return profile
    return replace(profile, context_window=cap)


def _match_by_id(candidates: Sequence[ModelProfile], target: str | None) -> ModelProfile | None:
    if not target:
        return None
    norm = strip_provider_prefix(target)
    for profile in candidates:
        if (
            profile.model_id == target
            or strip_provider_prefix(profile.model_id) == norm
            or profile.litellm_model == target
        ):
            return profile
    return None


def assign_role(
    inventory: Sequence[ModelProfile],
    role: ModelRole,
    policy: PolicyConfig,
    *,
    last_known_good: ModelProfile | None = None,
    locked_embedding: str | None = None,
) -> ModelProfile:
    """Assign the best ``ModelProfile`` for ``role`` from ``inventory``."""
    if role == "embedding":
        return _assign_embedding(
            inventory,
            policy,
            last_known_good=last_known_good,
            locked_embedding=locked_embedding,
        )

    chat_pool = [p for p in inventory if p.kind == "chat"]
    if not chat_pool:
        issue = SetupIssue(
            code="no_chat_model",
            severity="error",
            summary="No chat model is available on your local AI server.",
            recommended_models=CURATED_CHAT_PATTERNS,
            next_step=(
                "Load or pull a chat model (for example "
                f"{', '.join(CURATED_CHAT_PATTERNS[:2])}) in your local AI server."
            ),
        )
        raise ModelSetupError(issue.summary, issue=issue)

    loaded_tier = [p for p in chat_pool if p.loaded]
    tier = loaded_tier if loaded_tier else chat_pool

    required = TASK_CAPABILITY_REQUIREMENTS.get(role, frozenset())
    filtered = [
        p
        for p in tier
        if required.issubset(p.capabilities) or not p.capabilities_observed
    ]
    if not filtered:
        # If strict capability filtering eliminated all models, allow pins to
        # override (with warning), otherwise keep full tier for non-strict fallback.
        filtered = list(tier)

    # 1. Explicit per-task pin
    task_pin = policy.task_pins.get(role)
    pinned = _match_by_id(tier, task_pin)
    if pinned is not None:
        if required and pinned.capabilities_observed and not required.issubset(pinned.capabilities):
            logger.warning(
                "Task pin %r for role=%r lacks %s; honouring operator pin anyway",
                pinned.model_id,
                role,
                ", ".join(sorted(required - pinned.capabilities)),
            )
        return _apply_context_cap(replace(pinned, task_kind=role), policy.context_cap)

    # 2. Global preferred pin
    preferred = _match_by_id(filtered, policy.preferred_model) or _match_by_id(
        tier, policy.preferred_model
    )
    if preferred is not None:
        return _apply_context_cap(replace(preferred, task_kind=role), policy.context_cap)

    # 3. Last-known-good stability
    if last_known_good is not None:
        lkg = _match_by_id(filtered, last_known_good.model_id)
        if lkg is not None:
            return _apply_context_cap(replace(lkg, task_kind=role), policy.context_cap)

    # 4. Sole surviving candidate
    if len(filtered) == 1:
        return _apply_context_cap(replace(filtered[0], task_kind=role), policy.context_cap)

    # 5. Strict disambiguation mode (power-user opt-in)
    if policy.strict_disambiguation:
        raise ModelSelectorError(
            f"{len(filtered)} candidate chat models found for role={role!r} and "
            "MODEL_STRICT_DISAMBIGUITY=true; set AI_MODEL or MODEL_TASK_* to disambiguate."
        )

    # 6. Plug-and-play deterministic tie-breaker:
    #    curated preference -> capability fit -> context window -> lexicographic id
    def _rank_key(p: ModelProfile) -> tuple[int, int, int, str]:
        cap_miss = 0 if required.issubset(p.capabilities) else 1
        curated = _curated_rank(p.model_id, CURATED_CHAT_PATTERNS)
        ctx_score = p.context_window if role == "fast" else -p.context_window
        return (cap_miss, curated, ctx_score, p.model_id)

    winner = min(filtered, key=_rank_key)
    return _apply_context_cap(replace(winner, task_kind=role), policy.context_cap)


def _assign_embedding(
    inventory: Sequence[ModelProfile],
    policy: PolicyConfig,
    *,
    last_known_good: ModelProfile | None = None,
    locked_embedding: str | None = None,
) -> ModelProfile:
    embed_pool = [p for p in inventory if p.kind == "embedding"]
    available_ids = tuple(p.model_id for p in embed_pool)
    anchor = strip_provider_prefix(locked_embedding) if locked_embedding else None
    if not anchor and policy.embedding_pin:
        anchor = strip_provider_prefix(policy.embedding_pin)

    if anchor:
        matched = _match_by_id(embed_pool, anchor)
        if matched is None and not embed_pool:
            # Some servers (e.g. a dedicated llama-server --embedding) report a
            # generic model id without "embed" in its name; check full inventory
            # for an exact anchor match before declaring drift.
            matched = _match_by_id(inventory, anchor)
        if matched is not None:
            return replace(matched, task_kind="embedding")
        issue = SetupIssue(
            code="embedding_model_drift",
            severity="error",
            summary=(
                f"Your vault's semantic index is locked to {anchor!r}, which is not "
                "loaded on the embedding server."
            ),
            recommended_models=(anchor,),
            next_step=(
                f"Reload {anchor!r} in your local AI server, or run a fresh "
                "embedding index rebuild if you intend to switch embedding models."
            ),
        )
        raise EmbeddingModelDriftError(
            anchor,
            available_ids,
            issue=issue,
            message=issue.summary,
        )

    if not embed_pool:
        issue = SetupIssue(
            code="no_embedding_model",
            severity="error",
            summary="No embedding model was found on your local AI server.",
            recommended_models=CURATED_EMBEDDING_PATTERNS,
            next_step=(
                "Load or pull an embedding model (for example "
                f"{', '.join(CURATED_EMBEDDING_PATTERNS[:2])}) on your AI server, "
                "or start the portable CPU embeddings sidecar with "
                "`./sentinel.sh --embeddings up -d` to enable semantic recall."
            ),
        )
        raise ModelSetupError(issue.summary, issue=issue)

    loaded_tier = [p for p in embed_pool if p.loaded]
    tier = loaded_tier if loaded_tier else embed_pool

    if last_known_good is not None:
        lkg = _match_by_id(tier, last_known_good.model_id)
        if lkg is not None:
            return replace(lkg, task_kind="embedding")

    winner = min(
        tier,
        key=lambda p: (_curated_rank(p.model_id, CURATED_EMBEDDING_PATTERNS), p.model_id),
    )
    return replace(winner, task_kind="embedding")


def evaluate_readiness(
    inventory: Sequence[ModelProfile] | None,
    role: ModelRole,
    policy: PolicyConfig,
    *,
    locked_embedding: str | None = None,
    canary_ok: bool | None = None,
) -> ReadinessVerdict:
    """Fail-closed live readiness check for ``role``."""
    if not inventory:
        return ReadinessVerdict(ready=False, role=role, reason="server_unreachable_or_empty")

    try:
        profile = assign_role(
            inventory,
            role,
            policy,
            locked_embedding=locked_embedding,
        )
    except EmbeddingModelDriftError:
        return ReadinessVerdict(ready=False, role=role, reason="embedding_model_drift")
    except ModelSelectorError as exc:
        return ReadinessVerdict(ready=False, role=role, reason=str(exc))

    if not profile.live:
        return ReadinessVerdict(
            ready=False, role=role, profile=profile, reason="offline_static_profile"
        )

    if role == "structured":
        if profile.capabilities_observed:
            if CAPABILITY_TOOL_USE not in profile.capabilities:
                return ReadinessVerdict(
                    ready=False, role=role, profile=profile, reason="missing_tool_use_capability"
                )
            return ReadinessVerdict(ready=True, role=role, profile=profile, reason="ok")
        if canary_ok is True:
            return ReadinessVerdict(ready=True, role=role, profile=profile, reason="canary_ok")
        return ReadinessVerdict(
            ready=False, role=role, profile=profile, reason="structured_capability_unverified"
        )

    if role == "embedding" and not profile.loaded:
        return ReadinessVerdict(
            ready=False, role=role, profile=profile, reason="embedding_model_not_loaded"
        )

    return ReadinessVerdict(ready=True, role=role, profile=profile, reason="ok")


def build_setup_report(
    *,
    chat_catalog: WireCatalog | None,
    chat_inventory: Sequence[ModelProfile],
    embed_catalog: WireCatalog | None,
    embed_inventory: Sequence[ModelProfile],
    policy: PolicyConfig,
    locked_embedding: str | None,
    cloud_configured: bool,
    cloud_only: bool,
    sweep_verdict: ReadinessVerdict,
) -> SetupReport:
    """Build a complete, plain-English ``SetupReport`` from current discovery state."""
    issues: list[SetupIssue] = []

    if cloud_only:
        mode: RuntimeMode = "cloud_only"
        return SetupReport(
            ready=True,
            mode=mode,
            endpoint_url=None,
            endpoint_origin="cloud",
            chat=CapabilityStatus(status="ready", active_model=policy.offline_fallback_model),
            embeddings=CapabilityStatus(
                status="unreachable" if not embed_inventory else "ready",
                locked_model=locked_embedding or policy.embedding_pin,
            ),
            sweep_ready=sweep_verdict.ready,
            issues=(),
        )

    mode = "local_with_cloud_fallback" if cloud_configured else "local"
    endpoint_url = chat_catalog.base_url if chat_catalog else None
    endpoint_origin: EndpointOrigin = chat_catalog.origin if chat_catalog else "none"

    # Chat status
    chat_models = tuple(p.model_id for p in chat_inventory if p.kind == "chat")
    if chat_catalog is None or not chat_catalog.live:
        chat_status = CapabilityStatus(status="unreachable")
        issues.append(
            SetupIssue(
                code="no_local_server",
                severity="error",
                summary="No local OpenAI-compatible AI server responded.",
                recommended_models=CURATED_CHAT_PATTERNS,
                next_step=(
                    "Start LM Studio, Ollama, llama.cpp, or mlx-serve (or set AI_BASE_URL "
                    "in .env to your server's /v1 URL)."
                ),
            )
        )
    else:
        try:
            chosen_chat = assign_role(chat_inventory, "chat", policy)
            chat_status = CapabilityStatus(
                status="ready",
                active_model=chosen_chat.model_id,
                available_models=chat_models,
                context_window=chosen_chat.context_window,
            )
        except ModelSetupError as exc:
            chat_status = CapabilityStatus(status="missing", available_models=chat_models)
            if isinstance(exc.issue, SetupIssue):
                issues.append(exc.issue)
        except ModelSelectorError as exc:
            chat_status = CapabilityStatus(status="missing", available_models=chat_models)
            issues.append(
                SetupIssue(
                    code="no_chat_model",
                    severity="error",
                    summary=str(exc),
                    recommended_models=CURATED_CHAT_PATTERNS,
                    next_step="Set AI_MODEL in .env to select one of the available chat models.",
                )
            )

    # Embedding status
    embed_models = tuple(p.model_id for p in embed_inventory if p.kind == "embedding")
    effective_lock = locked_embedding or policy.embedding_pin
    if embed_catalog is None or not embed_catalog.live:
        embed_status = CapabilityStatus(
            status="unreachable",
            locked_model=effective_lock,
        )
    else:
        try:
            chosen_emb = assign_role(
                embed_inventory,
                "embedding",
                policy,
                locked_embedding=locked_embedding,
            )
            embed_status = CapabilityStatus(
                status="ready",
                active_model=chosen_emb.model_id,
                locked_model=effective_lock,
                available_models=embed_models,
            )
        except EmbeddingModelDriftError as exc:
            embed_status = CapabilityStatus(
                status="drift",
                locked_model=exc.expected_model,
                available_models=embed_models,
            )
            if isinstance(exc.issue, SetupIssue):
                issues.append(exc.issue)
        except ModelSetupError as exc:
            embed_status = CapabilityStatus(
                status="missing",
                locked_model=effective_lock,
                available_models=embed_models,
            )
            if isinstance(exc.issue, SetupIssue):
                issues.append(exc.issue)

    if chat_status.status == "ready" and not sweep_verdict.ready:
        issues.append(
            SetupIssue(
                code="sweep_model_unverified",
                severity="warning",
                summary="Destructive vault sweeps are paused until structured JSON output is verified.",
                recommended_models=CURATED_CHAT_PATTERNS,
                next_step=(
                    "Use a tool-use / JSON-schema capable chat model before running a live vault sweep."
                ),
            )
        )

    return SetupReport(
        ready=chat_status.status == "ready",
        mode=mode,
        endpoint_url=endpoint_url,
        endpoint_origin=endpoint_origin,
        chat=chat_status,
        embeddings=embed_status,
        sweep_ready=sweep_verdict.ready,
        issues=tuple(issues),
    )
