"""Tezlik chegarasi va umumiy sig'im.

Ikkalasi ham 2026-09-05 da operatsion qarz sifatida yopildi:

* `TelegramRetryAfter` faqat reklama tarqatishda ishlov ko'rardi. Video
  yuborish yo'lida esa **yuklash tugagandan keyin** yiqilardi — ya'ni eng
  qimmat nuqtada, va foydalanuvchi hech narsa olmasdi.
* Konkurentlik chegarasi faqat foydalanuvchi boshiga edi. 500 kishi bittadan
  so'rasa 500 ta parallel yuklash bo'lardi; yagona to'siq Python'ning
  standart thread pool'i edi, ya'ni tasodifiy.
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.limits.infrastructure.service import LimitService
from app.shared.core.errors import BotBusyError, ConcurrencyLimitError
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 991_401
LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


async def _cached(container: Container, tg_id: int) -> None:
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, "720p")
    await container.cache.store(
        platform="youtube",
        media_id="dQw4w9WgXcQ",
        quality="720p",
        file_id="CACHED",
        title="Sinov",
    )


class TestFloodWaitOnSend:
    async def test_video_still_arrives_after_a_rate_limit(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Telegram bir marta 429 bersa, video baribir yetkazilishi kerak."""
        await _cached(container, USER)
        await container.settings.set("service.send_attempts", 3)
        telegram_state.flood("sendVideo", retry_after=1, times=1)

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER))

        sent = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert sent, "429 dan keyin video yuborilmadi"

    async def test_gives_up_after_the_configured_attempts(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Cheksiz urinmasligi kerak — urinishlar soni sozlamadan."""
        await _cached(container, USER + 1)
        await container.settings.set("service.send_attempts", 2)
        telegram_state.flood("sendVideo", retry_after=1, times=5)

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 1))

        sent = [m for m in telegram_state.messages_to(USER + 1) if m.method == "sendVideo"]
        assert not sent, "urinishlar tugagach ham yuborildi"

        # Foydalanuvchi nima bo'lganini bilishi kerak — "yuklanmoqda" da
        # qotib qolmasin.
        texts = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(USER + 1)
        )
        assert "band" in texts, f"foydalanuvchiga xabar berilmadi: {texts[:120]}"

    async def test_daily_quota_is_refunded_when_delivery_fails(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Olinmagan fayl uchun kunlik limit yechilmasligi kerak.

        2026-09-10 da aniqlandi: `refund_daily()` yozilgan edi, lekin uni
        HECH KIM chaqirmasdi. `execute()` limitni yuborishdan oldin
        sarflaydi, ya'ni yetkazish yiqilganda odam hech narsa olmay turib
        kun hisobidan bittasini yo'qotardi.
        """
        tg_id = USER + 7
        await _cached(container, tg_id)
        await container.settings.set("service.send_attempts", 2)
        telegram_state.flood("sendVideo", retry_after=1, times=5)

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=tg_id))

        status = await container.limits.status(tg_id, is_pro=False)
        assert status.daily_used == 0, (
            f"yetkazilmagan fayl uchun limit yechildi: {status.daily_used}"
        )

    async def test_undelivered_is_not_counted_as_success(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yetib bormagan fayl statistikada muvaffaqiyat bo'lmasligi kerak.

        `execute()` yozuvni `done` qiladi — fayl tayyor bo'lgani uchun.
        Yuborish keyin, handler'da bo'ladi. 2026-09-10 gacha u yiqilsa
        yozuv `done` bo'lib qolardi va panel odam olmagan faylni
        muvaffaqiyat deb sanardi.
        """
        tg_id = USER + 8
        await _cached(container, tg_id)
        await container.settings.set("service.send_attempts", 2)
        telegram_state.flood("sendVideo", retry_after=1, times=5)

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=tg_id))

        overview = await container.overview.compute()
        assert overview.downloads_undelivered == 1, "yetkazilmagan yuklash qayd etilmadi"
        assert overview.downloads_total == 0, (
            f"yetib bormagan fayl `done` deb sanaldi: {overview.downloads_total}"
        )

    async def test_attempt_count_comes_from_settings(self, container: Container) -> None:
        """Kodda qattiq yozilgan son bo'lmasin."""
        await container.settings.set("service.send_attempts", 7)
        assert await container.settings.get_int("service.send_attempts") == 7


class TestGlobalCapacity:
    async def test_global_limit_stops_a_second_user(
        self, limit_service: LimitService, container: Container
    ) -> None:
        """Har biri o'z chegarasida bo'lsa ham, umumiy chegara ushlaydi."""
        await container.settings.set("limits.global_concurrent_jobs", 1)
        await limit_service.acquire_job(101, is_pro=False)

        with pytest.raises(BotBusyError):
            await limit_service.acquire_job(102, is_pro=False)

    async def test_the_blocked_user_keeps_no_slot(
        self, limit_service: LimitService, container: Container
    ) -> None:
        """Umumiy chegaraga urilgan foydalanuvchi o'z o'rnini yo'qotmasin."""
        await container.settings.set("limits.global_concurrent_jobs", 1)
        await container.settings.set("limits.free_concurrent_jobs", 1)
        await limit_service.acquire_job(201, is_pro=False)

        with pytest.raises(BotBusyError):
            await limit_service.acquire_job(202, is_pro=False)

        # 202 ning shaxsiy hisoblagichi qaytarilgan bo'lishi kerak, aks holda
        # u bot bo'shagach ham o'z chegarasida qolib ketardi.
        await limit_service.release_job(201)
        await limit_service.release_global_job()
        await limit_service.acquire_job(202, is_pro=False)

    async def test_releasing_frees_the_global_slot(
        self, limit_service: LimitService, container: Container
    ) -> None:
        await container.settings.set("limits.global_concurrent_jobs", 1)
        async with limit_service.job_slot(301, is_pro=False):
            pass
        async with limit_service.job_slot(302, is_pro=False):
            pass

    async def test_bot_busy_is_a_concurrency_error(self) -> None:
        """Mavjud tutuvchilar buzilmasligi kerak."""
        assert issubclass(BotBusyError, ConcurrencyLimitError)
        assert BotBusyError.message_key != ConcurrencyLimitError.message_key

    async def test_limit_comes_from_settings(self, container: Container) -> None:
        await container.settings.set("limits.global_concurrent_jobs", 42)
        assert await container.settings.get_int("limits.global_concurrent_jobs") == 42


class TestSendEffect:
    """Effekt haqiqiy yuborish payloadiga tushishi kerak."""

    async def test_effect_reaches_telegram(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _cached(container, USER + 10)
        await container.settings.set("ui.send_effect_id", "5104841245755180586")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 10))

        sent = [m for m in telegram_state.messages_to(USER + 10) if m.method == "sendVideo"]
        assert sent, "video yuborilmadi"
        assert sent[0].payload.get("message_effect_id") == "5104841245755180586"

    async def test_empty_setting_replaces_the_notice_instead(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Effektsiz rejimda kutish xabari videoning o'ziga aylanadi.

        Ikkalasi bir vaqtda bo'lolmaydi: `editMessageMedia` da
        `message_effect_id` yo'q. Sozlama qaysi birini tanlashni aytadi.
        """
        await _cached(container, USER + 11)
        await container.settings.set("ui.send_effect_id", "")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 11))

        edits = [m for m in telegram_state.sent if m.method == "editMessageMedia"]
        assert edits, "kutish xabari almashtirilmadi"
        assert not [m for m in telegram_state.sent if m.method == "sendVideo"], (
            "video alohida xabar bo'lib ketdi"
        )
        assert not [m for m in telegram_state.sent if m.method == "deleteMessage"], (
            "almashtirilgan xabar ustiga o'chirish ham yuborildi"
        )

    async def test_effect_mode_still_sends_a_new_message(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Effekt yoqilganda eski yo'l saqlanadi: yuborish + o'chirish."""
        await _cached(container, USER + 12)
        await container.settings.set("ui.send_effect_id", "5104841245755180586")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 12))

        assert [m for m in telegram_state.sent if m.method == "sendVideo"]
        assert not [m for m in telegram_state.sent if m.method == "editMessageMedia"]


