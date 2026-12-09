"""Foydalanuvchi oqimlari boshidan oxirigacha.

Yangilanish haqiqiy dispatcher'ga beriladi: middleware'lar, filtrlar,
handler'lar, xizmatlar, baza, Redis va Telegram API — hammasi haqiqiy.
Yagona chegara — Telegram serveri, u ham haqiqiy HTTP server
(`tests/support/telegram_server.py`).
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
from app.modules.users.presentation.common import PROMPT_LANGUAGES, _language_sort_key
from app.shared.i18n.catalog import CATALOG
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.factories import create_placement
from tests.support.telegram_server import TelegramState
from tests.support.updates import (
    make_callback,
    make_chat_member,
    make_forwarded_media,
    make_group_message,
    make_message,
)

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 910_001
GROUP = -100_910_001
CHANNEL = -1003000000001
REEL = "https://www.instagram.com/reel/DcyToM_IdCv/"


def _leading_language(state: TelegramState, chat_id: int) -> str:
    """Til so'rovining birinchi qatori — qaysi til boshda turgani.

    Xom matnning boshiga qarash mo'rt: so'rov `🌐` bilan boshlanadi va
    bezak o'zgarsa test yiqiladi, garchi tartib to'g'ri bo'lsa ham.
    Bu yerda tekshirilayotgan narsa — TARTIB.
    """
    first_line = _texts(state, chat_id)[0].split("\n")[0]
    return next(
        (
            code
            for code, entries in CATALOG.items()
            if entries["start.choose_language"] in first_line
        ),
        "",
    )


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    """Foydalanuvchiga yuborilgan barcha matnlar."""
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


async def _prefer_quality(container: Container, tg_id: int, quality: str = "720p") -> None:
    """Picker'ni o'tkazib yuborish uchun foydalanuvchiga standart sifat qo'yadi.

    Yuklash/gate/limit oqimlarini tekshiradigan testlar sifat tanlash bilan
    chalg'imasligi kerak — bu testlar aynan yetkazilishni sinaydi.
    """
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, quality)


def _all_buttons(state: TelegramState, chat_id: int) -> dict[str, str]:
    """Oxirgi klaviaturali xabardan {tugma_matni: callback_data}."""
    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        buttons = {
            b.get("text", ""): b.get("callback_data", "")
            for row in data.get("inline_keyboard", [])
            for b in row
        }
        if buttons:
            return buttons
    return {}


class TestOnboarding:
    async def test_start_asks_for_language_first(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        sent = telegram_state.messages_to(USER)
        assert sent, "javob kelmadi"
        assert "reply_markup" in sent[-1].payload

    async def test_choosing_language_persists_it(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        await dispatcher.feed_update(bot, make_callback("lang:ru", tg_id=USER))

        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == USER))).scalar_one()
        assert user.language == "ru"

    async def test_second_start_greets_without_language_prompt(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        await dispatcher.feed_update(bot, make_callback("lang:uz", tg_id=USER))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        assert any("Salom" in text for text in _texts(telegram_state, USER))

    async def test_language_prompt_speaks_every_language_it_offers(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Til so'ralayotgan ekran bitta tilda bo'lishi mumkin emas.

        Uni ko'rgan odamning tili hali noma'lum — `resolve()` shu paytda
        `ui.default_language` ga tushadi. Bitta tilda yozilsa, rus tilida
        o'qiydigan odam "Tilni tanlang:" ni ko'radi, garchi ruscha tarjima
        katalogda tursa ham.
        """
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))

        shown = [c for c in CATALOG if CATALOG[c]["start.choose_language"] in page]
        assert len(shown) >= min(PROMPT_LANGUAGES, len(CATALOG)), (
            f"so'rov {len(shown)} tilda ko'rindi: {page}"
        )

    async def test_language_prompt_leads_with_the_telegram_app_language(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Klient tili javob emas, tartib.

        O'zbek odam ingliz tilidagi Telegram'dan foydalanishi mumkin, ya'ni
        bu qiymat o'quvchining afzalligi emas. Lekin ehtimoli eng yuqori
        variantni birinchi qo'yish uchun yetarli — noto'g'ri bo'lsa
        foydalanuvchi yonidagi tugmani bosadi.
        """
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER, language_code="ru-RU"))

        assert _leading_language(telegram_state, USER) == "ru", (
            "ruscha klientda ruscha birinchi turishi kerak"
        )

    async def test_unknown_app_language_leaves_the_order_alone(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Qo'llab-quvvatlanmaydigan til tartibni buzmasligi kerak.

        Nemischa klient uchun ko'tariladigan til yo'q, ya'ni ro'yxat sof
        alifbo tartibida qoladi. Bosh bozor tili emas, alifbo — bu ataylab:
        yuz tilli ro'yxatda odam KO'Z bilan qidiradi.
        """
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER, language_code="de"))

        alphabetical = sorted(CATALOG, key=_language_sort_key)
        assert _leading_language(telegram_state, USER) == alphabetical[0]

    async def test_language_prompt_drops_a_language_the_admin_disabled(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Matn qattiq yozilmagan: ro'yxat `ui.available_languages` dan keladi."""
        await container.settings.set("ui.available_languages", ["uz", "ru"])
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))

        assert CATALOG["uz"]["start.choose_language"] in page
        assert CATALOG["ru"]["start.choose_language"] in page
        assert CATALOG["en"]["start.choose_language"] not in page, "o'chirilgan til qoldi"

    async def test_single_language_skips_the_prompt(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        settings_service: SettingsService,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin bitta til qoldirsa, tanlash so'ralmasligi kerak."""
        await container.settings.set("ui.available_languages", ["uz"])
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        assert any("Salom" in text for text in _texts(telegram_state, USER))

    async def test_help_explains_rather_than_lists_commands(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Buyruqlar endi Telegram menyusida — ularni takrorlash joyni yeydi.

        `/help` o'rniga foydalanuvchi biladigan narsalarni aytishi kerak:
        chegara, sifat, nima ishlamasligi mumkin.
        """
        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))

        assert "2 GB" in page, "hajm chegarasi aytilmadi"
        assert "1080p" in page, "sifat variantlari aytilmadi"
        assert "Ishlamayaptimi" in page, "nosozlik bo'limi yo'q"
        assert "/tarix" not in page, "buyruqlar ro'yxati menyuni takrorlaydi"

    async def test_a_hostile_legal_url_cannot_break_the_page(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """URL admin panelidan keladi va to'g'ridan-to'g'ri `href` ga tushadi.

        Ichida qo'shtirnoq bo'lsa teg yorilib, Telegram BUTUN xabarni rad
        etadi — `/help` hech kimga ko'rinmay qoladi. Sozlamada URL
        tekshiruvi yo'q (`legal.privacy_url` — oddiy `str`), ya'ni himoya
        faqat ekranlashda.
        """
        await container.settings.set("legal.privacy_url", 'https://x.uz/"><b>buzuq')

        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))

        page = " ".join(_texts(telegram_state, USER))
        assert page, "javob umuman kelmadi"
        assert "&quot;" in page, "qo'shtirnoq ekranlanmadi"
        assert '"><b>' not in page, "teg yorilgan holda ketdi"

    async def test_help_shows_each_legal_link_only_when_it_has_an_address(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Sozlanmagan hujjat qator sifatida ham chiqmasligi kerak.

        Bo'sh `href` bilan chiqqan "Maxfiylik siyosati" — bosilganda hech
        qayerga olib bormaydigan qator, ya'ni yo'qligidan ham yomon. Ikki
        hujjat mustaqil: bittasi sozlanib, ikkinchisi sozlanmasligi mumkin.
        """
        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))
        assert "Maxfiylik" not in page
        assert "Foydalanish shartlari" not in page

        telegram_state.sent.clear()
        await container.settings.set("legal.privacy_url", "https://example.com/privacy")
        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))
        assert 'href="https://example.com/privacy"' in page, "havola sozlandi, qator chiqmadi"
        assert "Foydalanish shartlari" not in page, "shartlar sozlanmagan, lekin chiqdi"

        telegram_state.sent.clear()
        await container.settings.set("legal.terms_url", "https://example.com/terms")
        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))
        page = " ".join(_texts(telegram_state, USER))
        assert 'href="https://example.com/privacy"' in page
        assert 'href="https://example.com/terms"' in page

    async def test_no_screen_leaks_a_template_placeholder(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """`{platforms}` foydalanuvchiga yetib borgani ikki marta takrorlandi.

        Katalogdagi shablon kaliti handler'da to'ldirilmasa, `.format()`
        xato bermaydi — o'rniga jingalak qavs matnda qolib ketadi.
        """
        for command in ("/start", "/help"):
            telegram_state.sent.clear()
            await dispatcher.feed_update(bot, make_message(command, tg_id=USER))
            for text in _texts(telegram_state, USER):
                assert "{" not in text, f"{command}: to'ldirilmagan shablon — {text!r}"

    async def test_start_offers_something_to_do(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yangi odam havola qidirib ketmasligi kerak."""
        await container.users.get_or_create(USER + 77)
        await container.users.set_language(USER + 77, "uz")

        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 77))

        buttons = _all_buttons(telegram_state, USER + 77)
        assert "demo:play" in buttons.values(), f"namuna tugmasi yo'q: {buttons}"
        assert any("youtu.be" in t for t in _texts(telegram_state, USER + 77)), (
            "misol havola ko'rsatilmadi"
        )


class TestDownloadFromCache:
    """Kesh hit yo'li — tarmoqqa umuman chiqmaydi."""

    async def test_link_delivers_cached_video(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram",
            media_id="DcyToM_IdCv",
            quality="720p",
            file_id="CACHED-VIDEO",
            file_size=1_462_369,
            title="Sinov",
            duration_s=44,
        )
        await _prefer_quality(container, USER)
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos, "video yuborilmadi"
        assert videos[-1].payload["video"] == "CACHED-VIDEO"

    async def test_caption_mentions_the_bot(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await _prefer_quality(container, USER)
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert "TezSaverTestBot" in str(videos[-1].payload.get("caption", ""))

    async def test_unsupported_link_is_reported(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("https://example.com/video/1", tg_id=USER))
        assert any("tanimadim" in t.lower() for t in _texts(telegram_state, USER))

    async def test_disabled_platform_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        assert any("YouTube" in text for text in _texts(telegram_state, USER))

    async def test_plain_text_is_ignored(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("shunchaki salom", tg_id=USER))
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_instagram_username_is_treated_as_a_profile(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yalang `texno__bazzar` Instagram profil rasmi oqimini ochadi.

        Platforma o'chirilgan — tarmoqqa chiqilmaydi, lekin handler
        username ni tanigani ko'rinadi.
        """
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(bot, make_message("texno__bazzar", tg_id=USER))
        texts = _texts(telegram_state, USER)
        assert any("Instagram" in text for text in texts), texts

    async def test_at_handle_is_treated_as_a_profile(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(bot, make_message("@texno__bazzar", tg_id=USER))
        assert any("Instagram" in text for text in _texts(telegram_state, USER))

    async def test_ordinary_word_is_not_an_instagram_handle(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("salom", tg_id=USER))
        assert not _texts(telegram_state, USER)

    async def test_start_deeplink_opens_the_profile_flow(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """`t.me/Bot?start=ig-texno__bazzar` — Telegram `/start ig-...` yuboradi."""
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(bot, make_message("/start ig-texno__bazzar", tg_id=USER + 5))
        texts = _texts(telegram_state, USER + 5)
        assert any("Instagram" in text for text in texts), texts
        assert not any("Havolani yuboring" in text for text in texts)

    async def test_start_slash_payload_also_opens_the_profile_flow(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(
            bot, make_message("/start instagram/texno__bazzar", tg_id=USER + 6)
        )
        assert any("Instagram" in text for text in _texts(telegram_state, USER + 6))


class TestGateFlow:
    """ADR-002: gate ko'rsatiladi va obunadan keyin so'rov avtomatik davom etadi."""

    async def test_gate_is_shown_with_channel_buttons(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1, title="Homiy A")
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        texts = _texts(telegram_state, USER)
        assert any("obuna" in text.lower() for text in texts)
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_check_without_subscribing_is_rejected(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)

        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("obuna bo'lmadingiz" in str(m.payload.get("text", "")) for m in answers)

    async def test_partial_subscription_shrinks_the_list(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Obuna bo'lingan kanallar ro'yxatdan chiqishi kerak.

        2026-09-10 jonli sinovda topildi: 10 kanaldan uchtasiga obuna
        bo'lgan odam «Tasdiqlash» bosgach o'sha 10 tani QAYTA ko'rardi —
        allaqachon obuna bo'lganlari ham joyida turardi. Qaysi biri
        qolganini bilishning yagona yo'li hammasini birma-bir ochib
        chiqish edi.
        """
        await container.settings.set("gate.slots", 3)
        for slot in (1, 2, 3):
            await create_placement(
                session_factory, chat_id=CHANNEL - slot, slot_no=slot, title=f"Homiy {slot}"
            )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)

        telegram_state.set_member(CHANNEL - 1, USER)
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))

        # Faqat ENG OXIRGI klaviatura: birinchi renderda uchalasi ham bor edi.
        latest = next(
            m for m in reversed(telegram_state.messages_to(USER)) if m.payload.get("reply_markup")
        )
        markup = latest.payload["reply_markup"]
        data = json.loads(markup) if isinstance(markup, str) else markup
        titles = " ".join(b.get("text", "") for row in data["inline_keyboard"] for b in row)

        assert "Homiy 1" not in titles, f"obuna bo'lingan kanal ro'yxatda qoldi: {titles}"
        assert "Homiy 2" in titles and "Homiy 3" in titles, f"qolganlari yo'qoldi: {titles}"

    async def test_pending_request_resumes_after_subscribing(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Eng muhim talab: foydalanuvchi havolani QAYTA yubormasligi kerak.

        Preferred sifat o'rnatilgan — obunadan keyin video to'g'ridan-to'g'ri
        keladi, picker'siz.
        """
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        await container.cache.store(
            platform="instagram",
            media_id="DcyToM_IdCv",
            quality="720p",
            file_id="RESUMED-VIDEO",
        )
        await _prefer_quality(container, USER)

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)

        telegram_state.set_member(CHANNEL, USER)
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))

        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos, "obunadan keyin video avtomatik kelmadi"
        assert videos[-1].payload["video"] == "RESUMED-VIDEO"

    async def test_subscription_event_is_recorded(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """Homiyga hisobot berish uchun obuna hodisasi yozilishi kerak."""
        from app.modules.sponsors.infrastructure.model import SubEvent

        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        token = _gate_token(telegram_state, USER)

        telegram_state.set_member(CHANNEL, USER)
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{token}", tg_id=USER))

        async with session_factory() as session:
            events = (await session.execute(select(SubEvent))).scalars().all()
        assert len(events) == 1

    async def test_pro_user_never_sees_the_gate(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="PRO-VIDEO"
        )
        user = await container.users.get_or_create(USER)
        await container.users.grant_pro(user.id)
        await container.users.set_quality(USER, "720p")

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos and videos[-1].payload["video"] == "PRO-VIDEO"


class TestLimits:
    async def test_daily_limit_message_is_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("limits.free_daily_downloads", 1)
        await container.settings.set("limits.rate_limit_seconds", 0.0)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await _prefer_quality(container, USER)

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert any("limit" in text.lower() for text in _texts(telegram_state, USER))

    async def test_rate_limit_message_is_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("limits.rate_limit_seconds", 30.0)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await _prefer_quality(container, USER)
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert any("sekinroq" in text.lower() for text in _texts(telegram_state, USER))


class TestSettingsAndHistory:
    async def test_quality_choice_is_remembered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/sozlamalar", tg_id=USER))
        await dispatcher.feed_update(bot, make_callback("set:quality", tg_id=USER))
        await dispatcher.feed_update(bot, make_callback("setq:1080p", tg_id=USER))

        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == USER))).scalar_one()
        assert user.preferred_quality == "1080p"

    async def test_history_is_empty_at_first(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        assert any("hech narsa" in text.lower() for text in _texts(telegram_state, USER))

    async def test_history_lists_a_completed_download(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        await _prefer_quality(container, USER)
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        assert any("DcyToM_IdCv" in text for text in _texts(telegram_state, USER))

    async def test_pro_page_shows_price(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("pro.price_stars", 250)
        await dispatcher.feed_update(bot, make_message("/pro", tg_id=USER))
        assert any("250" in text for text in _texts(telegram_state, USER))


class TestMaintenance:
    async def test_regular_user_is_blocked(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("service.maintenance_mode", True)
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        assert any("texnik ishlar" in text.lower() for text in _texts(telegram_state, USER))

    async def test_admin_passes_through(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin rejimni o'chira olishi uchun o'tkazilishi shart."""
        await container.settings.set("service.maintenance_mode", True)
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("Admin" in text for text in texts)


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


def _button_texts(state: TelegramState, chat_id: int) -> list[str]:
    """Oxirgi klaviaturali xabardan tugma matnlari."""
    import json as _json

    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = _json.loads(markup) if isinstance(markup, str) else markup
        return [b.get("text", "") for row in data.get("inline_keyboard", []) for b in row]
    return []


class TestSettingsReflectActualBehaviour:
    """Sozlamalar ekrani haqiqiy xatti-harakatni ko'rsatishi kerak.

    Topilgan sana: 2026-09-05, jonli sinovda. `preferred_quality` NULL
    bo'lganda ekran "Sifat: 720p" derdi (reyestr sukuti), holbuki bot har
    safar picker chiqarardi. Foydalanuvchi tanlagan deb o'ylardi.
    """

    async def test_unset_quality_says_it_will_ask(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.users.get_or_create(999_301)
        await dispatcher.feed_update(bot, make_message("/sozlamalar", tg_id=999_301))

        buttons = _button_texts(telegram_state, 999_301)
        joined = " ".join(buttons)
        assert "so'raladi" in joined, f"tugmalar: {buttons}"
        assert "720p" not in joined

    async def test_chosen_quality_is_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.users.get_or_create(999_302)
        await container.users.set_quality(999_302, "480p")
        await dispatcher.feed_update(bot, make_message("/sozlamalar", tg_id=999_302))

        buttons = _button_texts(telegram_state, 999_302)
        assert any("480p" in b for b in buttons)


#: Havola xabarda qanday shakllarda kelishi mumkin — haqiqiy odam yozadigan
#: shakllar, taxmin emas. Har biri bugungi nuqsonlardan birini qamrab oladi.
ACCEPTED_SHAPES: list[tuple[str, str]] = [
    ("yolg'iz havola", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("oldida so'z", "Mana: https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("gap ichida", "Ajoyib video! https://www.youtube.com/watch?v=dQw4w9WgXcQ 😍"),
    ("nuqta bilan", "Yuklab bering https://www.youtube.com/watch?v=dQw4w9WgXcQ."),
    ("qavs ichida", "Mana (https://www.youtube.com/watch?v=dQw4w9WgXcQ)"),
    ("vergul bilan", "Zo'r, https://www.youtube.com/watch?v=dQw4w9WgXcQ, rahmat"),
    ("ko'p qatorli", "Salom\n\nhttps://www.youtube.com/watch?v=dQw4w9WgXcQ\n\nrahmat"),
    ("katta harf", "HTTPS://www.youtube.com/watch?v=dQw4w9WgXcQ"),
]


class TestHowPeopleActuallyWrite:
    """Havola xabarda qanday shakllarda kelishi mumkin.

    Bu jadval bugungi to'rtta nuqsondan keyin yozildi. Ularning hammasi bir
    xil edi: filtr mos kelmadi, handler chaqirilmadi, **xato ham chiqmadi**.
    Foydalanuvchi uchun jimgina javobsizlik botning o'chiqligidan farq
    qilmaydi.

    Har bir qator — haqiqiy odam yozadigan shakl, taxmin emas.
    """

    @pytest.mark.parametrize(
        ("name", "text"), ACCEPTED_SHAPES, ids=[name for name, _ in ACCEPTED_SHAPES]
    )
    async def test_accepted_shapes(
        self,
        name: str,
        text: str,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = 6_300_000 + hash(name) % 10_000
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(tg_id)
        await container.users.set_quality(tg_id, "720p")

        await dispatcher.feed_update(bot, make_message(text, tg_id=tg_id))

        assert [m for m in telegram_state.messages_to(tg_id) if m.method == "sendVideo"], (
            f"javobsiz qoldi ({name}): {text}"
        )

    async def test_forwarded_post_is_accepted(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Media xabarida matn `caption` da bo'ladi, `text` da emas."""
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(6_100_001)
        await container.users.set_quality(6_100_001, "720p")

        await dispatcher.feed_update(
            bot,
            make_forwarded_media(
                "Ajoyib video! https://www.youtube.com/watch?v=dQw4w9WgXcQ", tg_id=6_100_001
            ),
        )

        assert [m for m in telegram_state.messages_to(6_100_001) if m.method == "sendVideo"], (
            "caption'dagi havola e'tiborsiz qoldi"
        )

    @pytest.mark.parametrize("text", ["salom, qalaysiz", "rahmat!", "/start", "1234"])
    async def test_messages_without_links_stay_silent(
        self, text: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Havolasiz xabar yuklash oqimiga tushmasligi kerak."""
        tg_id = 6_400_000 + len(text)
        await dispatcher.feed_update(bot, make_message(text, tg_id=tg_id))
        assert not [m for m in telegram_state.messages_to(tg_id) if m.method == "sendVideo"]

    async def test_media_without_a_link_is_ignored(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_forwarded_media("shunchaki izoh", tg_id=6_100_002))
        assert not telegram_state.messages_to(6_100_002)


class TestStartShowsState:
    """`/start` qaytib kelgan odam uchun ham foydali bo'lishi kerak.

    Raqobatchi tahlilidan (`docs/research/`): yirik botlar `/start` da
    foydalanuvchining joriy holatini ko'rsatadi. Bizda bu ma'lumot bazada
    bor edi va hech qayerda chiqmasdi.
    """

    async def test_free_user_sees_the_daily_count(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        await container.settings.set("limits.free_daily_downloads", 10)
        tg_id = 951_201
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert "0/10" in page, page

    async def test_start_hides_the_raw_account_id(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Foydalanuvchiga o'z raqamli ID'si kerak emas.

        Raqobatchida u bor, chunki u qo'llab-quvvatlash quroli — foydalanuvchi
        ID'ni support'ga aytadi. Bizda bu shovqin, ustiga admin rolini
        oshkor qilardi.
        """
        tg_id = 951_204
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert str(tg_id) not in page, "raqamli ID ekranga chiqdi"

    async def test_small_cache_is_not_shown_as_proof(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """16 ta fayl isbot emas — u botning ishlatilmasligini aytadi."""
        await container.cache.store(
            platform="youtube", media_id="proofcheck", quality="720p", file_id="X"
        )
        tg_id = 951_205
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert "Kesh:" not in page, "kichik kesh statistikasi ko'rsatildi"

    async def test_no_unbuilt_platforms_are_promised(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Qurilmagan narsani va'da qilmaymiz."""
        tg_id = 951_206
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert "Reddit" not in page and "Threads" not in page, page
        assert "@" in page, "inline ko'rsatma yo'q"

    async def test_start_keyboard_has_help_and_language(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        tg_id = 951_204
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        labels = _button_texts(telegram_state, tg_id)
        assert any("Qanday" in t or "❓" in t for t in labels)
        assert any("Til" in t or "🌐" in t for t in labels)

    async def test_pro_user_sees_days_left_not_a_limit(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """To'lagan odamga limit ko'rsatish sotib bo'lingan narsani sotishdir."""
        tg_id = 951_202
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        user = await container.users.by_tg_id(tg_id)
        assert user is not None
        await container.users.grant_pro(user.id)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        page = " ".join(_texts(telegram_state, tg_id))
        assert "PRO" in page and "kun" in page, page
        assert "0/" not in page, "PRO foydalanuvchiga limit ko'rsatildi"

    async def test_platforms_carry_a_detail(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Quruq nom nima olishini aytmaydi."""
        tg_id = 951_203
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert "karusel" in page, "Instagram tafsiloti yo'q"
        assert "1080p" in page, "YouTube tafsiloti yo'q"


class TestScreensReachableByButton:
    """Tugmalar bilan ochiladigan ekranlar.

    Bularning har biri buyruq bilan ham ochiladi va o'sha yo'l sinalgan edi,
    lekin tugma yo'li alohida funksiya — `callback.message` `Message` emas
    bo'lsa jimgina hech narsa qilmaydi.
    """

    async def test_settings_open_from_the_start_screen(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = 950_101
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("set:open", tg_id=tg_id))
        assert _texts(telegram_state, tg_id), "sozlamalar ochilmadi"

    async def test_history_opens_from_the_start_screen(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = 950_102
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("hist:open", tg_id=tg_id))
        assert any("hech narsa" in text.lower() for text in _texts(telegram_state, tg_id))

    async def test_pro_opens_from_the_gate(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Gate'da to'silgan odam uchun bu — sotuvga yagona yo'l."""
        tg_id = 950_103
        await container.settings.set("pro.price_stars", 175)
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("pro:open", tg_id=tg_id))
        assert any("175" in text for text in _texts(telegram_state, tg_id))

    async def test_language_choice_is_offered(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        tg_id = 950_104
        await dispatcher.feed_update(bot, make_message("/sozlamalar", tg_id=tg_id))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("set:language", tg_id=tg_id))
        buttons = [
            button.get("callback_data", "")
            for message in telegram_state.messages_to(tg_id)
            if message.payload.get("reply_markup")
            for row in json.loads(str(message.payload["reply_markup"]))["inline_keyboard"]
            for button in row
        ]
        assert any(b.startswith("lang:") for b in buttons), f"til tugmalari yo'q: {buttons}"


class TestQualityRejection:
    async def test_unknown_quality_is_not_saved(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        """`setq:` callback'i tashqaridan kelishi mumkin.

        Reyestrda yo'q sifat saqlansa, keyingi yuklashda bot mavjud bo'lmagan
        formatni so'rab yiqilardi.
        """
        tg_id = 950_105
        await dispatcher.feed_update(bot, make_message("/sozlamalar", tg_id=tg_id))
        await dispatcher.feed_update(bot, make_callback("setq:4320p", tg_id=tg_id))

        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == tg_id))).scalar_one()
        assert user.preferred_quality is None, "reyestrda yo'q sifat saqlanib qoldi"


class TestProScreenForSubscribers:
    async def test_active_subscriber_sees_the_expiry_not_the_price(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """To'lagan odamga yana narx ko'rsatish — sotib bo'lingan narsani sotish."""
        tg_id = 950_106
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))
        user = await container.users.by_tg_id(tg_id)
        assert user is not None
        subscription = await container.users.grant_pro(user.id)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/pro", tg_id=tg_id))
        page = " ".join(_texts(telegram_state, tg_id))
        assert subscription.expires_at.strftime("%Y-%m-%d") in page, page
        assert "⭐" not in page, "PRO foydalanuvchiga narx ko'rsatildi"


class TestGroupDownload:
    """Guruhda havola avtomatik qabul qilinadi, `/dl` ham ishlaydi.

    2026-09-10 gacha guruhda faqat `/dl` ishlardi va oddiy havola
    e'tiborsiz qolardi. ADR-022 buni o'zgartirdi: havola ko'rinsa bot uni
    o'zi yuklab beradi — foydalanuvchi `/dl` ni bilishi shart emas.
    """

    async def test_bare_link_in_group_is_answered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_group_message(REEL, chat_id=GROUP, tg_id=USER + 50))
        assert telegram_state.messages_to(GROUP), "guruhdagi havolaga javob berilmadi"

    async def test_dl_without_link_shows_usage(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = USER + 51
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_group_message("/dl", chat_id=GROUP, tg_id=tg_id))

        texts = _texts(telegram_state, GROUP)
        assert any("/dl" in text for text in texts), texts

    async def test_dl_with_link_starts_download(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = USER + 52
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="GRP-CACHED"
        )
        await _prefer_quality(container, tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(
            bot, make_group_message(f"/dl {REEL}", chat_id=GROUP, tg_id=tg_id)
        )

        # Guruhda kutish xabari media bilan ALMASHTIRILADI (`editMessageMedia`),
        # ya'ni ortiqcha xabar qolmaydi. Shaxsiy chatda esa `ui.send_effect_id`
        # qo'yilgan bo'lsa alohida `sendVideo` ketadi — effekt tahrirda ishlamaydi.
        media = [
            m
            for m in telegram_state.messages_to(GROUP)
            if m.method in ("sendVideo", "editMessageMedia")
        ]
        assert media, "guruhda video yuborilmadi"
        payload = media[-1].payload
        spec = payload.get("media")
        sent = json.loads(spec)["media"] if isinstance(spec, str) else payload.get("video")
        assert sent == "GRP-CACHED"

    async def test_dl_with_instagram_handle_starts_profile_flow(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = USER + 53
        await container.settings.set("platforms.enabled", ["youtube"])
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(
            bot, make_group_message("/dl texno__bazzar", chat_id=GROUP, tg_id=tg_id)
        )
        texts = _texts(telegram_state, GROUP)
        assert any("Instagram" in text for text in texts), texts


class TestStartGroupButton:
    async def test_start_offers_add_to_group_link(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = USER + 60
        await container.users.get_or_create(tg_id)
        await container.users.set_language(tg_id, "uz")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))

        for message in telegram_state.messages_to(tg_id):
            markup = message.payload.get("reply_markup")
            if not markup:
                continue
            data = json.loads(markup) if isinstance(markup, str) else markup
            urls = [
                b["url"] for row in data.get("inline_keyboard", []) for b in row if b.get("url")
            ]
            assert any("startgroup=" in url for url in urls), urls
            assert any("TezSaverTestBot" in url for url in urls), urls
            return
        pytest.fail("guruhga qo'shish tugmasi topilmadi")


class TestEveryLinkIsTaken:
    """Bitta xabarda bir nechta havola bo'lsa hammasi ishlanadi.

    Ilgari faqat birinchisi olinardi va qolgani jimgina yo'qolardi:
    foydalanuvchi ikkinchi videosi qayerga ketganini bilmasdi.
    """

    async def test_two_links_start_two_downloads(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        chat = 910_777
        await dispatcher.feed_update(
            bot,
            make_message("https://youtu.be/aaaaaaaaaaa https://youtu.be/bbbbbbbbbbb", tg_id=chat),
        )

        # Har bir havola o'z javobini oladi — bitta emas.
        assert len(telegram_state.messages_to(chat)) >= 2, _texts(telegram_state, chat)


@pytest.mark.e2e
@pytest.mark.requires_redis
class TestJoiningRefreshesTheCache:
    """Kanalga qo'shilish a'zolik keshini darhol bekor qilishi kerak.

    2026-09-10 jonli sinovda topildi: `track_membership` faqat CHIQISHNI
    kuzatardi. A'zo bo'lgan odam «Tasdiqlash» o'rniga yangi havola
    yuborsa, gate uni o'sha kanalga qayta chaqirardi — kesh muddati
    (`cache.subscription_ttl_seconds`, standart 10 daqiqa) tugagunicha.
    «Tasdiqlash» keshni majburan yangilagani uchun muammo faqat o'sha
    yo'ldan yurmaganlarda ko'rinardi.
    """

    CHANNEL = -1003000009001
    USER = 915_101

    async def test_join_invalidates_a_stale_negative_entry(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        session_factory: async_sessionmaker[AsyncSession],
        telegram_state: TelegramState,
    ) -> None:
        await create_placement(session_factory, chat_id=self.CHANNEL, slot_no=1)

        # "A'zo emas" natijasi keshga tushadi.
        assert not await container.gate._is_member_cached(self.CHANNEL, self.USER)

        # Odam kanalga qo'shiladi.
        telegram_state.set_member(self.CHANNEL, self.USER)
        await dispatcher.feed_update(
            bot, make_chat_member(chat_id=self.CHANNEL, tg_id=self.USER, status="member")
        )

        assert await container.gate._is_member_cached(self.CHANNEL, self.USER), (
            "qo'shilgandan keyin ham kesh eski 'a'zo emas' qiymatini qaytardi"
        )
