"""Uch tugma: qayta urinish, namuna va pullik tanlov.

Uchalasi ham shu paytgacha faqat **ko'rinish** darajasida sinalgan edi —
tugma bor-yo'qligi tekshirilardi, lekin hech kim uni bosmagan. Handler'lar
`PendingStore` dan o'qiydi, tokenni bekor qiladi va yuklashni qaytadan
boshlaydi; bu yo'llarning hech biri qoplanmagan edi.

Tarmoq kerak emas: mavjud bo'lmagan reel ishlatiladi va nusxa keshga
to'g'ridan-to'g'ri urug'lantiriladi.
"""

from __future__ import annotations

import pytest
import structlog
from aiogram import Bot, Dispatcher

from app.constants import RICK_ROLL_MEDIA_ID, RICK_ROLL_URL
from app.modules.download.infrastructure.pending_store import PendingRequest, PendingStore
from app.shared.core.container import Container
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 970_001
MEDIA = "Cyyyyyyyyyy"
REEL = f"https://www.instagram.com/reel/{MEDIA}/"


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


async def _prefer_quality(container: Container, tg_id: int, quality: str = "720p") -> None:
    """Sifat pickerini o'tkazib yuboradi — bu testlar yetkazilishni sinaydi."""
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, quality)


async def _pending(container: Container, tg_id: int, *, quality: str = "720p") -> str:
    """Gate yoki xato to'xtatgan so'rovni saqlaydi va tokenini qaytaradi."""
    return await PendingStore(container.redis).save(
        PendingRequest(tg_id=tg_id, url=REEL, platform="instagram", media_id=MEDIA, quality=quality)
    )


class TestRetryButton:
    """Xato boshi berk ko'cha bo'lmasligi kerak."""

    async def test_retry_downloads_again(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id=MEDIA, quality="720p", file_id="RETRY"
        )
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        token = await _pending(container, USER)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(f"retry:{token}", tg_id=USER))

        sent = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert sent, "qayta urinish yuklamadi"

    async def test_token_works_only_once(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Ikki marta bosish ikki marta yuklamasligi kerak."""
        await container.cache.store(
            platform="instagram", media_id=MEDIA, quality="720p", file_id="RETRY"
        )
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 1))
        token = await _pending(container, USER + 1)

        await dispatcher.feed_update(bot, make_callback(f"retry:{token}", tg_id=USER + 1))
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback(f"retry:{token}", tg_id=USER + 1))

        assert not [m for m in telegram_state.messages_to(USER + 1) if m.method == "sendVideo"]

    async def test_expired_token_says_so(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Redis kaliti muddati tugaydi — bot jim qolmasligi kerak."""
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 2))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("retry:yoq-token", tg_id=USER + 2))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert answers, "javob berilmadi"
        assert any(a.payload.get("show_alert") for a in answers), "ogohlantirish ko'rsatilmadi"


class TestDemoButton:
    """`/start` dagi namuna — birinchi taassurot.

    Namuna gate'dan o'tkazilmaydi: birinchi tanishuvda to'siq qo'yish uni
    ma'nosiz qiladi.
    """

    async def test_demo_sends_the_configured_media(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.demo_url", RICK_ROLL_URL)
        await container.cache.store(
            platform="youtube", media_id=RICK_ROLL_MEDIA_ID, quality="720p", file_id="DEMO"
        )
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 10))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("demo:play", tg_id=USER + 10))
        assert [m for m in telegram_state.messages_to(USER + 10) if m.method == "sendVideo"]

    async def test_unset_demo_does_nothing(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Sozlanmagan namuna xato bermasligi kerak — tugma shunchaki jim."""
        await container.settings.set("ui.demo_url", "")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 11))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("demo:play", tg_id=USER + 11))
        assert not [m for m in telegram_state.messages_to(USER + 11) if m.method == "sendVideo"]

    async def test_broken_demo_url_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin noto'g'ri havola qo'ysa, bot jimgina yiqilmasligi kerak."""
        await container.settings.set("ui.demo_url", "https://example.com/yoq")
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 12))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("demo:play", tg_id=USER + 12))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any(a.payload.get("show_alert") for a in answers), "ogohlantirish yo'q"


