"""Fon broadcast vazifalari shutdown'da bekor qilinadi va osilib qolmaydi.

Kuzatilmagan `create_task` teardown paytida jadvalni o'chirish bilan poyga berardi
(PostgreSQL DeadlockDetectedError). Konteyner endi vazifalarni saqlaydi va yopishda
ularni bekor qiladi.
"""

from __future__ import annotations

import asyncio
import contextlib
import types
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.infrastructure.container import Container

pytestmark = pytest.mark.unit


def _fake_container(background: set[asyncio.Task[None]]) -> Any:
    fake = SimpleNamespace(
        background=background,
        settings=SimpleNamespace(stop_listener=AsyncMock()),
        queue=SimpleNamespace(aclose=AsyncMock()),
        redis=SimpleNamespace(aclose=AsyncMock()),
        engine=SimpleNamespace(dispose=AsyncMock()),
    )
    fake.cancel_background = types.MethodType(Container.cancel_background, fake)
    return fake


async def test_aclose_cancels_running_campaign() -> None:
    task: asyncio.Task[None] = asyncio.create_task(asyncio.sleep(3600))
    fake = _fake_container({task})

    await Container.aclose(fake)

    assert task.cancelled()
    fake.settings.stop_listener.assert_awaited_once()


async def test_cancel_background_is_bounded_when_task_ignores_cancel() -> None:
    async def stubborn() -> None:
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            await asyncio.sleep(3600)

    task: asyncio.Task[None] = asyncio.create_task(stubborn())
    await asyncio.sleep(0)
    fake = _fake_container({task})

    await asyncio.wait_for(Container.cancel_background(fake, grace_seconds=0.1), timeout=5)

    assert not task.done(), "vazifa bekor qilinmadi, lekin kutish chegaralangan bo'lishi kerak"
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


async def test_no_background_tasks_is_a_noop() -> None:
    fake = _fake_container(set())

    await asyncio.wait_for(Container.cancel_background(fake), timeout=1)
