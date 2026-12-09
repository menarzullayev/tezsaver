"""Har bir yangilanish uchun kontekst tayyorlaydigan middleware.

Handler'ga quyidagilar uzatiladi:

* `container` — barcha xizmatlar
* `user` — bazadagi foydalanuvchi yozuvi
* `is_pro`, `is_admin` — hisoblangan holat
* `t` — foydalanuvchi tiliga bog'langan tarjimon
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from aiogram.types import User as TgUser

from app.infrastructure.container import Container


class ContextMiddleware(BaseMiddleware):
    """Foydalanuvchi, tarjimon va xizmatlarni handler'ga uzatadi."""

    def __init__(self, container: Container) -> None:
        self._container = container

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        container = self._container
        data["container"] = container

        tg_user: TgUser | None = data.get("event_from_user")
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)

        user = await container.users.get_or_create(
            tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name,
            client_language=tg_user.language_code,
        )
        data["user"] = user
        data["is_pro"] = await container.users.is_pro(user.id)
        data["is_admin"] = await container.users.is_admin(
            tg_user.id, bootstrap_admins=container.bootstrap.BOOTSTRAP_ADMIN_IDS
        )
        data["t"] = await container.translator.for_user(
            user_language=user.language,
            client_language=tg_user.language_code,
        )
        return await handler(event, data)


class MaintenanceMiddleware(BaseMiddleware):
    """Texnik ishlar rejimida oddiy foydalanuvchilarni to'xtatadi.

    Adminlar o'tkaziladi — aks holda rejimni o'chirish ham imkonsiz bo'lardi.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        container: Container | None = data.get("container")
        if container is None or data.get("is_admin"):
            return await handler(event, data)

        if not await container.settings.get_bool("service.maintenance_mode"):
            return await handler(event, data)

        translator = data.get("t")
        text = translator("error.maintenance") if translator else "maintenance"

        if isinstance(event, Message):
            await event.answer(text)
        elif isinstance(event, CallbackQuery):
            await event.answer(text, show_alert=True)
        return None
