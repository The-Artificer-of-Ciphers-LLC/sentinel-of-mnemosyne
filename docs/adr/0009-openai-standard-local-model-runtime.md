# ADR-0009 — Standard OpenAI-Compatible Local Model Runtime

**Status:** accepted — implemented in `sentinel-core/app/model_policy.py`, `sentinel-core/app/clients/openai_wire.py`, and `sentinel-core/app/model_runtime.py`
**Date:** 2026-12-26
**Related:** ADR-0004 (Semantic recall), ADR-0007 (Request-time `ActiveModel` seam)

---

## Context

Even after ADR-0007 unified request-time resolution behind `ActiveModel`, local model support remained vendored-in and fragmented across four places:

1. **`app/config.py`** defined `ai_provider: Literal["lmstudio", "claude", "ollama", "llamacpp", "mlx-serve"]` alongside 14+ vendor-specific environment variables (`LMSTUDIO_*`, `OLLAMA_*`, `LLAMACPP_*`, `MLX_SERVE_*`).
2. **`app/model.py`** maintained three separate local `ModelSource` adapters (`LMStudioModelSource`, `LlamaCppModelSource`, `MlxServeModelSource`), had no Ollama discovery, and raised `ModelSelectorError` whenever more than one model was loaded or reported unless the operator manually pinned IDs.
3. **`app/composition.py`** unconditionally wired `active_model` to LM Studio, constructed a second `primary_model` for `llamacpp`/`mlx-serve`, and built a 5-entry `provider_map` of `LiteLLMProvider`.
4. **`app/clients/embeddings.py`** and **`app/services/model_selector.py`** hardcoded LM Studio URLs, dummy `"lm-studio"` API keys, `"Load via lms load..."` error messages, and `/api/v0/models` probes.

Meanwhile, LM Studio (`:1234/v1`), Ollama (`:11434/v1`), `llama.cpp` (`llama-server`, `:8080/v1`), and `mlx-serve` (`:11234/v1` / `:8000/v1`) all implement the standard OpenAI REST wire contract: `GET /v1/models`, `POST /v1/chat/completions`, and `POST /v1/embeddings`.

For non-technical users, plug-and-play setup requires pointing Sentinel at a single standard OpenAI URL (or zero config when running locally) and having Sentinel discover available models, separate chat vs. embedding models, auto-assign roles cleanly, and surface plain-English setup recommendations when a model is missing—without vendor-specific configuration or ambiguity crashes.

---

## Decision

Replace the vendored local-model layer with one deep runtime module (`ModelRuntime` in `app/model_runtime.py`) backed by a pure in-process policy module (`app/model_policy.py`) and three narrow ports:

- **`OpenAIWirePort`** (`app/clients/openai_wire.py`) — single OpenAI HTTP wire adapter (`HttpOpenAIWireAdapter` over `httpx.AsyncClient` in production, `StaticOpenAIWireAdapter` / fakes in tests) handling `/v1/models`, `/v1/chat/completions`, `/v1/embeddings`, and cached structured-capability canary probes.
- **`EmbeddingLockPort`** (`VaultEmbeddingLock` in `app/model_runtime.py`) — reads and records the active embedding model bound to `ops/sweeps/embedding-index.json`.
- **`CloudCompletionPort`** (`LiteLLMCloudAdapter` in `app/clients/openai_wire.py`) — confines `litellm` / Anthropic strictly to cloud fallback (or `AI_PROVIDER=claude` legacy primary) and optional `AI_FALLBACK_BASE_URL` OpenAI endpoints.

### Seven Load-Bearing Decisions

1. **Direct `httpx` on the local OpenAI wire.**
   All local OpenAI-compatible traffic (`list_models`, `chat_complete`, `create_embeddings`) routes directly through `HttpOpenAIWireAdapter` over the shared `httpx.AsyncClient`, eliminating `openai/` and `ollama/` LiteLLM prefix mangling, dummy `"lm-studio"` API keys, and duplicate HTTP connection pools. `litellm` is retained solely in `LiteLLMCloudAdapter` for non-OpenAI cloud APIs (Anthropic Claude).

2. **Zero-config concurrent local port auto-probing + 1-URL override.**
   When `AI_BASE_URL` is unset (and no legacy vendor URL is explicitly set), `HttpOpenAIWireAdapter` concurrently probes `:1234/v1`, `:11434/v1`, `:11234/v1`, `:8000/v1`, and `:8080/v1` (using `host.docker.internal` inside Docker or `127.0.0.1` natively, 1.5s connect timeout). It latches the first reachable server listing at least one model (falling back to the first reachable server if none have models loaded). Setting `AI_BASE_URL` overrides probing immediately, and `EMBEDDING_BASE_URL` optionally splits embeddings onto a second OpenAI server (e.g., a dedicated `llama-server` embeddings port).

3. **Opportunistic internal enrichment behind `HttpOpenAIWireAdapter`.**
   Standard `GET /v1/models` is the only required endpoint. Internally, `HttpOpenAIWireAdapter` opportunistically enriches models with server-specific metadata when available—LM Studio (`/api/v1/models` → `/api/v0/models`), `llama.cpp` (`/props`), and Ollama (`/api/ps` + `/api/show`)—memoizing the detected dialect per `api_base` and silently absorbing 404/timeout responses. This never leaks into user configuration or caller interfaces.

