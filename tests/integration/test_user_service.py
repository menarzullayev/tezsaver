"""Foydalanuvchi yozuvlari va PRO obuna holati."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User
from app.modules.users.infrastructure.service import UserService

pytestmark = pytest.mark.integration

TG_ID = 7_000_007


class TestGetOrCreate:
    async def test_creates_new_user(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID, username="ali", full_name="Ali Valiev")
        assert user.tg_id == TG_ID
        assert user.username == "ali"

    async def test_returns_existing_user(
        self,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        first = await user_service.get_or_create(TG_ID)
        second = await user_service.get_or_create(TG_ID)
        assert first.id == second.id
        async with session_factory() as session:
            assert len((await session.execute(select(User))).scalars().all()) == 1

    async def test_updates_profile_on_return(self, user_service: UserService) -> None:
        await user_service.get_or_create(TG_ID, username="eski")
        updated = await user_service.get_or_create(TG_ID, username="yangi")
        assert updated.username == "yangi"

    async def test_records_last_seen(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID)
        assert user.last_seen_at is not None

    async def test_by_tg_id_returns_none_for_unknown(self, user_service: UserService) -> None:
        assert await user_service.by_tg_id(999_999_999) is None


class TestProStatus:
    async def test_new_user_is_not_pro(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID)
        assert await user_service.is_pro(user.id) is False

    async def test_granting_pro_makes_user_pro(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID)
        await user_service.grant_pro(user.id)
        assert await user_service.is_pro(user.id) is True

    async def test_duration_comes_from_settings(
        self, user_service: UserService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("pro.duration_days", 7)
        user = await user_service.get_or_create(TG_ID)
        subscription = await user_service.grant_pro(user.id)
        span = subscription.expires_at - subscription.starts_at
        assert 6 <= span.days <= 7

    async def test_expired_subscription_is_not_pro(
        self,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        past = datetime.now(UTC) - timedelta(days=1)
        async with session_factory() as session:
            session.add(
                Subscription(
                    user_id=user.id,
                    status=SubscriptionStatus.ACTIVE,
                    starts_at=past - timedelta(days=30),
                    expires_at=past,
                )
            )
            await session.commit()
        assert await user_service.is_pro(user.id) is False

    async def test_renewal_extends_from_current_expiry(
        self, user_service: UserService, settings_service: SettingsService
    ) -> None:
        """Uzaytirish qolgan kunlarni yo'qotmasligi kerak."""
        await settings_service.set("pro.duration_days", 30)
        user = await user_service.get_or_create(TG_ID)
        first = await user_service.grant_pro(user.id)
        first_expiry = first.expires_at

        second = await user_service.grant_pro(user.id)
        assert (second.expires_at - first_expiry).days >= 29

    async def test_renewal_does_not_create_second_row(
        self,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        await user_service.grant_pro(user.id)
        await user_service.grant_pro(user.id)
        async with session_factory() as session:
            rows = (await session.execute(select(Subscription))).scalars().all()
        assert len(rows) == 1

    async def test_active_subscription_is_returned(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID)
        await user_service.grant_pro(user.id)
        assert await user_service.active_subscription(user.id) is not None

    async def test_expire_stale_marks_expired(
        self,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        past = datetime.now(UTC) - timedelta(days=1)
        async with session_factory() as session:
            session.add(
                Subscription(
                    user_id=user.id,
                    status=SubscriptionStatus.ACTIVE,
                    starts_at=past - timedelta(days=30),
                    expires_at=past,
                )
            )
            await session.commit()

        assert await user_service.expire_stale() == 1
        async with session_factory() as session:
            row = (await session.execute(select(Subscription))).scalar_one()
        assert row.status == SubscriptionStatus.EXPIRED

    async def test_expire_stale_leaves_active_alone(self, user_service: UserService) -> None:
        user = await user_service.get_or_create(TG_ID)
        await user_service.grant_pro(user.id)
        assert await user_service.expire_stale() == 0


class TestPreferences:
    async def test_language_is_saved(self, user_service: UserService) -> None:
        await user_service.get_or_create(TG_ID)
        await user_service.set_language(TG_ID, "ru")
        user = await user_service.by_tg_id(TG_ID)
        assert user is not None and user.language == "ru"

    async def test_quality_is_remembered(self, user_service: UserService) -> None:
        """Chuqurlik feature'i: sifat bir marta tanlanadi."""
        await user_service.get_or_create(TG_ID)
        await user_service.set_quality(TG_ID, "1080p")
        user = await user_service.by_tg_id(TG_ID)
        assert user is not None and user.preferred_quality == "1080p"


class TestAdminCheck:
    async def test_bootstrap_admin_is_recognised(self, user_service: UserService) -> None:
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[TG_ID]) is True

    async def test_non_admin_is_rejected(self, user_service: UserService) -> None:
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[]) is False

    async def test_admin_can_be_added_at_runtime(
        self, user_service: UserService, settings_service: SettingsService
    ) -> None:
        """Admin qo'shish uchun qayta deploy kerak bo'lmasligi kerak."""
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[]) is False
        await settings_service.set("service.admin_ids", [TG_ID])
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[]) is True

    async def test_admin_can_be_removed_at_runtime(
        self, user_service: UserService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("service.admin_ids", [TG_ID])
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[]) is True
        await settings_service.set("service.admin_ids", [])
        assert await user_service.is_admin(TG_ID, bootstrap_admins=[]) is False
