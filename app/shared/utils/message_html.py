"""Xabar matnini entity'lari bilan HTML ga aylantirish.

Telegram buyruq argumenti (`command.args`) faqat qattiq matn — Premium emoji
`custom_emoji_id` yo'qoladi. Admin xabaridagi entity'larni saqlash uchun
to'liq `message.text` + `message.entities` ishlatiladi.
"""

from __future__ import annotations

from aiogram.enums import MessageEntityType
from aiogram.types import Message, MessageEntity
from aiogram.utils.text_decorations import add_surrogates, html_decoration, remove_surrogates

__all__ = ["command_payload_html", "reply_html"]


def command_payload_html(message: Message) -> str:
    """`/buyruq matn` dan buyruq qismini olib, qolganini HTML qilib qaytaradi.

    Entity yo'q bo'lsa — oddiy matn (RichEmojiMiddleware keyin bezaydi).
    """
    text = message.text or ""
    if not text.strip():
        return ""

    entities = list(message.entities or [])
    command = _command_at_start(entities)
    if command is None:
        return _strip_command_prefix(text)

    start = command.offset + command.length
    start = _skip_spaces(text, start)
    end = len(add_surrogates(text)) // 2
    if start >= end:
        return ""

    body = _utf16_slice(text, start, end)
    payload_entities = _shift_entities(entities, start=start, end=end)
    if not payload_entities:
        return body.strip()
    return html_decoration.unparse(body, payload_entities)


def reply_html(message: Message) -> str:
    """Javob qilingan xabarni entity'lari bilan HTML qilib qaytaradi."""
    target = message.reply_to_message
    if target is None:
        return ""
    text = target.text or target.caption or ""
    if not text.strip():
        return ""
    entities = target.entities or target.caption_entities
    if not entities:
        return text.strip()
    return html_decoration.unparse(text, list(entities))


def _command_at_start(entities: list[MessageEntity]) -> MessageEntity | None:
    for entity in entities:
        if entity.type == MessageEntityType.BOT_COMMAND and entity.offset == 0:
            return entity
    return None


def _skip_spaces(text: str, offset_utf16: int) -> int:
    utf16_len = len(add_surrogates(text)) // 2
    while offset_utf16 < utf16_len:
        try:
            ch = _utf16_slice(text, offset_utf16, offset_utf16 + 1)
        except UnicodeDecodeError:
            break
        if ch != " ":
            break
        offset_utf16 += 1
    return offset_utf16


def _utf16_slice(text: str, start: int, end: int) -> str:
    raw = add_surrogates(text)
    if start < 0 or end < start or end * 2 > len(raw):
        return ""
    try:
        return remove_surrogates(raw[start * 2 : end * 2])
    except UnicodeDecodeError:
        return ""


def _shift_entities(entities: list[MessageEntity], *, start: int, end: int) -> list[MessageEntity]:
    shifted: list[MessageEntity] = []
    for entity in entities:
        if entity.type == MessageEntityType.BOT_COMMAND and entity.offset == 0:
            continue
        if entity.offset < start or entity.offset >= end:
            continue
        shifted.append(entity.model_copy(update={"offset": entity.offset - start}))
    return shifted


def _strip_command_prefix(text: str) -> str:
    """Entity yo'q testlar va eski klientlar uchun zaxira."""
    if not text.startswith("/"):
        return text.strip()
    space = text.find(" ")
    if space == -1:
        return ""
    return text[space + 1 :].strip()
