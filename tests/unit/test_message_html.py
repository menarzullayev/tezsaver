"""Xabar entity'larini HTML ga aylantirish."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram.enums import MessageEntityType
from aiogram.types import Chat, Message, MessageEntity, User

from app.shared.utils.message_html import command_payload_html, reply_html

pytestmark = pytest.mark.unit

EYES_ID = "5424885441100782420"


def _message(
    text: str,
    *,
    entities: list[MessageEntity] | None = None,
    reply: Message | None = None,
) -> Message:
    user = User(id=1, is_bot=False, first_name="Admin")
    return Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=1, type="private"),
        from_user=user,
        text=text,
        entities=entities,
        reply_to_message=reply,
    )


class TestCommandPayloadHtml:
    def test_preserves_custom_emoji_from_premium_picker(self) -> None:
        text = "/reklama Xabar matni 👀"
        entities = [
            MessageEntity(type=MessageEntityType.BOT_COMMAND, offset=0, length=8),
            MessageEntity(
                type=MessageEntityType.CUSTOM_EMOJI,
                offset=21,
                length=2,
                custom_emoji_id=EYES_ID,
            ),
        ]
        html = command_payload_html(_message(text, entities=entities))
        assert f'emoji-id="{EYES_ID}"' in html
        assert "👀" in html
        assert "/reklama" not in html

    def test_plain_text_without_entities(self) -> None:
        html = command_payload_html(_message("/reklama Salom"))
        assert html == "Salom"

    def test_bold_and_custom_emoji_together(self) -> None:
        text = "/reklama Qalin 👀"
        entities = [
            MessageEntity(type=MessageEntityType.BOT_COMMAND, offset=0, length=8),
            MessageEntity(type=MessageEntityType.BOLD, offset=9, length=5),
            MessageEntity(
                type=MessageEntityType.CUSTOM_EMOJI,
                offset=15,
                length=2,
                custom_emoji_id=EYES_ID,
            ),
        ]
        html = command_payload_html(_message(text, entities=entities))
        assert "<b>Qalin</b>" in html
        assert f'emoji-id="{EYES_ID}"' in html

    def test_empty_payload_returns_empty(self) -> None:
        assert command_payload_html(_message("/reklama")) == ""


class TestReplyHtml:
    def test_uses_replied_message_entities(self) -> None:
        reply = _message(
            "Reklama 👀",
            entities=[
                MessageEntity(
                    type=MessageEntityType.CUSTOM_EMOJI,
                    offset=8,
                    length=2,
                    custom_emoji_id=EYES_ID,
                )
            ],
        )
        html = reply_html(_message("/reklama", reply=reply))
        assert f'emoji-id="{EYES_ID}"' in html
        assert "Reklama" in html
