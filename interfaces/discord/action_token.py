"""Stateless HMAC-SHA256-signed action tokens (<= 100 UTF-8 bytes) for Discord components."""

from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Mapping
from urllib.parse import parse_qsl, urlencode

MAX_DISCORD_CUSTOM_ID_BYTES = 100


class TokenError(ValueError):
    """Base error for invalid or oversized action tokens."""


class TokenTooLongError(TokenError):
    """Raised when an encoded token exceeds Discord's 100-byte custom_id cap."""


class TokenInvalidError(TokenError):
    """Raised when a token is malformed or fails HMAC verification."""


class TokenExpiredError(TokenError):
    """Raised when a token's expiration timestamp has passed."""


def derive_signing_secret(explicit_secret: str = "", api_key: str = "") -> bytes:
    """Derive a stable HMAC signing key from explicit config or SENTINEL_API_KEY."""
    if explicit_secret:
        return explicit_secret.encode("utf-8")
    seed = api_key or "sentinel-discord-dev-signing-key"
    return hashlib.pbkdf2_hmac(
        "sha256",
        seed.encode("utf-8"),
        b"sentinel-action-token",
        100_000,
    )


def _sign(payload: str, secret: bytes) -> str:
    digest = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:9]).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class ActionToken:
    """Compact, authenticated action reference carried inside Discord custom_id."""

    action_id: str
    params: Mapping[str, str] = field(default_factory=dict)
    actor_id: str | None = None
    exp: int | None = None

    def encode(self, secret: bytes) -> str:
        """Serialize and HMAC-sign this token, enforcing Discord's 100-byte limit."""
        if not self.action_id or "|" in self.action_id:
            raise TokenInvalidError("action_id must be non-empty and cannot contain '|'")
        sorted_items = sorted((str(k), str(v)) for k, v in self.params.items())
        encoded_params = urlencode(sorted_items)
        actor_part = self.actor_id if self.actor_id is not None else ""
        exp_part = str(self.exp) if self.exp is not None else ""
        payload = f"v1|{self.action_id}|{encoded_params}|a={actor_part}|e={exp_part}"
        sig = _sign(payload, secret)
        token = f"{payload}|{sig}"
        if len(token.encode("utf-8")) > MAX_DISCORD_CUSTOM_ID_BYTES:
            raise TokenTooLongError(
                f"encoded ActionToken exceeds {MAX_DISCORD_CUSTOM_ID_BYTES} bytes "
                f"({len(token.encode('utf-8'))} bytes)"
            )
        return token

    @classmethod
    def verify(cls, raw: str, secret: bytes, *, now: int) -> "ActionToken":
        """Verify HMAC signature and expiry, returning the decoded ActionToken."""
        if not raw or "|" not in raw:
            raise TokenInvalidError("malformed action token")
        payload, _, sig = raw.rpartition("|")
        parts = payload.split("|")
        if len(parts) != 5 or parts[0] != "v1":
            raise TokenInvalidError("unsupported token version or structure")
        expected_sig = _sign(payload, secret)
        if not hmac.compare_digest(sig, expected_sig):
            raise TokenInvalidError("invalid action token signature")

        _, action_id, encoded_params, actor_field, exp_field = parts
        if not action_id or not actor_field.startswith("a=") or not exp_field.startswith("e="):
            raise TokenInvalidError("malformed token metadata")

        actor_raw = actor_field[2:]
        actor_id = actor_raw if actor_raw else None

        exp_raw = exp_field[2:]
        if exp_raw:
            try:
                exp: int | None = int(exp_raw)
            except ValueError as exc:
                raise TokenInvalidError("invalid token expiration") from exc
            if now > exp:
                raise TokenExpiredError("action token has expired")
        else:
            exp = None

        params = dict(parse_qsl(encoded_params, keep_blank_values=True))
        return cls(action_id=action_id, params=params, actor_id=actor_id, exp=exp)
