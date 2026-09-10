"""Haqiqiy aiogram `Update` obyektlarini quruvchi yordamchilar.

Bular soxta obyekt emas: haqiqiy pydantic modellari, dispatcher ularni
xuddi Telegram yuborganidek qayta ishlaydi.
"""

from __future__ import annotations

import itertools
from datetime import UTC, datetime

from aiogram.enums import ChatMemberStatus, MessageEntityType
from aiogram.types import (
    CallbackQuery,
    Chat,
    ChatJoinRequest,
    ChatMemberBanned,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUnion,
    ChatMemberUpdated,
    InlineQuery,
    Message,
    MessageEntity,
    PreCheckoutQuery,
    SuccessfulPayment,
    Update,
    Video,
)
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


def make_message(
    text: str,
    *,
    tg_id: int,
    language_code: str | None = None,
    chat_id: int | None = None,
    chat_type: str = "private",
) -> Update:
    """Matnli xabar yangilanishi.

    `chat_type="supergroup"` guruhdagi xabarni beradi: 2026-09-10 dan
    boshlab bot guruhda ham havolaga javob beradi (ADR-022), ya'ni bu
    yo'l ham sinaladi.
    """
    user = make_user(tg_id, language_code=language_code)
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=chat_id if chat_id is not None else tg_id, type=chat_type),
        from_user=user,
        text=text,
    )
    return Update(update_id=next(_ids), message=message)


def make_group_message(
    text: str,
    *,
    chat_id: int,
    tg_id: int,
    chat_type: str = "supergroup",
    title: str = "Test guruhi",
) -> Update:
    """Guruh yoki supergroupdagi matnli xabar.

    `chat_id` va `tg_id` alohida: guruhda yuklash limiti foydalanuvchiga
    bog'langan, shuning uchun ikkalasi ham kerak.
    """
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=chat_id, type=chat_type, title=title),
        from_user=make_user(tg_id),
        text=text,
    )
    return Update(update_id=next(_ids), message=message)


def make_broadcast_command(
    payload: str,
    *,
    tg_id: int,
    custom_emoji: tuple[int, str] | None = None,
) -> Update:
    """`/reklama` xabari; `custom_emoji` = (UTF-16 offset, id) to'liq matnda."""
    text = f"/reklama {payload}"
    entities: list[MessageEntity] = [
        MessageEntity(type=MessageEntityType.BOT_COMMAND, offset=0, length=8),
    ]
    if custom_emoji is not None:
        offset, emoji_id = custom_emoji
        entities.append(
            MessageEntity(
                type=MessageEntityType.CUSTOM_EMOJI,
                offset=offset,
                length=2,
                custom_emoji_id=emoji_id,
            )
        )
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=make_user(tg_id),
        text=text,
        entities=entities,
    )
    return Update(update_id=next(_ids), message=message)


def make_forwarded_media(caption: str, *, tg_id: int) -> Update:
    """Boshqa chatdan forward qilingan video — havola caption'da.

    Bu eng ko'p uchraydigan shakl: foydalanuvchi postni ko'radi, uni botga
    forward qiladi. Xabarda `text` yo'q, faqat `caption` bo'ladi.
    """
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=make_user(tg_id),
        caption=caption,
        video=Video(
            file_id="FORWARDED",
            file_unique_id="fw",
            width=720,
            height=1280,
            duration=15,
        ),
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


def make_successful_payment(
    *,
    tg_id: int,
    payload: str,
    amount: int = 150,
    currency: str = "XTR",
    charge_id: str = "test-charge",
    is_recurring: bool | None = None,
    is_first_recurring: bool | None = None,
) -> Update:
    """Telegram Stars to'lovi muvaffaqiyatli tugagandagi yangilanish.

    Haqiqiy pul kerak emas: Telegram to'lov tugagach aynan shunday xabar
    yuboradi, va bot uni qayta ishlab PRO beradi. Bu yo'l shu paytgacha
    umuman sinalmagan edi.
    """
    user = make_user(tg_id)
    message = Message(
        message_id=next(_ids),
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=user,
        successful_payment=SuccessfulPayment(
            currency=currency,
            total_amount=amount,
            invoice_payload=payload,
            telegram_payment_charge_id=charge_id,
            provider_payment_charge_id="",
            is_recurring=is_recurring,
            is_first_recurring=is_first_recurring,
        ),
    )
    return Update(update_id=next(_ids), message=message)


