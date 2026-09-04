"""Ma'lumotlar bazasi ulanishi.

MySQL (ishlab chiqarish) va SQLite (testlar) bir xil kod bilan ishlaydi —
farq faqat ulanish URL'ida, shuning uchun testlarda soxta baza emas,
**haqiqiy** baza ishlatiladi.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.models.base import Base


def make_engine(
    url: str, *, echo: bool = False, pool_size: int = 10, max_overflow: int = 5
) -> AsyncEngine:
    """Ulanish URL'iga mos engine yaratadi.

    SQLite havza (pool) parametrlarini qo'llab-quvvatlamaydi, shuning uchun
    ular faqat server bazalari uchun uzatiladi.
    """
    kwargs: dict[str, object] = {"echo": echo, "future": True}
    if not url.startswith("sqlite"):
        kwargs |= {"pool_size": pool_size, "max_overflow": max_overflow, "pool_pre_ping": True}
    return create_async_engine(url, **kwargs)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessiya fabrikasi."""
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def create_all(engine: AsyncEngine) -> None:
    """Barcha jadvallarni yaratadi (testlar va birinchi ishga tushirish uchun)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_all(engine: AsyncEngine) -> None:
    """Barcha jadvallarni o'chiradi (faqat testlarda)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@asynccontextmanager
async def session_scope(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Tranzaksiya doirasi: muvaffaqiyatda commit, xatoda rollback."""
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
