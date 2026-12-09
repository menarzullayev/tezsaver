"""Homiy buyruqlarining validatsiya va ruxsat shoxlari.

Daromad yo'li — shuning uchun noto'g'ri kiritma va ruxsatsizlik aniq
boshqarilishi kerak.
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 990_011
CHANNEL = -1008000000001


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


class TestListSponsors:
    async def test_empty_list_prompts_to_add(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/homiylar", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("/homiy_qoshish" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_list_shows_sponsor_and_channel(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        sponsor = await container.sponsors.add_sponsor(name="Alfa", contact="@a")
        await container.sponsors.add_channel(
            sponsor_id=sponsor.id,
            chat_id=CHANNEL,
            title="Alfa kanal",
            invite_link="https://t.me/alfa",
        )
        await dispatcher.feed_update(bot, make_message("/homiylar", tg_id=BOOTSTRAP_ADMIN_ID))
        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("Alfa" in t for t in texts)
        assert any("Alfa kanal" in t for t in texts)

    async def test_non_admin_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/homiylar", tg_id=USER))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))


class TestAddChannelValidation:
    async def test_missing_args_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/kanal_qoshish", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("kanal_qoshish" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_numeric_ids_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot,
            make_message(
                "/kanal_qoshish abc | xyz | Kanal | https://t.me/x", tg_id=BOOTSTRAP_ADMIN_ID
            ),
        )
        assert any("kanal_qoshish" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_admin_denied(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot,
            make_message(f"/kanal_qoshish 1 | {CHANNEL} | K | https://t.me/x", tg_id=USER),
        )
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))
        assert await container.sponsors.list_sponsors() == []


class TestRentSlotValidation:
    async def test_missing_args_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/slot_ijara", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("slot_ijara" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_numeric_args_show_usage(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_message("/slot_ijara a | b | c | d", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any("slot_ijara" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_admin_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_message("/slot_ijara 1 | 1 | 30 | 500000", tg_id=USER)
        )
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))


class TestAddSponsorValidation:
    async def test_sponsor_without_contact(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kontakt ixtiyoriy — faqat nom bilan ham qo'shilishi kerak."""
        await dispatcher.feed_update(
            bot, make_message("/homiy_qoshish YolgizNom", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        sponsors = await container.sponsors.list_sponsors()
        assert len(sponsors) == 1
        assert sponsors[0].name == "YolgizNom"

    async def test_non_admin_denied(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/homiy_qoshish X", tg_id=USER))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))
        assert await container.sponsors.list_sponsors() == []


class TestUsageIsAlwaysAnswered:
    """Argumentsiz chaqirilgan buyruq javobsiz qolmasligi kerak.

    To'rttasi jonli muhitda JIMGINA javobsiz qolardi: foydalanish matnida
    `<homiy_id>` kabi o'rin egallovchilar bor va ular `<code>` ichida HTML
    bo'lib ketardi — Telegram butun xabarni rad etardi. Testlar o'tardi,
    chunki soxta server matnni tekshirmasdi.
    """

    @pytest.mark.parametrize(
        "command",
        ["/homiy_qoshish", "/kanal_qoshish", "/slot_ijara", "/slot_hisobot", "/kanal_rejimi"],
    )
    async def test_bare_command_explains_itself(
        self,
        command: str,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message(command, tg_id=BOOTSTRAP_ADMIN_ID))

        answers = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert answers, f"{command}: javob yo'q"
        assert command in answers[-1], f"{command}: foydalanish matni emas — {answers[-1]!r}"
