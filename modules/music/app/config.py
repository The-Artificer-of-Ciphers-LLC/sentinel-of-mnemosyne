"""Music module configuration — pydantic-settings.

Reads from environment variables (injected by Docker Compose) and .env file.
All env vars are UPPER_CASE. pydantic-settings maps them automatically.

Trimmed to the fields the module actually needs (D-11): no LiteLLM/session/
Discord fields — those are pf2e-only surface this module never touches.
"""
from typing import Any

from pydantic import model_validator
from pydantic_settings import BaseSettings


def _read_secret(name: str, env_fallback: str = "") -> str:
    """Read a Docker secret from /run/secrets/<name>; fall back to env_fallback."""
    path = f"/run/secrets/{name}"
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return env_fallback


class Settings(BaseSettings):
    # Sentinel Core — for startup registration
    sentinel_core_url: str = "http://sentinel-core:8000"
    sentinel_api_key: str  # Required — no default; startup fails fast if missing

    # Obsidian Local REST API — music calls directly via ObsidianClient (D-03)
    # Default: http://host.docker.internal:27123 (Docker → Mac host port 27123)
    obsidian_base_url: str = "http://host.docker.internal:27123"
    obsidian_api_key: str = ""  # blank if Obsidian REST API auth disabled

    # ListenBrainz & Discogs integrations (Wave 1 / v0.6.0)
    music_listenbrainz_enabled: bool = False
    listenbrainz_user: str = ""
    listenbrainz_token: str = ""
    listenbrainz_poll_interval_seconds: int = 300
    music_discogs_enabled: bool = False
    discogs_username: str = ""
    discogs_token: str = ""

    @model_validator(mode="before")
    @classmethod
    def load_secrets(cls, values: Any) -> Any:
        """Populate secret fields from /run/secrets/ files when present."""
        if not isinstance(values, dict):
            return values
        for field_name, secret_name in (
            ("sentinel_api_key", "sentinel_api_key"),
            ("obsidian_api_key", "obsidian_api_key"),
            ("listenbrainz_token", "listenbrainz_token"),
            ("discogs_token", "discogs_token"),
        ):
            file_val = _read_secret(secret_name)
            if file_val:
                values[field_name] = file_val
        return values

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
