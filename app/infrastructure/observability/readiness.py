"""Bitta tayyorlik tekshiruvi: /ready, /metrics va heartbeat uchun.

Tayyor bo'lish sharti: baza `SELECT 1` ga, Redis `PING` ga qisqa vaqt ichida javob beradi
va (Telegram bilan ishlaydigan jarayon uchun) so'nggi muvaffaqiyatli Telegram chaqiruvi
`STALE_AFTER_S` soniyadan yangi. Heartbeat'ning daqiqalik tsikli `getMe` chaqiradi, shuning
uchun foydalanuvchisiz uzoq turgan bot ham tayyor ko'rinadi.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = structlog.get_logger(__name__)

STALE_AFTER_S = 300.0
CHECK_TIMEOUT_S = 2.0


class TelegramHealth:
    """Monotonik vaqt: so'nggi muvaffaqiyatli Telegram chaqiruvi."""

    def __init__(self) -> None:
        self._at: float | None = None

    def mark(self) -> None:
        self._at = time.monotonic()

    def healthy(self) -> bool:
        return self._at is not None and time.monotonic() - self._at < STALE_AFTER_S


async def check_db(engine: AsyncEngine) -> bool:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S), engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as error:  # tekshiruv xato qaytaradi, ko'tarmaydi
        logger.warning("readiness_db_failed", error_type=type(error).__name__)
        return False
    return True


async def check_redis(client: Any) -> bool:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S):
            await client.ping()
    except Exception as error:
        logger.warning("readiness_redis_failed", error_type=type(error).__name__)
        return False
    return True


@dataclass(frozen=True)
class Readiness:
    db: bool
    redis: bool
    telegram: bool | None  # None: bu jarayon Telegram bilan ishlamaydi

    @property
    def ready(self) -> bool:
        return self.db and self.redis and self.telegram is not False


async def readiness(
    *, engine: AsyncEngine, redis: Any, telegram: TelegramHealth | None
) -> Readiness:
    db_ok = await check_db(engine)
    redis_ok = await check_redis(redis)
    telegram_ok = telegram.healthy() if telegram is not None else None
    return Readiness(db=db_ok, redis=redis_ok, telegram=telegram_ok)
