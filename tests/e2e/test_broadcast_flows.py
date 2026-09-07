"""Reklama tarqatish oqimi admin nuqtai nazaridan."""

from __future__ import annotations

import asyncio

import pytest
from aiogram import Bot, Dispatcher

from app.core.container import Container
from tests.conftest import BOOTSTRAP_ADMIN_ID, wait_for
from tests.support.factories import grant_pro
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_broadcast_command, make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER_A = 950_005
USER_B = 950_006


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


async def _register(dispatcher: Dispatcher, bot: Bot, *tg_ids: int) -> None:
    """Foydalanuvchilarni bazaga kiritadi."""
    for tg_id in tg_ids:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))


class TestBroadcastCommand:
    async def test_menu_shown_without_text(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/reklama", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any(
            "Reklama markazi" in t or "Broadcast hub" in t or "Yangi tarqatish" in t
            for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        )

    async def test_non_admin_is_denied(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/reklama Salom", tg_id=USER_A))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER_A))

    async def test_disabled_ads_block_the_command(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ads.enabled", False)
        await dispatcher.feed_update(bot, make_message("/reklama Salom", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("o'chirilgan" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_message_reaches_registered_users(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message("/reklama Yangi funksiya!", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        async def both_received() -> bool:
            return all(
                any("Yangi funksiya!" in t for t in _texts(telegram_state, tg_id))
                for tg_id in (USER_A, USER_B)
            )

        assert await wait_for(both_received, limit=10.0), "reklama yetib bormadi"

    async def test_custom_emoji_survives_broadcast(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Premium picker emojisi entity sifatida tarqalishi kerak."""
        eyes_id = "5424885441100782420"
        await _register(dispatcher, bot, USER_A)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot,
            make_broadcast_command(
                "Xabar matni 👀",
                tg_id=BOOTSTRAP_ADMIN_ID,
                custom_emoji=(21, eyes_id),
            ),
        )

        async def delivered() -> bool:
            for message in telegram_state.messages_to(USER_A):
                if message.method != "sendMessage":
                    continue
                body = str(message.payload.get("text") or "")
                if "Xabar matni" in body and eyes_id in body:
                    return True
            return False

        assert await wait_for(delivered, limit=10.0), "custom emoji yo'qolgan"

    async def test_admin_gets_a_summary(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/reklama Xabar", tg_id=BOOTSTRAP_ADMIN_ID))

        async def summary_arrived() -> bool:
            return any(
                "yakunlandi" in t.lower() for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
            )

        assert await wait_for(summary_arrived, limit=10.0), "hisobot kelmadi"

    async def test_pro_user_is_not_reached(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """PRO — reklamasiz, bu ular to'layotgan narsaning bir qismi."""
        await _register(dispatcher, bot, USER_A, USER_B)
        pro_user = await container.users.by_tg_id(USER_A)
        assert pro_user is not None
        await grant_pro(container.session_factory, user_id=pro_user.id)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message("/reklama Chegirma", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        async def free_user_received() -> bool:
            return any("Chegirma" in t for t in _texts(telegram_state, USER_B))

        assert await wait_for(free_user_received, limit=10.0)
        await asyncio.sleep(0.2)
        assert not any("Chegirma" in t for t in _texts(telegram_state, USER_A))

    async def test_blocked_user_is_recorded(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.block_bot(USER_A)

        await dispatcher.feed_update(bot, make_message("/reklama Xabar", tg_id=BOOTSTRAP_ADMIN_ID))

        async def user_marked() -> bool:
            user = await container.users.by_tg_id(USER_A)
            return user is not None and user.is_blocked

        assert await wait_for(user_marked, limit=10.0), "bloklagan foydalanuvchi belgilanmadi"


class TestAudienceButton:
    async def test_panel_shows_audience_size(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("adm:broadcast", tg_id=BOOTSTRAP_ADMIN_ID))

        expected = len(await container.broadcast.audience())
        assert expected >= 2

        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any(str(expected) in t for t in texts)
        assert any("Reklama markazi" in t or "Broadcast" in t for t in texts)

    async def test_non_admin_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("adm:broadcast", tg_id=USER_A))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("Ruxsat yo'q" in str(m.payload.get("text", "")) for m in answers)
