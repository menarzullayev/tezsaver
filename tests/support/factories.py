"""Test ma'lumotlarini yaratuvchi yordamchilar.

Bular soxta obyekt emas — haqiqiy ORM yozuvlarini haqiqiy bazaga yozadi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    Sponsor,
    SponsorChannel,
)
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User


async def create_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    tg_id: int,
    language: str | None = None,
    preferred_quality: str | None = None,
) -> User:
    """Foydalanuvchi yaratadi."""
    async with session_factory() as session:
        user = User(
            tg_id=tg_id,
            username=f"user{tg_id}",
            full_name=f"Test {tg_id}",
            language=language,
            preferred_quality=preferred_quality,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def grant_pro(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: int,
    days: int = 30,
) -> Subscription:
    """Foydalanuvchiga PRO obuna beradi."""
    now = datetime.now(UTC)
    async with session_factory() as session:
        subscription = Subscription(
            user_id=user_id,
            status=SubscriptionStatus.ACTIVE,
            starts_at=now,
            expires_at=now + timedelta(days=days),
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription


async def create_placement(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    chat_id: int,
    slot_no: int,
    title: str | None = None,
    status: str = PlacementStatus.ACTIVE,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    channel_active: bool = True,
) -> Placement:
    """Homiy, kanal va slot ijarasini birga yaratadi."""
    now = datetime.now(UTC)
    async with session_factory() as session:
        sponsor = Sponsor(name=f"Homiy {chat_id}", contact="@sponsor")
        session.add(sponsor)
        await session.flush()

        channel = SponsorChannel(
            sponsor_id=sponsor.id,
            chat_id=chat_id,
            title=title or f"Kanal {chat_id}",
            invite_link=f"https://t.me/joinchat/{abs(chat_id)}",
            is_active=channel_active,
        )
        session.add(channel)
        await session.flush()

        placement = Placement(
            channel_id=channel.id,
            slot_no=slot_no,
            starts_at=starts_at or now - timedelta(days=1),
            ends_at=ends_at or now + timedelta(days=29),
            fee=500_000,
            currency="UZS",
            status=status,
        )
        session.add(placement)
        await session.commit()
        await session.refresh(placement)
        return placement
