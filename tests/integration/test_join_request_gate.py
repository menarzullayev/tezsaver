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
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.container import Container
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateService
from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    Sponsor,
    SponsorChannel,
    SubEvent,
)
from app.modules.sponsors.infrastructure.sponsor_service import SponsorService
from app.modules.users.infrastructure.model import User
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_join_request, make_my_chat_member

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
        from app.shared.core.errors import TezSaverError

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


class TestLeavingIsRecorded:
    """Chiqib ketgan odam homiy hisobotida obunachi bo'lib qolmasligi kerak.

    Bot kanalda admin bo'lgani uchun Telegram chiqishni darhol xabar qiladi.
    Usiz a'zolik keshi eskirgunicha odam obunachi bo'lib sanalardi va homiyga
    haqiqatdan katta raqam ko'rsatilardi — bu sotuvda aldash bo'ladi.
    """

    async def test_report_separates_current_from_ever(
        self,
        gate_service: GateService,
        sponsor_service: SponsorService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        channel_id = await _channel(session_factory, chat_id=CHAT + 20)
        async with session_factory() as session:
            placement_id = await session.scalar(
                select(Placement.id).where(Placement.channel_id == channel_id)
            )
            for tg_id in (7_001, 7_002):
                session.add(User(tg_id=tg_id, username=f"u{tg_id}"))
            await session.commit()
            rows = (
                (await session.execute(select(User).where(User.tg_id.in_([7_001, 7_002]))))
                .scalars()
                .all()
            )
            for row in rows:
                session.add(
                    SubEvent(
                        placement_id=placement_id,
                        user_id=row.id,
                        first_seen_at=datetime.now(UTC),
                    )
                )
            await session.commit()

        before = await sponsor_service.report(int(placement_id or 0))
        assert before is not None and before.subscribers == 2 and before.churned == 0

        assert await gate_service.mark_left(CHAT + 20, 7_001) == 1

        after = await sponsor_service.report(int(placement_id or 0))
        assert after is not None
        assert after.subscribers == 1, "chiqib ketgan odam hali ham sanalyapti"
        assert after.ever_subscribed == 2, "tarix yo'qoldi"
        assert after.churned == 1

    async def test_returning_reopens_the_record(
        self,
        gate_service: GateService,
        sponsor_service: SponsorService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Qaytib kelgan odam abadiy 'chiqib ketgan' bo'lib qolmasligi kerak."""
        channel_id = await _channel(session_factory, chat_id=CHAT + 21)
        async with session_factory() as session:
            placement_id = await session.scalar(
                select(Placement.id).where(Placement.channel_id == channel_id)
            )
            user = User(tg_id=7_010, username="qaytgan")
            session.add(user)
            await session.commit()
            await session.refresh(user)
            session.add(
                SubEvent(
                    placement_id=placement_id, user_id=user.id, first_seen_at=datetime.now(UTC)
                )
            )
            await session.commit()
            user_db_id = user.id

        await gate_service.mark_left(CHAT + 21, 7_010)
        channels = await gate_service.active_channels()
        await gate_service.record_subscriptions(
            user_db_id, [c for c in channels if c.chat_id == CHAT + 21]
        )

        report = await sponsor_service.report(int(placement_id or 0))
        assert report is not None and report.subscribers == 1 and report.churned == 0

    async def test_unknown_user_is_harmless(self, gate_service: GateService) -> None:
        assert await gate_service.mark_left(CHAT + 22, 999_999) == 0


class TestBotLosingAccess:
    """Bot kanaldan chiqarilsa gate jimgina butun botni to'xtatadi.

    `getChatMember` "chat not found" beradi, ya'ni bot hech kimni a'zo deb
    hisoblamaydi — faqat o'sha homiy emas, **hamma** yuklashdan to'siladi.
    Bot yiqilmagani uchun `OnFailure` ogohlantirishi ham ishlamaydi.
    """

    @pytest.mark.parametrize("status", ["left", "kicked", "member"])
    async def test_channel_leaves_the_gate(
        self,
        status: str,
        dispatcher: Dispatcher,
        bot: Bot,
        gate_service: GateService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """`member` ham kifoya: a'zolikni faqat admin o'qiy oladi."""
        chat_id = CHAT + 30 + ["left", "kicked", "member"].index(status)
        await _channel(session_factory, chat_id=chat_id)
        assert [c for c in await gate_service.active_channels() if c.chat_id == chat_id]

        await dispatcher.feed_update(bot, make_my_chat_member(chat_id=chat_id, status=status))

        assert not [c for c in await gate_service.active_channels() if c.chat_id == chat_id], (
            "kanal gate'da qoldi — hech kim yuklay olmaydi"
        )

    async def test_admin_is_told(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await _channel(session_factory, chat_id=CHAT + 40)

        await dispatcher.feed_update(bot, make_my_chat_member(chat_id=CHAT + 40, status="kicked"))

        texts = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
        )
        assert "huquqini yo'qotdi" in texts, f"admin xabardor qilinmadi: {texts[:120]}"

    async def test_foreign_chat_changes_nothing(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_my_chat_member(chat_id=-100_000_777, status="kicked")
        )
        assert not telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)


class TestBlockingTheBot:
    """Bloklash `is_blocked` ga yozilishi kerak.

    Signal bepul: Telegram buni `my_chat_member` orqali darhol xabar qiladi.
    Usiz reklama tarqatish har safar bekorga urinardi va admin paneldagi
    "faol foydalanuvchilar" raqami haqiqatdan katta bo'lardi.
    """

    async def test_blocking_is_recorded(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await container.users.get_or_create(8_001)

        await dispatcher.feed_update(
            bot, make_my_chat_member(chat_id=8_001, status="kicked", private=True)
        )

        async with session_factory() as session:
            blocked = await session.scalar(select(User.is_blocked).where(User.tg_id == 8_001))
        assert blocked is True, "bloklash yozilmadi — sponsors routeri yutib yubordimi?"

    async def test_returning_clears_the_flag(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Qaytib kelgan odam abadiy yo'qotilmasligi kerak."""
        await container.users.get_or_create(8_002)
        await container.users.set_blocked(8_002, blocked=True)

        await dispatcher.feed_update(
            bot, make_my_chat_member(chat_id=8_002, status="member", private=True)
        )

        async with session_factory() as session:
            blocked = await session.scalar(select(User.is_blocked).where(User.tg_id == 8_002))
        assert blocked is False

    async def test_blocked_users_leave_the_admin_numbers(self, container: Container) -> None:
        await container.users.get_or_create(8_003)
        before = (await container.overview.compute()).users_total

        await container.users.set_blocked(8_003, blocked=True)

        assert (await container.overview.compute()).users_total == before - 1


class TestKnownChatCache:
    """Begona chatdan kelgan yangilanish bazaga bormasligi kerak.

    Telegram homiy kanalidagi **har bir** a'zolik o'zgarishini yuboradi.
    100 000 obunachili kanalda bu kuniga minglab yangilanish, va bot boshqa
    guruhlarda ham admin bo'lishi mumkin — ularning hammasi uchun bazaga
    borish polling navbatini sekinlashtiradi.
    """

    async def test_knows_our_channels(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await _channel(session_factory, chat_id=CHAT + 50)
        assert await gate_service.is_known_chat(CHAT + 50) is True

    async def test_rejects_foreign_chats(self, gate_service: GateService) -> None:
        assert await gate_service.is_known_chat(-100_123_456) is False

    async def test_second_call_is_served_from_redis(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Kesh isitilgach javob o'zgarmasligi kerak."""
        await _channel(session_factory, chat_id=CHAT + 51)
        assert await gate_service.is_known_chat(CHAT + 51) is True
        assert await gate_service.is_known_chat(CHAT + 51) is True
        assert await gate_service.is_known_chat(-100_999_111) is False

    async def test_new_channel_is_seen_after_invalidation(
        self, gate_service: GateService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Kesh isiganidan keyin qo'shilgan kanal ko'rinishi kerak."""
        await _channel(session_factory, chat_id=CHAT + 52)
        await gate_service.is_known_chat(CHAT + 52)

        await _channel(session_factory, chat_id=CHAT + 53)
        assert await gate_service.is_known_chat(CHAT + 53) is False, "kesh hali eski"

        await gate_service.forget_known_chats()
        assert await gate_service.is_known_chat(CHAT + 53) is True

    async def test_ttl_zero_always_reads_the_database(
        self,
        gate_service: GateService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.known_chats_ttl_seconds", 0)
        await _channel(session_factory, chat_id=CHAT + 54)
        await gate_service.is_known_chat(CHAT + 54)
        await _channel(session_factory, chat_id=CHAT + 55)
        assert await gate_service.is_known_chat(CHAT + 55) is True
