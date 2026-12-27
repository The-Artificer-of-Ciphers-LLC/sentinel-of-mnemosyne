"""Tests for Music module Docker /run/secrets loading."""
from app import config as music_config


def test_settings_loads_docker_secrets_without_env(monkeypatch) -> None:
    monkeypatch.delenv("SENTINEL_API_KEY", raising=False)
    monkeypatch.delenv("OBSIDIAN_API_KEY", raising=False)
    monkeypatch.delenv("LISTENBRAINZ_TOKEN", raising=False)
    monkeypatch.delenv("DISCOGS_TOKEN", raising=False)
    fake_secrets = {
        "sentinel_api_key": "secret-sentinel-key",
        "obsidian_api_key": "secret-obsidian-key",
        "listenbrainz_token": "secret-lb-token",
        "discogs_token": "secret-discogs-token",
    }
    monkeypatch.setattr(
        music_config,
        "_read_secret",
        lambda name, env_fallback="": fake_secrets.get(name, env_fallback),
    )

    loaded = music_config.Settings(_env_file=None)
    assert loaded.sentinel_api_key == "secret-sentinel-key"
    assert loaded.obsidian_api_key == "secret-obsidian-key"
    assert loaded.listenbrainz_token == "secret-lb-token"
    assert loaded.discogs_token == "secret-discogs-token"
    assert loaded.music_listenbrainz_enabled is False
    assert loaded.listenbrainz_poll_interval_seconds == 300
    assert loaded.music_discogs_enabled is False


def test_settings_falls_back_to_env_when_secret_missing(monkeypatch) -> None:
    monkeypatch.setenv("SENTINEL_API_KEY", "env-sentinel-key")
    monkeypatch.setenv("OBSIDIAN_API_KEY", "env-obsidian-key")
    monkeypatch.setenv("LISTENBRAINZ_TOKEN", "env-lb-token")
    monkeypatch.setenv("DISCOGS_TOKEN", "env-discogs-token")
    monkeypatch.setattr(music_config, "_read_secret", lambda name, env_fallback="": env_fallback)

    loaded = music_config.Settings(_env_file=None)
    assert loaded.sentinel_api_key == "env-sentinel-key"
    assert loaded.obsidian_api_key == "env-obsidian-key"
    assert loaded.listenbrainz_token == "env-lb-token"
    assert loaded.discogs_token == "env-discogs-token"


async def test_register_with_retry_uses_settings_sentinel_key(monkeypatch) -> None:
    from unittest.mock import AsyncMock, MagicMock

    from app import main as music_main

    monkeypatch.delenv("SENTINEL_API_KEY", raising=False)
    monkeypatch.setattr(music_main.settings, "sentinel_api_key", "docker-secret-key")
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    client = AsyncMock()
    client.post = AsyncMock(return_value=resp)

    await music_main._register_with_retry(client)
    _, kwargs = client.post.call_args
    assert kwargs["headers"]["X-Sentinel-Key"] == "docker-secret-key"
