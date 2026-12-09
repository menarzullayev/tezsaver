"""Admin paneldagi raqamlar — haqiqiy baza bilan.

Bu ekran biznes qarorlari uchun ishlatiladi: homiyga "kuniga N ta yuklash"
deb aytiladigan raqam shu yerdan olinadi. Noto'g'ri hisob narxga aylanadi,
shuning uchun har bir son alohida tekshiriladi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.stats import StatsSnapshot
from app.modules.admin.infrastructure.overview_service import OverviewService
from app.modules.download.infrastructure.model import Download, DownloadStatus
from app.modules.payments.infrastructure.model import (
    Payment,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
)
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    Sponsor,
    SponsorChannel,
)
from app.modules.users.infrastructure.model import User

pytestmark = pytest.mark.integration


async def _user(session: AsyncSession, tg_id: int, *, seen_days_ago: int | None = 0) -> User:
    user = User(tg_id=tg_id, username=f"u{tg_id}")
    if seen_days_ago is not None:
        user.last_seen_at = datetime.now(UTC) - timedelta(days=seen_days_ago)
    session.add(user)
    await session.flush()
    return user


async def _download(session: AsyncSession, user: User, *, days_ago: float, status: str) -> None:
    row = Download(
        user_id=user.id,
        platform="youtube",
        media_id=f"m{days_ago}{status}",
        source_url="https://youtu.be/x",
        quality="720p",
        status=status,
    )
    session.add(row)
    await session.flush()
    row.created_at = datetime.now(UTC) - timedelta(days=days_ago)


class TestOverview:
    @pytest.fixture
    def service(
        self, session_factory: async_sessionmaker[AsyncSession], settings_service: SettingsService
    ) -> OverviewService:
        return OverviewService(session_factory, settings_service)

    async def test_counts_users_and_recent_activity(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            await _user(session, 1, seen_days_ago=0)
            await _user(session, 2, seen_days_ago=3)
            await _user(session, 3, seen_days_ago=30)
            await _user(session, 4, seen_days_ago=None)
            await session.commit()

        overview = await service.compute()
        assert overview.users_total == 4
        assert overview.users_active == 2, "faqat 7 kun ichida ko'ringanlar"

    async def test_active_window_comes_from_settings(
        self,
        service: OverviewService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        async with session_factory() as session:
            await _user(session, 10, seen_days_ago=20)
            await session.commit()

        assert (await service.compute()).users_active == 0
        await settings_service.set("ui.active_window_days", 30)
        overview = await service.compute()
        assert overview.users_active == 1
        assert overview.active_window_days == 30

    async def test_counts_only_finished_downloads(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Yiqilgan yuklash homiyga ko'rsatiladigan raqamga kirmasligi kerak."""
        async with session_factory() as session:
            user = await _user(session, 20)
            await _download(session, user, days_ago=0.1, status=DownloadStatus.DONE)
            await _download(session, user, days_ago=3, status=DownloadStatus.DONE)
            await _download(session, user, days_ago=20, status=DownloadStatus.DONE)
            await _download(session, user, days_ago=0.2, status=DownloadStatus.FAILED)
            await session.commit()

        overview = await service.compute()
        assert overview.downloads_today == 1
        assert overview.downloads_week == 2
        assert overview.downloads_total == 3
        assert overview.downloads_per_day == pytest.approx(2 / 7)

    async def test_sums_only_paid_stars(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            user = await _user(session, 30)
            for amount, status, provider in (
                (100, PaymentStatus.PAID, PaymentProvider.STARS),
                (50, PaymentStatus.PAID, PaymentProvider.STARS),
                (999, PaymentStatus.PENDING, PaymentProvider.STARS),
                (777, PaymentStatus.PAID, PaymentProvider.P2P_CARD),
            ):
                session.add(
                    Payment(
                        user_id=user.id,
                        provider=provider,
                        status=status,
                        purpose=PaymentPurpose.PRO_SUBSCRIPTION,
                        amount=amount,
                        currency="XTR",
                    )
                )
            await session.commit()

        assert (await service.compute()).stars_earned == 150

    async def test_ignores_cancelled_sponsor_slots(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            sponsor = Sponsor(name="Homiy", contact="@x")
            session.add(sponsor)
            await session.flush()
            channel = SponsorChannel(
                sponsor_id=sponsor.id, chat_id=-100, title="K", invite_link="https://t.me/+x"
            )
            session.add(channel)
            await session.flush()
            now = datetime.now(UTC)
            for fee, status in (
                (100_000, PlacementStatus.ACTIVE),
                (50_000, PlacementStatus.FINISHED),
                (999_000, PlacementStatus.CANCELLED),
            ):
                session.add(
                    Placement(
                        channel_id=channel.id,
                        slot_no=1,
                        starts_at=now,
                        ends_at=now + timedelta(days=7),
                        fee=fee,
                        status=status,
                    )
                )
            await session.commit()

        assert (await service.compute()).sponsor_income == 150_000


class TestAudienceBreakdown:
    """Birinchi homiyga ko'rsatiladigan yagona raqamlar.

    Slot hali sotilmagani uchun "obunachi keltiradi" degan va'da berib
    bo'lmaydi. Ko'rsatiladigan narsa auditoriyaning o'zi: nima yuklaydi va
    qaysi tilda gapiradi.
    """

    @pytest.fixture
    def service(
        self, session_factory: async_sessionmaker[AsyncSession], settings_service: SettingsService
    ) -> OverviewService:
        return OverviewService(session_factory, settings_service)

    async def test_reports_platform_share(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            user = await _user(session, 40)
            for index, platform in enumerate(["instagram"] * 3 + ["youtube"]):
                row = Download(
                    user_id=user.id,
                    platform=platform,
                    media_id=f"m{index}",
                    source_url="https://x",
                    quality="720p",
                    status=DownloadStatus.DONE,
                )
                session.add(row)
            await session.commit()

        overview = await service.compute()
        assert overview.platforms == {"instagram": 3, "youtube": 1}

    async def test_ignores_failed_downloads(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            user = await _user(session, 41)
            session.add(
                Download(
                    user_id=user.id,
                    platform="vk",
                    media_id="failed",
                    source_url="https://x",
                    quality="720p",
                    status=DownloadStatus.FAILED,
                )
            )
            await session.commit()

        assert "vk" not in (await service.compute()).platforms

    async def test_reports_language_share(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            for tg_id, language in ((50, "uz"), (51, "uz"), (52, "ru")):
                user = await _user(session, tg_id)
                user.language = language
            await session.commit()

        assert (await service.compute()).languages == {"uz": 2, "ru": 1}

    async def test_blocked_users_leave_the_language_share(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Ular auditoriya emas — ularga na reklama yetadi, na homiy posti."""
        async with session_factory() as session:
            user = await _user(session, 60)
            user.language = "en"
            user.is_blocked = True
            await session.commit()

        assert "en" not in (await service.compute()).languages

    async def test_reports_peak_hours(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            user = await _user(session, 70)
            for index in range(3):
                row = Download(
                    user_id=user.id,
                    platform="youtube",
                    media_id=f"h{index}",
                    source_url="https://x",
                    quality="720p",
                    status=DownloadStatus.DONE,
                )
                session.add(row)
                await session.flush()
                row.created_at = datetime(2026, 9, 1, 14, 30, tzinfo=UTC)
            await session.commit()

        assert 14 in (await service.compute()).peak_hours


class TestSnapshot:
    """`stats_snapshot`: panel raqamlarini oldindan hisoblash.

    Jonli hisoblash 30M yuklashda 133 soniya oladi (miqyos.md), Telegram
    esa callback javobini ~10 soniya kutadi. Shu sababli panel nusxadan
    o'qiydi — lekin faqat hisoblash haqiqatan sekin bo'lganda.
    """

    @pytest.fixture
    def service(
        self, session_factory: async_sessionmaker[AsyncSession], settings_service: SettingsService
    ) -> OverviewService:
        return OverviewService(session_factory, settings_service)

    async def test_first_call_computes_and_saves(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with session_factory() as session:
            await _user(session, 101)
            await session.commit()

        overview, computed_at = await service.collect()
        assert overview.users_total == 1
        # Nusxa yo'q edi — hozir hisoblandi.
        assert computed_at is None

        async with session_factory() as session:
            row = await session.get(StatsSnapshot, 1)
        assert row is not None
        assert row.payload["users_total"] == 1

    async def test_slow_snapshot_is_served_instead_of_recomputing(
        self,
        service: OverviewService,
        session_factory: async_sessionmaker[AsyncSession],
        settings_service: SettingsService,
    ) -> None:
        """Sekin deb belgilangan nusxa qaytadi — yangi qator sanalmaydi."""
        await service.refresh()
        async with session_factory() as session:
            row = await session.get(StatsSnapshot, 1)
            assert row is not None
            row.compute_seconds = 999.0  # katta bazani taqlid qiladi
            await session.commit()

        async with session_factory() as session:
            await _user(session, 102)
            await session.commit()

        overview, computed_at = await service.collect()
        assert overview.users_total == 0, "nusxa qaytishi kerak edi, jonli hisob emas"
        assert computed_at is not None

    async def test_fast_snapshot_is_recomputed_live(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Kichik bazada hisoblash arzon — panel doim yangi bo'lsin."""
        await service.refresh()
        async with session_factory() as session:
            await _user(session, 103)
            await session.commit()

        overview, computed_at = await service.collect()
        assert overview.users_total == 1
        assert computed_at is None

    async def test_refresh_records_how_long_it_took(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        await service.refresh()
        async with session_factory() as session:
            row = await session.get(StatsSnapshot, 1)
        assert row is not None
        assert row.compute_seconds > 0

    async def test_stale_snapshot_shape_is_discarded(
        self, service: OverviewService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Relizda yangi ko'rsatkich qo'shilsa eski nusxa panelni yiqitmasin."""
        await service.refresh()
        async with session_factory() as session:
            row = await session.get(StatsSnapshot, 1)
            assert row is not None
            payload = dict(row.payload)
            payload.pop("downloads_total")  # eski shakl: maydon hali yo'q edi
            payload["ancient_metric"] = 1  # va endi olib tashlangan maydon
            row.payload = payload
            row.compute_seconds = 999.0  # nusxa o'qilsin, jonli hisoblanmasin
            await session.commit()

        overview, computed_at = await service.collect()
        assert overview.downloads_total == 0, "nomuvofiq nusxa tashlanib qayta hisoblanishi kerak"
        assert computed_at is None
