"""
Sentinel Core configuration.
All settings loaded from environment variables via pydantic-settings.
Never call os.getenv() directly — use settings singleton instead.

Secret fields (API keys, tokens) are read from /run/secrets/<name> files when running
in Docker. Falls back to environment variables for local development without Docker secrets.
"""
from typing import Any, Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings


def _read_secret(name: str, env_fallback: str = "") -> str:
    """Read a Docker secret from /run/secrets/<name>.
    Falls back to env_fallback value (for local dev without Docker secrets)."""
    path = f"/run/secrets/{name}"
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        return env_fallback


class Settings(BaseSettings):
    # Local OpenAI-compatible inference backend (LM Studio) reached via Docker's
    # host-gateway alias -- NOT "localhost", which inside this container resolves
    # to the container itself rather than the host machine running the backend
    # (T-lmstudio-provider-switch). Override via LMSTUDIO_BASE_URL in .env.
    # The default points at LM Studio on port 1234, which implements
    # POST /v1/embeddings.
    lmstudio_base_url: str = "http://host.docker.internal:1234/v1"
    sentinel_api_key: str  # Required — no default. Startup fails fast if missing.
    # Tracked default kept in sync with the model actually loaded in LM Studio
    # (exo-model-notfound-502). A local backend may advertise more catalog entries
    # than it will actually serve, so this MUST match the loaded model exactly, or
    # override via MODEL_NAME in .env when the loaded model changes.
    model_name: str = "google/gemma-4-31b"
    # LM Studio embedding model id (no provider prefix — `openai/` is added at
    # the litellm call site). Single source of truth: previously duplicated as
    # hardcoded constants in app/clients/embeddings.py and
    # app/services/vault_sweeper.py (260502-1zv D-03).
    embedding_model: str = "text-embedding-nomic-embed-text-v1.5"
    # Embeddings backend — fully independent of the chat `ai_provider` (D-04).
    # Defaults to LM Studio's nomic endpoint on port 1234 (D-01). LM Studio was
    # chosen specifically because the prior local backend never implemented
    # POST /v1/embeddings (see exo-explore/exo#1047, D-02) — that history is
    # why this field exists as its own independently-configurable setting
    # rather than reusing `lmstudio_base_url`. Setting `lmstudio_base_url`
    # (chat-only) does NOT affect this field and vice versa. Override via
    # EMBEDDING_BASE_URL in .env (D-03).
    embedding_base_url: str = "http://host.docker.internal:1234/v1"
    embedding_api_key: str = ""  # optional — only if the embeddings backend requires auth
    log_level: str = "INFO"
    obsidian_api_url: str = "http://host.docker.internal:27123"  # HTTP mode (port 27123, not 27124)
    obsidian_api_key: str = ""  # blank = no Authorization header sent

    # AI provider selection (PROV-01, PROV-02). Literal (not bare str) so a
    # stale/typo'd AI_PROVIDER (e.g. the retired "exo") fails fast at startup
    # with a clear pydantic ValidationError instead of silently degrading to
    # LM Studio at the primary-provider selection call site.
    ai_provider: Literal["lmstudio", "claude", "ollama", "llamacpp", "mlx-serve"] = "lmstudio"
    ai_fallback_provider: Literal["lmstudio", "claude", "ollama", "llamacpp", "mlx-serve", "none"] = "none"  # (D-05)

    # Claude / Anthropic (PROV-02)
    anthropic_api_key: str = ""  # blank = Claude provider disabled
    claude_model: str = "claude-haiku-4-5"  # runtime configurable

    # Ollama (stub — Linux workstation LAN)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:14b"

    # llama.cpp (OpenAI-compatible llama-server)
    llamacpp_base_url: str = "http://host.docker.internal:8080/v1"
    llamacpp_model: str = "local-model"
    llamacpp_api_key: str = ""

    # mlx-serve (Apple Silicon native MLX OpenAI-compatible server, default port 11234)
    mlx_serve_base_url: str = "http://host.docker.internal:11234/v1"
    mlx_serve_model: str = "local-model"
    mlx_serve_api_key: str = ""

    # LM Studio API key (optional — only if LM Studio auth is enabled)
    lmstudio_api_key: str = ""

    # Model auto-discovery (lcl-model-agnostic)
    model_auto_discover: bool = True
    model_preferred: str | None = None
    model_task_chat: str | None = None
    model_task_structured: str | None = None
    model_task_fast: str | None = None

    # Active model seam (ADR-0007).
    #
    # MODEL_CONTEXT_CAP is an operator ceiling applied ON TOP of the resolved
    # context window; it never raises a lower resolved value. It exists because
    # "what the server accepts" and "what produces usable output" are different
    # numbers — a 71936-token context on the 24 GB host drove the model into
    # repetition loops and 200s timeouts. That ceiling is host- and
    # model-specific, so it belongs here rather than in code. Unset = no cap.
    model_context_cap: int | None = None
    # How long a resolved candidate list is trusted before ActiveModel refetches.
    # 60s is ADR decision 1's window: long enough that a 6 Rs pipeline run costs
    # at most one metadata request, short enough that swapping the model in the
    # LM Studio UI is picked up without a restart.
    model_ttl_seconds: float = 60.0

    # Alpaca trading keys (optional — trading module only)
    alpaca_paper_api_key: str = ""
    alpaca_paper_secret_key: str = ""
    alpaca_live_api_key: str = ""
    alpaca_live_secret_key: str = ""

    @model_validator(mode="before")
    @classmethod
    def load_secrets(cls, values: Any) -> Any:
        """Populate secret fields from /run/secrets/ files.
        File value wins over env var; falls back to whatever env var provides."""
        secret_map = {
            "sentinel_api_key": "sentinel_api_key",
            "obsidian_api_key": "obsidian_api_key",
            "lmstudio_api_key": "lmstudio_api_key",
            "llamacpp_api_key": "llamacpp_api_key",
            "mlx_serve_api_key": "mlx_serve_api_key",
            "embedding_api_key": "embedding_api_key",
            "anthropic_api_key": "anthropic_api_key",
            "alpaca_paper_api_key": "alpaca_paper_api_key",
            "alpaca_paper_secret_key": "alpaca_paper_secret_key",
            "alpaca_live_api_key": "alpaca_live_api_key",
            "alpaca_live_secret_key": "alpaca_live_secret_key",
        }
        if not isinstance(values, dict):
            return values
        for field, secret_name in secret_map.items():
            file_val = _read_secret(secret_name)
            if file_val:
                values[field] = file_val
        return values

    # CORS — Foundry VTT / browser interface (Phase 28, MOD-02)
    cors_allow_origins: str = "http://localhost:30000"
    cors_allow_origin_regex: str = r"https://.*\.forge-vtt\.com"

    # Vault sweeper skip-prefix denylist (260427-cza). Any vault path that
    # startswith one of these prefixes is excluded from sweep walks. Defaults
    # cover every module-managed subtree as of 2026-04-27. Override via env
    # SWEEP_SKIP_PREFIXES (JSON list) when a new module mounts a curated dir.
    sweep_skip_prefixes: tuple[str, ...] = (
        "_trash/",
        "pf2e/",            # legacy entry — covered by `mnemosyne/` for the
                            # actual NPC path; kept for defense-in-depth and
                            # to avoid weakening the shipped denylist.
        "mnemosyne/",       # covers mnemosyne/pf2e/, mnemosyne/self/, etc.
        "core/",
        "self/",
        "templates/",
        "archive/",
        "security/",
        "ops/sessions/",
        "ops/sweeps/",
        # D-02 (VAULT-04): inbox/ intentionally REMOVED — first-class embedded
        # staging area; kept out of warm recall via RecallConfig.exclude_prefixes
        # instead. Do NOT re-add "for symmetry" with the module constant.
        ".obsidian/",
        "music/",           # MUS-03: music module's curated vault subtree
    )

    # MEM-06 hot-window retention knobs (D-04).
    # These two fields make RetentionPolicy operator-tunable without a redeploy.
    # Defaults (3 / 2) preserve the "today+yesterday, top-3 sessions" behavior
    # shipped in plan 41-01.  A wider window surfaces more of the operator's own
    # session history; see T-41-06 in the threat model for the negative-value
    # degradation note (empty-slice, never unbounded read).
    retention_hot_limit: int = 3          # env: RETENTION_HOT_LIMIT
    retention_hot_window_days: int = 2    # env: RETENTION_HOT_WINDOW_DAYS

    # Protected-namespace allowlist (40-05 gap closure, MEM-05).
    # Operator-critical paths that the Vault seam REFUSES to relocate or trash.
    # These are NOT the same as sweep_skip_prefixes (which governs PROCESSING):
    # protected_namespaces governs whether a file may EVER be physically moved.
    #
    # Scope decision (round-2 item F, plan 40-05):
    #   sentinel/ — non-negotiable: persona.md crash-loops boot if missing.
    #   self/     — identity context; RecallConfig.self_paths depends on it;
    #               identity-critical even if not boot-halting.
    #   security/ — explicit operator security namespace; already skip-prefix;
    #               protected so a sweep can never accidentally move it.
    # Override via env PROTECTED_NAMESPACES (JSON list) to extend or narrow.
    protected_namespaces: tuple[str, ...] = (
        "sentinel/",   # boot-critical: persona.md absence crash-loops composition.py:424
        "self/",       # identity-critical: self/identity.md is the operator identity context
        "security/",   # operator-curated security namespace: never swept, never moved
        "templates/",  # VAULT-01 (Plan 44-02): note templates must never be moved/trashed —
                       # additive, segment-boundary-matched; cannot weaken the entries above.
        "music/",      # MUS-03: music module's curated vault subtree: never swept, never moved
    )

    # MUS-03 / RCL-01: Opt-in gate for ambient music recall (music-v0.3.0).
    # False (default): "music/" is included in RecallConfig.exclude_prefixes so
    # music notes do not surface in warm Recall. True: "music/" is omitted so
    # embedded music/ notes participate in warm Recall.
    music_ambient_recall_enabled: bool = False  # env: MUSIC_AMBIENT_RECALL_ENABLED

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
