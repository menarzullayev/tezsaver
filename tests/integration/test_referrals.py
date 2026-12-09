"""Taklif tizimi.

Botning o'sishiga to'g'ridan-to'g'ri tegadigan yagona mexanizm: har bir
foydalanuvchi keyingisining manbai bo'ladi. Shuning uchun uni suiiste'mol
qilishning oldi olinishi kerak — aks holda bitta odam o'z havolasini
qayta-qayta bosib cheksiz limit yig'ib olardi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.container import Container
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.modules.users.infrastructure.service import UserService
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = pytest.mark.integration

INVITER = 9_700_001
INVITED = 9_700_002


class TestRecordingAReferral:
    async def test_first_start_records_the_inviter(
        self, user_service: UserService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await user_service.get_or_create(INVITER)
        await user_service.get_or_create(INVITED)

        assert (
            await user_service.record_referral(invited_tg_id=INVITED, inviter_tg_id=INVITER) is True
        )

        async with session_factory() as session:
            inviter_id = await session.scalar(select(User.id).where(User.tg_id == INVITER))
            invited_by = await session.scalar(select(User.invited_by).where(User.tg_id == INVITED))
        assert invited_by == inviter_id

    async def test_a_second_claim_is_refused(self, user_service: UserService) -> None:
        """Havolani qayta bosish yangi taklif bo'lib hisoblanmasligi kerak."""
        await user_service.get_or_create(INVITER)
        await user_service.get_or_create(INVITED)
        await user_service.record_referral(invited_tg_id=INVITED, inviter_tg_id=INVITER)

        assert (
            await user_service.record_referral(invited_tg_id=INVITED, inviter_tg_id=INVITER + 5)
            is False
        )

    async def test_inviting_yourself_is_refused(self, user_service: UserService) -> None:
        await user_service.get_or_create(INVITER)
        assert (
            await user_service.record_referral(invited_tg_id=INVITER, inviter_tg_id=INVITER)
            is False
        )

    async def test_unknown_inviter_is_ignored(self, user_service: UserService) -> None:
        await user_service.get_or_create(INVITED)
        assert (
            await user_service.record_referral(invited_tg_id=INVITED, inviter_tg_id=404_404_404)
            is False
        )

    async def test_counts_only_real_invites(self, user_service: UserService) -> None:
        inviter = await user_service.get_or_create(INVITER)
        for tg_id in (INVITED, INVITED + 1, INVITED + 2):
            await user_service.get_or_create(tg_id)
            await user_service.record_referral(invited_tg_id=tg_id, inviter_tg_id=INVITER)
        await user_service.get_or_create(INVITED + 9)  # taklifsiz kelgan

        assert await user_service.referral_count(inviter.id) == 3


