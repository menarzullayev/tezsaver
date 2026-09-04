"""Reklama va e'lonlarni tarqatish.

Uch qoida amal qiladi:

* **PRO foydalanuvchilar reklama ko'rmaydi** — bu ular to'layotgan narsaning
  bir qismi (ADR-013).
* **Kunlik chegara** (`ads.max_per_user_per_day`) — foydalanuvchini
  charchatmaslik uchun.
* **Tezlik chegarasi** — Telegram botlar uchun soniyasiga taxminan 30 ta
  xabarga ruxsat beradi; undan oshsa `429` va vaqtinchalik blok keladi.

Botni bloklagan foydalanuvchilar belgilanadi va keyingi tarqatishga
kiritilmaydi.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import session_scope
from app.models.user import Subscription, SubscriptionStatus, User
from app.services.settings_service import SettingsService

_DAILY_ADS_KEY = "ads:sent:{user_id}:{day}"

#: Telegram botlar uchun umumiy chegara — soniyasiga ~30 xabar.
#: Bu qiymat Telegram tomonidan belgilangan, biznes qarori emas, shuning
#: uchun sozlamada emas, kodda turadi.
MESSAGES_PER_SECOND = 25


@dataclass(slots=True)
class BroadcastResult:
    """Tarqatish natijasi."""

    total: int = 0
    sent: int = 0
    skipped_pro: int = 0
    skipped_limit: int = 0
    blocked: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def delivery_rate(self) -> float:
        """Yetkazilgan xabarlar ulushi."""
        return self.sent / self.total if self.total else 0.0


class BroadcastService:
    """Reklama xabarlarini tarqatadi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        redis: Redis,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._redis = redis

    async def audience(self, *, include_pro: bool = False) -> list[tuple[int, int]]:
        """Tarqatish auditoriyasi: `(user_id, tg_id)` juftliklari.

        Bloklagan foydalanuvchilar chiqarib tashlanadi.
        """
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            stmt = select(User.id, User.tg_id).where(User.is_blocked.is_(False))
            if not include_pro:
                active_pro = select(Subscription.user_id).where(
                    Subscription.status == SubscriptionStatus.ACTIVE,
                    Subscription.expires_at > now,
                )
                stmt = stmt.where(User.id.not_in(active_pro))
            rows = (await session.execute(stmt)).all()
        return [(int(user_id), int(tg_id)) for user_id, tg_id in rows]

    async def send(
        self,
        bot: Bot,
        *,
        text: str,
        include_pro: bool = False,
        respect_daily_cap: bool = True,
    ) -> BroadcastResult:
        """Xabarni auditoriyaga tarqatadi.

        Args:
            bot: xabar yuboriladigan bot.
            text: xabar matni.
            include_pro: PRO foydalanuvchilarga ham yuborilsinmi (e'lonlar uchun).
            respect_daily_cap: kunlik reklama chegarasi hisobga olinsinmi.
        """
        if not await self._settings.get_bool("ads.enabled"):
            logger.info("Reklama o'chirilgan — tarqatish bekor qilindi")
            return BroadcastResult()

        recipients = await self.audience(include_pro=include_pro)
        result = BroadcastResult(total=len(recipients))
        cap = await self._settings.get_int("ads.max_per_user_per_day")
        interval = 1 / MESSAGES_PER_SECOND

        for user_id, tg_id in recipients:
            if respect_daily_cap and cap and await self._sent_today(user_id) >= cap:
                result.skipped_limit += 1
                continue

            delivered = await self._deliver(bot, tg_id=tg_id, text=text, result=result)
            if delivered:
                result.sent += 1
                await self._record_sent(user_id)
            await asyncio.sleep(interval)

        logger.info(
            "Tarqatish yakunlandi: {}/{} yuborildi, {} bloklagan, {} limit",
            result.sent,
            result.total,
            result.blocked,
            result.skipped_limit,
        )
        return result

    async def _deliver(self, bot: Bot, *, tg_id: int, text: str, result: BroadcastResult) -> bool:
        """Bitta xabarni yuboradi va xatoliklarni hisobga oladi."""
        try:
            await bot.send_message(chat_id=tg_id, text=text)
            return True
        except TelegramForbiddenError:
            # Foydalanuvchi botni bloklagan — keyingi tarqatishlarga kirmasin.
            await self._mark_blocked(tg_id)
            result.blocked += 1
            return False
        except TelegramRetryAfter as exc:
            # Telegram tezlikni pasaytirishni so'radi; kutamiz va qayta urinamiz.
            logger.warning("Tezlik chegarasi: {} soniya kutilmoqda", exc.retry_after)
            await asyncio.sleep(exc.retry_after)
            try:
                await bot.send_message(chat_id=tg_id, text=text)
                return True
            except Exception as retry_exc:
                result.failed += 1
                result.errors.append(f"{tg_id}: {retry_exc}")
                return False
        except Exception as exc:
            result.failed += 1
            result.errors.append(f"{tg_id}: {exc}")
            return False

    async def _mark_blocked(self, tg_id: int) -> None:
        """Foydalanuvchini bloklagan deb belgilaydi."""
        async with session_scope(self._session_factory) as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()
            if user is not None:
                user.is_blocked = True

    async def _sent_today(self, user_id: int) -> int:
        """Bugun shu foydalanuvchiga nechta reklama yuborilgan."""
        raw = await self._redis.get(self._key(user_id))
        return int(raw or 0)

    async def _record_sent(self, user_id: int) -> None:
        """Kunlik hisoblagichni oshiradi."""
        key = self._key(user_id)
        pipe = self._redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, 86_400, nx=True)
        await pipe.execute()

    @staticmethod
    def _key(user_id: int) -> str:
        return _DAILY_ADS_KEY.format(user_id=user_id, day=datetime.now(UTC).strftime("%Y%m%d"))
