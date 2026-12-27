"""Tests for Music module Docker /run/secrets loading."""
from app import config as music_config


def test_settings_loads_docker_secrets_without_env(monkeypatch) -> None:
    monkeypatch.delenv("SENTINEL_API_KEY", raising=False)
    monkeypatch.delenv("OBSIDIAN_API_KEY", raising=False)
    fake_secrets = {
        "sentinel_api_key": "secret-sentinel-key",
        "obsidian_api_key": "secret-obsidian-key",
    }
    monkeypatch.setattr(
        music_config,
        "_read_secret",
        lambda name, env_fallback="": fake_secrets.get(name, env_fallback),
    )

    loaded = music_config.Settings(_env_file=None)
    assert loaded.sentinel_api_key == "secret-sentinel-key"
    assert loaded.obsidian_api_key == "secret-obsidian-key"


def test_settings_falls_back_to_env_when_secret_missing(monkeypatch) -> None:
    monkeypatch.setenv("SENTINEL_API_KEY", "env-sentinel-key")
    monkeypatch.setenv("OBSIDIAN_API_KEY", "env-obsidian-key")
    monkeypatch.setattr(music_config, "_read_secret", lambda name, env_fallback="": env_fallback)

    loaded = music_config.Settings(_env_file=None)
    assert loaded.sentinel_api_key == "env-sentinel-key"
    assert loaded.obsidian_api_key == "env-obsidian-key"
