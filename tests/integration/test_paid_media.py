"""Faylni Stars evaziga sotish.

Uch kirish nuqtasi bitta mexanizmga olib keladi: gate'ni chetlab o'tish,
bepul sifat shiftidan yuqorisi, kunlik limit tugagani. Narx va shift ikkalasi
ham sozlamadan olinadi — kodda qattiq yozilgan son bo'lmasligi kerak.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.payments.infrastructure.model import Payment, PaymentPurpose, PaymentStatus
from app.modules.payments.infrastructure.paid_media_service import PaidMediaService
from app.modules.payments.infrastructure.payment_service import PaymentService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User

pytestmark = pytest.mark.integration


class TestWhatCostsMoney:
    @pytest.fixture
    def paid(self, settings_service: SettingsService) -> PaidMediaService:
        return PaidMediaService(settings_service)

    async def test_quality_above_the_ceiling_is_paid(self, paid: PaidMediaService) -> None:
        assert await paid.requires_payment("1080p", is_pro=False) is True
        assert await paid.requires_payment("720p", is_pro=False) is False
        assert await paid.requires_payment("360p", is_pro=False) is False

    async def test_pro_never_pays(self, paid: PaidMediaService) -> None:
        """PRO obunachi allaqachon to'lagan."""
        assert await paid.requires_payment("1080p", is_pro=True) is False

    async def test_audio_is_never_paid(self, paid: PaidMediaService) -> None:
        """Shift video sifatlari haqida — audioda balandlik yo'q."""
        assert await paid.requires_payment("audio", is_pro=False) is False

    async def test_ceiling_comes_from_settings(
        self, paid: PaidMediaService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.free_quality_ceiling", "360p")
        assert await paid.requires_payment("720p", is_pro=False) is True

    async def test_empty_ceiling_makes_everything_free(
        self, paid: PaidMediaService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.free_quality_ceiling", "")
        assert await paid.requires_payment("1080p", is_pro=False) is False

    async def test_zero_price_disables_selling(
        self, paid: PaidMediaService, settings_service: SettingsService
    ) -> None:
        """Narx 0 bo'lsa hech narsa sotilmaydi — shift ham ta'sir qilmaydi."""
        await settings_service.set("payments.paid_media_stars", 0)
        assert await paid.is_enabled() is False
        assert await paid.requires_payment("1080p", is_pro=False) is False


class TestRecordingTheSale:
    """Sotuv admin panelidagi daromad raqamiga tushishi kerak."""

    @pytest.fixture
    async def user(self, session_factory: async_sessionmaker[AsyncSession]) -> User:
        async with session_factory() as session:
            row = User(tg_id=555_001, username="xaridor")
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row

    async def test_writes_a_paid_stars_row(
        self,
        payment_service: PaymentService,
        user: User,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await payment_service.record_paid_media(tg_id=user.tg_id, payload="youtube:abc:1080p:15")

        async with session_factory() as session:
            payment = await session.scalar(select(Payment).where(Payment.user_id == user.id))
        assert payment is not None
        assert payment.status == PaymentStatus.PAID
        assert payment.purpose == PaymentPurpose.PAID_MEDIA
        assert payment.amount == 15
        assert payment.currency == "XTR"

    async def test_survives_a_payload_without_a_price(
        self, payment_service: PaymentService, user: User
    ) -> None:
        """Sotuv bo'lgani summadan muhimroq — yozuv baribir yaratiladi."""
        payment = await payment_service.record_paid_media(tg_id=user.tg_id, payload="buzuq")
        assert payment is not None
        assert payment.amount == 0

    async def test_unknown_buyer_is_skipped(self, payment_service: PaymentService) -> None:
        assert await payment_service.record_paid_media(tg_id=404_404, payload="x:y:z:5") is None


class TestPaidCacheIsSeparate:
    """Sotilgan nusxa bepul so'rovga ko'rinmasligi kerak.

    Aks holda birinchi xaridordan keyin fayl hammaga bepul tarqalardi va
    sotuv bir martalik bo'lib qolardi. Ayni paytda ikkinchi xaridor uchun
    qayta yuklash ham kerak emas — shuning uchun ikkita alohida kesh.
    """

    async def test_free_lookup_does_not_see_the_paid_copy(
        self, cache_service: CacheService
    ) -> None:
        await cache_service.store(
            platform="youtube", media_id="sold", quality="1080p", file_id="PAID", is_paid=True
        )
        assert await cache_service.lookup("youtube", "sold", "1080p") is None

    async def test_paid_lookup_finds_it(self, cache_service: CacheService) -> None:
        await cache_service.store(
            platform="youtube", media_id="sold2", quality="1080p", file_id="PAID", is_paid=True
        )
        found = await cache_service.lookup("youtube", "sold2", "1080p", is_paid=True)
        assert found is not None and found.file_id == "PAID"

    async def test_both_copies_can_coexist(self, cache_service: CacheService) -> None:
        """Bir xil video ikkala keshda yashashi mumkin."""
        await cache_service.store(
            platform="youtube", media_id="both", quality="1080p", file_id="FREE"
        )
        await cache_service.store(
            platform="youtube", media_id="both", quality="1080p", file_id="PAID", is_paid=True
        )
        free = await cache_service.lookup("youtube", "both", "1080p")
        paid = await cache_service.lookup("youtube", "both", "1080p", is_paid=True)
        assert free is not None and free.file_id == "FREE"
        assert paid is not None and paid.file_id == "PAID"
