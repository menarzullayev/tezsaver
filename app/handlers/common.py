"""Asosiy buyruqlar: /start, /help va til tanlash."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message
from loguru import logger

from app.config.registry import PLATFORM_LABELS
from app.core.container import Container
from app.i18n.catalog import CATALOG
from app.i18n.translator import BoundTranslator
from app.keyboards.common import language_keyboard, start_keyboard
from app.models.user import User


async def handle_start(
    message: Message, container: Container, user: User, t: BoundTranslator
) -> None:
    """Botni ishga tushirish. Til tanlanmagan bo'lsa avval shuni so'raydi."""
    if user.language is None:
        languages = await container.translator.available()
        if len(languages) > 1:
            names = {code: CATALOG[code]["lang.name"] for code in languages}
            await message.answer(
                t("start.choose_language"), reply_markup=language_keyboard(languages, names)
            )
            return

    platforms = await _platform_labels(container)
    demo = bool((await container.settings.get_str("ui.demo_url")).strip())
    await message.answer(
        t("start.greeting", name=user.full_name or "", platforms=platforms),
        parse_mode="HTML",
        reply_markup=start_keyboard(t, demo=demo),
    )


async def handle_help(message: Message, t: BoundTranslator) -> None:
    """Yordam matni."""
    await message.answer(t("help.text"), parse_mode="HTML")


async def handle_language_choice(callback: CallbackQuery, container: Container, user: User) -> None:
    """Til tanlanganda uni saqlaydi va salomlashadi."""
    code = (callback.data or "").split(":", 1)[1]
    available = await container.translator.available()
    if code not in available:
        await callback.answer()
        return

    await container.users.set_language(user.tg_id, code)
    t = await container.translator.for_user(user_language=code)

    platforms = await _platform_labels(container)
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("start.greeting", name=user.full_name or "", platforms=platforms),
            parse_mode="HTML",
        )
    await callback.answer(t("settings.saved"))


async def track_block(update: ChatMemberUpdated, container: Container) -> None:
    """Foydalanuvchi botni bloklaganini yoki qayta ochganini yozadi.

    Faqat shaxsiy chat: kanal va guruhdagi holat o'zgarishi homiy oqimiga
    tegishli va boshqa joyda ishlanadi.
    """
    if update.chat.type != "private":
        return
    blocked = update.new_chat_member.status == "kicked"
    if await container.users.set_blocked(update.chat.id, blocked=blocked):
        logger.info("Bot {}: {}", "bloklandi" if blocked else "qayta ochildi", update.chat.id)


def build_router() -> Router:
    """`common` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="common")
    router.my_chat_member.register(track_block, F.chat.type == "private")
    router.message.register(handle_start, CommandStart())
    router.message.register(handle_help, Command("help"))
    router.callback_query.register(handle_language_choice, F.data.startswith("lang:"))
    return router


async def _platform_labels(container: Container) -> str:
    """Yoqilgan platformalarning o'qiladigan nomlari."""
    enabled = await container.settings.get_list("platforms.enabled")
    return ", ".join(PLATFORM_LABELS.get(str(code), str(code)) for code in enabled)
