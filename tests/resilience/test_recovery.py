"""Recovery: bog'liqlik qaytganda tizim tiklanadimi?

Telegram API va Redis vaqtincha ishlamay qolishi mumkin. Savol — ular
qaytganda xizmat o'zi tiklanadimi, yoki qayta ishga tushirish kerakmi?
"""

from __future__ import annotations

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateService
from tests.support.factories import create_placement
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.recovery, pytest.mark.requires_redis]

USER = 12_000_001
CHANNEL = -1004000000001


class TestTelegramApiRecovery:
    async def test_gate_works_again_after_api_recovers(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """API yiqilganda o'tkazib yuborilgan foydalanuvchi keyin to'g'ri tekshiriladi."""
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)

        telegram_state.fail("getChatMember", 502, "Bad Gateway")
        assert (await gate_service.check(USER, is_pro=False)).passed, (
            "uzilish paytida foydalanuvchi bloklanmasligi kerak"
        )

        telegram_state.recover("getChatMember")
        decision = await gate_service.check(USER, is_pro=False)
        assert not decision.passed, "API qaytgach obuna qayta tekshirilishi kerak"

    async def test_failed_check_is_not_cached(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Uzilish natijasi keshlanib qolsa, xizmat uzoq vaqt noto'g'ri ishlardi."""
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)

        telegram_state.fail("getChatMember", 500, "Internal Server Error")
        await gate_service.check(USER, is_pro=False)

        telegram_state.recover("getChatMember")
        telegram_state.set_member(CHANNEL, USER)
        assert (await gate_service.check(USER, is_pro=False)).reason == "subscribed"

    async def test_intermittent_failures_are_survived(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Uzilish va tiklanish navbatma-navbat kelganda ham ishlashi kerak."""
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        telegram_state.set_member(CHANNEL, USER)

        for cycle in range(5):
            if cycle % 2 == 0:
                telegram_state.fail("getChatMember", 503, "Service Unavailable")
            else:
                telegram_state.recover("getChatMember")
            await gate_service.invalidate_membership(CHANNEL, USER)
            assert (await gate_service.check(USER, is_pro=False)).passed


class TestSettingsRecovery:
    async def test_corrupted_value_recovers_after_fix(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Buzuq qiymat tuzatilgach, xizmat yangi qiymatni olishi kerak."""
        from app.modules.settings.infrastructure.model import Setting

        async with session_factory() as session:
            session.add(Setting(key="gate.slots", value="buzuq"))
            await session.commit()
        await settings_service.refresh()
        assert await settings_service.get("gate.slots") == 3  # standart

        await settings_service.set("gate.slots", 2)
        assert await settings_service.get("gate.slots") == 2

    async def test_cache_reload_picks_up_external_change(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Baza tashqaridan o'zgartirilsa, `refresh()` uni ko'rishi kerak."""
        from app.modules.settings.infrastructure.model import Setting

        assert await settings_service.get("gate.slots") == 3
        async with session_factory() as session:
            session.add(Setting(key="gate.slots", value="7"))
            await session.commit()

        await settings_service.refresh()
        assert await settings_service.get("gate.slots") == 7


class TestCounterRecovery:
    async def test_limits_resume_after_redis_flush(
        self, limit_service: LimitService, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        """Redis tozalansa hisoblagich nolga qaytadi, lekin xizmat ishlashda davom etadi."""
        await settings_service.set("limits.free_daily_downloads", 3)
        await limit_service.consume_daily(USER, is_pro=False)

        await redis_client.flushdb()

        status = await limit_service.status(USER, is_pro=False)
        assert status.daily_used == 0
        await limit_service.check_daily(USER, is_pro=False)

    async def test_stuck_job_slot_expires(
        self, limit_service: LimitService, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        """Jarayon halok bo'lsa, band o'rin muddat tugagach o'z-o'zidan bo'shashi kerak."""
        await settings_service.set("limits.free_concurrent_jobs", 1)
        await limit_service.acquire_job(USER, is_pro=False)

        ttl = await redis_client.ttl(f"limit:jobs:{USER}")
        assert ttl > 0, "band o'rinda muddat yo'q — jarayon halok bo'lsa abadiy qoladi"
