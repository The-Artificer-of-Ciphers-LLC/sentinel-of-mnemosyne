"""Tests for SentinelCoreClient — shared HTTP client used by all interfaces."""
import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock

from shared.sentinel_client import SentinelCoreClient


@pytest.fixture
def client():
    return SentinelCoreClient(
        base_url="http://sentinel-core:8000",
        api_key="test-secret-key",
        timeout=10.0,
    )


async def test_send_message_success(client):
    """200 response with {"content": "AI reply"} returns "AI reply"."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"content": "AI reply"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    result = await client.send_message("user1", "hello", mock_http)
    assert result == "AI reply"
    mock_http.post.assert_called_once()
    assert mock_http.post.call_args.args == ("http://sentinel-core:8000/message",)
    assert mock_http.post.call_args.kwargs == {
        "json": {"content": "hello", "user_id": "user1"},
        "headers": {"X-Sentinel-Key": "test-secret-key"},
        "timeout": 10.0,
    }


async def test_send_message_timeout(client):
    """httpx.TimeoutException returns a user-facing timeout string (contains "too long")."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.TimeoutException("timed out"))

    result = await client.send_message("user1", "hello", mock_http)
    assert "too long" in result.lower()


async def test_send_message_401(client):
    """HTTPStatusError with status 401 returns auth error string (contains "Authentication")."""
    mock_resp = MagicMock()
    mock_resp.status_code = 401

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("401", request=MagicMock(), response=mock_resp)
    )

    result = await client.send_message("user1", "hello", mock_http)
    assert "Authentication" in result


async def test_send_message_422(client):
    """HTTPStatusError with status 422 returns context-too-long string (contains "too long")."""
    mock_resp = MagicMock()
    mock_resp.status_code = 422

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("422", request=MagicMock(), response=mock_resp)
    )

    result = await client.send_message("user1", "hello", mock_http)
    assert "too long" in result.lower()


async def test_send_message_connect_error(client):
    """httpx.ConnectError returns unreachable string (contains "Cannot reach")."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    result = await client.send_message("user1", "hello", mock_http)
    assert "Cannot reach" in result


async def test_send_message_never_leaks_url(client):
    """ConnectError error string returned to caller does NOT contain the base_url value."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    result = await client.send_message("user1", "hello", mock_http)
    # The base_url "http://sentinel-core:8000" must not appear in the returned string
    assert "sentinel-core:8000" not in result
    assert "http://sentinel-core" not in result


async def test_send_message_never_leaks_api_key(client):
    """Error strings returned to caller do NOT contain the api_key value."""
    mock_resp = MagicMock()
    mock_resp.status_code = 401

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("401", request=MagicMock(), response=mock_resp)
    )

    result = await client.send_message("user1", "hello", mock_http)
    # The api_key "test-secret-key" must not appear in the returned string
    assert "test-secret-key" not in result


# ---------------------------------------------------------------------------
# post_to_module() tests — RED phase (Task 1, 29-03)
# ---------------------------------------------------------------------------


async def test_post_to_module_success(client):
    """200 response returns parsed JSON dict."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"name": "Varek", "slug": "varek", "path": "mnemosyne/pf2e/npcs/varek.md"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    result = await client.post_to_module("modules/pathfinder/npc/create", {"name": "Varek"}, mock_http)
    assert result == {"name": "Varek", "slug": "varek", "path": "mnemosyne/pf2e/npcs/varek.md"}
    mock_http.post.assert_called_once()
    assert mock_http.post.call_args.args == (
        "http://sentinel-core:8000/modules/pathfinder/npc/create",
    )
    assert mock_http.post.call_args.kwargs == {
        "json": {"name": "Varek"},
        "headers": {"X-Sentinel-Key": "test-secret-key"},
        "timeout": 10.0,
    }


async def test_post_to_module_strips_leading_slash(client):
    """Leading slash in path is stripped so URL is not doubled."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"ok": True}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.post_to_module("/modules/pathfinder/npc/show", {"name": "Varek"}, mock_http)
    call_url = mock_http.post.call_args[0][0]
    assert "//" not in call_url.replace("http://", "")


async def test_post_to_module_raises_http_status_error(client):
    """4xx/5xx HTTPStatusError propagates to caller (not swallowed)."""
    mock_resp = MagicMock()
    mock_resp.status_code = 409

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("409", request=MagicMock(), response=mock_resp)
    )

    with pytest.raises(httpx.HTTPStatusError):
        await client.post_to_module("modules/pathfinder/npc/create", {"name": "Varek"}, mock_http)


async def test_post_to_module_raises_connect_error(client):
    """ConnectError propagates to caller (not swallowed)."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(httpx.ConnectError):
        await client.post_to_module("modules/pathfinder/npc/create", {"name": "Varek"}, mock_http)


async def test_post_to_module_sends_sentinel_key_header(client):
    """X-Sentinel-Key header is sent with correct value on every call."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.post_to_module("modules/pathfinder/npc/show", {"name": "Varek"}, mock_http)
    call_kwargs = mock_http.post.call_args[1]
    assert call_kwargs["headers"]["X-Sentinel-Key"] == "test-secret-key"


# ---------------------------------------------------------------------------
# complete() tests (Phase 42-03, SC-6) — raise-on-error posture, like
# post_to_module(), NOT send_message()'s swallow-to-string posture.
# ---------------------------------------------------------------------------


