"""Yuklama ostidagi xatti-harakat: load, stress, spike va soak.

Bu testlar sekin, shuning uchun `slow` bilan belgilangan va standart
ishga tushirishda o'tkazib yuboriladi:

    pytest -m "load or stress or spike or soak" --override-ini="addopts="

O'lchov absolyut tezlik emas — mashinadan mashinaga farq qiladi. Tekshirilayotgan
narsa **to'g'rilik**: yuklama ostida hisoblagichlar buzilmasligi, kesh mos
javob berishi va xotira o'smasligi.
"""

from __future__ import annotations

import asyncio
import gc
import time
from collections.abc import Awaitable
from dataclasses import dataclass

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.model import MediaCache
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import DailyLimitReachedError

pytestmark = [pytest.mark.slow, pytest.mark.requires_redis]


@dataclass(frozen=True, slots=True)
class Measurement:
    """O'lchov natijasi."""

    operations: int
    seconds: float
    failures: int

    @property
    def ops_per_second(self) -> float:
        return self.operations / self.seconds if self.seconds else 0.0


async def _measure(coroutines: list[Awaitable[object]], *, label: str) -> Measurement:
    """Korutinalarni parallel bajarib, natijani o'lchaydi."""
    started = time.perf_counter()
    results = await asyncio.gather(*coroutines, return_exceptions=True)
    elapsed = time.perf_counter() - started
    failures = sum(1 for r in results if isinstance(r, BaseException))
    measurement = Measurement(len(results), elapsed, failures)
    print(
        f"\n[{label}] {measurement.operations} amal / {elapsed:.2f}s "
        f"= {measurement.ops_per_second:.0f} op/s, xato: {failures}"
    )
    return measurement