def make_pre_checkout(
    *, tg_id: int, payload: str, amount: int = 150, currency: str = "XTR"
) -> Update:
    """To'lovdan oldingi so'rov (Telegram 10 soniya ichida javob kutadi)."""
    return Update(
        update_id=next(_ids),
        pre_checkout_query=PreCheckoutQuery(
            id=str(next(_ids)),
            from_user=make_user(tg_id),
            currency=currency,
            total_amount=amount,
            invoice_payload=payload,
        ),
    )


def make_join_request(*, chat_id: int, tg_id: int = 1_000_001) -> Update:
    """`chat_join_request` — homiy kanaliga kirish so'rovi."""
    return Update(
        update_id=next(_ids),
        chat_join_request=ChatJoinRequest(
            chat=Chat(id=chat_id, type="channel", title="Homiy kanali"),
            from_user=make_user(tg_id),
            user_chat_id=tg_id,
            date=datetime.now(UTC),
        ),
    )


def make_inline_query(query: str, *, tg_id: int = 1_000_001) -> Update:
    """`inline_query` — istalgan chatda `@bot <matn>`."""
    return Update(
        update_id=next(_ids),
        inline_query=InlineQuery(
            id=str(next(_ids)),
            from_user=make_user(tg_id),
            query=query,
            offset="",
        ),
    )


def make_my_chat_member(
    *, chat_id: int, status: str, bot_id: int = 8_310_700_533, private: bool = False
) -> Update:
    """`my_chat_member` — botning o'z holati o'zgardi.

    `private=True` bo'lsa shaxsiy chat, ya'ni foydalanuvchi botni bloklagan
    yoki qayta ochgan.
    """
    bot_user = TgUser(id=bot_id, is_bot=True, first_name="TezSaver")
    chat = (
        Chat(id=chat_id, type="private", first_name="Foydalanuvchi")
        if private
        else Chat(id=chat_id, type="channel", title="Homiy kanali")
    )
    return Update(
        update_id=next(_ids),
        my_chat_member=ChatMemberUpdated(
            chat=chat,
            from_user=make_user(chat_id if private else 1),
            date=datetime.now(UTC),
            # Handler faqat yangi holatni o'qiydi — eskisi shakl uchun.
            old_chat_member=ChatMemberMember(status=ChatMemberStatus.MEMBER, user=bot_user),
            new_chat_member=_member_for(status, bot_user),
        ),
    )


def make_chat_member(*, chat_id: int, tg_id: int, status: str = "left") -> Update:
    """`chat_member` — kanaldagi **foydalanuvchi** holati o'zgardi.

    `my_chat_member` dan farqi shu: u botning o'zi haqida, bu esa boshqa
    odam haqida. Homiy hisobotidagi "chiqib ketganlar" shu yo'ldan yoziladi.
    """
    member = make_user(tg_id)
    return Update(
        update_id=next(_ids),
        chat_member=ChatMemberUpdated(
            chat=Chat(id=chat_id, type="channel", title="Homiy kanali"),
            from_user=member,
            date=datetime.now(UTC),
            old_chat_member=ChatMemberMember(status=ChatMemberStatus.MEMBER, user=member),
            new_chat_member=_member_for(status, member),
        ),
    )


def _member_for(status: str, user: TgUser) -> ChatMemberUnion:
    """Holat nomidan tegishli a'zolik obyektini quradi."""
    if status == "member":
        return ChatMemberMember(status=ChatMemberStatus.MEMBER, user=user)
    if status == "kicked":
        return ChatMemberBanned(
            status=ChatMemberStatus.KICKED, user=user, until_date=datetime.now(UTC)
        )
    return ChatMemberLeft(status=ChatMemberStatus.LEFT, user=user)
