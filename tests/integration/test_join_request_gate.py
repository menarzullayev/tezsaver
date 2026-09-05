"""Kirish so'rovi bilan ishlaydigan homiy kanallari.

Kanal "kirish so'rovi bilan" rejimida bo'lsa, havolani bosgan foydalanuvchi
a'zo bo'lmaydi — so'rovi navbatga tushadi. Uni hech kim tasdiqlamasa
`getChatMember` "left" qaytaradi va gate **hech qachon** o'tmaydi: ya'ni
bunday kanalda homiy slotini sotib bo'lmaydi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from aiogram import Bot, Dispatcher
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.sponsor import Placement, PlacementStatus, Sponsor, SponsorChannel
from app.services.gate_service import GateService
from app.services.sponsor_service import SponsorService
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_join_request

pytestmark = pytest.mark.integration

CHAT = -100_777_001


async def _channel(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    chat_id: int = CHAT,
    auto_approve: bool = True,
    is_active: bool = True,
) -> int:
    async with session_factory() as session:
        sponsor = Sponsor(name="Homiy", contact="@x")
        session.add(sponsor)
        await session.flush()
        channel = SponsorChannel(
            sponsor_id=sponsor.id,
            chat_id=chat_id,
            title="Kanal",
            invite_link="https://t.me/+x",
            is_active=is_active,
            auto_approve=auto_approve,
        )
        session.add(channel)
        await session.flush()
        now = datetime.now(UTC)
        session.add(
            Placement(
                channel_id=channel.id,
                slot_no=1,
                starts_at=now,
                ends_at=now + timedelta(days=7),
                fee=1,
                status=PlacementStatus.ACTIVE,
            )
        )
        await session.commit()
        return channel.id


class TestAutoApprove:
    async def test_approves_for_our_channels(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await _channel(session_factory)
        assert await gate_service.should_auto_approve(CHAT) is True

    async def test_ignores_channels_we_do_not_know(self, gate_service: GateService) -> None:
        """Bot boshqa guruhlarda ham admin bo'lishi mumkin — ularga tegmaymiz."""
        assert await gate_service.should_auto_approve(-100_999_999) is False

    async def test_respects_the_manual_flag(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await _channel(session_factory, chat_id=CHAT + 1, auto_approve=False)
        assert await gate_service.should_auto_approve(CHAT + 1) is False

    async def test_skips_deactivated_channels(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await _channel(session_factory, chat_id=CHAT + 2, is_active=False)
        assert await gate_service.should_auto_approve(CHAT + 2) is False


class TestToggling:
    async def test_admin_can_switch_a_channel_to_manual(
        self,
        sponsor_service: SponsorService,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        channel_id = await _channel(session_factory, chat_id=CHAT + 3)

        await sponsor_service.set_auto_approve(channel_id, enabled=False)
        assert await gate_service.should_auto_approve(CHAT + 3) is False

        await sponsor_service.set_auto_approve(channel_id, enabled=True)
        assert await gate_service.should_auto_approve(CHAT + 3) is True

    async def test_unknown_channel_is_rejected(self, sponsor_service: SponsorService) -> None:
        from app.core.errors import TezSaverError

        with pytest.raises(TezSaverError, match="topilmadi"):
            await sponsor_service.set_auto_approve(999_999, enabled=True)


class TestApprovalReachesTelegram:
    """Handler haqiqatan `approveChatJoinRequest` yuborishi kerak."""

    async def test_our_channel_gets_approved(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await _channel(session_factory, chat_id=CHAT + 10)

        await dispatcher.feed_update(bot, make_join_request(chat_id=CHAT + 10, tg_id=4_242))

        approved = [m for m in telegram_state.sent if m.method == "approveChatJoinRequest"]
        assert approved, "so'rov tasdiqlanmadi — gate hech qachon o'tmaydi"
        assert approved[0].payload["user_id"] in (4_242, "4242")

    async def test_foreign_chat_is_left_alone(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Bot boshqa guruhlarda ham admin bo'lishi mumkin."""
        await dispatcher.feed_update(bot, make_join_request(chat_id=-100_000_555))

        assert not [m for m in telegram_state.sent if m.method == "approveChatJoinRequest"]
