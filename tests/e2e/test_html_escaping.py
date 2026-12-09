"""Foydalanuvchi ismi HTML xabarga tushganda ekranlanadi.

Ism `<` yoki `&` bilan bo'lsa, Telegram `parse_mode=HTML` xabarni rad etadi: odam `/start`
ga javob olmaydi. Testlar haqiqiy handler yo'li bilan ishlaydi; fake Telegram server noma'lum
tegli xabarni rad etadi (`_bad_html`), shuning uchun ekranlanmagan ism yetib bormaydi.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, Update
from aiogram.types import User as TgUser

from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 61_001
HOSTILE_NAME = "<3 Ali & Co"


def _start_with_first_name(first_name: str) -> Update:
    """`/start` xabari berilgan ism bilan (qolgan maydonlar `make_message` bilan bir xil)."""
    user = TgUser(
        id=USER,
        is_bot=False,
        first_name=first_name,
        last_name="",
        username=f"user{USER}",
        language_code="uz",
    )
    message = Message(
        message_id=USER + 1,
        date=datetime.now(UTC),
        chat=Chat(id=USER, type="private"),
        from_user=user,
        text="/start",
    )
    return Update(update_id=USER + 2, message=message)


async def _choose_language(dispatcher: Dispatcher, bot: Bot) -> None:
    """Til tanlangach, `/start` tabrik ekranini to'g'ridan-to'g'ri beradi."""
    await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
    await dispatcher.feed_update(bot, make_callback("lang:uz", tg_id=USER))


def _texts(state: TelegramState) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(USER)
    ]


class TestGreetingName:
    async def test_name_with_markup_characters_is_escaped_and_delivered(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await _choose_language(dispatcher, bot)
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, _start_with_first_name(HOSTILE_NAME))

        texts = _texts(telegram_state)
        assert texts, "javob yetib bormadi: Telegram ismdagi '<' ni rad etgan bo'lishi mumkin"
        assert any("&lt;3 Ali &amp; Co" in text for text in texts), texts

    async def test_plain_name_is_unchanged(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await _choose_language(dispatcher, bot)
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, _start_with_first_name("Ali"))

        texts = _texts(telegram_state)
        assert any("Ali" in text and "&amp;" not in text for text in texts), texts

    async def test_make_message_helper_still_produces_plain_greeting(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER, language_code="uz"))
        assert _texts(telegram_state)
