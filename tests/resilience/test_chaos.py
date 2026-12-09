"""Chaos: kutilmagan uzilishlarga tizim qanday javob beradi?

Bu yerda Redis konteyneri **haqiqatan** to'xtatiladi va qayta ishga
tushiriladi — soxta uzilish emas.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from tests.conftest import wait_for

pytestmark = [pytest.mark.chaos, pytest.mark.requires_redis]

CONTAINER = "tezsaver-redis"


def _docker_available() -> bool:
    """Docker mavjud va konteyner ishlaydimi?"""
    if shutil.which("docker") is None:
        return False
    result = subprocess.run(  # noqa: S603
        ["docker", "ps", "--filter", f"name={CONTAINER}", "--format", "{{.Names}}"],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=15,
    )
    return CONTAINER in result.stdout


def _docker(action: str) -> None:
    """Konteynerni to'xtatadi yoki ishga tushiradi."""
    subprocess.run(  # noqa: S603
        ["docker", action, CONTAINER],  # noqa: S607
        capture_output=True,
        timeout=30,
        check=False,
    )


class TestDatabaseWithoutRedis:
    """Redis yo'q bo'lganda ham bazaga tayanadigan qism ishlashi kerak."""

    async def test_settings_work_without_redis(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Sozlamalar Redis'siz ham o'qilishi va yozilishi kerak."""
        service = SettingsService(session_factory, redis=None)
        assert await service.get("gate.slots") == 3
        await service.set("gate.slots", 5)
        assert await service.get("gate.slots") == 5

    async def test_cache_works_without_redis(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Kesh statistikasi Redis'siz nol bo'ladi, lekin kesh o'zi ishlaydi."""
        settings = SettingsService(session_factory, redis=None)
        cache = CacheService(session_factory, settings, redis=None)

        await cache.store(platform="vk", media_id="chaos", quality="720p", file_id="F")
        found = await cache.lookup("vk", "chaos", "720p")
        assert found is not None and found.file_id == "F"

        stats = await cache.stats()
        assert stats.entries == 1
        assert stats.hits == 0  # hisoblagich Redis'da edi


class TestBrokenRedisConnection:
    """Yaroqsiz manzilga ulanish aniq xatolik berishi kerak, osib qo'ymasligi."""

    async def test_limit_service_raises_on_dead_redis(
        self, settings_service: SettingsService
    ) -> None:
        dead = Redis.from_url("redis://127.0.0.1:6399/15", decode_responses=True)
        await dead.aclose()
        broken = Redis.from_url(
            "redis://127.0.0.1:1/0", decode_responses=True, socket_connect_timeout=1
        )
        service = LimitService(broken, settings_service)
        with pytest.raises((RedisConnectionError, OSError)):
            await service.check_rate(1)
        await broken.aclose()

    async def test_failure_is_fast_not_hanging(self, settings_service: SettingsService) -> None:
        """Uzilish darhol ma'lum bo'lishi kerak — foydalanuvchi kutib qolmasin."""
        broken = Redis.from_url(
            "redis://127.0.0.1:1/0", decode_responses=True, socket_connect_timeout=1
        )
        service = LimitService(broken, settings_service)
        started = asyncio.get_running_loop().time()
        with pytest.raises((RedisConnectionError, OSError)):
            await service.check_rate(1)
        elapsed = asyncio.get_running_loop().time() - started
        await broken.aclose()
        assert elapsed < 5.0, f"uzilish {elapsed:.1f}s davom etdi — juda sekin"


@pytest.mark.slow
@pytest.mark.skipif(not _docker_available(), reason="Docker yoki Redis konteyneri yo'q")
class TestRealRedisOutage:
    """Redis konteynerini haqiqatan to'xtatib, tiklanishni tekshiramiz."""

    async def test_service_recovers_after_container_restart(
        self, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        await redis_client.set("chaos:probe", "1")
        assert await redis_client.get("chaos:probe") == "1"

        _docker("stop")
        try:
            with pytest.raises((RedisConnectionError, OSError)):
                await redis_client.get("chaos:probe")
        finally:
            _docker("start")

        async def redis_is_back() -> bool:
            try:
                return bool(await redis_client.ping())
            except Exception:
                return False

        assert await wait_for(redis_is_back, limit=30.0, interval=0.5), "Redis qayta ishga tushmadi"

    async def test_database_survives_redis_outage(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis_client: Redis,
    ) -> None:
        """Redis yo'q bo'lganda ham bazaga yozish davom etishi kerak."""
        service = SettingsService(session_factory, redis=None)
        _docker("stop")
        try:
            await service.set("gate.slots", 4)
            assert await service.get("gate.slots") == 4
        finally:
            _docker("start")

        async def redis_is_back() -> bool:
            try:
                return bool(await redis_client.ping())
            except Exception:
                return False

        await wait_for(redis_is_back, limit=30.0, interval=0.5)


class TestPartialFailures:
    async def test_one_bad_setting_does_not_break_the_rest(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bitta buzuq qator butun sozlamalar tizimini yiqitmasligi kerak."""
        from app.modules.settings.infrastructure.model import Setting

        async with session_factory() as session:
            session.add(Setting(key="gate.slots", value="buzuq"))
            session.add(Setting(key="limits.free_daily_downloads", value="25"))
            await session.commit()
        await settings_service.refresh()

        assert await settings_service.get("gate.slots") == 3  # standartga qaytdi
        assert await settings_service.get("limits.free_daily_downloads") == 25  # ishlaydi

    async def test_unknown_key_in_database_is_ignored(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Reyestrdan olib tashlangan eski kalit xatolik bermasligi kerak."""
        from app.modules.settings.infrastructure.model import Setting

        async with session_factory() as session:
            session.add(Setting(key="eski.olib_tashlangan", value="1"))
            await session.commit()
        await settings_service.refresh()

        effective = await settings_service.all_effective()
        assert "eski.olib_tashlangan" not in effective
        assert await settings_service.get("gate.slots") == 3
