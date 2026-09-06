"""Chiquvchi xabarlarda emojini animatsiyali ikonkaga almashtiradi.

Nega handler'da emas, shu yerda: tugma matnida entity bo'lmaydi, ya'ni
`<tg-emoji>` u yerga tushsa foydalanuvchi tegning o'zini o'qiydi. Bu
middleware faqat `text` va `caption` maydonlarini ko'radi va
`reply_markup` ga umuman tegmaydi — ya'ni xato qilish imkoni yo'q.

Shart: `parse_mode="HTML"`. Boshqa rejimda teg matn bo'lib chiqardi.
"""

from __future__ import annotations

from typing import Any

from aiogram import Bot
from aiogram.client.session.middlewares.base import (
    BaseRequestMiddleware,
    NextRequestMiddlewareType,
)
from aiogram.methods import Response, TelegramMethod
from aiogram.methods.base import TelegramType
from loguru import logger

from app.i18n.custom_emoji import decorate
from app.services.settings_service import SettingsService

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
        try:
            if await self._settings.get_bool("ui.rich_emoji"):
                _decorate_method(method)
        except Exception as exc:  # pragma: no cover — bezak xabarni to'xtatmasin
            logger.warning("Rich emoji qo'llanmadi: {}", exc)
        return await make_request(bot, method)


def _decorate_method(method: Any) -> None:
    """Metodning matn maydonlarini joyida o'zgartiradi."""
    _decorate_object(method)
    media = getattr(method, "media", None)
    if media is not None and not isinstance(media, list | str):
        _decorate_object(media)


def _decorate_object(obj: Any) -> None:
    if getattr(obj, "parse_mode", None) != "HTML":
        return
    for field in ("text", "caption"):
        value = getattr(obj, field, None)
        if isinstance(value, str) and value:
            object.__setattr__(obj, field, decorate(value))
