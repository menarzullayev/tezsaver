"""Limit xizmati: kunlik miqdor, parallel vazifalar va chastota.

Haqiqiy Redis bilan ishlaydi — hisoblagich mantiqi soxta obyektda emas,
haqiqiy atomik amallarda tekshiriladi.
"""

from __future__ import annotations

import asyncio

import pytest

from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import ConcurrencyLimitError, DailyLimitReachedError, RateLimitedError

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

USER = 1_000_001


class TestDailyLimit:
    async def test_allows_up_to_the_limit(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 3)
        for _ in range(3):
            await limit_service.check_daily(USER, is_pro=False)
            await limit_service.consume_daily(USER, is_pro=False)
        with pytest.raises(DailyLimitReachedError):
            await limit_service.check_daily(USER, is_pro=False)

    async def test_consume_returns_running_total(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 5)
        assert await limit_service.consume_daily(USER, is_pro=False) == 1
        assert await limit_service.consume_daily(USER, is_pro=False) == 2

    async def test_zero_means_unlimited(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 0)
        for _ in range(50):
            await limit_service.check_daily(USER, is_pro=False)
            await limit_service.consume_daily(USER, is_pro=False)

    async def test_pro_uses_its_own_limit(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 1)
        await settings_service.set("limits.pro_daily_downloads", 0)
        await limit_service.consume_daily(USER, is_pro=True)
        await limit_service.consume_daily(USER, is_pro=True)
        await limit_service.check_daily(USER, is_pro=True)

    async def test_limit_change_takes_effect_immediately(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Admin limitni oshirsa, bot qayta ishga tushirilmasdan ta'sir qilsin."""
        await settings_service.set("limits.free_daily_downloads", 1)
        await limit_service.consume_daily(USER, is_pro=False)
        with pytest.raises(DailyLimitReachedError):
            await limit_service.check_daily(USER, is_pro=False)

        await settings_service.set("limits.free_daily_downloads", 5)
        await limit_service.check_daily(USER, is_pro=False)

    async def test_refund_returns_a_slot(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Yuklash yiqilsa, foydalanuvchidan limit yeyilmasligi kerak."""
        await settings_service.set("limits.free_daily_downloads", 1)
        await limit_service.consume_daily(USER, is_pro=False)
        await limit_service.refund_daily(USER)
        await limit_service.check_daily(USER, is_pro=False)

    async def test_refund_never_goes_negative(self, limit_service: LimitService) -> None:
        await limit_service.refund_daily(USER)
        await limit_service.refund_daily(USER)
        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_used == 0

    async def test_counter_is_isolated_per_user(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 1)
        await limit_service.consume_daily(USER, is_pro=False)
        await limit_service.check_daily(USER + 1, is_pro=False)


class TestConcurrency:
    async def test_blocks_second_job_for_free_user(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 1)
        await limit_service.acquire_job(USER, is_pro=False)
        with pytest.raises(ConcurrencyLimitError):
            await limit_service.acquire_job(USER, is_pro=False)

    async def test_release_frees_the_slot(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 1)
        await limit_service.acquire_job(USER, is_pro=False)
        await limit_service.release_job(USER)
        await limit_service.acquire_job(USER, is_pro=False)

    async def test_context_manager_releases_on_success(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 1)
        async with limit_service.job_slot(USER, is_pro=False):
            pass
        status = await limit_service.status(USER, is_pro=False)
        assert status.concurrent_used == 0

    async def test_context_manager_releases_on_error(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Vazifa xato bilan tugasa ham o'rin bo'shashi shart."""
        await settings_service.set("limits.free_concurrent_jobs", 1)
        with pytest.raises(RuntimeError):
            async with limit_service.job_slot(USER, is_pro=False):
                raise RuntimeError("yuklash yiqildi")
        await limit_service.acquire_job(USER, is_pro=False)

    async def test_pro_gets_more_slots(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.pro_concurrent_jobs", 3)
        for _ in range(3):
            await limit_service.acquire_job(USER, is_pro=True)
        with pytest.raises(ConcurrencyLimitError):
            await limit_service.acquire_job(USER, is_pro=True)

    async def test_release_without_acquire_is_safe(self, limit_service: LimitService) -> None:
        await limit_service.release_job(USER)


class TestRateLimit:
    async def test_second_immediate_request_is_rejected(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 5.0)
        await limit_service.check_rate(USER)
        with pytest.raises(RateLimitedError):
            await limit_service.check_rate(USER)

    async def test_allowed_again_after_window(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 0.1)
        await limit_service.check_rate(USER)
        await asyncio.sleep(0.15)
        await limit_service.check_rate(USER)

    async def test_zero_disables_rate_limiting(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 0.0)
        for _ in range(20):
            await limit_service.check_rate(USER)

    async def test_error_carries_retry_hint(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        """Foydalanuvchiga qancha kutishni aytish uchun ma'lumot bo'lishi kerak."""
        await settings_service.set("limits.rate_limit_seconds", 5.0)
        await limit_service.check_rate(USER)
        with pytest.raises(RateLimitedError) as exc_info:
            await limit_service.check_rate(USER)
        assert exc_info.value.context["retry_after"] > 0

    async def test_rate_limit_is_per_user(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 5.0)
        await limit_service.check_rate(USER)
        await limit_service.check_rate(USER + 1)


class TestStatus:
    async def test_reports_usage(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 10)
        await limit_service.consume_daily(USER, is_pro=False)
        await limit_service.acquire_job(USER, is_pro=False)
        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_used == 1
        assert status.daily_limit == 10
        assert status.concurrent_used == 1
        assert status.daily_remaining == 9

    async def test_remaining_is_none_when_unlimited(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 0)
        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_remaining is None

    async def test_reset_clears_everything(
        self, limit_service: LimitService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 10)
        await limit_service.consume_daily(USER, is_pro=False)
        await limit_service.acquire_job(USER, is_pro=False)
        await limit_service.reset(USER)
        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_used == 0
        assert status.concurrent_used == 0