async def test_complete_success(client):
    """200 response returns parsed {content, model} dict."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"content": "Hi there", "model": "exo"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    messages = [{"role": "user", "content": "hello"}]
    result = await client.complete(messages, mock_http)
    assert result == {"content": "Hi there", "model": "exo"}
    mock_http.post.assert_called_once()
    assert mock_http.post.call_args.args == ("http://sentinel-core:8000/provider/complete",)
    assert mock_http.post.call_args.kwargs == {
        "json": {
            "messages": messages,
            "stop": None,
            "temperature": None,
            "task": "chat",
        },
        "headers": {"X-Sentinel-Key": "test-secret-key"},
        "timeout": 10.0,
    }


async def test_complete_forwards_stop_and_temperature(client):
    """stop and temperature, when provided, are forwarded in the JSON body."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"content": "ok", "model": "exo"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    messages = [{"role": "user", "content": "hello"}]
    await client.complete(messages, mock_http, stop=["\n"], temperature=0.2)
    assert mock_http.post.call_args.kwargs["json"] == {
        "messages": messages,
        "stop": ["\n"],
        "temperature": 0.2,
        "task": "chat",
    }


async def test_complete_forwards_the_task_tier(client):
    """A module names a TIER, never a model (ADR-0007 decision 7).

    This is the whole of what pf2e is allowed to say about model selection: core
    resolves, pf2e asks.
    """
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"content": "ok", "model": "qwen/qwen3.8-27b"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    messages = [{"role": "user", "content": "hello"}]
    await client.complete(messages, mock_http, task="structured")

    body = mock_http.post.call_args.kwargs["json"]
    assert body["task"] == "structured"
    # And nothing that would make pf2e a second discoverer crossed the wire.
    assert "model" not in body
    assert "api_base" not in body
    assert "profile" not in body


async def test_complete_raises_http_status_error(client):
    """4xx/5xx HTTPStatusError propagates to caller (not swallowed into a string)."""
    mock_resp = MagicMock()
    mock_resp.status_code = 503

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("503", request=MagicMock(), response=mock_resp)
    )

    with pytest.raises(httpx.HTTPStatusError):
        await client.complete([{"role": "user", "content": "hello"}], mock_http)


async def test_complete_raises_connect_error(client):
    """ConnectError propagates to caller (not swallowed)."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(httpx.ConnectError):
        await client.complete([{"role": "user", "content": "hello"}], mock_http)


async def test_complete_raises_timeout_exception(client):
    """TimeoutException propagates to caller (not swallowed)."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.TimeoutException("timed out"))

    with pytest.raises(httpx.TimeoutException):
        await client.complete([{"role": "user", "content": "hello"}], mock_http)


async def test_complete_sends_sentinel_key_header(client):
    """X-Sentinel-Key header is sent with correct value."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"content": "ok", "model": "exo"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.complete([{"role": "user", "content": "hello"}], mock_http)
    call_kwargs = mock_http.post.call_args[1]
    assert call_kwargs["headers"]["X-Sentinel-Key"] == "test-secret-key"


# ---------------------------------------------------------------------------
# embed() tests (Phase 43-03, EMB-01/D-06/D-07) — raise-on-error posture,
# mirrors complete() EXACTLY (not send_message()'s swallow-to-string posture),
# so pf2e's _build_rules_index_safely() 503-degrade contract keeps working.
# ---------------------------------------------------------------------------


async def test_embed_success(client):
    """200 response returns parsed {embeddings, model} dict."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"embeddings": [[0.1, 0.2], [0.3, 0.4]], "model": "nomic"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    texts = ["a", "b"]
    result = await client.embed(texts, mock_http)
    assert result == {"embeddings": [[0.1, 0.2], [0.3, 0.4]], "model": "nomic"}
    mock_http.post.assert_called_once()
    assert mock_http.post.call_args.args == ("http://sentinel-core:8000/embeddings",)
    assert mock_http.post.call_args.kwargs == {
        "json": {"texts": texts},
        "headers": {"X-Sentinel-Key": "test-secret-key"},
        "timeout": 10.0,
    }


async def test_embed_sends_only_texts_no_model_or_base_url(client):
    """D-04: request body carries ONLY texts — no model/api_base/base_url override."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"embeddings": [[0.1]], "model": "nomic"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.embed(["a"], mock_http)
    assert mock_http.post.call_args.kwargs["json"] == {"texts": ["a"]}


async def test_embed_forwards_explicit_purpose(client):
    """When purpose is explicitly provided, it is forwarded in the JSON payload."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"embeddings": [[0.1]], "model": "nomic"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.embed(["a"], mock_http, purpose="query")
    assert mock_http.post.call_args.kwargs["json"] == {"texts": ["a"], "purpose": "query"}


async def test_embed_raises_http_status_error(client):
    """4xx/5xx HTTPStatusError propagates to caller (not swallowed into a string) —
    pf2e's _build_rules_index_safely() 503-degrade path relies on a real exception."""
    mock_resp = MagicMock()
    mock_resp.status_code = 503

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(
        side_effect=httpx.HTTPStatusError("503", request=MagicMock(), response=mock_resp)
    )

    with pytest.raises(httpx.HTTPStatusError):
        await client.embed(["a"], mock_http)


async def test_embed_raises_connect_error(client):
    """ConnectError propagates to caller (not swallowed)."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(httpx.ConnectError):
        await client.embed(["a"], mock_http)


async def test_embed_raises_timeout_exception(client):
    """TimeoutException propagates to caller (not swallowed)."""
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(side_effect=httpx.TimeoutException("timed out"))

    with pytest.raises(httpx.TimeoutException):
        await client.embed(["a"], mock_http)


async def test_embed_sends_sentinel_key_header(client):
    """X-Sentinel-Key header is sent with correct value."""
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"embeddings": [[0.1]], "model": "nomic"}
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)

    await client.embed(["a"], mock_http)
    call_kwargs = mock_http.post.call_args[1]
    assert call_kwargs["headers"]["X-Sentinel-Key"] == "test-secret-key"