class TestDeepLink:
    async def test_start_payload_records_the_referral(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await container.users.get_or_create(INVITER)

        await dispatcher.feed_update(bot, make_message(f"/start ref_{INVITER}", tg_id=INVITED))

        async with session_factory() as session:
            invited_by = await session.scalar(select(User.invited_by).where(User.tg_id == INVITED))
        assert invited_by is not None, "deep link taklifni yozmadi"

    async def test_plain_start_still_answers(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """`deep_link=True` filtri oddiy `/start` ni javobsiz qoldirardi."""
        await dispatcher.feed_update(bot, make_message("/start", tg_id=INVITED + 20))
        assert telegram_state.messages_to(INVITED + 20)

    @pytest.mark.parametrize("payload", ["ref_abc", "ref_", "nonsense", "ref_1"])
    async def test_bad_payload_is_harmless(
        self, payload: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = INVITED + 30 + len(payload)
        await dispatcher.feed_update(bot, make_message(f"/start {payload}", tg_id=tg_id))
        assert telegram_state.messages_to(tg_id), f"javob kelmadi: {payload!r}"


class TestBonusRaisesTheLimit:
    async def test_invited_users_add_downloads(
        self, container: Container, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await container.settings.set("limits.free_daily_downloads", 3)
        await container.settings.set("limits.referral_bonus_downloads", 2)
        await container.users.get_or_create(INVITER)
        for tg_id in (INVITED, INVITED + 1):
            await container.users.get_or_create(tg_id)
            await container.users.record_referral(invited_tg_id=tg_id, inviter_tg_id=INVITER)

        # 3 + (2 taklif, har biri 2 ta) = 7 marta o'tishi kerak.
        for _ in range(7):
            await container.limits.consume_daily(
                INVITER,
                is_pro=False,
                bonus=await container.downloads._referral_bonus(INVITER, is_pro=False),
            )

    async def test_cap_stops_unlimited_growth(self, container: Container) -> None:
        """Chegarasiz bo'lsa bitta odam limitni butunlay chetlab o'tardi."""
        await container.settings.set("limits.free_daily_downloads", 3)
        await container.settings.set("limits.referral_bonus_downloads", 5)
        await container.settings.set("limits.referral_bonus_cap", 4)
        await container.users.get_or_create(INVITER)
        for offset in range(10):
            await container.users.get_or_create(INVITED + offset)
            await container.users.record_referral(
                invited_tg_id=INVITED + offset, inviter_tg_id=INVITER
            )

        bonus = await container.downloads._referral_bonus(INVITER, is_pro=False)
        assert bonus == 50, "hisob noto'g'ri"
        # Chegara qo'llanganda jami limit 3 + 4 = 7 bo'ladi.
        assert await container.limits._daily_limit(is_pro=False, bonus=bonus) == 7

    async def test_pro_users_get_no_bonus(self, container: Container) -> None:
        """PRO limiti allaqachon boshqa — ikkalasini qo'shish ma'nosiz."""
        await container.users.get_or_create(INVITER)
        assert await container.downloads._referral_bonus(INVITER, is_pro=True) == 0


class TestInviteScreen:
    """Havolani nusxalash bir tegishda bo'lishi kerak.

    Ilgari ekranda faqat matn bor edi: odam uni belgilab, ushlab turib
    nusxalashi kerak edi — telefonda bu taklif tizimining eng nozik joyi.
    """

    async def test_copy_button_carries_the_real_link(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = 940_101
        await dispatcher.feed_update(bot, make_message("/taklif", tg_id=tg_id))

        buttons = [
            button
            for message in telegram_state.messages_to(tg_id)
            if message.payload.get("reply_markup")
            for row in json.loads(str(message.payload["reply_markup"]))["inline_keyboard"]
            for button in row
        ]
        copies = [b for b in buttons if "copy_text" in b]
        assert copies, f"nusxalash tugmasi yo'q: {buttons}"
        assert copies[0]["copy_text"]["text"].endswith(f"?start=ref_{tg_id}"), copies[0]

    async def test_share_button_points_at_telegram_share(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = 940_102
        await dispatcher.feed_update(bot, make_message("/taklif", tg_id=tg_id))

        urls = [
            button.get("url", "")
            for message in telegram_state.messages_to(tg_id)
            if message.payload.get("reply_markup")
            for row in json.loads(str(message.payload["reply_markup"]))["inline_keyboard"]
            for button in row
        ]
        assert any("t.me/share/url" in url and f"ref_{tg_id}" in url for url in urls), urls


class TestQualityIsNotAOneWayDoor:
    """Standart sifat tanlangach undan qaytish yo'li bo'lishi kerak.

    Ilgari `set_quality` faqat satr qabul qilardi va klaviaturada bekor
    qilish tugmasi yo'q edi — ya'ni bir marta tanlagan odam "har safar
    so'ralsin" holatiga **hech qachon** qayta olmasdi.
    """

    async def test_choice_can_be_cleared(
        self, user_service: UserService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await user_service.get_or_create(INVITER)
        await user_service.set_quality(INVITER, "720p")

        await user_service.set_quality(INVITER, None)

        async with session_factory() as session:
            stored = await session.scalar(
                select(User.preferred_quality).where(User.tg_id == INVITER)
            )
        assert stored is None, "tanlov bekor qilinmadi"

    async def test_the_keyboard_offers_the_way_back(
        self, settings_service: SettingsService
    ) -> None:
        from app.shared.i18n.catalog import FALLBACK_LANGUAGE
        from app.shared.i18n.translator import BoundTranslator, Translator
        from app.shared.presentation.keyboards import quality_choice_keyboard

        bound = BoundTranslator(Translator(settings_service), FALLBACK_LANGUAGE)
        markup = quality_choice_keyboard(["360p", "720p"], bound)

        callbacks = [b.callback_data for row in markup.inline_keyboard for b in row]
        assert "setq:" in callbacks, f"bekor qilish tugmasi yo'q: {callbacks}"
