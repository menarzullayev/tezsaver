"""Foydalanuvchi oqimlari boshidan oxirigacha.

Yangilanish haqiqiy dispatcher'ga beriladi: middleware'lar, filtrlar,
handler'lar, xizmatlar, baza, Redis va Telegram API — hammasi haqiqiy.
Yagona chegara — Telegram serveri, u ham haqiqiy HTTP server
(`tests/support/telegram_server.py`).
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.container import Container
from app.models.user import User
from app.services.settings_service import SettingsService
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.factories import create_placement
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_forwarded_media, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 910_001
CHANNEL = -1003000000001
REEL = "https://www.instagram.com/reel/DcyToM_IdCv/"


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

    async def test_help_command_answers(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/help", tg_id=USER))
        assert any("/start" in text for text in _texts(telegram_state, USER))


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
        from app.models.sponsor import SubEvent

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
                    return callback.rsplit(":", 1)[-1]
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


class TestLinkInCaption:
    """Havola media sarlavhasida ham bo'ladi.

    Amalda eng ko'p uchraydigan shakl: foydalanuvchi postni boshqa chatdan
    **forward** qiladi va havola o'sha postning caption'ida keladi. `F.text`
    uni ko'rmaydi — bot jimgina javob bermay qolardi, xato ham chiqmasdi.
    Foydalanuvchi uchun bu "bot buzuq" degani.
    """

    async def test_forwarded_post_is_accepted(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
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

    async def test_media_without_a_link_is_still_ignored(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Oddiy video forward qilinsa bot javob bermasligi kerak."""
        await dispatcher.feed_update(bot, make_forwarded_media("shunchaki izoh", tg_id=6_100_002))
        assert not telegram_state.messages_to(6_100_002)


class TestLinkPosition:
    """Havola xabarning istalgan joyida bo'lishi mumkin.

    `F.text.regexp()` sukut bo'yicha `re.match` ishlatadi — ya'ni havola satr
    **boshida** turishini talab qiladi. "Mana: https://..." kabi eng oddiy
    xabar shu sababdan javobsiz qolardi, xato ham chiqmasdi.
    """

    @pytest.mark.parametrize(
        "text",
        [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "Mana: https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "Ajoyib video! https://www.youtube.com/watch?v=dQw4w9WgXcQ 😍",
        ],
    )
    async def test_link_anywhere_in_the_message(
        self,
        text: str,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = 6_200_000 + len(text)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(tg_id)
        await container.users.set_quality(tg_id, "720p")

        await dispatcher.feed_update(bot, make_message(text, tg_id=tg_id))

        assert [m for m in telegram_state.messages_to(tg_id) if m.method == "sendVideo"], (
            f"javobsiz qoldi: {text}"
        )

    async def test_message_without_a_link_is_ignored(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("salom, qalaysiz", tg_id=6_200_999))
        assert not telegram_state.messages_to(6_200_999)
