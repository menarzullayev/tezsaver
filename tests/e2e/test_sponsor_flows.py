"""Homiy boshqaruvi oqimi: qo'shishdan hisobotgacha.

Bu — daromadning asosiy yo'li (ADR-002), shuning uchun to'liq kuzatiladi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.sponsors.infrastructure.model import Placement
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import (
    make_callback,
    make_chat_member,
    make_message,
    make_my_chat_member,
)

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 930_003
CHANNEL_CHAT = -1006000000001
REEL = "https://www.instagram.com/reel/DcyToM_IdCv/"


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


class TestSponsorOnboarding:
    async def test_full_path_from_sponsor_to_active_gate(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin homiy qo'shadi → kanal → slot → gate faollashadi."""
        await dispatcher.feed_update(
            bot,
            make_message("/homiy_qoshish Zo'r Kanal | @egasi", tg_id=BOOTSTRAP_ADMIN_ID),
        )
        sponsors = await container.sponsors.list_sponsors()
        assert len(sponsors) == 1
        sponsor_id = sponsors[0].id

        await dispatcher.feed_update(
            bot,
            make_message(
                f"/kanal_qoshish {sponsor_id} | {CHANNEL_CHAT} | Zo'r Kanal | https://t.me/zor",
                tg_id=BOOTSTRAP_ADMIN_ID,
            ),
        )
        sponsors = await container.sponsors.list_sponsors()
        channel_id = sponsors[0].channels[0].id

        await dispatcher.feed_update(
            bot,
            make_message(f"/slot_ijara {channel_id} | 1 | 30 | 500000", tg_id=BOOTSTRAP_ADMIN_ID),
        )

        active = await container.gate.active_channels()
        assert len(active) == 1
        assert active[0].chat_id == CHANNEL_CHAT

    async def test_gate_blocks_user_after_slot_is_rented(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert any("obuna" in text.lower() for text in _texts(telegram_state, USER))

    async def test_subscriber_count_reaches_the_report(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Homiy nima olganini ko'rishi kerak — aks holda uzaytirmaydi."""
        await _setup_slot(dispatcher, bot, container)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)
        telegram_state.set_member(CHANNEL_CHAT, USER)
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))

        reports = await container.sponsors.list_placements()
        assert reports and reports[0].subscribers == 1

    async def test_admin_panel_shows_slots(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("adm:sponsors", tg_id=BOOTSTRAP_ADMIN_ID))
        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("slot 1" in text for text in texts)
        assert any("obunachi" in text for text in texts)


