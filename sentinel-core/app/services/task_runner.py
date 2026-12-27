"""Background task scheduling seam."""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Any, Awaitable, Protocol


class TaskRunner(Protocol):
    def schedule(self, coro: Awaitable[object]) -> object:
        ...


class AsyncioTaskRunner:
    """Production adapter that retains strong Task references until completion."""

    def __init__(self) -> None:
        self._tasks: set[Any] = set()

    def schedule(self, coro: Awaitable[object]) -> object:
        task = asyncio.create_task(coro)
        if callable(getattr(task, "add_done_callback", None)):
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return task


class ManualTaskRunner:
    """Deterministic test adapter for driving scheduled coroutines explicitly."""

    def __init__(self) -> None:
        self._pending: deque[Awaitable[object]] = deque()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def schedule(self, coro: Awaitable[object]) -> Awaitable[object]:
        self._pending.append(coro)
        return coro

    async def run_next(self) -> bool:
        if not self._pending:
            return False
        coro = self._pending.popleft()
        await coro
        return True

    async def drain(self) -> int:
        count = 0
        while await self.run_next():
            count += 1
        return count
