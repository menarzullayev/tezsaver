"""Haqiqiy aiogram `Update` obyektlarini quruvchi yordamchilar.

Bular soxta obyekt emas: haqiqiy pydantic modellari, dispatcher ularni
xuddi Telegram yuborganidek qayta ishlaydi.
"""

from __future__ import annotations

import itertools
from datetime import UTC, datetime

from aiogram.types import CallbackQuery, Chat, Message, Update
from aiogram.types import User as TgUser

_ids = itertools.count(1)


def make_user(tg_id: int, *, language_code: str | None = None) -> TgUser:
    """Telegram foydalanuvchisi."""
    return TgUser(
        id=tg_id,
        is_bot=False,
        first_name="Test",
        last_name="Foydalanuvchi",
        username=f"user{tg_id}",
        language_code=language_code,
    )


def make_message(text: str, *, tg_id: int, language_code: str | None = None) -> Update:
    """Matnli xabar yangilanishi."""
    user = make_user(tg_id, language_code=language_code)
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=user,
        text=text,
    )
    return Update(update_id=next(_ids), message=message)


def make_callback(
    data: str, *, tg_id: int, message_id: int = 1, language_code: str | None = None
) -> Update:
    """Tugma bosilishi yangilanishi."""
    user = make_user(tg_id, language_code=language_code)
    message = Message(
        message_id=message_id,
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=user,
        text="…",
    )
    callback = CallbackQuery(
        id=str(next(_ids)),
        from_user=user,
        chat_instance=str(tg_id),
        message=message,
        data=data,
    )
    return Update(update_id=next(_ids), callback_query=callback)