4. **Plug-and-play deterministic auto-assignment with zero phantom IDs.**
   Models are partitioned into `chat` vs. `embedding` using explicit metadata first and deterministic name markers (`embed`, `bge-`, `e5-`, `gte-`, `minilm`, `mxbai`, `nomic-embed`, `snowflake-arctic-embed`, `jina-embeddings`) second. Within the `loaded` tier (falling back to `reported` when empty), `assign_role()` selects deterministically:
   1. Explicit per-task pin (`MODEL_TASK_*`) if present on the server
   2. Explicit global pin (`AI_MODEL` / `MODEL_PREFERRED`) if present on the server
   3. Last-known-good for that role (prevents mid-session oscillation when a new model is downloaded)
   4. Sole surviving candidate
   5. Curated preferred-model tie-breaker (`qwen3`, `gemma-4`, `qwen2.5`, `llama-3` for chat; `nomic-embed-text-v1.5`, `nomic-embed-text`, `mxbai-embed-large`, `bge-m3` for embeddings) → capability fit (`tool_use` for `structured`) → context window size (largest for `chat`, smallest for `fast`) → lexicographic ID.

   Live servers never receive phantom IDs from config. When no eligible model exists, `SetupReport` / `ModelSetupError` surfaces plain-English `SetupIssue` recommendations listing the curated preferred models. Power users who want strict refusal on multi-model ambiguity can set `MODEL_STRICT_DISAMBIGUITY=true`.

5. **Embedding index safety lock (ADR-0004 / ADR-0007 Decision 5).**
   On a fresh vault with no `ops/sweeps/embedding-index.json` (and no `EMBEDDING_MODEL` pin), Sentinel auto-selects an embedding model and records it on first successful embed. Once locked, `resolve("embedding")` requires an exact bare-ID match; if the server no longer serves that model, Sentinel raises `EmbeddingModelDriftError` (and reports `embedding_model_drift` in `SetupReport`) with reload-or-rebuild instructions rather than silently corrupting vector recall.

6. **Vendor-agnostic fail-closed sweep readiness gate.**
   `ModelRuntime.is_ready("structured")` always bypasses the 60s TTL cache and never raises. When a server reports observed capabilities (`capabilities_observed=True`), it checks `tool_use` directly; when a bare `/v1/models` server omits capability metadata, it runs a single cached tiny JSON-schema canary completion on `POST /v1/chat/completions`, failing closed (`ready=False`) on any failure.

7. **Seamless legacy `.env` compatibility inside `Settings`.**
   Canonical env vars (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`, `AI_FALLBACK_BASE_URL`, `AI_FALLBACK_API_KEY`, `AI_FALLBACK_MODEL`, `CLOUD_FALLBACK`, `MODEL_STRICT_DISAMBIGUITY`) take precedence. Explicitly set legacy vendor variables (`AI_PROVIDER`, `LMSTUDIO_*`, `OLLAMA_*`, `LLAMACPP_*`, `MLX_SERVE_*`, `MODEL_NAME`) are translated once in `Settings` via `model_fields_set` with a deprecation `WARNING`, while untouched legacy defaults leave `ai_base_url=None` so zero-config auto-probing works out of the box.

---

## Consequences

- Adding any new OpenAI-compatible local or hosted backend (vLLM, Jan, LocalAI, OpenRouter, etc.) requires zero code changes and zero new env vars.
- `app/services/provider_router.py` no longer imports `litellm` directly (and is removed from `test_ai_agnostic_guardrail.py`'s exclusion list).
- Unauthenticated `GET /health` continues to emit only boolean/enum readiness states (`chat_model`, `embedding_model`, `setup_ready`) without leaking URLs or model IDs (`T-42-08`), while authenticated `GET /status` surfaces full `SetupReport` diagnostics.

---

## Addendum — Cross-Platform Embedding Seam & Portable CPU Sidecar

- **Deep family-formatting seam (`EmbeddingSpec` + `purpose`):** `model_policy.resolve_embedding_spec()` and `format_embedding_inputs()` centralize per-family prompt formatting (`nomic`, `bge`, `e5`, `snowflake-arctic`, `qwen3`, `mxbai`, and generic fallback) inside `sentinel-core` for `purpose="document" | "query" | "raw"`. Callers (`vault_sweeper`, `pipeline_orchestrator`, `migration_orchestrator`, `recall`, and external modules via `POST /embeddings`) never concatenate model-specific prefixes.
- **Core-to-Pathfinder model provenance:** `POST /embeddings` returns `model` and `dimensions` alongside `embeddings`, and `modules/pathfinder` records Core's active model rather than assuming a static `RULES_EMBEDDING_MODEL`.
- **Linux host-gateway reachability:** `sentinel-core/compose.yml` declares `extra_hosts: ["host.docker.internal:host-gateway"]` so `host.docker.internal` probing works on Linux Docker Engine as well as Docker Desktop.
- **Optional portable multi-arch CPU sidecar (`--embeddings`):** `services/embeddings/compose.yml` (`profiles: ["embeddings"]`) runs `ghcr.io/ggml-org/llama.cpp:server` (`linux/amd64` + `linux/arm64`) on `:8081`. `ModelRuntime` falls back to `sidecar_wire` (`EMBEDDINGS_SIDECAR_URL`) only when using the shared wire and the primary server has no matching embedding model (or `cloud_only=True`), with a 10s negative cache when stopped and strict `VaultEmbeddingLock` enforcement across both wires.
