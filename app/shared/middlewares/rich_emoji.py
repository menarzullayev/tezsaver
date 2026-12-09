"""Chiquvchi xabarlarda emojini animatsiyali ikonkaga almashtiradi.

Nega handler'da emas, shu yerda: tugma matnida entity bo'lmaydi, ya'ni
`<tg-emoji>` u yerga tushsa foydalanuvchi tegning o'zini o'qiydi. Bu
middleware faqat `text` va `caption` maydonlarini ko'radi va
`reply_markup` ga umuman tegmaydi — ya'ni xato qilish imkoni yo'q.

Shart: `parse_mode="HTML"`. Boshqa rejimda teg matn bo'lib chiqardi.
"""

from __future__ import annotations

from typing import Any

import structlog
from aiogram import Bot
from aiogram.client.session.middlewares.base import (
    BaseRequestMiddleware,
    NextRequestMiddlewareType,
)
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import Response, TelegramMethod
from aiogram.methods.base import TelegramType

from app.modules.settings.infrastructure.service import SettingsService
from app.shared.i18n.custom_emoji import decorate, split_icon

logger = structlog.get_logger(__name__)

__all__ = ["RichEmojiMiddleware"]


class RichEmojiMiddleware(BaseRequestMiddleware):
    """`text`/`caption` ichidagi emojini `<tg-emoji>` ga o'raydi."""

    def __init__(self, settings: SettingsService) -> None:
        self._settings = settings

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        original = _snapshot(method)
        try:
            if await self._settings.get_bool("ui.rich_emoji"):
                _decorate_method(method)
        except Exception as exc:  # pragma: no cover — bezak xabarni to'xtatmasin
            logger.warning("rich_emoji_not_applied", error=str(exc))
            original = None

        try:
            return await make_request(bot, method)
        except TelegramBadRequest as exc:
            # Telegram `<tg-emoji>` ichida haqiqiy emoji talab qiladi va
            # katalogga yangi belgi qo'shilsa u shartni buzishi mumkin. Bezak
            # tufayli butun xabarni yo'qotish — bezakdan voz kechishdan
            # yomonroq.
            if original is None or "ENTITY" not in exc.message.upper():
                raise
            logger.warning("rich_emoji_rejected_resending_plain", reason=exc.message)
            _restore(method, original)
            return await make_request(bot, method)


def _decorate_method(method: Any) -> None:
    """Metodning matn maydonlarini joyida o'zgartiradi."""
    for obj in _targets(method):
        _decorate_object(obj)
    for button in _buttons(method):
        text, cid = split_icon(button.text or "")
        if cid is not None:
            object.__setattr__(button, "text", text)
            object.__setattr__(button, "icon_custom_emoji_id", cid)


def _buttons(method: Any) -> list[Any]:
    """Klaviaturadagi tugmalar; klaviatura bo'lmasa bo'sh ro'yxat.

    `icon_custom_emoji_id` bo'lmagan turlar (masalan `ReplyKeyboardRemove`)
    chetlab o'tiladi.
    """
    markup = getattr(method, "reply_markup", None)
    rows = getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None)
    if not rows:
        return []
    return [b for row in rows for b in row if hasattr(b, "icon_custom_emoji_id")]


def _decorate_object(obj: Any) -> None:
    if getattr(obj, "parse_mode", None) != "HTML":
        return
    for field in ("text", "caption"):
        value = getattr(obj, field, None)
        if isinstance(value, str) and value:
            object.__setattr__(obj, field, decorate(value))


def _snapshot(method: Any) -> list[tuple[Any, str, str]] | None:
    """Bezakdan oldingi matnlarni eslab qoladi."""
    saved: list[tuple[Any, str, str]] = []
    for obj in _targets(method):
        for field in ("text", "caption"):
            value = getattr(obj, field, None)
            if isinstance(value, str) and value:
                saved.append((obj, field, value))
    # Tugmalar ham tiklanishi kerak: matnidan emoji olib tashlangan bo'ladi.
    for button in _buttons(method):
        saved.append((button, "text", button.text or ""))
        saved.append((button, "icon_custom_emoji_id", button.icon_custom_emoji_id or ""))
    return saved or None


def _restore(method: Any, saved: list[tuple[Any, str, str]]) -> None:
    for obj, field, value in saved:
        object.__setattr__(obj, field, value or None if "icon" in field else value)


def _targets(method: Any) -> list[Any]:
    """Matn saqlaydigan obyektlar: metodning o'zi va `media`."""
    out = [method]
    media = getattr(method, "media", None)
    if media is not None and not isinstance(media, list | str):
        out.append(media)
    return out
