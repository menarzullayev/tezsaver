"""Monitoring: heartbeat, tayyorlik va probe endpoint'lari (fake sessiya/ping, haqiqiy aiohttp).

Tekshiruvlar tarmoqqa chiqmaydi: Healthchecks sessiyasi fake, Redis va baza xato beradigan
qilib yasaladi. Kalit va URL'lar ish vaqtida yasaladi.
"""

from __future__ import annotations

import time
from typing import Any, cast

import pytest
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy.ext.asyncio import create_async_engine

from app.infrastructure.observability import heartbeat as hb
from app.infrastructure.observability import readiness as rd
from app.infrastructure.observability.probes import HOST, make_app

pytestmark = pytest.mark.unit


class FakeResponse:
    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    def raise_for_status(self) -> None:
        return None


class FakeSession:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def get(self, url: str) -> FakeResponse:
        self.urls.append(url)
        return FakeResponse()


async def _ready() -> bool:
    return True


async def _not_ready() -> bool:
    return False


def _key() -> str:
    return "-".join(["ping", "key"])


async def test_tick_pings_plain_when_ready() -> None:
    session = FakeSession()
    assert await hb.tick(cast(Any, session), _key(), "tezsaver-bot", is_ready=_ready) is True
    assert session.urls[-1].endswith("/tezsaver-bot?create=1")


async def test_tick_pings_fail_when_not_ready() -> None:
    session = FakeSession()
    assert await hb.tick(cast(Any, session), _key(), "tezsaver-bot", is_ready=_not_ready) is False
    assert session.urls[-1].endswith("/tezsaver-bot/fail?create=1")


async def test_tick_without_session_sends_nothing_but_still_pulses_and_checks() -> None:
    seen: list[str] = []

    async def pulse() -> None:
        seen.append("pulse")

    assert await hb.tick(None, "", "tezsaver-bot", is_ready=_ready, pulse=pulse) is True
    assert seen == ["pulse"]


async def test_failing_pulse_is_logged_not_raised() -> None:
    async def pulse() -> None:
        raise RuntimeError("getMe failed")

    assert await hb.tick(None, "", "tezsaver-bot", is_ready=_ready, pulse=pulse) is True


def test_no_loop_without_key_and_without_pulse() -> None:
    assert hb.start_heartbeat("", "tezsaver-worker", is_ready=_ready) is None


def test_ping_url_carries_key_and_signal() -> None:
    assert hb.ping_url("K", "s", "/fail") == "https://hc-ping.com/K/s/fail?create=1"


class _BadEngine:
    def connect(self) -> Any:
        raise OSError("db down")


class _BadRedis:
    async def ping(self) -> None:
        raise ConnectionError("redis down")


class _GoodRedis:
    async def ping(self) -> bool:
        return True


async def test_db_and_redis_failures_are_reported_not_raised() -> None:
    assert await rd.check_db(cast(Any, _BadEngine())) is False
    assert await rd.check_redis(_BadRedis()) is False


def test_telegram_health_goes_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    health = rd.TelegramHealth()
    assert health.healthy() is False
    health.mark()
    assert health.healthy() is True
    clock[0] += rd.STALE_AFTER_S + 1
    assert health.healthy() is False


async def test_probe_endpoints_report_readiness() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    health = rd.TelegramHealth()
    app = make_app(engine=engine, redis=_GoodRedis(), telegram=health)
    async with TestClient(TestServer(app)) as client:
        assert (await client.get("/health")).status == 200
        ready = await client.get("/ready")
        assert ready.status == 503  # Telegram getMe hali bo'lmagan
        health.mark()
        ready = await client.get("/ready")
        assert ready.status == 200
        body = await ready.json()
        assert body == {"ready": True, "db": True, "redis": True, "telegram": True}
        metrics = await client.get("/metrics")
        assert metrics.content_type == "text/plain"
        text = await metrics.text()
        assert "tezsaver_ready 1.0" in text
        assert "tezsaver_telegram_up 1.0" in text
    await engine.dispose()


async def test_ready_is_503_when_redis_is_down() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    app = make_app(engine=engine, redis=_BadRedis(), telegram=None)
    async with TestClient(TestServer(app)) as client:
        assert (await client.get("/ready")).status == 503
        text = await (await client.get("/metrics")).text()
        assert "tezsaver_redis_up 0.0" in text
        assert "telegram" not in text
    await engine.dispose()


def test_probes_listen_on_loopback_only() -> None:
    assert HOST == "127.0.0.1"
