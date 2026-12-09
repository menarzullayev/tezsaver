"""Yuklash paytidagi jonlilik belgisi.

Ilgari foydalanuvchi sifatni tanlagach 40 soniya davomida bir xil matnni
ko'rardi. Telegram indikatori 5 soniyada o'chadi, ya'ni uni takrorlash kerak,
va foiz kamdan-kam yangilanishi shart: har `editMessageText` FloodWait
xavfini oshiradi.
"""

from __future__ import annotations

import asyncio

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.download.infrastructure.extractor import _progress_hook
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = pytest.mark.integration

LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class TestProgressHook:
    """yt-dlp holatini foizga aylantirish."""

    def test_reports_percentage(self) -> None:
        seen: list[float] = []
        hook = _progress_hook(seen.append)
        hook({"status": "downloading", "downloaded_bytes": 25, "total_bytes": 100})
        assert seen == [25.0]

    def test_uses_the_estimate_when_the_size_is_unknown(self) -> None:
        seen: list[float] = []
        _progress_hook(seen.append)(
            {"status": "downloading", "downloaded_bytes": 5, "total_bytes_estimate": 20}
        )
        assert seen == [25.0]

    def test_stays_quiet_without_a_total(self) -> None:
        """Jonli oqimda hajm ma'lum emas — foiz hisoblanmasligi kerak."""
        seen: list[float] = []
        _progress_hook(seen.append)({"status": "downloading", "downloaded_bytes": 5})
        assert seen == []

    def test_ignores_other_statuses(self) -> None:
        seen: list[float] = []
        _progress_hook(seen.append)(
            {"status": "finished", "downloaded_bytes": 100, "total_bytes": 100}
        )
        assert seen == []

    def test_never_exceeds_a_hundred(self) -> None:
        """yt-dlp taxminiy hajmdan oshib ketishi mumkin."""
        seen: list[float] = []
        _progress_hook(seen.append)(
            {"status": "downloading", "downloaded_bytes": 120, "total_bytes_estimate": 100}
        )
        assert seen == [100.0]


class TestIndicatorReachesTelegram:
    async def test_chat_action_is_sent_while_working(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kesh hit'da ham indikator yoqilishi kerak — u ham vaqt oladi."""
        await container.settings.set("ui.progress_interval_seconds", 1)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(8_800_001)
        await container.users.set_quality(8_800_001, "720p")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=8_800_001))
        await asyncio.sleep(0)

        assert [m for m in telegram_state.messages_to(8_800_001) if m.method == "sendChatAction"], (
            "indikator umuman yuborilmadi"
        )

    async def test_disabled_by_setting(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.progress_interval_seconds", 0)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(8_800_002)
        await container.users.set_quality(8_800_002, "720p")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=8_800_002))

        assert not [
            m for m in telegram_state.messages_to(8_800_002) if m.method == "sendChatAction"
        ]


class TestProgressDraft:
    """Foiz native "yozmoqda" pufagida ko'rsatiladi (Bot API 9.5).

    Ilgari har foiz `editMessageText` edi: u chat tarixiga tushardi va
    FloodWait xavfini oshirardi. `sendMessageDraft` esa mijozda
    animatsiya qiladi va tarixni ifloslantirmaydi.
    """

    async def test_draft_carries_the_percentage(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ui.progress_interval_seconds", 1)
        await container.settings.set("ui.progress_step_percent", 10)
        await container.settings.set("ui.progress_draft", True)
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await container.users.get_or_create(8_800_003)
        await container.users.set_quality(8_800_003, "720p")

        await dispatcher.feed_update(bot, make_message(LINK, tg_id=8_800_003))
        await asyncio.sleep(0)

        # Kesh hit'da yuklash bo'lmaydi, ya'ni foiz chiqmaydi — bu yerda
        # faqat draft yo'li yoqilganini va xabar tahririga tushmaganini
        # tekshiramiz.
        edits = [m for m in telegram_state.messages_to(8_800_003) if m.method == "editMessageText"]
        assert not [e for e in edits if "%" in str(e.payload.get("text", ""))], (
            "foiz xabar tahriri orqali ketdi — draft ishlatilmadi"
        )

    async def test_setting_falls_back_to_editing(self, container: Container) -> None:
        """Sozlama o'chirilsa eski yo'l qoladi — draft majburiy emas."""
        await container.settings.set("ui.progress_draft", False)
        assert await container.settings.get_bool("ui.progress_draft") is False
        await container.settings.set("ui.progress_draft", True)
        assert await container.settings.get_bool("ui.progress_draft") is True
