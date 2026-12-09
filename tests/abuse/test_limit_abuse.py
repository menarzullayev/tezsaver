"""Spam va suiiste'molga qarshi himoya.

Asosiy savol: limitlar parallel hujum ostida ham ushlab turadimi? Klassik
xatolik — "tekshir, keyin sarfla" (TOCTOU): ikki so'rov bir vaqtda tekshiruvdan
o'tib, chegaradan oshib ketadi.
"""

from __future__ import annotations

import asyncio

import pytest

from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import ConcurrencyLimitError, DailyLimitReachedError, RateLimitedError

pytestmark = [pytest.mark.abuse, pytest.mark.requires_redis]

USER = 2_000_002


class TestConcurrentDailyLimit:
    async def test_parallel_consume_never_exceeds_limit(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """50 ta parallel so'rovdan faqat limitgacha bo'lgani o'tishi kerak."""
        limit = 5
        await settings_service.set("limits.free_daily_downloads", limit)

        results = await asyncio.gather(
            *(limit_service.consume_daily(USER, is_pro=False) for _ in range(50)),
            return_exceptions=True,
        )
        allowed = [r for r in results if not isinstance(r, BaseException)]
        rejected = [r for r in results if isinstance(r, DailyLimitReachedError)]

        assert len(allowed) == limit, f"{len(allowed)} ta o'tdi, {limit} kutilgandi"
        assert len(rejected) == 50 - limit
        assert not [
            r
            for r in results
            if isinstance(r, BaseException) and not isinstance(r, DailyLimitReachedError)
        ]

    async def test_counter_matches_allowed_requests(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Hisoblagich haqiqatda o'tgan so'rovlar soniga teng bo'lishi kerak."""
        await settings_service.set("limits.free_daily_downloads", 8)
        await asyncio.gather(
            *(limit_service.consume_daily(USER, is_pro=False) for _ in range(40)),
            return_exceptions=True,
        )
        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_used == 8

    async def test_burst_from_many_users_does_not_cross_contaminate(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Bir foydalanuvchining spam'i boshqasini bloklamasligi kerak."""
        await settings_service.set("limits.free_daily_downloads", 2)
        spammer, victim = USER, USER + 1

        await asyncio.gather(
            *(limit_service.consume_daily(spammer, is_pro=False) for _ in range(30)),
            return_exceptions=True,
        )
        await limit_service.check_daily(victim, is_pro=False)


class TestConcurrentJobSlots:
    async def test_parallel_acquire_respects_limit(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 2)
        results = await asyncio.gather(
            *(limit_service.acquire_job(USER, is_pro=False) for _ in range(20)),
            return_exceptions=True,
        )
        granted = [r for r in results if r is None]
        assert len(granted) == 2

    async def test_slots_recover_after_parallel_release(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 3)

        async def work() -> None:
            async with limit_service.job_slot(USER, is_pro=False):
                await asyncio.sleep(0.01)

        await asyncio.gather(*(work() for _ in range(3)))
        status = await limit_service.status(USER, is_pro=False)
        assert status.concurrent_used == 0

    async def test_failed_jobs_do_not_leak_slots(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Ketma-ket yiqilgan vazifalar o'rinni band qilib qo'ymasligi kerak."""
        await settings_service.set("limits.free_concurrent_jobs", 1)

        async def failing() -> None:
            with pytest.raises(ValueError):
                async with limit_service.job_slot(USER, is_pro=False):
                    raise ValueError("yiqildi")

        for _ in range(10):
            await failing()

        status = await limit_service.status(USER, is_pro=False)
        assert status.concurrent_used == 0


class TestFloodProtection:
    async def test_rapid_fire_requests_are_throttled(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """100 ta ketma-ket so'rovdan faqat bittasi o'tishi kerak."""
        await settings_service.set("limits.rate_limit_seconds", 10.0)
        results = await asyncio.gather(
            *(limit_service.check_rate(USER) for _ in range(100)),
            return_exceptions=True,
        )
        passed = [r for r in results if r is None]
        assert len(passed) == 1, f"{len(passed)} ta so'rov o'tdi, 1 kutilgandi"

    async def test_throttle_does_not_block_other_users(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 10.0)
        await asyncio.gather(
            *(limit_service.check_rate(USER) for _ in range(50)),
            return_exceptions=True,
        )
        await limit_service.check_rate(USER + 999)

    async def test_error_context_does_not_leak_other_users(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Xatolik konteksti faqat so'rov egasiga tegishli bo'lishi kerak."""
        await settings_service.set("limits.rate_limit_seconds", 5.0)
        await limit_service.check_rate(USER)
        with pytest.raises(RateLimitedError) as exc_info:
            await limit_service.check_rate(USER)
        assert exc_info.value.context["user_id"] == USER


class TestAdminOverride:
    async def test_admin_can_unblock_a_user_instantly(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Noto'g'ri bloklangan foydalanuvchini admin darhol ozod qila olsin."""
        await settings_service.set("limits.free_daily_downloads", 1)
        await limit_service.consume_daily(USER, is_pro=False)
        with pytest.raises(DailyLimitReachedError):
            await limit_service.check_daily(USER, is_pro=False)

        await limit_service.reset(USER)
        await limit_service.check_daily(USER, is_pro=False)

    async def test_tightening_limit_applies_to_active_abuser(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Hujum paytida limitni pasaytirish darhol kuchga kirishi kerak."""
        await settings_service.set("limits.free_daily_downloads", 100)
        for _ in range(5):
            await limit_service.consume_daily(USER, is_pro=False)

        await settings_service.set("limits.free_daily_downloads", 3)
        with pytest.raises(DailyLimitReachedError):
            await limit_service.check_daily(USER, is_pro=False)

    async def test_concurrency_limit_can_be_dropped_to_stop_abuse(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 5)
        await limit_service.acquire_job(USER, is_pro=False)
        await settings_service.set("limits.free_concurrent_jobs", 1)
        with pytest.raises(ConcurrencyLimitError):
            await limit_service.acquire_job(USER, is_pro=False)
