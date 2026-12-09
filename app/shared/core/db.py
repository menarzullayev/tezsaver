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

from app.shared.core.orm import Base


def make_engine(
    url: str, *, echo: bool = False, pool_size: int = 10, max_overflow: int = 5
) -> AsyncEngine:
    """Ulanish URL'iga mos engine yaratadi.

    Xotiradagi SQLite `StaticPool` ishlatadi va havza parametrlarini qabul
    qilmaydi. Fayl-asosidagi SQLite esa oddiy navbatli havzaga ega —
    parametrlarsiz u SQLAlchemy sukutiga (5 + 10) qoladi, ya'ni testlardagi
    parallel yuklama o'sha chegaraga urilib, 30 soniyalik kutishdan keyin
    yiqilardi.
    """
    kwargs: dict[str, object] = {"echo": echo, "future": True}
    # Xotiradagi SQLite `StaticPool` ishlatadi va havza parametrlarining
    # bittasini ham qabul qilmaydi — `pool_timeout` ham shu jumlada.
    pooled = ":memory:" not in url
    if pooled:
        kwargs |= {"pool_size": pool_size, "max_overflow": max_overflow}
    if url.startswith("sqlite"):
        # SQLite bir vaqtda bitta yozuvchiga ruxsat beradi. Kutish vaqtisiz
        # ikkinchi yozuvchi darhol "database is locked" bilan yiqiladi;
        # u bilan esa navbatda turadi — MySQL'dagi xatti-harakatga yaqin.
        kwargs["connect_args"] = {"timeout": 30}
        # Havza navbatining sukut chegarasi 30 s. Yuklama testlari yuzlab
        # parallel so'rov yuboradi va sekin runner'da navbat shu vaqtga
        # sig'masdi — natijada test kodni emas, mashina tezligini o'lchardi.
        # MySQL'da tegilmaydi: u yerda havza tugashi haqiqiy signal.
        if pooled:
            kwargs["pool_timeout"] = 120
    else:
        kwargs["pool_pre_ping"] = True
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
