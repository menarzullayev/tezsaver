"""Homiy gate: faol slotlar, obuna tekshiruvi va hisobot yozuvlari.

Obuna tekshiruvi haqiqiy aiogram orqali haqiqiy Bot API serveriga boradi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateService
from app.modules.sponsors.infrastructure.model import PlacementStatus, SubEvent
from tests.support.factories import create_placement, create_user
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

USER_TG = 5_000_001
CHANNEL_A = -1001000000001
CHANNEL_B = -1001000000002
CHANNEL_C = -1001000000003
CHANNEL_D = -1001000000004


class TestActiveChannels:
    async def test_empty_when_no_placements(self, gate_service: GateService) -> None:
        assert await gate_service.active_channels() == []

    async def test_returns_active_placement(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        channels = await gate_service.active_channels()
        assert len(channels) == 1
        assert channels[0].chat_id == CHANNEL_A

    async def test_respects_slot_setting(
        self,
        gate_service: GateService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """ADR-012: sonni admin o'zgartira olishi kerak."""
        for index, chat_id in enumerate((CHANNEL_A, CHANNEL_B, CHANNEL_C, CHANNEL_D), start=1):
            await create_placement(session_factory, chat_id=chat_id, slot_no=index)

        await settings_service.set("gate.slots", 3)
        assert len(await gate_service.active_channels()) == 3

        await settings_service.set("gate.slots", 1)
        assert len(await gate_service.active_channels()) == 1

    async def test_ordered_by_slot_number(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_B, slot_no=2)
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        channels = await gate_service.active_channels()
        assert [c.slot_no for c in channels] == [1, 2]

    @pytest.mark.parametrize(
        "status",
        [PlacementStatus.SCHEDULED, PlacementStatus.FINISHED, PlacementStatus.CANCELLED],
    )
    async def test_non_active_status_excluded(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        status: str,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1, status=status)
        assert await gate_service.active_channels() == []

    async def test_expired_window_excluded(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        past = datetime.now(UTC) - timedelta(days=10)
        await create_placement(
            session_factory,
            chat_id=CHANNEL_A,
            slot_no=1,
            starts_at=past,
            ends_at=past + timedelta(days=1),
        )
        assert await gate_service.active_channels() == []

    async def test_future_window_excluded(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        future = datetime.now(UTC) + timedelta(days=5)
        await create_placement(
            session_factory,
            chat_id=CHANNEL_A,
            slot_no=1,
            starts_at=future,
            ends_at=future + timedelta(days=30),
        )
        assert await gate_service.active_channels() == []

    async def test_inactive_channel_excluded(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1, channel_active=False)
        assert await gate_service.active_channels() == []


class TestGateDecision:
    async def test_pro_user_always_passes(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """ADR-013: PRO — gate'dan o'tishning yagona yo'li."""
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        decision = await gate_service.check(USER_TG, is_pro=True)
        assert decision.passed
        assert decision.reason == "pro"

    async def test_disabled_gate_passes_everyone(
        self,
        gate_service: GateService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        await settings_service.set("gate.enabled", False)
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert decision.passed
        assert decision.reason == "disabled"

    async def test_passes_when_no_sponsors(self, gate_service: GateService) -> None:
        """Homiy bo'lmasa foydalanuvchini bloklash mantiqsiz."""
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert decision.passed
        assert decision.reason == "no_active_sponsors"

    async def test_blocks_unsubscribed_user(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert not decision.passed
        assert decision.requires_action
        assert [c.chat_id for c in decision.missing] == [CHANNEL_A]

    async def test_passes_subscribed_user(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        telegram_state.set_member(CHANNEL_A, USER_TG)
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert decision.passed
        assert decision.reason == "subscribed"

    async def test_reports_only_missing_channels(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        await create_placement(session_factory, chat_id=CHANNEL_B, slot_no=2)
        telegram_state.set_member(CHANNEL_A, USER_TG)
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert [c.chat_id for c in decision.missing] == [CHANNEL_B]

    @pytest.mark.parametrize("status", ["creator", "administrator", "member"])
    async def test_all_subscribed_statuses_count(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
        status: str,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        telegram_state.set_member(CHANNEL_A, USER_TG, status)
        assert (await gate_service.check(USER_TG, is_pro=False)).passed

    @pytest.mark.parametrize("status", ["left", "kicked", "restricted"])
    async def test_non_member_statuses_are_rejected(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
        status: str,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        telegram_state.set_member(CHANNEL_A, USER_TG, status)
        assert not (await gate_service.check(USER_TG, is_pro=False)).passed


class TestMembershipCache:
    async def test_result_is_cached(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Ikkinchi tekshiruv Telegram'ga bormasligi kerak."""
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        telegram_state.set_member(CHANNEL_A, USER_TG)

        await gate_service.check(USER_TG, is_pro=False)
        first_calls = telegram_state.call_counts.get("getChatMember", 0)
        await gate_service.check(USER_TG, is_pro=False)
        assert telegram_state.call_counts.get("getChatMember", 0) == first_calls

    async def test_invalidation_forces_recheck(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """«Tasdiqlash» bosilganda obuna qayta so'ralishi kerak."""
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        assert not (await gate_service.check(USER_TG, is_pro=False)).passed

        telegram_state.set_member(CHANNEL_A, USER_TG)
        await gate_service.invalidate_membership(CHANNEL_A, USER_TG)
        assert (await gate_service.check(USER_TG, is_pro=False)).passed

    async def test_zero_ttl_disables_caching(
        self,
        gate_service: GateService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await settings_service.set("cache.subscription_ttl_seconds", 0)
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)

        await gate_service.check(USER_TG, is_pro=False)
        before = telegram_state.call_counts.get("getChatMember", 0)
        await gate_service.check(USER_TG, is_pro=False)
        assert telegram_state.call_counts.get("getChatMember", 0) > before


class TestSubEventReporting:
    async def test_records_event_once(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Bir foydalanuvchi + bir slot uchun bitta yozuv (hisobot toza bo'lsin)."""
        placement = await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        user = await create_user(session_factory, tg_id=USER_TG)
        channels = await gate_service.active_channels()

        assert await gate_service.record_subscriptions(user.id, channels) == 1
        assert await gate_service.record_subscriptions(user.id, channels) == 0

        async with session_factory() as session:
            total = await session.scalar(select(func.count()).select_from(SubEvent))
        assert total == 1
        assert channels[0].placement_id == placement.id

    async def test_records_per_channel(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        await create_placement(session_factory, chat_id=CHANNEL_B, slot_no=2)
        user = await create_user(session_factory, tg_id=USER_TG)
        channels = await gate_service.active_channels()
        assert await gate_service.record_subscriptions(user.id, channels) == 2

    async def test_empty_list_is_noop(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        user = await create_user(session_factory, tg_id=USER_TG)
        assert await gate_service.record_subscriptions(user.id, []) == 0


class TestTelegramFailure:
    async def test_api_error_does_not_block_user(
        self,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Telegram javob bermasa xizmat to'xtamasligi kerak — foydalanuvchi o'tkaziladi."""
        await create_placement(session_factory, chat_id=CHANNEL_A, slot_no=1)
        telegram_state.fail("getChatMember", 500, "Internal Server Error")
        decision = await gate_service.check(USER_TG, is_pro=False)
        assert decision.passed, "gate xatosi tufayli xizmat bloklanmasligi kerak"
