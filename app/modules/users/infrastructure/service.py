"""Foydalanuvchi yozuvlari va PRO obuna holati."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User
from app.shared.core.db import session_scope


class UserService:
    """Foydalanuvchini topadi/yaratadi va obuna holatini biladi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def get_or_create(
        self,
        tg_id: int,
        *,
        username: str | None = None,
        full_name: str | None = None,
        client_language: str | None = None,
    ) -> User:
        """Foydalanuvchini qaytaradi; bo'lmasa yaratadi va profilni yangilaydi."""
        async with session_scope(self._session_factory) as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()

            if user is None:
                user = User(
                    tg_id=tg_id,
                    username=username,
                    full_name=full_name,
                    client_language=client_language,
                    last_seen_at=datetime.now(UTC),
                )
                session.add(user)
            else:
                user.username = username or user.username
                user.full_name = full_name or user.full_name
                user.client_language = client_language or user.client_language
                user.last_seen_at = datetime.now(UTC)

            # `flush` identifikatorni beradi. `refresh` bu yerda ishlatilmaydi:
            # u obyektni bazadagi holat bilan qayta to'ldiradi va hali commit
            # qilinmagan o'zgarishlarni yo'q qiladi.
            await session.flush()
            return user

    async def by_tg_id(self, tg_id: int) -> User | None:
        """Telegram ID bo'yicha topadi."""
        async with self._session_factory() as session:
            return (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()

    async def is_pro(self, user_id: int, *, now: datetime | None = None) -> bool:
        """Foydalanuvchining faol PRO obunasi bormi?"""
        moment = now or datetime.now(UTC)
        async with self._session_factory() as session:
            subscription = (
                await session.execute(
                    select(Subscription)
                    .where(
                        Subscription.user_id == user_id,
                        Subscription.status == SubscriptionStatus.ACTIVE,
                        Subscription.expires_at > moment,
                    )
                    .order_by(Subscription.expires_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        return subscription is not None

    async def active_subscription(self, user_id: int) -> Subscription | None:
        """Faol obunani qaytaradi (tugash sanasini ko'rsatish uchun)."""
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            return (
                await session.execute(
                    select(Subscription)
                    .where(
                        Subscription.user_id == user_id,
                        Subscription.status == SubscriptionStatus.ACTIVE,
                        Subscription.expires_at > now,
                    )
                    .order_by(Subscription.expires_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

    async def grant_pro(
        self, user_id: int, *, payment_id: int | None = None, days: int | None = None
    ) -> Subscription:
        """PRO obunani beradi yoki mavjudini uzaytiradi.

        Muddat `pro.duration_days` sozlamasidan olinadi.
        """
        duration = days if days is not None else await self._settings.get_int("pro.duration_days")
        now = datetime.now(UTC)

        async with session_scope(self._session_factory) as session:
            existing = (
                await session.execute(
                    select(Subscription)
                    .where(
                        Subscription.user_id == user_id,
                        Subscription.status == SubscriptionStatus.ACTIVE,
                        Subscription.expires_at > now,
                    )
                    .order_by(Subscription.expires_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()

            if existing is not None:
                # Uzaytirish: mavjud muddat oxiridan boshlab qo'shiladi.
                expires = existing.expires_at
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=UTC)
                existing.expires_at = expires + timedelta(days=duration)
                await session.flush()
                await session.refresh(existing)
                return existing

            subscription = Subscription(
                user_id=user_id,
                status=SubscriptionStatus.ACTIVE,
                starts_at=now,
                expires_at=now + timedelta(days=duration),
                payment_id=payment_id,
            )
            session.add(subscription)
            await session.flush()
            await session.refresh(subscription)
            return subscription

    async def by_id(self, user_id: int) -> User | None:
        """Ichki `users.id` bo'yicha foydalanuvchi."""
        async with session_scope(self._session_factory) as session:
            return await session.get(User, user_id)

    async def revoke_pro(self, user_id: int) -> bool:
        """Faol PRO obunani bekor qiladi.

        Pul qaytarilganda kirish ham olib qo'yiladi. Obuna to'lov bo'yicha
        emas, butunlay bekor qilinadi: `grant_pro` uzaytirganda mavjud
        qatorni o'zgartiradi, ya'ni ikkinchi to'lovni alohida "yechib olish"
        mumkin emas.

        Returns:
            Bekor qilingan obuna bo'lsa `True`.
        """
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            active = (
                (
                    await session.execute(
                        select(Subscription).where(
                            Subscription.user_id == user_id,
                            Subscription.status == SubscriptionStatus.ACTIVE,
                            Subscription.expires_at > now,
                        )
                    )
                )
                .scalars()
                .all()
            )
            for subscription in active:
                subscription.status = SubscriptionStatus.CANCELLED
        return bool(active)

    async def expire_stale(self, *, now: datetime | None = None) -> int:
        """Muddati o'tgan obunalarni `expired` holatiga o'tkazadi.

        Returns:
            O'zgartirilgan yozuvlar soni.
        """
        moment = now or datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            # Bitta `UPDATE`. Ilgari mos obunalar ORM obyektlari sifatida
            # o'qilar, keyin bittalab o'zgartirilardi — miqyosda bu butun
            # to'plamni xotiraga tortadi (miqyos.md dagi takrorlanuvchi naqsh).
            # `session.execute()` tip jihatdan `Result` qaytaradi, lekin
            # `UPDATE` da bu doim `CursorResult` — `rowcount` shu yerda.
            result = cast(
                CursorResult[Any],
                await session.execute(
                    update(Subscription)
                    .where(
                        Subscription.status == SubscriptionStatus.ACTIVE,
                        Subscription.expires_at <= moment,
                    )
                    .values(status=SubscriptionStatus.EXPIRED)
                ),
            )
        return int(result.rowcount or 0)

    async def set_language(self, tg_id: int, language: str) -> None:
        """Foydalanuvchi tilini saqlaydi."""
        async with session_scope(self._session_factory) as session:
            await session.execute(update(User).where(User.tg_id == tg_id).values(language=language))

    async def set_quality(self, tg_id: int, quality: str | None) -> None:
        """Standart sifatni saqlaydi; `None` — har safar so'ralsin."""
        async with session_scope(self._session_factory) as session:
            await session.execute(
                update(User).where(User.tg_id == tg_id).values(preferred_quality=quality)
            )

    async def record_referral(self, *, invited_tg_id: int, inviter_tg_id: int) -> bool:
        """Kim kimni taklif qilganini yozadi.

        Faqat bir marta va faqat hali hech kim tomonidan taklif qilinmagan
        foydalanuvchi uchun. Aks holda bitta odam havolani qayta-qayta bosib,
        taklif qilganga cheksiz mukofot yig'ib berardi.

        Returns:
            Yozuv haqiqatan qo'shilgan bo'lsa `True`.
        """
        if invited_tg_id == inviter_tg_id:
            return False

        async with session_scope(self._session_factory) as session:
            invited = (
                await session.execute(select(User).where(User.tg_id == invited_tg_id))
            ).scalar_one_or_none()
            if invited is None or invited.invited_by is not None:
                return False

            inviter_id = await session.scalar(select(User.id).where(User.tg_id == inviter_tg_id))
            if inviter_id is None or inviter_id == invited.id:
                return False

            invited.invited_by = inviter_id
            await session.flush()
            return True

    async def referral_count(self, user_id: int) -> int:
        """Shu foydalanuvchi nechta odamni taklif qilgan."""
        async with self._session_factory() as session:
            return int(
                await session.scalar(
                    select(func.count()).select_from(User).where(User.invited_by == user_id)
                )
                or 0
            )

    async def language_counts(self) -> dict[str, int]:
        """Til -> bloklamagan foydalanuvchilar soni, ko'pdan ozga.

        Reklama segmentini tanlash shu ro'yxatdan quriladi. Sabab miqyos:
        katalogda yuz til bo'lsa, ularning hammasini tugma qilib qo'yish
        adminni 95 ta bo'sh segment orasidan qidirishga majbur qilardi.
        Bu yerda faqat haqiqatan odam bor tillar qaytadi.

        Tili tanlanmaganlar (`NULL`) tashlanadi: ular alohida segment emas,
        "Barchasi" ichida qoladi.
        """
        async with self._session_factory() as session:
            rows = (
                await session.execute(
                    select(User.language, func.count())
                    .where(User.language.is_not(None), User.is_blocked.is_(False))
                    .group_by(User.language)
                    .order_by(func.count().desc())
                )
            ).all()

        return {str(language): int(count) for language, count in rows if language}

    async def set_blocked(self, tg_id: int, *, blocked: bool) -> bool:
        """Foydalanuvchi botni bloklagan yoki qayta ochganini yozadi.

        Telegram buni `my_chat_member` orqali darhol xabar qiladi, ya'ni
        signal bepul. Usiz reklama tarqatish har safar bekorga urinardi va
        "faol foydalanuvchilar" raqami haqiqatdan katta bo'lardi.

        Returns:
            Holat haqiqatan o'zgargan bo'lsa `True`.
        """
        async with session_scope(self._session_factory) as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()
            if user is None or user.is_blocked == blocked:
                return False
            user.is_blocked = blocked
            await session.flush()
            return True

    async def is_admin(self, tg_id: int, *, bootstrap_admins: list[int]) -> bool:
        """Foydalanuvchi adminmi?

        Bootstrap adminlar `.env` dan, qolganlari `service.admin_ids`
        sozlamasidan olinadi — ya'ni admin qo'shish uchun deploy kerak emas.
        """
        if tg_id in bootstrap_admins:
            return True
        dynamic = await self._settings.get_list("service.admin_ids")
        return tg_id in {int(item) for item in dynamic}
