"""Fayl chegaradan katta — pastroq sifat taklif qilinadi.

Qayta urinish befoyda (fayl baribir katta), lekin pastroq sifat ko'pincha
sig'adi. 2026-09-11 dagi 11-qaror: aniq xabar + "pastroq sifat" tugmasi,
foydalanuvchi o'zi tanlaydi.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from aiogram import Bot

from app.infrastructure.container import Container
from app.modules.download.infrastructure.pending_store import PendingStore
from app.modules.download.presentation.handlers import _fail, _lower_quality
from app.shared.core.errors import MediaTooLargeError
from app.shared.i18n.translator import BoundTranslator, Translator
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 983_100
REEL = "https://www.instagram.com/reel/Dc--loCslZ0/"


class TestLowerQuality:
    @pytest.mark.parametrize(
        ("current", "expected"),
        [("1080p", "720p"), ("720p", "480p"), ("360p", None), ("audio", None)],
    )
    async def test_one_step_down(
        self, container: Container, current: str, expected: str | None
    ) -> None:
        await container.settings.set(
            "downloader.offered_qualities", ["360p", "480p", "720p", "1080p", "audio"]
        )
        assert await _lower_quality(container, current) == expected

    async def test_unknown_quality_starts_from_the_default(self, container: Container) -> None:
        await container.settings.set("downloader.offered_qualities", ["360p", "480p", "720p"])
        await container.settings.set("downloader.default_quality", "720p")
        assert await _lower_quality(container, "") == "480p"


class TestOversizeOffer:
    async def _fail_with_oversize(
        self, bot: Bot, container: Container, telegram_state: TelegramState, quality: str
    ) -> dict[str, Any]:
        user = await container.users.get_or_create(USER)
        notice_update = make_message("⏳", tg_id=USER)
        assert notice_update.message is not None
        notice = notice_update.message.as_(bot)
        telegram_state.sent.clear()

        await _fail(
            notice,
            container,
            user,
            BoundTranslator(Translator(container.settings), "uz"),
            MediaTooLargeError("fayl juda katta", size=2_400_000_000, limit=2_097_152_000),
            url=REEL,
            quality=quality,
        )
        edits = [m for m in telegram_state.sent if m.method in ("editMessageText", "sendMessage")]
        assert edits, [m.method for m in telegram_state.sent]
        return edits[-1].payload

    async def test_a_lower_quality_button_is_offered(
        self, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        await container.settings.set(
            "downloader.offered_qualities", ["360p", "480p", "720p", "1080p"]
        )
        payload = await self._fail_with_oversize(bot, container, telegram_state, "720p")

        markup = payload.get("reply_markup")
        assert markup is not None, "tugma umuman chiqmadi"
        buttons = (json.loads(markup) if isinstance(markup, str) else markup)["inline_keyboard"]
        [[button]] = buttons
        assert "480p" in button["text"]
        assert button["callback_data"].startswith("retry:")

        pending = await PendingStore(container.redis).load(button["callback_data"].split(":", 1)[1])
        assert pending is not None
        assert pending.quality == "480p", "tugma pastroq sifatni emas, xuddi o'shani qayta so'raydi"

    async def test_the_real_size_is_in_the_text(
        self, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        payload = await self._fail_with_oversize(bot, container, telegram_state, "720p")
        assert "2288.8" in str(payload.get("text")), payload.get("text")

    async def test_lowest_quality_gets_no_button(
        self, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Pastroq sifat yo'q — ishlamaydigan tugma ko'rsatilmaydi."""
        await container.settings.set("downloader.offered_qualities", ["360p", "720p"])
        payload = await self._fail_with_oversize(bot, container, telegram_state, "360p")
        assert not payload.get("reply_markup")
