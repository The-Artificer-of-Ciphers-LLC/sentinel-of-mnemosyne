"""Tests for stateless HMAC-signed ActionToken encoding and verification."""

import pytest

from action_token import (
    MAX_DISCORD_CUSTOM_ID_BYTES,
    ActionToken,
    TokenExpiredError,
    TokenInvalidError,
    TokenTooLongError,
    derive_signing_secret,
)


def test_action_token_roundtrip_and_size_limit():
    secret = derive_signing_secret(api_key="my-secret")
    token = ActionToken(
        action_id="vault.inbox_classify",
        params={"n": "3"},
        actor_id="12345",
        exp=2000,
    )
    encoded = token.encode(secret)
    assert encoded.startswith("v1|")
    assert len(encoded.encode("utf-8")) <= MAX_DISCORD_CUSTOM_ID_BYTES

    decoded = ActionToken.verify(encoded, secret, now=1500)
    assert decoded == token


def test_action_token_rejects_tamper_wrong_secret_and_expiry():
    secret = b"secret-one"
    token = ActionToken(action_id="pf.session_recap", actor_id="99", exp=1000)
    encoded = token.encode(secret)

    # Tampered character
    tampered = encoded[:-1] + ("A" if encoded[-1] != "A" else "B")
    with pytest.raises(TokenInvalidError):
        ActionToken.verify(tampered, secret, now=500)

    # Wrong secret
    with pytest.raises(TokenInvalidError):
        ActionToken.verify(encoded, b"wrong-secret", now=500)

    # Expired
    with pytest.raises(TokenExpiredError):
        ActionToken.verify(encoded, secret, now=1001)


def test_action_token_rejects_oversized_payload():
    secret = b"secret"
    oversized = ActionToken(action_id="sen.chat", params={"x": "a" * 90})
    with pytest.raises(TokenTooLongError):
        oversized.encode(secret)
