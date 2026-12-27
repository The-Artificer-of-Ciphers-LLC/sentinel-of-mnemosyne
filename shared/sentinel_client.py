"""Canonical HTTP client for Sentinel Core — used by all interfaces."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from sentinel_shared.judge_contract import JudgeRequest, JudgeVerdict


def _judge_contract():
    try:
        from sentinel_shared import judge_contract
    except ModuleNotFoundError:
        from shared.sentinel_shared import judge_contract
    return judge_contract

logger = logging.getLogger(__name__)


class SentinelCoreClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 200.0):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def send_message(self, user_id: str, content: str, client: httpx.AsyncClient) -> str:
        try:
            resp = await client.post(
                f"{self._base_url}/message",
                json={"content": content, "user_id": user_id},
                headers={"X-Sentinel-Key": self._api_key},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            return resp.json()["content"]
        except httpx.TimeoutException:
            logger.error("Core request timed out after %ss", self._timeout)
            return "The Sentinel took too long to respond. Try again."
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                logger.error("Auth mismatch — check SENTINEL_API_KEY")
                return "Authentication error. Check configuration."
            if status == 422:
                logger.warning("Context too long for model window")
                return "Your message plus context is too long. Try a shorter message."
            logger.error("Core returned HTTP %d: %s", status, exc.response.text)
            return f"Something went wrong (HTTP {status})."
        except httpx.ConnectError:
            logger.error("Cannot reach Sentinel Core at %s", self._base_url)
            return "Cannot reach the Sentinel. Is sentinel-core running?"
        except Exception as exc:
            logger.exception("Unexpected error calling Core: %s", exc)
            return "An unexpected error occurred."

    async def post_to_module(self, path: str, payload: dict, client: httpx.AsyncClient) -> dict:
        """POST to a sentinel-core module proxy path.

        Unlike send_message(), this method raises on error so callers can
        format domain-specific error messages (e.g., 409 NPC collision).

        Args:
            path: Module proxy path, e.g. 'modules/pathfinder/npc/create'.
                  Leading slash is stripped automatically.
            payload: JSON-serializable request body.
            client: Caller-owned httpx.AsyncClient (same pattern as send_message).

        Returns:
            Parsed JSON response dict.

        Raises:
            httpx.HTTPStatusError: On 4xx/5xx responses.
            httpx.ConnectError: If sentinel-core is unreachable.
            httpx.TimeoutException: If request exceeds self._timeout.
        """
        resp = await client.post(
            f"{self._base_url}/{path.lstrip('/')}",
            json=payload,
            headers={"X-Sentinel-Key": self._api_key},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def complete(
        self,
        messages: list[dict],
        client: httpx.AsyncClient,
        stop: list[str] | None = None,
        temperature: float | None = None,
        task: str = "chat",
    ) -> dict:
        """POST /provider/complete — thin chat/completion passthrough to core.

        Mirrors post_to_module()'s raise-on-error posture EXACTLY (NOT
        send_message()'s swallow-to-string posture) so pf2e call sites get
        real exceptions to react to.

        Args:
            messages: list of {"role": ..., "content": ...} dicts.
            client: Caller-owned httpx.AsyncClient (same pattern as send_message).
            stop: optional stop sequences forwarded to core.
            temperature: optional sampling temperature forwarded to core.
            task: which model TIER to answer with — "chat", "structured" or
                "fast". This is deliberately a task NAME and not a model or a
                profile: ADR-0007 decision 7 makes core the only process that
                asks the backend which model is loaded, so a module that named a
                model would be a second discoverer with its own cache. Naming a
                tier is how a module expresses what it needs without discovering
                anything. Core rejects an unrecognised value with 422.

        Returns:
            Parsed JSON response dict: {"content": str, "model": str}.
            ``model`` is the RESOLVED model id — the model that actually
            answered — not the backend/provider name it used to carry.

        Raises:
            httpx.HTTPStatusError: On 4xx/5xx responses.
            httpx.ConnectError: If sentinel-core is unreachable.
            httpx.TimeoutException: If request exceeds self._timeout.

        Deploy note: core and the pf2e module ship from one compose stack and
        restart together, so this field is added without an
        optional-for-one-release shim. Both images MUST ship in the same deploy.
        """
        resp = await client.post(
            f"{self._base_url}/provider/complete",
            json={
                "messages": messages,
                "stop": stop,
                "temperature": temperature,
                "task": task,
            },
            headers={"X-Sentinel-Key": self._api_key},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def embed(
        self,
        texts: list[str],
        client: httpx.AsyncClient,
        *,
        purpose: str | None = None,
    ) -> dict:
        """POST /embeddings — thin embeddings passthrough to core."""
        payload: dict[str, object] = {"texts": texts}
        if purpose is not None:
            payload["purpose"] = purpose
        resp = await client.post(
            f"{self._base_url}/embeddings",
            json=payload,
            headers={"X-Sentinel-Key": self._api_key},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def judge(
        self,
        request: JudgeRequest,
        client: httpx.AsyncClient,
        *,
        timeout: float | None = None,
    ) -> JudgeVerdict:
        """POST /provider/judge — evaluate binary criteria over shared context.

        Raises HTTPStatusError on 401/422 (auth or contract bug). Degrades
        Core transport / timeout / 5xx errors into an ``unavailable`` verdict
        so optional judge outages never crash module workflows.
        """
        jc = _judge_contract()
        try:
            resp = await client.post(
                f"{self._base_url}/provider/judge",
                json=request.to_dict(),
                headers={"X-Sentinel-Key": self._api_key},
                timeout=timeout if timeout is not None else min(self._timeout, 60.0),
            )
        except httpx.TimeoutException:
            return jc.JudgeVerdict(status="unavailable", passed=None, reason="timeout")
        except httpx.ConnectError:
            return jc.JudgeVerdict(status="unavailable", passed=None, reason="core_unreachable")
        except httpx.HTTPError:
            return jc.JudgeVerdict(status="unavailable", passed=None, reason="core_unreachable")

        if resp.status_code in (502, 503, 504):
            return jc.JudgeVerdict(status="unavailable", passed=None, reason="core_unreachable")
        resp.raise_for_status()
        return jc.JudgeVerdict.from_dict(resp.json())


class RemoteJudgeAdapter:
    """Module-side ``JudgePort`` adapter backed by ``SentinelCoreClient.judge``."""

    def __init__(self, core_client: SentinelCoreClient, *, timeout: float = 60.0) -> None:
        self._client = core_client
        self._timeout = timeout

    async def evaluate(self, request: JudgeRequest) -> JudgeVerdict:
        async with httpx.AsyncClient(timeout=self._timeout) as http_client:
            return await self._client.judge(request, http_client, timeout=self._timeout)
