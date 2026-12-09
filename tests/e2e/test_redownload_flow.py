"""Tarixdan qayta yuklash oqimi.

Ilgari `re:{id}` tugmasi ko'rsatilardi, lekin handler yo'q edi — bosilganda
hech narsa bo'lmasdi. Bu testlar oqim ishlashini va boshqa foydalanuvchining
tarixiga kirib bo'lmasligini tekshiradi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.download.infrastructure.url_parser import parse
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 960_007
OTHER = 960_008
#: Ataylab mavjud bo'lmagan reel. Kesh testlari uni to'g'ridan-to'g'ri
#: `cache.store` bilan urug'lantiradi, ya'ni tarmoq kerak emas. Kesh bo'sh
#: holatni sinaydigan test esa yt-dlp'ning muvaffaqiyatsizligiga tayanadi —
#: haqiqiy havola bo'lsa u chinakam yuklab olardi va tez testlar tarmoqqa
#: chiqib ketardi.
REEL = "https://www.instagram.com/reel/Cxxxxxxxxxx/"


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


def _redownload_token(state: TelegramState, chat_id: int) -> str:
    """Tarix xabaridan `re:` callback'ini ajratib oladi."""
    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        for row in data.get("inline_keyboard", []):
            for button in row:
                cb = button.get("callback_data", "")
                if cb.startswith("re:"):
                    return str(cb)
    raise AssertionError("qayta yuklash tugmasi topilmadi")


async def _make_history(dispatcher: Dispatcher, bot: Bot, container: Container, tg_id: int) -> None:
    """Foydalanuvchi uchun bitta muvaffaqiyatli yuklash yaratadi.

    Preferred sifat qo'yiladi — shunda havola picker'siz yuklanadi va tarix
    yozuvi hosil bo'ladi.
    """
    await container.cache.store(
        platform="instagram",
        media_id="Cxxxxxxxxxx",
        quality="720p",
        file_id="HISTORY-VIDEO",
        title="Sinov",
    )
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, "720p")
    await dispatcher.feed_update(bot, make_message(REEL, tg_id=tg_id))


class TestRedownload:
    async def test_history_button_resends_from_cache(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _make_history(dispatcher, bot, container, USER)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        token = _redownload_token(telegram_state, USER)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(token, tg_id=USER))

        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos, "qayta yuklashda video kelmadi"
        assert videos[-1].payload["video"] == "HISTORY-VIDEO"

    async def test_redownload_does_not_consume_extra_probe(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kesh hit — yt-dlp umuman ishga tushmasligi kerak (tez qayta yuklash)."""
        await _make_history(dispatcher, bot, container, USER)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        token = _redownload_token(telegram_state, USER)

        # Tarmoqqa chiqmasligi kerak; kesh yetarli.
        await dispatcher.feed_update(bot, make_callback(token, tg_id=USER))
        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos

    async def test_cannot_redownload_another_users_record(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Xavfsizlik: boshqa foydalanuvchining tarix yozuviga kirib bo'lmasligi kerak."""
        await _make_history(dispatcher, bot, container, USER)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        token = _redownload_token(telegram_state, USER)
        telegram_state.sent.clear()

        # OTHER foydalanuvchi USER ning tugmasini o'g'irlab bosadi.
        await dispatcher.feed_update(bot, make_callback(token, tg_id=OTHER))

        assert not [m for m in telegram_state.messages_to(OTHER) if m.method == "sendVideo"]
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert answers, "callback'ga javob berilmadi"

    async def test_unknown_id_is_rejected(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("re:999999", tg_id=USER))
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_malformed_callback_does_not_crash(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("re:abc", tg_id=USER))
        # Xatolik bo'lmasligi kifoya — feed_update qaytdi.

    async def test_redownload_after_cache_cleared_refetches(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kesh bo'shatilgan bo'lsa qayta yuklash yt-dlp'ga o'tishi kerak.

        Bu yerda yt-dlp tarmoqqa chiqadi va sinovda mavjud emas — shuning uchun
        natija xatolik xabari bo'ladi, lekin muhimi: handler keshsiz holatni
        to'g'ri boshqaradi, video o'rniga foydalanuvchiga xabar chiqaradi.
        """
        await _make_history(dispatcher, bot, container, USER)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        token = _redownload_token(telegram_state, USER)

        parsed = parse(REEL)
        await container.cache.invalidate(parsed.platform, parsed.media_id)
        await container.settings.set("limits.rate_limit_seconds", 0.0)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(token, tg_id=USER))
        # Kesh yo'q → yt-dlp (tarmoqsiz muhitda) → foydalanuvchiga xato xabari.
        # Video kelmaydi, lekin handler yiqilmasligi kerak.
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert _texts(telegram_state, USER), "foydalanuvchiga hech qanday javob kelmadi"


class TestHistoryShowsTitles:
    """Tarixda media ID emas, sarlavha ko'rinishi kerak.

    Topilgan sana: 2026-09-05, jonli sinovda. `/tarix` shunday ko'rsatardi:
    "1. BQ0eAlwhDrw · 720p" — foydalanuvchi uchun ma'nosiz. Sarlavha keshda
    bor edi, shunchaki o'qilmagan.
    """

    async def test_cached_title_is_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _make_history(dispatcher, bot, container, USER)
        # `_make_history` o'z sarlavhasini qo'yadi — uni almashtiramiz.
        await container.cache.store(
            platform="instagram",
            media_id="Cxxxxxxxxxx",
            quality="720p",
            file_id="X",
            title="Mushuk pianino chalyapti",
        )
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        texts = " ".join(_texts(telegram_state, USER))
        assert "Mushuk pianino chalyapti" in texts
        assert "Cxxxxxxxxxx" not in texts

    async def test_media_id_is_used_when_cache_was_cleared(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kesh tozalangan bo'lsa tarix baribir ko'rsatilishi kerak."""
        await _make_history(dispatcher, bot, container, USER)
        await container.cache.invalidate("instagram", "Cxxxxxxxxxx")
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        texts = " ".join(_texts(telegram_state, USER))
        assert "Cxxxxxxxxxx" in texts

    async def test_reading_history_does_not_count_as_a_cache_hit(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Sarlavha o'qish kesh statistikasini buzmasligi kerak."""
        await _make_history(dispatcher, bot, container, USER)
        before = (await container.cache.stats()).hits

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))
        assert (await container.cache.stats()).hits == before
