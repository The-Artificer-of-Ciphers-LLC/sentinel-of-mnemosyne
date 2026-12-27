import asyncio

import pytest

from app.services.task_runner import AsyncioTaskRunner, ManualTaskRunner


def test_asyncio_task_runner_uses_create_task(monkeypatch):
    called = {"count": 0}
    task = object()

    def _fake_create_task(coro):
        called["count"] += 1
        coro.close()
        return task

    monkeypatch.setattr(asyncio, "create_task", _fake_create_task)

    async def _work():
        return None

    runner = AsyncioTaskRunner()
    scheduled = runner.schedule(_work())

    assert called["count"] == 1
    assert scheduled is task


@pytest.mark.asyncio
async def test_asyncio_task_runner_retains_and_releases_task_reference():
    gate = asyncio.Event()
    finished = False

    async def _work():
        nonlocal finished
        await gate.wait()
        finished = True

    runner = AsyncioTaskRunner()
    task = runner.schedule(_work())
    assert task in runner._tasks

    gate.set()
    await task
    # Allow done callback to run if scheduled on next loop tick
    await asyncio.sleep(0)

    assert finished is True
    assert task not in runner._tasks


@pytest.mark.asyncio
async def test_manual_task_runner_runs_explicitly():
    order: list[str] = []

    async def _first():
        order.append("first")

    async def _second():
        order.append("second")

    runner = ManualTaskRunner()
    assert runner.pending_count == 0
    assert await runner.run_next() is False

    runner.schedule(_first())
    runner.schedule(_second())
    assert runner.pending_count == 2

    assert await runner.run_next() is True
    assert order == ["first"]
    assert runner.pending_count == 1

    ran = await runner.drain()
    assert ran == 1
    assert order == ["first", "second"]
    assert runner.pending_count == 0
