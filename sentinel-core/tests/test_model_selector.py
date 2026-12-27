"""Tests for app.services.model_selector readiness probes and prefix helpers (ADR-0009)."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services.model_selector import (
    ensure_litellm_prefix,
    probe_classifier_model_ready,
    strip_litellm_prefix,
)


def test_prefix_helpers_preserve_hf_namespaces() -> None:
    assert strip_litellm_prefix("openai/qwen/qwen3.8-27b") == "qwen/qwen3.8-27b"
    assert ensure_litellm_prefix("qwen/qwen3.8-27b") == "openai/qwen/qwen3.8-27b"
    assert ensure_litellm_prefix("ollama/qwen3:14b") == "ollama/qwen3:14b"


async def test_probe_classifier_ready_true_when_tool_use_observed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "qwen3-14b",
                            "capabilities": {"trained_for_tool_use": True},
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await probe_classifier_model_ready(client, "http://127.0.0.1:1234/v1") is True


async def test_probe_classifier_ready_uses_canary_for_bare_openai_server() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "qwen3:14b"}]})
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps({"ok": True})}}]},
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await probe_classifier_model_ready(client, "http://127.0.0.1:11434/v1") is True


async def test_probe_classifier_ready_fails_closed_when_unreachable() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await probe_classifier_model_ready(client, "http://127.0.0.1:1234/v1") is False
