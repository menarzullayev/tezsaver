"""Band probe porti botni to'xtatmaydi: xato bir qator, heartbeat ishlayveradi.

Port band qilish uchun haqiqiy soket ochiladi (127.0.0.1, bo'sh port).
"""

from __future__ import annotations

import io
import json
import socket
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.infrastructure.observability.monitoring import Monitoring
from app.shared.config.logging_setup import configure_logging

pytestmark = pytest.mark.unit


class _FakeBot:
    async def get_me(self) -> None:
        return None


class _GoodRedis:
    async def ping(self) -> bool:
        return True


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _errors(stream: io.StringIO) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
    return [row for row in rows if row.get("event") == "probe_server_failed"]


async def test_busy_port_does_not_stop_the_process() -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)
    engine = create_async_engine("sqlite+aiosqlite://")
    busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    port = int(busy.getsockname()[1])
    monitoring = Monitoring(
        bot=cast(Any, _FakeBot()),
        engine=engine,
        redis=_GoodRedis(),
        ping_key="",
        slug="tezsaver-bot",
        port=port,
    )
    try:
        await monitoring.start()  # xato ko'tarmasligi kerak
        assert monitoring._runner is None
        assert monitoring._heartbeat is not None
        assert not monitoring._heartbeat.done()
        rows = _errors(stream)
        assert len(rows) == 1
        assert rows[0]["port"] == port
        assert rows[0]["level"] == "error"
    finally:
        await monitoring.stop()
        busy.close()
        await engine.dispose()


async def test_two_instances_on_one_port_second_one_logs_and_runs() -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)
    engine = create_async_engine("sqlite+aiosqlite://")
    port = _free_port()
    first = Monitoring(
        bot=cast(Any, _FakeBot()),
        engine=engine,
        redis=_GoodRedis(),
        ping_key="",
        slug="tezsaver-bot",
        port=port,
    )
    second = Monitoring(
        bot=cast(Any, _FakeBot()),
        engine=engine,
        redis=_GoodRedis(),
        ping_key="",
        slug="tezsaver-worker",
        port=port,
    )
    try:
        await first.start()
        await second.start()  # ikkinchisi ham xato bermasdan ishga tushadi
        assert first._runner is not None
        assert second._runner is None
        assert second._heartbeat is not None
        assert len(_errors(stream)) == 1
    finally:
        await second.stop()
        await first.stop()
        await engine.dispose()