class TestPaidChoice:
    """Stars evaziga sotish — daromadning ikkinchi yo'li."""

    async def test_purchase_sends_paid_media(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.paid_media_stars", 15)
        await container.cache.store(
            platform="instagram",
            media_id=MEDIA,
            quality="1080p",
            is_paid=True,
            file_id="PAID",
        )
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 20))
        token = await _pending(container, USER + 20, quality="1080p")
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(f"pay:{token}:1080p", tg_id=USER + 20))

        paid = [m for m in telegram_state.sent if m.method == "sendPaidMedia"]
        assert paid, f"pullik media yuborilmadi: {[m.method for m in telegram_state.sent]}"
        assert int(paid[-1].payload["star_count"]) == 15

    async def test_selling_disabled_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Narx 0 — sotuv o'chiq; tugma eski xabarda qolgan bo'lishi mumkin."""
        await container.settings.set("payments.paid_media_stars", 0)
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 21))
        token = await _pending(container, USER + 21)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(f"pay:{token}:720p", tg_id=USER + 21))

        assert not [m for m in telegram_state.sent if m.method == "sendPaidMedia"]
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any(a.payload.get("show_alert") for a in answers)

    async def test_expired_token_is_reported(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.paid_media_stars", 15)
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER + 22))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("pay:yoq-token:720p", tg_id=USER + 22))

        assert not [m for m in telegram_state.sent if m.method == "sendPaidMedia"]
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any(a.payload.get("show_alert") for a in answers)


class TestNoticeEditingIsForgiving:
    """Kutish xabari bir xil matn bilan ikki marta yozilishi mumkin.

    Telegram bunday `edit_text` ni **xato** bilan rad etadi. Holat
    o'tishlari bir necha yo'ldan kelgani uchun bu odatiy hol, ya'ni uni
    o'tkazib yubormasa har oddiy yuklash yiqilardi.
    """

    async def test_unchanged_notice_does_not_break_the_download(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id=MEDIA, quality="720p", file_id="SAME"
        )
        await _prefer_quality(container, USER + 30)
        telegram_state.fail(
            "editMessageText", 400, "Bad Request: message is not modified: nothing changed"
        )
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER + 30))

        assert [m for m in telegram_state.messages_to(USER + 30) if m.method == "sendVideo"], (
            "o'zgarmagan xabar butun yuklashni to'xtatdi"
        )

    async def test_other_edit_errors_still_surface(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Faqat "o'zgarmadi" kechiriladi — qolgani yashirilmasligi kerak.

        Xabar o'chirilgan bo'lsa jimgina davom etish noto'g'ri: foydalanuvchi
        hech narsa ko'rmaydi va biz ham bilmay qolamiz.

        2026-09-09 gacha bu xato `feed_update` dan tashqariga chiqardi va
        test shuni tekshirardi. Ishlab chiqarishda esa uni aiogram bir
        qavat yuqorida ushlab, standart `logging` ga yozardi — ya'ni
        "bilmay qolamiz" aynan yuz berardi. Endi `app.shared.presentation.errors`
        uni ushlaydi: log ham qoladi, odam ham javob oladi. Test shu
        maqsadning o'zini tekshiradi, uning eski mexanizmini emas.
        """
        await container.cache.store(
            platform="instagram", media_id=MEDIA, quality="720p", file_id="SAME"
        )
        await _prefer_quality(container, USER + 31)
        telegram_state.fail("editMessageText", 400, "Bad Request: message to edit not found")

        with structlog.testing.capture_logs() as captured:
            await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER + 31))
        seen = [str(entry) for entry in captured if entry["log_level"] == "error"]

        assert any("message to edit not found" in line for line in seen), "xato loglanmadi"
        assert "Kutilmagan xatolik" in _texts(telegram_state, USER + 31)[-1]
