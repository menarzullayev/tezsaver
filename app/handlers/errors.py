"""Kutilmagan xatolar uchun yagona to'siq.

Handler ichidagi xatoni aiogram o'zi ushlaydi, standart `logging` ga yozadi
va yangilanishni tashlab yuboradi. Ya'ni bot tirik qoladi, lekin odam javob
KUTIB qoladi: xabar ham, xato ham yo'q. 2026-09-09 da shu aniqlandi.

Bu router shu bo'shliqni yopadi: xato loglanadi va foydalanuvchiga
`error.unknown` yuboriladi. `TezSaverError` bu yerga yetib kelmaydi —
uni tegishli handler o'zi ushlab, aniq matn ko'rsatadi.
"""

from __future__ import annotations

from contextlib import suppress

from aiogram import Router
from aiogram.types import ErrorEvent
from loguru import logger

from app.core.container import Container


async def _notify(event: ErrorEvent, container: Container) -> None:
    """Foydalanuvchiga umumiy xato matnini yuboradi.

    Faqat javob berish mumkin bo'lgan yangilanishlarda: kanal a'zoligi
    o'zgarishiga yoki to'lov hodisasiga javob yozib bo'lmaydi.
    """
    update = event.update
    message = update.message or (update.callback_query.message if update.callback_query else None)
    if message is None:
        return

    from_user = update.message.from_user if update.message else None
    if from_user is None and update.callback_query is not None:
        from_user = update.callback_query.from_user

    # Avval bazadagi tanlov, keyin Telegram ilovasining tili. Bazasiz
    # qurish xavfsizroq ko'rinardi (xato bazaning o'zidan chiqqan
    # bo'lishi mumkin), lekin 2026-09-10 dagi jonli sinovda botda
    # o'zbekchani tanlagan odam INGLIZCHA xato oldi — telefoni inglizcha
    # edi. Shuning uchun baza sinaladi va yiqilsa ilova tiliga qaytiladi.
    saved: str | None = None
    if from_user is not None:
        with suppress(Exception):
            record = await container.users.by_tg_id(from_user.id)
            saved = record.language if record else None

    t = await container.translator.for_user(
        user_language=saved,
        client_language=from_user.language_code if from_user else None,
    )
    text = t("error.unknown")

    if update.callback_query is not None:
        await update.callback_query.answer(text, show_alert=True)
    else:
        await message.answer(text)


def build_router(container: Container) -> Router:
    """Xato handlerini yangi routerga ulaydi."""
    router = Router(name="errors")

    async def handle_error(event: ErrorEvent) -> bool:
        logger.opt(exception=event.exception).error(
            "Yangilanish qayta ishlanmadi (update_id={})", event.update.update_id
        )
        try:
            await _notify(event, container)
        except Exception as exc:
            logger.warning("Xato haqida xabar yuborilmadi: {}", exc)
        # `True` — xato hal qilindi, aiogram uni qayta ko'tarmaydi.
        return True

    router.errors.register(handle_error)
    return router
