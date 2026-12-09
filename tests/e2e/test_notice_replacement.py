"""Kutish xabari medianing o'ziga aylanadi.

Bot API 10.3 dan matn xabarini media bilan almashtirish mumkin, ya'ni
"yuklanmoqda" yozuvi turgan joyda videoga aylanadi. Bir vaqtda bir nechta
havola yuborilganda bu shunchaki chiroylik emas: har bir javob o'z
so'roviga yopishib qoladi, hammasi oxiriga tartibsiz to'planmaydi.

Effekt bilan birga ishlamaydi — `editMessageMedia` da `message_effect_id`
yo'q, shuning uchun `ui.send_effect_id` qaysi yo'l tanlanishini aytadi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 992_501
LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


async def _ready(container: Container, tg_id: int, *, media_type: str = "video") -> None:
    """Keshda tayyor fayli bor foydalanuvchi, effektsiz rejimda."""
    await container.settings.set("ui.send_effect_id", "")
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, "720p" if media_type == "video" else "audio")
    await container.cache.store(
        platform="youtube",
        media_id="dQw4w9WgXcQ",
        quality="720p" if media_type == "video" else "audio",
        file_id="CACHED",
        media_type=media_type,
        title="Sinov",
    )


class TestReplacement:
    async def test_caption_and_cover_survive_the_edit(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Bugun qo'shilgan narsalar yo'qolmasligi kerak.

        `InputMediaVideo` sarlavha ustidagi caption va oqim uzatishni
        qo'llab-quvvatlaydi — ular `sendVideo` ga xos emas.
        """
        await _ready(container, USER)
        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER))

        edits = [m for m in telegram_state.sent if m.method == "editMessageMedia"]
        assert edits, "almashtirilmadi"
        media = str(edits[-1].payload["media"])
        assert "show_caption_above_media" in media, media
        assert "supports_streaming" in media, media
        assert "Sinov" in media, "sarlavha caption'ga tushmadi"

    async def test_audio_is_replaced_as_audio(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Video turi noto'g'ri bo'lsa Telegram tahrirni rad etadi."""
        await _ready(container, USER + 1, media_type="audio")
        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 1))

        edits = [m for m in telegram_state.sent if m.method == "editMessageMedia"]
        assert edits, "almashtirilmadi"
        assert '"type": "audio"' in str(edits[-1].payload["media"]).replace("'", '"')

    async def test_failed_edit_falls_back_to_sending(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Xabar o'chirilgan bo'lsa fayl baribir yetkazilishi kerak.

        Tahrir yiqilib, zaxira yo'l ham bo'lmasa, foydalanuvchi yuklab
        bo'lingan faylni umuman ko'rmasdi.
        """
        await _ready(container, USER + 2)
        telegram_state.fail("editMessageMedia", 400, "Bad Request: message to edit not found")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 2))

        assert [m for m in telegram_state.messages_to(USER + 2) if m.method == "sendVideo"], (
            "tahrir yiqildi va fayl yo'qoldi"
        )

    async def test_notice_is_not_deleted_after_replacing(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Almashtirilgan xabar javobning o'zi — uni o'chirish uni yo'qotardi."""
        await _ready(container, USER + 3)
        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 3))

        assert not [m for m in telegram_state.sent if m.method == "deleteMessage"]


class TestDoneReaction:
    """Tugagach foydalanuvchi havolasiga reaksiya qo'yiladi.

    Bir vaqtda bir nechta havola yuborilganda qaysi biri tayyor ekanini
    ko'rsatadi — bunda yangi xabar yubormaydi.
    """

    async def test_successful_download_gets_a_reaction(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _ready(container, USER + 40)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 40))

        reactions = [m for m in telegram_state.sent if m.method == "setMessageReaction"]
        assert reactions, "reaksiya qo'yilmadi"
        emoji = json.loads(str(reactions[-1].payload["reaction"]))[0]["emoji"]
        assert emoji == "👍"

    async def test_failed_download_gets_none(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yiqilgan yuklashga "tayyor" belgisi qo'yish yolg'on bo'lardi.

        `0` cheksiz degani, shuning uchun chegara `1` qilinadi va ikkinchi
        yuklash limitga uriladi.
        """
        await _ready(container, USER + 41)
        await container.settings.set("limits.free_daily_downloads", 1)

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 41))
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 41))

        delivered = [
            m
            for m in telegram_state.messages_to(USER + 41)
            if m.method in ("editMessageMedia", "sendVideo")
        ]
        assert not delivered, "ikkinchi so'rov o'tib ketdi — test chegarani sinamayapti"
        assert not [m for m in telegram_state.sent if m.method == "setMessageReaction"]

    async def test_empty_setting_disables_it(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _ready(container, USER + 42)
        await container.settings.set("ui.done_reaction", "")
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 42))
        assert not [m for m in telegram_state.sent if m.method == "setMessageReaction"]

    def test_default_reaction_is_one_telegram_accepts(self) -> None:
        """`✅` jonli sinovda `REACTION_INVALID` berdi — u ro'yxatda yo'q.

        Telegram reaksiya sifatida faqat o'z to'plamini qabul qiladi, va bu
        jimgina nuqson edi: yuklash o'tdi, faqat belgi qo'yilmadi.
        """
        from app.modules.settings.domain.registry import REACTION_CHOICES, get_spec

        spec = get_spec("ui.done_reaction")
        assert spec.default in REACTION_CHOICES
        assert "✅" not in REACTION_CHOICES, "rad etilgani ro'yxatga qaytib kelibdi"

    async def test_rejected_reaction_does_not_break_delivery(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Telegram ruxsat etilgan reaksiyalarni o'zi belgilaydi."""
        await _ready(container, USER + 43)
        telegram_state.fail("setMessageReaction", 400, "Bad Request: REACTION_INVALID")
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=USER + 43))
        assert [m for m in telegram_state.messages_to(USER + 43) if m.method == "editMessageMedia"]