class TestNetworkFailureOnSend:
    """Ulanish uzilsa yuborish qayta urinishi kerak.

    2026-09-09 da lokal Bot API serveri yuklash o'rtasida qulagan. Fayl
    yuklab bo'lingan va bazada `done` deb yozilgan, foydalanuvchida esa
    "Yuborilmoqda…" abadiy qotib qolgan: `_send_with_retry` faqat tezlik
    chegarasini tutardi.
    """

    async def test_a_dropped_connection_is_retried(self) -> None:
        from aiogram.exceptions import TelegramNetworkError
        from aiogram.methods import SendVideo

        from app.modules.download.presentation.handlers import _send_with_retry

        dropped = TelegramNetworkError(
            method=SendVideo(chat_id=1, video="x"), message="Server disconnected"
        )
        calls = 0

        async def flaky() -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise dropped
            return "yuborildi"

        assert await _send_with_retry(flaky, attempts=3) == "yuborildi"
        assert calls == 2

    async def test_it_gives_up_and_lets_the_caller_explain(self) -> None:
        """Urinishlar tugasa xato yuqoriga chiqadi — jimgina yutilmaydi."""
        from aiogram.exceptions import TelegramNetworkError
        from aiogram.methods import SendVideo

        from app.modules.download.presentation.handlers import _send_with_retry

        async def always_down() -> str:
            raise TelegramNetworkError(
                method=SendVideo(chat_id=1, video="x"), message="Server disconnected"
            )

        with pytest.raises(TelegramNetworkError):
            await _send_with_retry(always_down, attempts=2)


