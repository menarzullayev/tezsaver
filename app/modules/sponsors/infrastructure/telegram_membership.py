"""aiogram `Bot` ustidagi `MembershipChecker` adapteri."""

from __future__ import annotations

from aiogram import Bot

from app.modules.sponsors.infrastructure.gate_service import SUBSCRIBED_STATUSES, MembershipChecker


class BotMembershipChecker(MembershipChecker):
    """A'zolikni Telegram Bot API orqali tekshiradi."""

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def is_member(self, chat_id: int, user_id: int) -> bool:
        """`getChatMember` natijasidan a'zolikni aniqlaydi.

        `creator`, `administrator` va `member` holatlari obuna hisoblanadi;
        `left`, `kicked` va `restricted` (a'zo emas) — yo'q.
        """
        member = await self._bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        status = str(getattr(member, "status", ""))
        # aiogram enum `ChatMemberStatus.MEMBER` ko'rinishida qaytarishi mumkin.
        normalised = status.rsplit(".", 1)[-1].lower()
        return normalised in SUBSCRIBED_STATUSES