class TestValidation:
    async def test_missing_arguments_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/homiy_qoshish", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("/homiy_qoshish" in text for text in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_bad_slot_number_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 2)
        channel_id = await _create_channel(dispatcher, bot, container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/slot_ijara {channel_id} | 9 | 30 | 1", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any(
            "noto'g'ri" in text.lower() for text in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        )

    async def test_double_rental_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        channel_id = await _create_channel(dispatcher, bot, container)
        await dispatcher.feed_update(
            bot, make_message(f"/slot_ijara {channel_id} | 1 | 30 | 1", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        telegram_state.sent.clear()
        await dispatcher.feed_update(
            bot, make_message(f"/slot_ijara {channel_id} | 1 | 30 | 1", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any("band" in text.lower() for text in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_admin_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/homiy_qoshish X | @y", tg_id=USER))
        assert await container.sponsors.list_sponsors() == []
        assert any("Ruxsat yo'q" in text for text in _texts(telegram_state, USER))


async def _create_channel(dispatcher: Dispatcher, bot: Bot, container: Container) -> int:
    """Homiy va kanal yaratadi, kanal identifikatorini qaytaradi."""
    await dispatcher.feed_update(
        bot, make_message("/homiy_qoshish Homiy | @x", tg_id=BOOTSTRAP_ADMIN_ID)
    )
    sponsor_id = (await container.sponsors.list_sponsors())[0].id
    await dispatcher.feed_update(
        bot,
        make_message(
            f"/kanal_qoshish {sponsor_id} | {CHANNEL_CHAT} | Kanal | https://t.me/x",
            tg_id=BOOTSTRAP_ADMIN_ID,
        ),
    )
    return (await container.sponsors.list_sponsors())[0].channels[0].id


async def _setup_slot(dispatcher: Dispatcher, bot: Bot, container: Container) -> None:
    """To'liq sozlangan faol slot yaratadi."""
    channel_id = await _create_channel(dispatcher, bot, container)
    await dispatcher.feed_update(
        bot,
        make_message(f"/slot_ijara {channel_id} | 1 | 30 | 500000", tg_id=BOOTSTRAP_ADMIN_ID),
    )


def _gate_token(state: TelegramState, chat_id: int) -> str:
    """Gate klaviaturasidan tokenni ajratib oladi."""
    import json

    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        for row in data.get("inline_keyboard", []):
            for button in row:
                callback = button.get("callback_data", "")
                if callback.startswith("gate:check:"):
                    return str(callback.rsplit(":", 1)[-1])
    raise AssertionError("gate tokeni topilmadi")


class TestChannelValidation:
    """Nosoz kanal bazaga umuman tushmasligi kerak.

    Gate barcha faol kanallarga obunani talab qiladi. Bot ko'ra olmaydigan
    kanal ro'yxatga tushsa, `getChatMember` "chat not found" beradi va **hech
    kim** hech narsa yuklay olmaydi. Bunday holatda `my_chat_member` ham
    kelmaydi, ya'ni o'z-o'zidan tuzalmaydi.
    """

    async def test_unknown_chat_is_refused(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        sponsor = await container.sponsors.add_sponsor(name="Homiy", contact="@x")
        telegram_state.fail_chat(-100_555_001, 400, "Bad Request: chat not found")

        await dispatcher.feed_update(
            bot,
            make_message(
                f"/kanal_qoshish {sponsor.id} | -100555001 | Kanal | https://t.me/+x",
                tg_id=BOOTSTRAP_ADMIN_ID,
            ),
        )

        texts = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
        )
        assert "topilmadi" in texts, f"nosoz kanal rad etilmadi: {texts[:150]}"
        assert not await container.gate.active_channels()

    async def test_bot_without_admin_rights_is_refused(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        sponsor = await container.sponsors.add_sponsor(name="Homiy", contact="@x")
        telegram_state.set_member(-100_555_002, telegram_state.bot_id, "member")

        await dispatcher.feed_update(
            bot,
            make_message(
                f"/kanal_qoshish {sponsor.id} | -100555002 | Kanal | https://t.me/+x",
                tg_id=BOOTSTRAP_ADMIN_ID,
            ),
        )

        texts = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
        )
        assert "admin emas" in texts, f"admin bo'lmagan bot o'tkazildi: {texts[:150]}"

    async def test_valid_channel_is_accepted(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        sponsor = await container.sponsors.add_sponsor(name="Homiy", contact="@x")

        await dispatcher.feed_update(
            bot,
            make_message(
                f"/kanal_qoshish {sponsor.id} | -100555003 | Kanal | https://t.me/+x",
                tg_id=BOOTSTRAP_ADMIN_ID,
            ),
        )

        texts = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
        )
        assert "❌" not in texts, f"to'g'ri kanal rad etildi: {texts[:150]}"


class TestExpiryNotice:
    """Slot tugaganini admin bilishi kerak.

    Uzaytirish eng arzon daromad: mijoz allaqachon bor, sotuv qilingan,
    ishonch qurilgan. Rejalashtiruvchi ataylab qo'shilmagan — tekshiruv
    yuklash oqimiga ilingan va Redis kaliti bilan chegaralangan.
    """

    async def _expired_slot(self, container: Container) -> None:
        sponsor = await container.sponsors.add_sponsor(name="Homiy", contact="@x")
        channel = await container.sponsors.add_channel(
            sponsor_id=sponsor.id,
            chat_id=-100_666_001,
            title="Tugagan kanal",
            invite_link="https://t.me/+x",
        )
        placement = await container.sponsors.rent_slot(
            channel_id=channel.id, slot_no=1, days=7, fee=100_000
        )
        async with container.session_factory() as session:
            row = await session.get(Placement, placement.id)
            assert row is not None
            row.ends_at = datetime.now(UTC) - timedelta(days=1)
            await session.commit()

    async def test_admin_is_told_once(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await self._expired_slot(container)

        for _ in range(3):
            await dispatcher.feed_update(
                bot, make_message("https://youtu.be/dQw4w9WgXcQ", tg_id=555_777)
            )

        notices = [
            m
            for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
            if "muddati tugadi" in str(m.payload.get("text") or "")
        ]
        assert notices, "slot tugagani haqida xabar yo'q"
        assert len(notices) == 1, f"xabar takrorlandi: {len(notices)} marta"

    async def test_slot_is_closed(
        self, dispatcher: Dispatcher, bot: Bot, container: Container
    ) -> None:
        await self._expired_slot(container)

        await dispatcher.feed_update(
            bot, make_message("https://youtu.be/dQw4w9WgXcQ", tg_id=555_778)
        )

        reports = await container.sponsors.list_placements()
        assert reports and not reports[0].is_active, "slot ochiq qoldi"

    async def test_disabled_by_setting(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("service.slot_sweep_seconds", 0)
        await self._expired_slot(container)

        await dispatcher.feed_update(
            bot, make_message("https://youtu.be/dQw4w9WgXcQ", tg_id=555_779)
        )

        assert not [
            m
            for m in telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)
            if "muddati tugadi" in str(m.payload.get("text") or "")
        ]


class TestChannelMode:
    """`/kanal_rejimi` — kirish so'rovlarini kim tasdiqlaydi.

    Kanal "so'rov bilan" rejimida bo'lsa va hech kim tasdiqlamasa, gate
    **hech qachon** o'tmaydi va o'sha homiy sloti umuman ishlamaydi.
    """

    async def test_switching_to_manual_and_back(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        channel_id = await _create_channel(dispatcher, bot, container)

        await dispatcher.feed_update(
            bot, make_message(f"/kanal_rejimi {channel_id} | qo'lda", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert not await container.gate.should_auto_approve(CHANNEL_CHAT)

        await dispatcher.feed_update(
            bot, make_message(f"/kanal_rejimi {channel_id} | avto", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.gate.should_auto_approve(CHANNEL_CHAT)

    async def test_bad_arguments_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        await dispatcher.feed_update(
            bot, make_message("/kanal_rejimi nonsense", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any("/kanal_rejimi" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_unknown_mode_shows_usage(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        channel_id = await _create_channel(dispatcher, bot, container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/kanal_rejimi {channel_id} | maybe", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any("/kanal_rejimi" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_unknown_channel_is_reported(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        await dispatcher.feed_update(
            bot, make_message("/kanal_rejimi 99999 | avto", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert _texts(telegram_state, BOOTSTRAP_ADMIN_ID), "javob berilmadi"

    async def test_non_admin_is_ignored(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        channel_id = await _create_channel(dispatcher, bot, container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/kanal_rejimi {channel_id} | qo'lda", tg_id=USER)
        )
        assert await container.gate.should_auto_approve(CHANNEL_CHAT), "admin bo'lmagan o'zgartirdi"


class TestBotLosesChannelAccess:
    """Bot kanaldan chiqarilishi — **hamma uchun** to'liq to'xtash holati.

    Bot admin bo'lmasa `getChatMember` "chat not found" beradi, ya'ni
    yuklashni faqat o'sha homiyning emas, hech kimning iloji qolmaydi. Bot
    yiqilmagani uchun bu jimgina sodir bo'ladi.
    """

    async def test_removal_takes_the_channel_out_of_the_gate(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        assert await container.gate.active_channels()

        await dispatcher.feed_update(
            bot, make_my_chat_member(chat_id=CHANNEL_CHAT, status="kicked")
        )
        assert not await container.gate.active_channels(), "kanal gate'da qoldi"

    async def test_demotion_to_member_counts_as_losing_access(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kanalda a'zolikni faqat admin o'qiy oladi."""
        await _setup_slot(dispatcher, bot, container)

        await dispatcher.feed_update(
            bot, make_my_chat_member(chat_id=CHANNEL_CHAT, status="member")
        )
        assert not await container.gate.active_channels()

    async def test_admins_are_told(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_my_chat_member(chat_id=CHANNEL_CHAT, status="left"))
        alerts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("huquqini yo'qotdi" in text for text in alerts), f"ogohlantirish yo'q: {alerts}"

    async def test_unrelated_channel_is_ignored(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Bot boshqa guruhlarda ham admin bo'lishi mumkin."""
        await _setup_slot(dispatcher, bot, container)

        await dispatcher.feed_update(bot, make_my_chat_member(chat_id=-1009999999, status="left"))
        assert await container.gate.active_channels(), "begona kanal bizinikini o'chirdi"


class TestMembershipLeaves:
    async def test_leaving_is_recorded_for_the_report(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Usiz odam kesh eskirgunicha obunachi bo'lib sanalardi."""
        await _setup_slot(dispatcher, bot, container)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)
        telegram_state.set_member(CHANNEL_CHAT, USER)
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))

        await dispatcher.feed_update(
            bot, make_chat_member(chat_id=CHANNEL_CHAT, tg_id=USER, status="left")
        )

        placements = await container.sponsors.list_placements()
        report = await container.sponsors.report(placements[0].placement_id)
        assert report is not None
        assert report.churned == 1, "chiqib ketish yozilmadi"

    async def test_unrelated_channel_leaves_are_ignored(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        await dispatcher.feed_update(
            bot, make_chat_member(chat_id=-1009999999, tg_id=USER, status="left")
        )
        placements = await container.sponsors.list_placements()
        report = await container.sponsors.report(placements[0].placement_id)
        assert report is not None
        assert report.churned == 0


class TestSlotReport:
    """Homiy bilan gaplashganda ko'rsatiladigan yagona ekran."""

    async def test_report_shows_the_numbers(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        placements = await container.sponsors.list_placements()
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot,
            make_message(f"/slot_hisobot {placements[0].placement_id}", tg_id=BOOTSTRAP_ADMIN_ID),
        )
        page = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))
        # Homiy bilan gaplashganda kerak bo'ladigan to'rt raqam.
        assert "Slot #1" in page, page
        assert "500 000" in page, "narx ko'rsatilmadi"
        assert "Obunachilar" in page, "obunachi soni yo'q"
        assert "chiqib ketgan" in page, "churn ko'rsatilmadi"

    async def test_unknown_slot_is_reported(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        await dispatcher.feed_update(
            bot, make_message("/slot_hisobot 99999", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert _texts(telegram_state, BOOTSTRAP_ADMIN_ID), "javob berilmadi"

    async def test_missing_and_broken_arguments_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        for command in ("/slot_hisobot", "/slot_hisobot abc"):
            telegram_state.sent.clear()
            await dispatcher.feed_update(bot, make_message(command, tg_id=BOOTSTRAP_ADMIN_ID))
            assert any("/slot_hisobot" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)), (
                command
            )

    async def test_non_admin_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        await _setup_slot(dispatcher, bot, container)
        placements = await container.sponsors.list_placements()
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/slot_hisobot {placements[0].placement_id}", tg_id=USER)
        )
        page = " ".join(_texts(telegram_state, USER))
        assert "Slot #1" not in page, "admin bo'lmagan hisobotni ko'rdi"
