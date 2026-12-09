"""Tarix sahifalari.

Sahifalashsiz `ui.history_page_size` dan keyingi yozuvlarga yetib bo'lmasdi:
ular bazada turardi, lekin foydalanuvchi ularni **hech qachon** ko'rmasdi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.download.infrastructure.model import Download, DownloadStatus
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 9_900_001


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [str(m.payload.get("text") or "") for m in state.messages_to(chat_id)]


def _callbacks(state: TelegramState, chat_id: int) -> list[str]:
    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        found = [b.get("callback_data", "") for row in data.get("inline_keyboard", []) for b in row]
        if found:
            return found
    return []


async def _downloads(container: Container, tg_id: int, count: int) -> None:
    """Tarixda ko'rinadigan tugallangan yuklashlar yaratadi."""
    user = await container.users.get_or_create(tg_id)
    async with container.session_factory() as session:
        for index in range(count):
            session.add(
                Download(
                    user_id=user.id,
                    platform="youtube",
                    media_id=f"vid{index:03d}",
                    source_url=f"https://youtu.be/vid{index:03d}",
                    quality="720p",
                    status=DownloadStatus.DONE,
                )
            )
        await session.commit()


class TestPaging:
    async def test_first_page_offers_next(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.history_page_size", 3)
        await _downloads(container, USER, 7)

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))

        callbacks = _callbacks(telegram_state, USER)
        assert "hist:1" in callbacks, f"keyingi sahifa tugmasi yo'q: {callbacks}"
        assert "hist:0" not in callbacks, "birinchi sahifada orqaga tugmasi bo'lmasligi kerak"
        assert "3 / …" in " ".join(_texts(telegram_state, USER))

    async def test_second_page_reaches_older_items(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.history_page_size", 3)
        await _downloads(container, USER + 1, 7)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER + 1))

        await dispatcher.feed_update(bot, make_callback("hist:1", tg_id=USER + 1))

        page = " ".join(_texts(telegram_state, USER + 1))
        assert "6 / …" in page, f"ikkinchi sahifa ko'rsatilmadi: {page[-200:]}"
        assert "hist:0" in _callbacks(telegram_state, USER + 1), "orqaga tugmasi yo'q"

    async def test_last_page_has_no_next(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.history_page_size", 3)
        await _downloads(container, USER + 2, 7)
        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER + 2))
        await dispatcher.feed_update(bot, make_callback("hist:2", tg_id=USER + 2))

        callbacks = _callbacks(telegram_state, USER + 2)
        assert "hist:3" not in callbacks, "oxirgi sahifada keyingi tugmasi qoldi"

    async def test_short_history_shows_no_paging(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Bitta sahifaga sig'sa sahifalash shovqin bo'ladi."""
        await container.settings.set("ui.history_page_size", 10)
        await _downloads(container, USER + 3, 2)

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER + 3))

        callbacks = _callbacks(telegram_state, USER + 3)
        assert not [c for c in callbacks if c.startswith("hist:")]
        assert "/" not in " ".join(_texts(telegram_state, USER + 3)).split("\n")[-1]


class TestRepeatsCollapse:
    """Bir xil media bir marta ko'rinadi.

    Kesh urilishi ham yangi `downloads` yozuvi yaratadi: bitta videoni ikki
    marta so'ragan odam uni tarixda ikki marta ko'rardi va ro'yxat foydali
    bo'lish o'rniga takrorga to'lardi.
    """

    async def test_the_same_media_appears_once(self, container: Container) -> None:
        user = await container.users.get_or_create(9_900_777)
        async with container.session_factory() as session:
            for _ in range(3):
                session.add(
                    Download(
                        user_id=user.id,
                        platform="youtube",
                        media_id="same",
                        source_url="https://youtu.be/same",
                        quality="720p",
                        status=DownloadStatus.DONE,
                    )
                )
            await session.commit()

        rows = (await container.downloads.history(user.id)).rows

        assert len(rows) == 1, [r.id for r in rows]
        assert (await container.downloads.history(user.id)).has_more is False

    async def test_a_different_quality_is_its_own_entry(self, container: Container) -> None:
        user = await container.users.get_or_create(9_900_778)
        async with container.session_factory() as session:
            for quality in ("720p", "audio"):
                session.add(
                    Download(
                        user_id=user.id,
                        platform="youtube",
                        media_id="same",
                        source_url="https://youtu.be/same",
                        quality=quality,
                        status=DownloadStatus.DONE,
                    )
                )
            await session.commit()

        assert len((await container.downloads.history(user.id)).rows) == 2
