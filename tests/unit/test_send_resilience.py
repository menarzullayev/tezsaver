"""Yuborish yo'lining bardoshliligi.

Video yuklab bo'lingandan keyin yiqilish eng qimmat xato: trafik sarflangan,
vaqt ketgan, foydalanuvchi hech narsa olmagan. Shuning uchun bezak
xususiyatlari (xabar effekti kabi) hech qachon yetkazishni to'xtata olmasligi
kerak.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendVideo

from app.modules.download.presentation.handlers import _send_with_effect

pytestmark = pytest.mark.unit


def _rejects_effects(calls: list[str | None]) -> Callable[[str | None], Awaitable[str]]:
    """Effekt berilsa Telegram'dek rad etadigan, aks holda ishlaydigan yuboruvchi."""

    async def send(effect: str | None) -> str:
        calls.append(effect)
        if effect is not None:
            raise TelegramBadRequest(
                method=SendVideo(chat_id=1, video="x"),
                message="Bad Request: MESSAGE_EFFECT_INVALID",
            )
        return "yuborildi"

    return send


class TestSendWithEffect:
    async def test_uses_the_effect_when_telegram_accepts_it(self) -> None:
        calls: list[str | None] = []

        async def send(effect: str | None) -> str:
            calls.append(effect)
            return "yuborildi"

        assert await _send_with_effect(send, effect_id="123", attempts=2) == "yuborildi"
        assert calls == ["123"]

    async def test_retries_without_the_effect_when_rejected(self) -> None:
        """Noto'g'ri effekt ID'si yuklashni yo'qotish uchun sabab emas."""
        calls: list[str | None] = []

        result = await _send_with_effect(_rejects_effects(calls), effect_id="999", attempts=2)

        assert result == "yuborildi"
        assert calls == ["999", None], "effektsiz qayta urinilmadi"

    async def test_skips_the_attempt_entirely_when_disabled(self) -> None:
        """Sozlama bo'sh bo'lsa Telegram'ga effekt umuman yuborilmaydi."""
        calls: list[str | None] = []

        await _send_with_effect(_rejects_effects(calls), effect_id="", attempts=2)

        assert calls == [None]
