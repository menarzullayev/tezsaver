"""Guruhda havolaga javob berish.

2026-09-10 qarori (ADR-022): guruhda havola ko'rilsa bot uni o'zi
yuklab beradi — `/dl` yozish shart emas. Bu tarqalish kanali, lekin
uchta narsa saqlanishi shart: gate, shaxsiy kunlik limit va guruhning
o'z chegarasi.
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = pytest.mark.e2e

LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
GROUP = -1001234567890


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [str(m.payload.get("text", "")) for m in state.messages_to(chat_id)]


class TestGroupLink:
    async def test_bare_link_is_answered_in_a_group(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Guruhda oddiy havola ham qabul qilinadi — `/dl` shart emas."""
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="F"
        )
        await container.users.get_or_create(9_100_001)
        await container.users.set_quality(9_100_001, "720p")

        await dispatcher.feed_update(
            bot, make_message(LINK, tg_id=9_100_001, chat_id=GROUP, chat_type="supergroup")
        )

        assert telegram_state.messages_to(GROUP), "guruhda javob berilmadi"

    async def test_reply_is_bound_to_the_request(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Guruh oqimida javob kimga tegishli ekani ko'rinib tursin."""
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="F"
        )
        await container.users.get_or_create(9_100_002)
        await container.users.set_quality(9_100_002, "720p")

        await dispatcher.feed_update(
            bot, make_message(LINK, tg_id=9_100_002, chat_id=GROUP - 1, chat_type="supergroup")
        )

        sent = telegram_state.messages_to(GROUP - 1)
        assert sent, "javob yo'q"
        assert any(m.payload.get("reply_parameters") for m in sent), (
            "guruhdagi javob so'rovga bog'lanmadi"
        )

    async def test_group_limit_stops_the_group_not_the_person(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Guruh chegarasi tugasa javob beriladi va shaxsiy chatga yo'naltiriladi."""
        await container.settings.set("limits.group_daily_downloads", 1)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="F"
        )
        await container.users.get_or_create(9_100_003)
        await container.users.set_quality(9_100_003, "720p")

        chat = GROUP - 2
        for _ in range(2):
            await dispatcher.feed_update(
                bot, make_message(LINK, tg_id=9_100_003, chat_id=chat, chat_type="supergroup")
            )

        joined = " ".join(_texts(telegram_state, chat))
        assert "shaxsiy chatda" in joined or "chegarasi tugadi" in joined, (
            f"guruh chegarasi ishlamadi: {joined[-200:]}"
        )

    async def test_private_chat_is_unaffected_by_the_group_limit(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Guruh chegarasi shaxsiy chatga tegmaydi — u guruhga qo'yilgan."""
        await container.settings.set("limits.group_daily_downloads", 0)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="F"
        )
        await container.users.get_or_create(9_100_004)
        await container.users.set_quality(9_100_004, "720p")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=9_100_004))

        joined = " ".join(_texts(telegram_state, 9_100_004))
        assert "chegarasi tugadi" not in joined


class TestMessageEffectIsPrivateOnly:
    """Bot API: `message_effect_id` — "for private chats only".

    Guruhda u har safar `Bad Request: can't use message effects in the
    chat` beradi. Fallback bor edi, lekin u BUTUN faylni ikkinchi marta
    yuklardi (`FSInputFile` qayta o'qiladi) — 2026-09-10 da jonli
    jurnalda aynan shu ogohlantirish ko'rindi.
    """

    @staticmethod
    async def _download(
        dispatcher: Dispatcher, bot: Bot, container: Container, chat_id: int, tg_id: int
    ) -> None:
        await container.settings.set("ui.send_effect_id", "5104841245755180586")
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="F"
        )
        await container.users.get_or_create(tg_id)
        await container.users.set_quality(tg_id, "720p")
        await dispatcher.feed_update(
            bot,
            make_message(
                LINK,
                tg_id=tg_id,
                chat_id=chat_id,
                chat_type="private" if chat_id > 0 else "supergroup",
            ),
        )

    async def test_group_send_carries_no_effect(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await self._download(dispatcher, bot, container, GROUP, 9_100_010)

        assert telegram_state.messages_to(GROUP), "guruhda javob berilmadi"
        assert not any(m.payload.get("message_effect_id") for m in telegram_state.sent)

    async def test_private_send_still_carries_the_effect(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Shaxsiy chatda effekt saqlanadi — bu sozlamaning butun ma'nosi."""
        await self._download(dispatcher, bot, container, 9_100_011, 9_100_011)

        assert any(m.payload.get("message_effect_id") for m in telegram_state.sent), (
            "shaxsiy chatda effekt yo'qoldi"
        )
