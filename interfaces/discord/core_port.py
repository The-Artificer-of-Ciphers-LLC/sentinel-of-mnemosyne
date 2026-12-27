"""Port and adapters for communicating with sentinel-core over HTTP or in-memory."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Protocol

import httpx


class CoreError(Exception):
    """Base error raised by CorePort implementations."""


class CoreTimeoutError(CoreError):
    """Raised when sentinel-core does not respond before the request timeout."""


class CoreUnreachableError(CoreError):
    """Raised when sentinel-core cannot be reached over the network."""


class CoreHttpError(CoreError):
    """Raised when sentinel-core returns a non-2xx HTTP status."""

    def __init__(self, status_code: int, detail: str = "") -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code}: {detail}" if detail else f"HTTP {status_code}")


class CorePort(Protocol):
    """Port separating Discord interaction logic from sentinel-core transport."""

    async def chat(self, *, user_id: str, content: str) -> str:
        ...

    async def get(
        self,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        ...

    async def post(
        self,
        path: str,
        payload: Mapping[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        ...


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict) and "detail" in body:
            return str(body["detail"])
    except Exception:
        pass
    return response.text[:300]


class HttpCoreAdapter:
    """Production CorePort adapter backed by httpx.AsyncClient."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 200.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._client = client
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"X-Sentinel-Key": self._api_key}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Mapping[str, Any] | None = None,
        params: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url}/{path.lstrip('/')}"
        effective_timeout = timeout if timeout is not None else self._timeout
        try:
            if self._client is not None:
                resp = await self._client.request(
                    method,
                    url,
                    json=json,
                    params=params,
                    headers=self._headers(),
                    timeout=effective_timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=effective_timeout) as client:
                    resp = await client.request(
                        method,
                        url,
                        json=json,
                        params=params,
                        headers=self._headers(),
                        timeout=effective_timeout,
                    )
            resp.raise_for_status()
            return resp.json()
        except httpx.TimeoutException as exc:
            raise CoreTimeoutError(str(exc)) from exc
        except httpx.ConnectError as exc:
            raise CoreUnreachableError(str(exc)) from exc
        except httpx.HTTPStatusError as exc:
            raise CoreHttpError(
                exc.response.status_code,
                _extract_error_detail(exc.response),
            ) from exc

    async def chat(self, *, user_id: str, content: str) -> str:
        data = await self._request(
            "POST",
            "message",
            json={"user_id": user_id, "content": content},
        )
        return str(data.get("content", ""))

    async def get(
        self,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        return await self._request("GET", path, params=params, timeout=timeout)

    async def post(
        self,
        path: str,
        payload: Mapping[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        return await self._request("POST", path, json=payload, timeout=timeout)


class InMemoryCoreAdapter:
    """In-memory CorePort adapter for deterministic tests without HTTP or Discord."""

    def __init__(
        self,
        *,
        chat_reply: str = "ok",
        chat_fn: Callable[[str, str], str] | None = None,
        routes: Mapping[tuple[str, str], Any] | None = None,
    ) -> None:
        self.chat_reply = chat_reply
        self.chat_fn = chat_fn
        self.routes: dict[tuple[str, str], Any] = {
            (method.upper(), path.lstrip("/")): value
            for (method, path), value in (routes or {}).items()
        }
        self.calls: list[tuple[str, str, Any]] = []

    async def chat(self, *, user_id: str, content: str) -> str:
        self.calls.append(("CHAT", "message", {"user_id": user_id, "content": content}))
        if self.chat_fn is not None:
            return self.chat_fn(user_id, content)
        return self.chat_reply

    async def get(
        self,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        clean = path.lstrip("/")
        self.calls.append(("GET", clean, dict(params or {})))
        return self._resolve("GET", clean, params or {})

    async def post(
        self,
        path: str,
        payload: Mapping[str, Any],
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        clean = path.lstrip("/")
        self.calls.append(("POST", clean, dict(payload)))
        return self._resolve("POST", clean, payload)

    def _resolve(self, method: str, path: str, data: Mapping[str, Any]) -> dict[str, Any]:
        target = self.routes.get((method, path))
        if isinstance(target, Exception):
            raise target
        if callable(target):
            out = target(data)
            if isinstance(out, Exception):
                raise out
            return out
        if target is None:
            return {}
        return dict(target)
