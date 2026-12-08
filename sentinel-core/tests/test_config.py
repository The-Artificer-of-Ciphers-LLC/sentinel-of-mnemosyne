"""Behavioral tests for Settings fields added in plan 41-03 (MEM-06).

All tests construct a real Settings() instance and assert on field values —
they do NOT grep source code or check tautologies.
"""
import pytest

from app.config import Settings


def test_retention_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings() with no env override yields the documented defaults (3 / 2)."""
    # Isolate from any ambient env values so the test is reproducible
    monkeypatch.delenv("RETENTION_HOT_LIMIT", raising=False)
    monkeypatch.delenv("RETENTION_HOT_WINDOW_DAYS", raising=False)
    # sentinel_api_key is required; provide a dummy so Settings() doesn't raise
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    s = Settings()

    assert s.retention_hot_limit == 3
    assert s.retention_hot_window_days == 2


def test_retention_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """RETENTION_HOT_LIMIT / RETENTION_HOT_WINDOW_DAYS override the defaults
    and are coerced to int (not left as strings) by pydantic-settings."""
    monkeypatch.setenv("RETENTION_HOT_LIMIT", "5")
    monkeypatch.setenv("RETENTION_HOT_WINDOW_DAYS", "4")
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    s = Settings()

    assert s.retention_hot_limit == 5
    assert s.retention_hot_window_days == 4
    assert isinstance(s.retention_hot_limit, int)
    assert isinstance(s.retention_hot_window_days, int)


def test_lmstudio_base_url_default_is_docker_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """T-lmstudio-provider-switch: the default must use host.docker.internal (Docker
    host-gateway alias), not bare 'localhost' -- which resolves to the container
    itself, not the host machine running the inference backend. Pinned at
    host.docker.internal:1234 (LM Studio) so a regression to an unreachable
    bare-localhost value fails this test."""
    monkeypatch.delenv("LMSTUDIO_BASE_URL", raising=False)
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    s = Settings()

    assert s.lmstudio_base_url == "http://host.docker.internal:1234/v1"
    assert "localhost" not in s.lmstudio_base_url


def test_ai_provider_rejects_retired_exo_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """AI_PROVIDER=exo (the retired backend) must fail fast at startup with a
    pydantic ValidationError now that ai_provider is a Literal, instead of
    silently degrading to LM Studio."""
    import pydantic

    monkeypatch.setenv("AI_PROVIDER", "exo")
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    with pytest.raises(pydantic.ValidationError):
        Settings()


def test_ai_fallback_provider_accepts_any_provider_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AI_FALLBACK_PROVIDER accepts any configured provider name, not just
    claude/none (D-05) — e.g. lmstudio."""
    monkeypatch.setenv("AI_FALLBACK_PROVIDER", "lmstudio")
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    s = Settings()

    assert s.ai_fallback_provider == "lmstudio"


def test_mlx_serve_and_llamacpp_defaults_and_provider_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """mlx-serve and llamacpp expose Docker-reachable defaults and are valid
    AI_PROVIDER / AI_FALLBACK_PROVIDER values."""
    monkeypatch.delenv("MLX_SERVE_BASE_URL", raising=False)
    monkeypatch.delenv("LLAMACPP_BASE_URL", raising=False)
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")
    monkeypatch.setenv("AI_PROVIDER", "mlx-serve")
    monkeypatch.setenv("AI_FALLBACK_PROVIDER", "llamacpp")

    s = Settings()

    assert s.ai_provider == "mlx-serve"
    assert s.ai_fallback_provider == "llamacpp"
    assert s.mlx_serve_base_url == "http://host.docker.internal:11234/v1"
    assert s.llamacpp_base_url == "http://host.docker.internal:8080/v1"
    assert s.mlx_serve_model == "local-model"
    assert s.llamacpp_model == "local-model"