@pytest.mark.e2e
@pytest.mark.requires_redis
class TestStaleFileIdHealsItself:
    """Telegram rad etgan `file_id` keshda qolmasligi kerak.

    `file_id` abadiy emas — fayl Telegram serveridan yo'qolishi mumkin.
    2026-09-10 gacha `cache.invalidate()` yozilgan edi, lekin uni hech
    kim chaqirmasdi: yaroqsiz yozuv keshda qolar va o'sha media UMRBOD
    buzuq bo'lardi, chunki har so'rov o'sha `file_id` ni qayta yuborardi.
    """

    async def test_rejected_file_id_is_removed_from_the_cache(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        tg_id = USER + 9
        await _cached(container, tg_id)
        assert await container.cache.lookup_group("youtube", "dQw4w9WgXcQ", "720p")

        telegram_state.fail(
            "sendVideo", 400, "Bad Request: wrong file identifier/HTTP URL specified"
        )
        await dispatcher.feed_update(bot, make_message(LINK, tg_id=tg_id))

        assert not await container.cache.lookup_group("youtube", "dQw4w9WgXcQ", "720p"), (
            "yaroqsiz `file_id` keshda qoldi — media umrbod buzuq bo'lardi"
        )

    async def test_the_user_is_offered_a_retry(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kesh tozalangach qayta urinish HAQIQATAN yordam beradi."""
        import json

        tg_id = USER + 10
        await _cached(container, tg_id)
        telegram_state.fail(
            "sendVideo", 400, "Bad Request: wrong file identifier/HTTP URL specified"
        )

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=tg_id))

        targets: list[str] = []
        for message in telegram_state.messages_to(tg_id):
            markup = message.payload.get("reply_markup")
            if not markup:
                continue
            data = json.loads(markup) if isinstance(markup, str) else markup
            targets += [b.get("callback_data", "") for row in data["inline_keyboard"] for b in row]

        assert any(t.startswith("retry:") for t in targets), (
            f"qayta urinish tugmasi yo'q: {targets}"
        )
