"""Reklama tarqatish — admin uchun."""

from __future__ import annotations

import asyncio

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from loguru import logger

from app.core.container import Container
from app.i18n.translator import BoundTranslator


async def start_broadcast(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Reklamani tarqatishni boshlaydi.

    Tarqatish fon vazifasi sifatida bajariladi: minglab foydalanuvchiga
    yuborish tezlik chegarasi tufayli daqiqalar olishi mumkin va admin
    handler'i shuncha vaqt kutib turmasligi kerak.
    """
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    text = (command.args or "").strip()
    if not text:
        await message.answer(t("admin.broadcast_usage"), parse_mode="HTML")
        return

    if not await container.settings.get_bool("ads.enabled"):
        await message.answer(t("admin.broadcast_disabled"))
        return

    audience = await container.broadcast.audience()
    await message.answer(t("admin.broadcast_started", count=len(audience)))

    if message.bot is None:  # pragma: no cover — aiogram har doim biriktiradi
        return

    asyncio.create_task(  # noqa: RUF006 — natija xabar orqali yetkaziladi
        _run(message.bot, container, chat_id=message.chat.id, text=text, t=t)
    )


async def _run(
    bot: Bot, container: Container, *, chat_id: int, text: str, t: BoundTranslator
) -> None:
    """Tarqatishni bajaradi va natijani adminga yuboradi."""
    try:
        result = await container.broadcast.send(bot, text=text)
    except Exception:
        logger.exception("Tarqatishda kutilmagan xatolik")
        await bot.send_message(chat_id=chat_id, text=t("error.unknown"))
        return

    await bot.send_message(
        chat_id=chat_id,
        text=t(
            "admin.broadcast_done",
            sent=result.sent,
            total=result.total,
            blocked=result.blocked,
            limited=result.skipped_limit,
            failed=result.failed,
        ),
        parse_mode="HTML",
    )


async def show_audience(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Tarqatish auditoriyasi hajmini ko'rsatadi."""
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    audience = await container.broadcast.audience()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("admin.broadcast_started", count=len(audience)) + "\n\n" + t("admin.broadcast_usage"),
            parse_mode="HTML",
        )
    await callback.answer()


def build_router() -> Router:
    """Reklama handler'larini yangi routerga ulaydi."""
    router = Router(name="broadcast")
    router.message.register(start_broadcast, Command("reklama"))
    router.callback_query.register(show_audience, F.data == "adm:broadcast")
    return router
