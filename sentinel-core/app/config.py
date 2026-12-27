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
    # Canonical OpenAI-compatible runtime settings (ADR-0009)
    ai_base_url: str | None = None
    ai_api_key: str = ""
    ai_model: str | None = None
    ai_fallback_base_url: str | None = None
    ai_fallback_api_key: str = ""
    ai_fallback_model: str | None = None
    cloud_fallback: bool = True
    model_strict_disambiguation: bool = False
    embeddings_sidecar_url: str = "http://sentinel-embeddings:8081/v1"
    judge_base_url: str | None = None
    judge_api_key: str = ""
    judge_model: str | None = None
    judge_negative_ttl_seconds: float = 15.0
    judge_max_auto_escalations: int = 1

    # Legacy vendor settings (kept for .env backward compatibility; resolved in
    # resolve_runtime_endpoints() with deprecation warnings when explicitly set).
    lmstudio_base_url: str = "http://host.docker.internal:1234/v1"
    sentinel_api_key: str  # Required — no default. Startup fails fast if missing.
    model_name: str = "google/gemma-4-31b"
    embedding_model: str = ""
    embedding_base_url: str = ""
    embedding_api_key: str = ""  # optional — only if the embeddings backend requires auth
    log_level: str = "INFO"
    obsidian_api_url: str = "http://host.docker.internal:27123"  # HTTP mode (port 27123, not 27124)
    obsidian_api_key: str = ""  # blank = no Authorization header sent

    ai_provider: Literal["lmstudio", "claude", "ollama", "llamacpp", "mlx-serve"] = "lmstudio"
    ai_fallback_provider: Literal["lmstudio", "claude", "ollama", "llamacpp", "mlx-serve", "none"] = "none"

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
            "ai_api_key": "ai_api_key",
            "ai_fallback_api_key": "ai_fallback_api_key",
            "lmstudio_api_key": "lmstudio_api_key",
            "llamacpp_api_key": "llamacpp_api_key",
            "mlx_serve_api_key": "mlx_serve_api_key",
            "embedding_api_key": "embedding_api_key",
            "judge_api_key": "judge_api_key",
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

    # Channel-scoped personalities & bindings persistence path
    channel_bindings_path: str = "data/channel_bindings.json"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def resolve_runtime_endpoints(self) -> dict[str, Any]:
        """Translate canonical + explicitly-set legacy env vars into normalized endpoint settings.

        Untouched legacy defaults do NOT override ``ai_base_url=None``, preserving
        zero-config local port auto-probing for new installs.
        """
        import logging  # noqa: PLC0415

        log = logging.getLogger(__name__)
        fields_set = self.model_fields_set

        ai_base_url = self.ai_base_url
        ai_api_key = self.ai_api_key
        ai_model = self.ai_model or self.model_preferred
        cloud_only = False

        if ai_base_url is None and "ai_provider" in fields_set:
            if self.ai_provider == "claude":
                cloud_only = True
            elif self.ai_provider == "ollama":
                ai_base_url = self.ollama_base_url
                ai_model = ai_model or (self.ollama_model if "ollama_model" in fields_set else None)
            elif self.ai_provider == "llamacpp":
                ai_base_url = self.llamacpp_base_url
                ai_api_key = ai_api_key or self.llamacpp_api_key
                ai_model = ai_model or (self.llamacpp_model if "llamacpp_model" in fields_set else None)
            elif self.ai_provider == "mlx-serve":
                ai_base_url = self.mlx_serve_base_url
                ai_api_key = ai_api_key or self.mlx_serve_api_key
                ai_model = ai_model or (self.mlx_serve_model if "mlx_serve_model" in fields_set else None)
            elif self.ai_provider == "lmstudio":
                ai_base_url = self.lmstudio_base_url
                ai_api_key = ai_api_key or self.lmstudio_api_key
            log.warning(
                "AI_PROVIDER=%r is deprecated (ADR-0009); set AI_BASE_URL directly instead.",
                self.ai_provider,
            )
        elif ai_base_url is None:
            for legacy_attr, key_attr in (
                ("lmstudio_base_url", "lmstudio_api_key"),
                ("ollama_base_url", ""),
                ("llamacpp_base_url", "llamacpp_api_key"),
                ("mlx_serve_base_url", "mlx_serve_api_key"),
            ):
                if legacy_attr in fields_set:
                    ai_base_url = getattr(self, legacy_attr)
                    if key_attr and not ai_api_key:
                        ai_api_key = getattr(self, key_attr, "")
                    log.warning(
                        "%s is deprecated (ADR-0009); set AI_BASE_URL instead.",
                        legacy_attr.upper(),
                    )
                    break

        if "model_name" in fields_set and not ai_model:
            ai_model = self.model_name

        embedding_base_url = self.embedding_base_url or None
        embedding_api_key = self.embedding_api_key or ai_api_key
        embedding_model = self.embedding_model or None

        cloud_fallback_active = bool(
            self.cloud_fallback
            and (
                bool(self.anthropic_api_key)
                or bool(self.ai_fallback_base_url)
                or self.ai_fallback_provider != "none"
            )
        )
        if "ai_fallback_provider" in fields_set and self.ai_fallback_provider == "none":
            cloud_fallback_active = False

        return {
            "ai_base_url": ai_base_url,
            "ai_api_key": ai_api_key,
            "ai_model": ai_model,
            "embedding_base_url": embedding_base_url,
            "embedding_api_key": embedding_api_key,
            "embedding_model": embedding_model,
            "cloud_only": cloud_only,
            "cloud_fallback_active": cloud_fallback_active,
        }

    def to_policy_config(self) -> Any:
        """Build a pure ``PolicyConfig`` from these settings."""
        from app.model_policy import PolicyConfig  # noqa: PLC0415

        resolved = self.resolve_runtime_endpoints()
        task_pins: dict[str, str] = {}
        if self.model_task_chat:
            task_pins["chat"] = self.model_task_chat
        if self.model_task_structured:
            task_pins["structured"] = self.model_task_structured
        if self.model_task_fast:
            task_pins["fast"] = self.model_task_fast

        offline_fallback: str | None = None
        if resolved["cloud_only"]:
            offline_fallback = self.claude_model
        elif "model_name" in self.model_fields_set or not self.model_auto_discover:
            offline_fallback = self.model_name

        return PolicyConfig(
            preferred_model=resolved["ai_model"],
            task_pins=task_pins,
            embedding_pin=resolved["embedding_model"],
            context_cap=self.model_context_cap,
            ttl_seconds=self.model_ttl_seconds,
            offline_fallback_model=offline_fallback,
            strict_disambiguation=self.model_strict_disambiguation,
        )


settings = Settings()
