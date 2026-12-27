"""Direct OpenAI HTTP wire adapter and cloud fallback adapter (ADR-0009).

All local OpenAI-compatible servers (LM Studio, Ollama, llama.cpp, mlx-serve,
vLLM, Jan, LocalAI, etc.) share the standard OpenAI wire contract:
``GET /v1/models``, ``POST /v1/chat/completions``, and ``POST /v1/embeddings``.

Opportunistic server-specific metadata enrichment (LM Studio ``/api/v1/models``
/ ``/api/v0/models``, ``llama.cpp`` ``/props``, Ollama ``/api/ps`` + ``/api/show``)
lives strictly behind this adapter and is never exposed in user configuration.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

import httpx
from tenacity import retry, retry_if_exception_type

from app.clients.retry_config import RETRY_STOP, RETRY_WAIT
from app.errors import (
    BackendTimeoutError,
    BackendUnreachableError,
    ContextLengthError,
    EmbeddingModelUnavailable,
    ModelNotServedError,
    ProviderError,
)
from app.model_policy import (
    CAPABILITY_TOOL_USE,
    CAPABILITY_VISION,
    ModelKind,
    RawCompletion,
    TokenLogprob,
    WireCatalog,
    WireMetadata,
    WireModel,
    normalize_openai_base_url,
    positive_int,
)
from sentinel_shared.llm_call import extract_completion_text

logger = logging.getLogger(__name__)

_DEFAULT_PROBE_PORTS: tuple[int, ...] = (1234, 11434, 11234, 8000, 8080)

_CONTEXT_LENGTH_MARKERS: tuple[str, ...] = (
    "context length",
    "context_length",
    "maximum context",
    "context window",
    "too many tokens",
    "tokens. however",
    "reduce the length",
    "prompt is too long",
)

_RETRYABLE_WIRE_ERRORS = (
    BackendUnreachableError,
    BackendTimeoutError,
)


def default_local_probe_urls() -> tuple[str, ...]:
    """Return candidate local OpenAI ``/v1`` URLs in priority order."""
    host = "host.docker.internal" if os.path.exists("/.dockerenv") else "127.0.0.1"
    return tuple(f"http://{host}:{port}/v1" for port in _DEFAULT_PROBE_PORTS)


def _is_context_length_message(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _CONTEXT_LENGTH_MARKERS)


def _auth_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def _entries(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "models"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


class OpenAIWirePort(Protocol):
    """Port for an OpenAI-compatible inference server."""

    async def list_models(self) -> WireCatalog: ...

    async def chat_complete(
        self,
        *,
        model_id: str,
        messages: Sequence[Mapping[str, Any]],
        stop: Sequence[str] = (),
        temperature: float | None = None,
        response_format: Mapping[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> str: ...

    async def chat_complete_raw(
        self,
        *,
        model_id: str,
        messages: Sequence[Mapping[str, Any]],
        stop: Sequence[str] = (),
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: Mapping[str, Any] | None = None,
        logprobs: bool = False,
        top_logprobs: int | None = None,
        timeout: float = 120.0,
    ) -> RawCompletion: ...

    async def create_embeddings(
        self,
        *,
        model_id: str,
        texts: Sequence[str],
        timeout: float = 60.0,
    ) -> list[list[float]]: ...

    async def probe_structured_capable(self, model_id: str) -> bool: ...


class CloudCompletionPort(Protocol):
    """Narrow port for non-OpenAI cloud fallback (Anthropic Claude)."""

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        temperature: float | None = None,
    ) -> str: ...


class _TransientWireStatusError(BackendUnreachableError):
    """Internal marker for retryable 429 / 503 HTTP responses."""


class HttpOpenAIWireAdapter:
    """Standard OpenAI HTTP adapter with local port auto-probing and silent enrichment."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        base_url: str | None = None,
        api_key: str = "",
        probe_urls: Sequence[str] | None = None,
        discovery_timeout: float = 5.0,
        probe_timeout: float = 1.5,
    ) -> None:
        self._client = http_client
        self._configured_base_url = (
            normalize_openai_base_url(base_url) if base_url else None
        )
        self._api_key = api_key
        self._probe_urls = tuple(
            normalize_openai_base_url(u)
            for u in (probe_urls if probe_urls is not None else default_local_probe_urls())
        )
        self._discovery_timeout = discovery_timeout
        self._probe_timeout = probe_timeout
        self._discovered_base_url: str | None = None
        self._dialect_by_base: dict[str, str] = {}
        self._canary_cache: dict[tuple[str, str], bool] = {}

    @property
    def current_base_url(self) -> str | None:
        return self._configured_base_url or self._discovered_base_url

    def reset_endpoint(self) -> None:
        """Clear cached auto-probed endpoint and dialect state."""
        self._discovered_base_url = None

    async def _probe_one(self, url: str) -> tuple[str, list[WireModel]] | None:
        try:
            resp = await self._client.get(
                f"{url}/models",
                headers=_auth_headers(self._api_key),
                timeout=self._probe_timeout,
            )
            if resp.status_code >= 500:
                return None
            resp.raise_for_status()
            payload = resp.json()
            models = [
                WireModel(
                    id=str(e.get("id") or e.get("key") or ""),
                    owned_by=str(e.get("owned_by") or ""),
                    raw_extra=e,
                )
                for e in _entries(payload)
                if isinstance(e, Mapping) and (e.get("id") or e.get("key"))
            ]
            return url, models
        except Exception:
            return None

    async def _resolve_base_url(self) -> tuple[str, str]:
        """Return ``(api_base, origin)`` using explicit config or concurrent port probe."""
        if self._configured_base_url:
            return self._configured_base_url, "configured"
        if self._discovered_base_url:
            return self._discovered_base_url, "auto_discovered"

        results = await asyncio.gather(
            *(self._probe_one(url) for url in self._probe_urls),
            return_exceptions=False,
        )
        reachable = [r for r in results if r is not None]
        if not reachable:
            raise BackendUnreachableError(
                "No local OpenAI-compatible AI server responded on standard ports."
            )
        # Prefer the first reachable server that actually has >= 1 model
        with_models = [r for r in reachable if r[1]]
        chosen_url = (with_models[0] if with_models else reachable[0])[0]
        self._discovered_base_url = chosen_url
        logger.info("Auto-discovered local OpenAI server at %s", chosen_url)
        return chosen_url, "auto_discovered"

    async def list_models(self) -> WireCatalog:
        api_base, origin = await self._resolve_base_url()
        try:
            resp = await self._client.get(
                f"{api_base}/models",
                headers=_auth_headers(self._api_key),
                timeout=self._discovery_timeout,
            )
            resp.raise_for_status()
            payload = resp.json()
        except httpx.ConnectError as exc:
            if not self._configured_base_url:
                self._discovered_base_url = None
            raise BackendUnreachableError(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise BackendTimeoutError(str(exc)) from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code >= 500:
                raise BackendUnreachableError(str(exc)) from exc
            raise ProviderError(str(exc)) from exc
        except ValueError as exc:
            raise ProviderError(f"Malformed /v1/models JSON: {exc}") from exc

        wire_models: list[WireModel] = []
        for entry in _entries(payload):
            if not isinstance(entry, Mapping):
                continue
            mid = entry.get("id") or entry.get("key")
            if isinstance(mid, str) and mid:
                wire_models.append(
                    WireModel(
                        id=mid,
                        owned_by=str(entry.get("owned_by") or ""),
                        raw_extra=dict(entry),
                    )
                )

        metadata = await self._enrich(api_base, wire_models)
        return WireCatalog(
            base_url=api_base,
            origin=origin,  # type: ignore[arg-type]
            models=tuple(wire_models),
            metadata=metadata,
            live=True,
        )

    async def _enrich(
        self, api_base: str, models: Sequence[WireModel]
    ) -> dict[str, WireMetadata]:
        """Best-effort opportunistic metadata enrichment; never raises."""
        dialect = self._dialect_by_base.get(api_base)
        api_root = api_base.removesuffix("/v1")
        headers = _auth_headers(self._api_key)

        if dialect == "none":
            return {}

        # 1. LM Studio v1 (/api/v1/models) -> v0 (/api/v0/models)
        if dialect in (None, "lmstudio_v1", "lmstudio_v0"):
            lm_meta = await self._try_lmstudio_enrichment(api_base, api_root, headers, dialect)
            if lm_meta is not None:
                return lm_meta

        # 2. llama.cpp (/props)
        if dialect in (None, "llamacpp_props"):
            llama_meta = await self._try_llamacpp_props(api_base, api_root, headers, models)
            if llama_meta is not None:
                return llama_meta

        # 3. Ollama (/api/ps + /api/show)
        if dialect in (None, "ollama"):
            ollama_meta = await self._try_ollama_enrichment(api_base, api_root, headers, models)
            if ollama_meta is not None:
                return ollama_meta

        self._dialect_by_base[api_base] = "none"
        return {}

    async def _try_lmstudio_enrichment(
        self,
        api_base: str,
        api_root: str,
        headers: dict[str, str],
        dialect: str | None,
    ) -> dict[str, WireMetadata] | None:
        if dialect != "lmstudio_v0":
            try:
                resp = await self._client.get(
                    f"{api_root}/api/v1/models", headers=headers, timeout=self._probe_timeout
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    self._dialect_by_base[api_base] = "lmstudio_v1"
                    return _parse_lmstudio_v1(payload)
            except Exception:
                pass
        try:
            resp = await self._client.get(
                f"{api_root}/api/v0/models", headers=headers, timeout=self._probe_timeout
            )
            if resp.status_code == 200:
                payload = resp.json()
                self._dialect_by_base[api_base] = "lmstudio_v0"
                return _parse_lmstudio_v0(payload)
        except Exception:
            pass
        return None

    async def _try_llamacpp_props(
        self,
        api_base: str,
        api_root: str,
        headers: dict[str, str],
        models: Sequence[WireModel],
    ) -> dict[str, WireMetadata] | None:
        try:
            resp = await self._client.get(
                f"{api_root}/props", headers=headers, timeout=self._probe_timeout
            )
            if resp.status_code != 200:
                return None
            payload = resp.json()
        except Exception:
            return None
        if not isinstance(payload, Mapping):
            return None
        dgs = payload.get("default_generation_settings")
        n_ctx = positive_int(dgs.get("n_ctx")) if isinstance(dgs, Mapping) else None
        total_slots = positive_int(payload.get("total_slots"))
        model_path = str(payload.get("model_path") or payload.get("model_alias") or "")
        family = Path(model_path).stem if model_path else ""
        if n_ctx is None and "default_generation_settings" not in payload:
            return None
        self._dialect_by_base[api_base] = "llamacpp_props"
        if n_ctx is None and total_slots is None and not family:
            return {}
        return {
            m.id: WireMetadata(
                loaded=True,
                loaded_context_length=n_ctx,
                family=family,
                concurrency_slots=total_slots,
            )
            for m in models
        }

    async def _try_ollama_enrichment(
        self,
        api_base: str,
        api_root: str,
        headers: dict[str, str],
        models: Sequence[WireModel],
    ) -> dict[str, WireMetadata] | None:
        try:
            ps_resp = await self._client.get(
                f"{api_root}/api/ps", headers=headers, timeout=self._probe_timeout
            )
            if ps_resp.status_code != 200:
                return None
            ps_payload = ps_resp.json()
        except Exception:
            return None
        if not isinstance(ps_payload, Mapping) or "models" not in ps_payload:
            return None

        self._dialect_by_base[api_base] = "ollama"
        running_names: dict[str, int | None] = {}
        for item in ps_payload.get("models") or []:
            if isinstance(item, Mapping) and isinstance(item.get("name"), str):
                running_names[item["name"]] = positive_int(item.get("context_length"))

        out: dict[str, WireMetadata] = {}
        for m in models:
            is_loaded = m.id in running_names if running_names else None
            loaded_ctx = running_names.get(m.id)
            out[m.id] = WireMetadata(
                loaded=is_loaded,
                loaded_context_length=loaded_ctx,
            )
        return out

    @retry(
        retry=retry_if_exception_type(_RETRYABLE_WIRE_ERRORS),
        stop=RETRY_STOP,
        wait=RETRY_WAIT,
        reraise=True,
    )
    async def chat_complete_raw(
        self,
        *,
        model_id: str,
        messages: Sequence[Mapping[str, Any]],
        stop: Sequence[str] = (),
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: Mapping[str, Any] | None = None,
        logprobs: bool = False,
        top_logprobs: int | None = None,
        timeout: float = 120.0,
    ) -> RawCompletion:
        api_base, _ = await self._resolve_base_url()
        body: dict[str, Any] = {
            "model": model_id,
            "messages": list(messages),
        }
        if stop:
            body["stop"] = list(stop)
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if response_format is not None:
            body["response_format"] = dict(response_format)
        if logprobs:
            body["logprobs"] = True
            if top_logprobs is not None:
                body["top_logprobs"] = top_logprobs

        try:
            resp = await self._client.post(
                f"{api_base}/chat/completions",
                json=body,
                headers=_auth_headers(self._api_key),
                timeout=timeout,
            )
        except httpx.ConnectError as exc:
            raise BackendUnreachableError(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise BackendTimeoutError(str(exc)) from exc

        if resp.status_code == 404:
            raise ModelNotServedError(f"Model {model_id!r} not served (404): {resp.text}")
        if resp.status_code in (429, 503):
            raise _TransientWireStatusError(
                f"Backend returned {resp.status_code}: {resp.text}"
            )
        if resp.status_code >= 500:
            raise BackendUnreachableError(
                f"Backend error {resp.status_code}: {resp.text}"
            )
        if resp.status_code >= 400:
            text = resp.text
            lowered = text.lower()
            if _is_context_length_message(text):
                raise ContextLengthError(
                    "Message plus context exceeds model capacity. Try a shorter message."
                )
            if "model_not_found" in lowered or "model not found" in lowered or "not loaded" in lowered:
                raise ModelNotServedError(f"Model {model_id!r} unavailable: {text}")
            raise ProviderError(f"Backend error {resp.status_code}: {text}")

        data = resp.json()
        content = extract_completion_text(data)
        reasoning_content = ""
        finish_reason: str | None = None
        parsed_logprobs: list[TokenLogprob] = []

        choices = data.get("choices") if isinstance(data, Mapping) else None
        if isinstance(choices, list) and choices:
            c0 = choices[0] if isinstance(choices[0], Mapping) else {}
            finish_reason = c0.get("finish_reason")
            msg = c0.get("message")
            if isinstance(msg, Mapping):
                rc = msg.get("reasoning_content")
                if isinstance(rc, str):
                    reasoning_content = rc
            lp_block = c0.get("logprobs")
            if isinstance(lp_block, Mapping) and isinstance(lp_block.get("content"), list):
                for item in lp_block["content"]:
                    if not isinstance(item, Mapping):
                        continue
                    tok = item.get("token")
                    lp = item.get("logprob")
                    if not isinstance(tok, str) or not isinstance(lp, (int, float)):
                        continue
                    top_list: list[tuple[str, float]] = []
                    for top in item.get("top_logprobs") or ():
                        if isinstance(top, Mapping) and isinstance(top.get("token"), str) and isinstance(top.get("logprob"), (int, float)):
                            top_list.append((top["token"], float(top["logprob"])))
                    parsed_logprobs.append(
                        TokenLogprob(
                            token=tok,
                            logprob=float(lp),
                            top_logprobs=tuple(top_list),
                        )
                    )

        return RawCompletion(
            content=content,
            reasoning_content=reasoning_content,
            logprobs=tuple(parsed_logprobs),
            finish_reason=finish_reason,
        )

    async def chat_complete(
        self,
        *,
        model_id: str,
        messages: Sequence[Mapping[str, Any]],
        stop: Sequence[str] = (),
        temperature: float | None = None,
        response_format: Mapping[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> str:
        raw = await self.chat_complete_raw(
            model_id=model_id,
            messages=messages,
            stop=stop,
            temperature=temperature,
            response_format=response_format,
            timeout=timeout,
        )
        return raw.content or raw.reasoning_content

    async def create_embeddings(
        self,
        *,
        model_id: str,
        texts: Sequence[str],
        timeout: float = 60.0,
    ) -> list[list[float]]:
        api_base, _ = await self._resolve_base_url()
        try:
            resp = await self._client.post(
                f"{api_base}/embeddings",
                json={"model": model_id, "input": list(texts)},
                headers=_auth_headers(self._api_key),
                timeout=timeout,
            )
        except httpx.ConnectError as exc:
            raise BackendUnreachableError(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise BackendTimeoutError(str(exc)) from exc

        if resp.status_code == 404:
            raise ModelNotServedError(f"Embedding model {model_id!r} not served (404)")
        if resp.status_code >= 400:
            text = resp.text
            lowered = text.lower()
            if "no models loaded" in lowered or "embedding" in lowered or resp.status_code == 400:
                raise EmbeddingModelUnavailable(
                    f"Embedding request failed for {model_id!r}: {text}"
                )
            raise BackendUnreachableError(f"Embedding backend error {resp.status_code}: {text}")

        payload = resp.json()
        data = payload.get("data", []) if isinstance(payload, Mapping) else []
        return [[float(x) for x in item["embedding"]] for item in data]

    async def probe_structured_capable(self, model_id: str) -> bool:
        """Run a tiny cached JSON-schema completion canary; never raises."""
        try:
            api_base, _ = await self._resolve_base_url()
        except Exception:
            return False

        cache_key = (api_base, model_id)
        if cache_key in self._canary_cache:
            return self._canary_cache[cache_key]

        schema = {
            "type": "json_schema",
            "json_schema": {
                "name": "canary",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {"ok": {"type": "boolean"}},
                    "required": ["ok"],
                    "additionalProperties": False,
                },
            },
        }
        try:
            resp = await self._client.post(
                f"{api_base}/chat/completions",
                json={
                    "model": model_id,
                    "messages": [{"role": "user", "content": 'Return JSON {"ok": true}'}],
                    "response_format": schema,
                    "max_tokens": 24,
                    "temperature": 0,
                },
                headers=_auth_headers(self._api_key),
                timeout=10.0,
            )
            if resp.status_code != 200:
                self._canary_cache[cache_key] = False
                return False
            content = extract_completion_text(resp.json()).strip()
            parsed = json.loads(content)
            ok = isinstance(parsed, dict) and "ok" in parsed
            self._canary_cache[cache_key] = ok
            return ok
        except Exception:
            self._canary_cache[cache_key] = False
            return False


class StaticOpenAIWireAdapter:
    """Zero-I/O adapter for ``MODEL_AUTO_DISCOVER=false`` or offline fallback."""

    def __init__(
        self,
        model_ids: Sequence[str],
        *,
        base_url: str | None = None,
        metadata: Mapping[str, WireMetadata] | None = None,
        live: bool = False,
    ) -> None:
        self._models = tuple(WireModel(id=mid) for mid in model_ids if mid)
        self._base_url = normalize_openai_base_url(base_url) if base_url else None
        self._metadata = dict(metadata or {})
        self._live = live

    async def list_models(self) -> WireCatalog:
        return WireCatalog(
            base_url=self._base_url,
            origin="static",
            models=self._models,
            metadata=self._metadata,
            live=self._live,
        )

    async def chat_complete(self, **_kwargs: Any) -> str:
        raise BackendUnreachableError("StaticOpenAIWireAdapter cannot execute live completions.")

    async def chat_complete_raw(self, **_kwargs: Any) -> RawCompletion:
        raise BackendUnreachableError("StaticOpenAIWireAdapter cannot execute live completions.")

    async def create_embeddings(self, **_kwargs: Any) -> list[list[float]]:
        raise EmbeddingModelUnavailable("StaticOpenAIWireAdapter cannot compute embeddings.")

    async def probe_structured_capable(self, model_id: str) -> bool:
        return False


class LiteLLMCloudAdapter:
    """Cloud fallback adapter wrapping LiteLLM strictly for non-OpenAI cloud APIs."""

    def __init__(self, model_string: str, api_key: str) -> None:
        from app.clients.litellm_provider import LiteLLMProvider

        self._provider = LiteLLMProvider(model_string=model_string, api_key=api_key)

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        temperature: float | None = None,
    ) -> str:
        return await self._provider.complete(list(messages), None, temperature=temperature)


class OpenAICloudAdapter:
    """Cloud fallback adapter for a second OpenAI-compatible remote endpoint."""

    def __init__(self, wire: OpenAIWirePort, model_id: str) -> None:
        self._wire = wire
        self._model_id = model_id

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        temperature: float | None = None,
    ) -> str:
        return await self._wire.chat_complete(
            model_id=self._model_id,
            messages=messages,
            temperature=temperature,
        )


def _parse_lmstudio_v1(payload: Any) -> dict[str, WireMetadata]:
    out: dict[str, WireMetadata] = {}
    for entry in _entries(payload):
        if not isinstance(entry, Mapping):
            continue
        mid = entry.get("key") or entry.get("id")
        if not isinstance(mid, str) or not mid:
            continue
        kind: ModelKind = (
            "embedding" if str(entry.get("type") or "").lower() in ("embedding", "embeddings") else "chat"
        )
        instances = entry.get("loaded_instances")
        instances = instances if isinstance(instances, list) else []
        loaded = len(instances) > 0
        loaded_win = None
        if loaded and isinstance(instances[0], Mapping):
            cfg = instances[0].get("config")
            if isinstance(cfg, Mapping):
                loaded_win = positive_int(cfg.get("context_length"))
        caps: set[str] = set()
        raw_caps = entry.get("capabilities")
        reasoning = None
        caps_observed = False
        if isinstance(raw_caps, Mapping):
            caps_observed = True
            if raw_caps.get("trained_for_tool_use"):
                caps.add(CAPABILITY_TOOL_USE)
            if raw_caps.get("vision"):
                caps.add(CAPABILITY_VISION)
            reasoning = raw_caps.get("reasoning")
        family = entry.get("architecture")
        out[mid] = WireMetadata(
            loaded=loaded,
            kind=kind,
            loaded_context_length=loaded_win,
            max_context_length=positive_int(entry.get("max_context_length")),
            capabilities=frozenset(caps),
            capabilities_observed=caps_observed,
            reasoning=reasoning,
            family=family if isinstance(family, str) else "",
        )
    return out


def _parse_lmstudio_v0(payload: Any) -> dict[str, WireMetadata]:
    out: dict[str, WireMetadata] = {}
    for entry in _entries(payload):
        if not isinstance(entry, Mapping):
            continue
        mid = entry.get("id") or entry.get("key")
        if not isinstance(mid, str) or not mid:
            continue
        entry_type = str(entry.get("type") or "").lower()
        kind: ModelKind = "embedding" if entry_type in ("embedding", "embeddings") else "chat"
        raw_caps = entry.get("capabilities")
        caps: set[str] = set()
        caps_observed = isinstance(raw_caps, list)
        if isinstance(raw_caps, list) and CAPABILITY_TOOL_USE in raw_caps:
            caps.add(CAPABILITY_TOOL_USE)
        if entry_type == "vlm":
            caps.add(CAPABILITY_VISION)
        family = entry.get("arch")
        out[mid] = WireMetadata(
            loaded=entry.get("state") == "loaded",
            kind=kind,
            loaded_context_length=positive_int(entry.get("loaded_context_length")),
            max_context_length=positive_int(entry.get("max_context_length")),
            capabilities=frozenset(caps),
            capabilities_observed=caps_observed,
            reasoning=None,
            family=family if isinstance(family, str) else "",
        )
    return out