@pytest.mark.load
class TestNormalLoad:
    """Normal yuklama: tizim kutilgandek ishlashi kerak."""

    async def test_cache_lookups_under_load(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        await cache_service.store(
            platform="instagram", media_id="load", quality="720p", file_id="F"
        )
        measurement = await _measure(
            [cache_service.lookup("instagram", "load", "720p") for _ in range(200)],
            label="kesh o'qish",
        )
        assert measurement.failures == 0

    async def test_settings_reads_are_cheap(self, settings_service: SettingsService) -> None:
        """Sozlama o'qish keshlangani uchun tez bo'lishi kerak."""
        await settings_service.get("gate.slots")  # keshni isitish
        measurement = await _measure(
            [settings_service.get("gate.slots") for _ in range(2_000)],
            label="sozlama o'qish",
        )
        assert measurement.failures == 0
        assert measurement.ops_per_second > 1_000, "keshlangan o'qish juda sekin"

    async def test_limit_checks_under_load(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 0)
        measurement = await _measure(
            [limit_service.check_daily(i, is_pro=False) for i in range(500)],
            label="limit tekshiruvi",
        )
        assert measurement.failures == 0


@pytest.mark.stress
class TestStress:
    """Chegaraviy yuklama: to'g'rilik saqlanishi kerak."""

    async def test_counter_stays_exact_under_heavy_contention(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Bitta foydalanuvchiga 1000 parallel so'rov — hisoblagich aniq qolsin."""
        limit = 50
        await settings_service.set("limits.free_daily_downloads", limit)

        await _measure(
            [limit_service.consume_daily(42, is_pro=False) for _ in range(1_000)],
            label="raqobatli hisoblagich",
        )
        status = await limit_service.status(42, is_pro=False)
        assert status.daily_used == limit, (
            f"hisoblagich {status.daily_used}, kutilgan {limit} — poyga holati bor"
        )

    async def test_cache_writes_do_not_duplicate(
        self,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bir xil kalitga 200 parallel yozish bitta qator qoldirishi kerak."""
        await _measure(
            [
                cache_service.store(
                    platform="tiktok", media_id="stress", quality="720p", file_id="F"
                )
                for _ in range(200)
            ],
            label="raqobatli kesh yozish",
        )
        async with session_factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(MediaCache).where(MediaCache.media_id == "stress")
            )
        assert count == 1

    async def test_many_distinct_users(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """2000 xil foydalanuvchi bir vaqtda — kalitlar aralashmasligi kerak."""
        await settings_service.set("limits.free_daily_downloads", 1)
        await _measure(
            [limit_service.consume_daily(100_000 + i, is_pro=False) for i in range(2_000)],
            label="2000 foydalanuvchi",
        )
        for offset in (0, 999, 1_999):
            with pytest.raises(DailyLimitReachedError):
                await limit_service.check_daily(100_000 + offset, is_pro=False)


@pytest.mark.spike
class TestSpike:
    """Keskin yuklama sakrashi."""

    async def test_sudden_burst_is_absorbed(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        """Tinch holatdan keyin 500 ta bir vaqtdagi so'rov."""
        await cache_service.store(platform="youtube", media_id="spike", quality="720p", file_id="F")
        await cache_service.lookup("youtube", "spike", "720p")
        await asyncio.sleep(0.1)

        measurement = await _measure(
            [cache_service.lookup("youtube", "spike", "720p") for _ in range(500)],
            label="sakrash",
        )
        assert measurement.failures == 0

    async def test_service_recovers_after_spike(self, cache_service: CacheService) -> None:
        """Sakrashdan keyin oddiy so'rov yana normal ishlashi kerak."""
        await cache_service.store(
            platform="youtube", media_id="spike2", quality="720p", file_id="F"
        )
        await _measure(
            [cache_service.lookup("youtube", "spike2", "720p") for _ in range(300)],
            label="sakrash oldidan",
        )
        result = await cache_service.lookup("youtube", "spike2", "720p")
        assert result is not None and result.file_id == "F"

    async def test_settings_change_during_spike(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Yuklama paytida admin limitni o'zgartirsa — tizim yiqilmasligi kerak."""
        await settings_service.set("limits.free_daily_downloads", 100)

        async def change_limit() -> None:
            await asyncio.sleep(0.01)
            await settings_service.set("limits.free_daily_downloads", 10)

        results = await asyncio.gather(
            change_limit(),
            *(limit_service.consume_daily(777, is_pro=False) for _ in range(200)),
            return_exceptions=True,
        )
        unexpected = [
            r
            for r in results
            if isinstance(r, BaseException) and not isinstance(r, DailyLimitReachedError)
        ]
        assert not unexpected, f"kutilmagan xatoliklar: {unexpected}"


@pytest.mark.soak
class TestSoak:
    """Uzoq muddatli ishlash: resurs sizib chiqmasligi kerak."""

    async def test_repeated_cycles_do_not_grow_memory(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        """20 sikl, har birida 40 amal — obyektlar soni barqaror qolishi kerak.

        Ilgari 100 ta edi va CI'da pool navbati `pool_timeout` dan oshib
        ketardi: har bir `lookup` o'z sessiyasini ochadi va hit'da `hits` ni
        yozadi, SQLite esa yozuvni ketma-ket bajaradi. Bu yerda o'lchanayotgan
        narsa parallellik emas, sikllar bo'ylab xotira o'sishi — parallellik
        uchun `TestSpike` bor.
        """
        await cache_service.store(
            platform="instagram", media_id="soak", quality="720p", file_id="F"
        )

        gc.collect()
        baseline = len(gc.get_objects())

        for _ in range(20):
            await asyncio.gather(
                *(cache_service.lookup("instagram", "soak", "720p") for _ in range(40))
            )
            await settings_service.get("gate.slots")

        gc.collect()
        final = len(gc.get_objects())
        growth = (final - baseline) / baseline
        print(f"\n[soak] obyektlar: {baseline} -> {final} ({growth:+.1%})")
        assert growth < 0.25, f"obyektlar soni {growth:.1%} ga o'sdi — sizish ehtimoli"

    async def test_counters_survive_long_run(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Uzoq ishlashda hisoblagich buzilmasligi kerak."""
        await settings_service.set("limits.free_daily_downloads", 0)
        for cycle in range(50):
            await limit_service.consume_daily(31_337, is_pro=False)
            if cycle % 10 == 0:
                status = await limit_service.status(31_337, is_pro=False)
                assert status.daily_used == cycle + 1

    async def test_job_slots_never_leak(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """500 sikldan keyin band o'rinlar qolmasligi kerak."""
        await settings_service.set("limits.free_concurrent_jobs", 2)

        async def work(index: int) -> None:
            try:
                async with limit_service.job_slot(4_242, is_pro=False):
                    if index % 3 == 0:
                        raise RuntimeError("sun'iy xatolik")
            except RuntimeError:
                pass

        for batch in range(50):
            await asyncio.gather(*(work(batch * 10 + i) for i in range(10)), return_exceptions=True)

        status = await limit_service.status(4_242, is_pro=False)
        assert status.concurrent_used == 0, f"{status.concurrent_used} ta o'rin sizib chiqdi"
