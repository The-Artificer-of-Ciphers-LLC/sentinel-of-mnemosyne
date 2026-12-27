"""Port and adapters for communicating with sentinel-core over HTTP or in-memory."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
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


@dataclass(frozen=True)
class PersonaChatResult:
    """Response from POST /message including resolved channel persona metadata."""

    content: str
    model: str = ""
    domain_id: str | None = None
    persona_id: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None


@dataclass(frozen=True)
class ChannelBindingView:
    """Resolved or persisted channel-to-domain/persona binding."""

    source: str
    channel_id: str
    workspace_id: str | None
    thread_id: str | None
    domain_id: str
    persona_id: str
    display_name: str
    avatar_url: str | None = None
    access_mode: str = "channel_members"
    is_bound: bool = False
    owner_only: bool = False
    dimensions: dict[str, str] | None = None


def _binding_from_dict(data: Mapping[str, Any]) -> ChannelBindingView:
    raw_dims = data.get("dimensions")
    dims = {str(k): str(v) for k, v in raw_dims.items()} if isinstance(raw_dims, Mapping) else None
    return ChannelBindingView(
        source=str(data.get("source", "discord")),
        channel_id=str(data.get("channel_id", "")),
        workspace_id=data.get("workspace_id"),
        thread_id=data.get("thread_id"),
        domain_id=str(data.get("domain_id", "general")),
        persona_id=str(data.get("persona_id", "general-assistant")),
        display_name=str(data.get("display_name", "Sentinel")),
        avatar_url=data.get("avatar_url"),
        access_mode=str(data.get("access_mode", "channel_members")),
        is_bound=bool(data.get("is_bound", False)),
        owner_only=bool(data.get("owner_only", False)),
        dimensions=dims,
    )


class CorePort(Protocol):
    """Port separating Discord interaction logic from sentinel-core transport."""

    async def chat(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> str:
        ...

    async def chat_with_persona(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> PersonaChatResult:
        ...

    async def resolve_binding(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        user_id: str | None = None,
    ) -> ChannelBindingView:
        ...

    async def bind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        domain_id: str,
        persona_id: str = "",
        display_name: str | None = None,
        avatar_url: str | None = None,
        access_mode: str = "channel_members",
        dimensions: Mapping[str, str] | None = None,
        actor_id: str = "",
    ) -> ChannelBindingView:
        ...

    async def unbind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        actor_id: str = "",
    ) -> bool:
        ...

    async def list_bindings(
        self,
        *,
        workspace_id: str | None = None,
        domain_id: str | None = None,
    ) -> list[ChannelBindingView]:
        ...

    async def list_personas(self, *, domain_id: str | None = None) -> list[dict[str, Any]]:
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


def _build_message_payload(
    *,
    user_id: str,
    content: str,
    source: str = "discord",
    channel_id: str | None = None,
    workspace_id: str | None = None,
    thread_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "user_id": user_id,
        "content": content,
        "source": source,
    }
    if channel_id is not None:
        payload["channel_id"] = channel_id
    if workspace_id is not None:
        payload["workspace_id"] = workspace_id
    if thread_id is not None:
        payload["thread_id"] = thread_id
    return payload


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

    async def chat(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> str:
        result = await self.chat_with_persona(
            user_id=user_id,
            content=content,
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
        )
        return result.content

    async def chat_with_persona(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> PersonaChatResult:
        payload = _build_message_payload(
            user_id=user_id,
            content=content,
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
        )
        data = await self._request("POST", "message", json=payload)
        return PersonaChatResult(
            content=str(data.get("content", "")),
            model=str(data.get("model", "")),
            domain_id=data.get("domain_id"),
            persona_id=data.get("persona_id"),
            display_name=data.get("display_name"),
            avatar_url=data.get("avatar_url"),
        )

    async def resolve_binding(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        user_id: str | None = None,
    ) -> ChannelBindingView:
        params: dict[str, str] = {"source": source, "channel_id": channel_id}
        if workspace_id is not None:
            params["workspace_id"] = workspace_id
        if thread_id is not None:
            params["thread_id"] = thread_id
        if user_id is not None:
            params["user_id"] = user_id
        data = await self._request("GET", "channels/resolve", params=params)
        return _binding_from_dict(data)

    async def bind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        domain_id: str,
        persona_id: str = "",
        display_name: str | None = None,
        avatar_url: str | None = None,
        access_mode: str = "channel_members",
        dimensions: Mapping[str, str] | None = None,
        actor_id: str = "",
    ) -> ChannelBindingView:
        payload: dict[str, Any] = {
            "source": source,
            "channel_id": channel_id,
            "workspace_id": workspace_id,
            "thread_id": thread_id,
            "domain_id": domain_id,
            "persona_id": persona_id,
            "display_name": display_name,
            "avatar_url": avatar_url,
            "access_mode": access_mode,
            "dimensions": dict(dimensions) if dimensions is not None else None,
            "actor_id": actor_id,
        }
        data = await self._request("POST", "channels/bind", json=payload)
        return _binding_from_dict(data)

    async def unbind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        actor_id: str = "",
    ) -> bool:
        payload: dict[str, Any] = {
            "source": source,
            "channel_id": channel_id,
            "workspace_id": workspace_id,
            "thread_id": thread_id,
            "actor_id": actor_id,
        }
        data = await self._request("POST", "channels/unbind", json=payload)
        return bool(data.get("unbound", data.get("ok", True)))

    async def list_bindings(
        self,
        *,
        workspace_id: str | None = None,
        domain_id: str | None = None,
    ) -> list[ChannelBindingView]:
        params: dict[str, str] = {}
        if workspace_id is not None:
            params["workspace_id"] = workspace_id
        if domain_id is not None:
            params["domain_id"] = domain_id
        data = await self._request("GET", "channels", params=params or None)
        raw = data.get("bindings", []) if isinstance(data, Mapping) else data
        return [_binding_from_dict(item) for item in raw if isinstance(item, Mapping)]

    async def list_personas(self, *, domain_id: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, str] = {}
        if domain_id is not None:
            params["domain_id"] = domain_id
        data = await self._request("GET", "personas", params=params or None)
        raw = data.get("personas", []) if isinstance(data, Mapping) else data
        return [dict(item) for item in raw if isinstance(item, Mapping)]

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
        bindings: list[ChannelBindingView] | None = None,
        personas: list[dict[str, Any]] | None = None,
    ) -> None:
        self.chat_reply = chat_reply
        self.chat_fn = chat_fn
        self.routes: dict[tuple[str, str], Any] = {
            (method.upper(), path.lstrip("/")): value
            for (method, path), value in (routes or {}).items()
        }
        self.bindings: dict[tuple[str, str, str | None, str | None], ChannelBindingView] = {
            (b.source, b.channel_id, b.workspace_id, b.thread_id): b
            for b in (bindings or ())
        }
        self.personas: list[dict[str, Any]] = list(
            personas
            or [
                {"domain_id": "second_brain", "persona_id": "sentinel-default", "display_name": "Sentinel"},
                {"domain_id": "pathfinder", "persona_id": "amiri-chronicler", "display_name": "Amiri, Chronicler"},
                {"domain_id": "music", "persona_id": "luthier", "display_name": "Luthier"},
                {"domain_id": "general", "persona_id": "general-assistant", "display_name": "Sentinel"},
            ]
        )
        self.calls: list[tuple[str, str, Any]] = []

    async def chat(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> str:
        res = await self.chat_with_persona(
            user_id=user_id,
            content=content,
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
        )
        return res.content

    async def chat_with_persona(
        self,
        *,
        user_id: str,
        content: str,
        source: str = "discord",
        channel_id: str | None = None,
        workspace_id: str | None = None,
        thread_id: str | None = None,
    ) -> PersonaChatResult:
        payload = _build_message_payload(
            user_id=user_id,
            content=content,
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
        )
        self.calls.append(("CHAT", "message", payload))
        text = self.chat_fn(user_id, content) if self.chat_fn is not None else self.chat_reply
        binding = await self.resolve_binding(
            source=source,
            channel_id=channel_id or "",
            workspace_id=workspace_id,
            thread_id=thread_id,
            user_id=user_id,
        )
        return PersonaChatResult(
            content=text,
            model="in-memory",
            domain_id=binding.domain_id,
            persona_id=binding.persona_id,
            display_name=binding.display_name,
            avatar_url=binding.avatar_url,
        )

    async def resolve_binding(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        user_id: str | None = None,
    ) -> ChannelBindingView:
        self.calls.append(
            (
                "GET",
                "channels/resolve",
                {
                    "source": source,
                    "channel_id": channel_id,
                    "workspace_id": workspace_id,
                    "thread_id": thread_id,
                    "user_id": user_id,
                },
            )
        )
        key = (source, channel_id, workspace_id, thread_id)
        if key in self.bindings:
            return self.bindings[key]
        if thread_id is not None:
            parent_key = (source, channel_id, workspace_id, None)
            if parent_key in self.bindings:
                return self.bindings[parent_key]
        if workspace_id is None:
            return ChannelBindingView(
                source=source,
                channel_id=channel_id,
                workspace_id=None,
                thread_id=thread_id,
                domain_id="second_brain",
                persona_id="sentinel-default",
                display_name="Sentinel",
                is_bound=False,
                owner_only=True,
            )
        return ChannelBindingView(
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
            domain_id="general",
            persona_id="general-assistant",
            display_name="Sentinel",
            is_bound=False,
            owner_only=False,
        )

    async def bind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        domain_id: str,
        persona_id: str = "",
        display_name: str | None = None,
        avatar_url: str | None = None,
        access_mode: str = "channel_members",
        dimensions: Mapping[str, str] | None = None,
        actor_id: str = "",
    ) -> ChannelBindingView:
        resolved_persona = persona_id or {
            "second_brain": "sentinel-default",
            "pathfinder": "amiri-chronicler",
            "music": "luthier",
        }.get(domain_id, "general-assistant")
        resolved_name = display_name or {
            "second_brain": "Sentinel",
            "pathfinder": "Amiri, Chronicler",
            "music": "Luthier",
        }.get(domain_id, "Sentinel")
        binding = ChannelBindingView(
            source=source,
            channel_id=channel_id,
            workspace_id=workspace_id,
            thread_id=thread_id,
            domain_id=domain_id,
            persona_id=resolved_persona,
            display_name=resolved_name,
            avatar_url=avatar_url,
            access_mode="owner_only" if domain_id == "second_brain" else access_mode,
            is_bound=True,
            owner_only=(domain_id == "second_brain"),
            dimensions=dict(dimensions) if dimensions is not None else None,
        )
        self.calls.append(("POST", "channels/bind", {"channel_id": channel_id, "domain_id": domain_id, "actor_id": actor_id}))
        self.bindings[(source, channel_id, workspace_id, thread_id)] = binding
        return binding

    async def unbind_channel(
        self,
        *,
        source: str = "discord",
        channel_id: str,
        workspace_id: str | None = None,
        thread_id: str | None = None,
        actor_id: str = "",
    ) -> bool:
        self.calls.append(("POST", "channels/unbind", {"channel_id": channel_id, "actor_id": actor_id}))
        key = (source, channel_id, workspace_id, thread_id)
        return self.bindings.pop(key, None) is not None

    async def list_bindings(
        self,
        *,
        workspace_id: str | None = None,
        domain_id: str | None = None,
    ) -> list[ChannelBindingView]:
        self.calls.append(("GET", "channels", {"workspace_id": workspace_id, "domain_id": domain_id}))
        out: list[ChannelBindingView] = []
        for b in self.bindings.values():
            if workspace_id is not None and b.workspace_id != workspace_id:
                continue
            if domain_id is not None and b.domain_id != domain_id:
                continue
            out.append(b)
        return out

    async def list_personas(self, *, domain_id: str | None = None) -> list[dict[str, Any]]:
        self.calls.append(("GET", "personas", {"domain_id": domain_id}))
        if domain_id is None:
            return [dict(p) for p in self.personas]
        return [dict(p) for p in self.personas if p.get("domain_id") == domain_id]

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
