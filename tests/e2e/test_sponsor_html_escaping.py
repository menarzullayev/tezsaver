"""Homiy nomi va aloqasi HTML ro'yxatga tushganda ekranlanadi (`/homiylar`).

Nomda `<` bo'lsa Telegram xabarni rad etadi; ekranlanmagan nom esa teglarni buzadi.
Testlar haqiqiy buyruq yo'li bilan ishlaydi (admin).
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher

from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

SPONSOR_NAME = "<3 Co & Ko"
CONTACT = "@egasi"


def _texts(state: TelegramState) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(BOOTSTRAP_ADMIN_ID)
    ]


class TestSponsorListEscaping:
    async def test_sponsor_name_with_markup_is_escaped_in_the_list(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot,
            make_message(f"/homiy_qoshish {SPONSOR_NAME} | {CONTACT}", tg_id=BOOTSTRAP_ADMIN_ID),
        )
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message("/homiylar", tg_id=BOOTSTRAP_ADMIN_ID))

        texts = _texts(telegram_state)
        assert any("&lt;3 Co &amp; Ko" in text for text in texts), texts
        assert not any("<3 Co" in text for text in texts), texts
