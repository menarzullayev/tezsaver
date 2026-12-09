"""To'lov xizmati: narx, yaratish, tasdiqlash va rad etish."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.payments.infrastructure.model import Payment, PaymentProvider, PaymentStatus
from app.modules.payments.infrastructure.payment_service import PaymentService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService
from app.shared.core.errors import PaymentError

pytestmark = pytest.mark.integration

TG_ID = 15_000_001


@pytest.fixture(autouse=True)
async def _p2p_card_configured(settings_service: SettingsService) -> None:
    """P2P oqimini sinaydigan testlar uchun karta raqami sozlangan bo'ladi.

    `quote()` sozlanmagan usulni filtrlaydi, ya'ni karta raqamisiz P2P to'lov
    yaratib bo'lmaydi — bu ataylab shunday. Haqiqiy deploy'da ham P2P qabul
    qiladigan bot karta raqamini kiritgan bo'ladi.
    """
    await settings_service.set("payments.p2p_card_number", "8600 1234 5678 9012")


class TestQuote:
    async def test_price_comes_from_settings(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("pro.price_stars", 199)
        await settings_service.set("pro.price_uzs", 35_000)
        await settings_service.set("pro.duration_days", 14)

        quote = await payment_service.quote()
        assert (quote.stars, quote.uzs, quote.days) == (199, 35_000, 14)

    async def test_methods_reflect_settings(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.methods_enabled", ["stars"])
        quote = await payment_service.quote()
        assert quote.allows("stars")
        assert not quote.allows("click")


class TestCreate:
    async def test_stars_payment_uses_xtr(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.STARS)
        assert payment.currency == "XTR"
        assert payment.status == PaymentStatus.PENDING

    async def test_card_payment_uses_uzs(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        assert payment.currency == "UZS"

    async def test_disabled_method_is_rejected(
        self,
        payment_service: PaymentService,
        settings_service: SettingsService,
        user_service: UserService,
    ) -> None:
        """Admin usulni o'chirsa, u darhol ishlamay qolishi kerak."""
        await settings_service.set("payments.methods_enabled", ["stars"])
        user = await user_service.get_or_create(TG_ID)
        with pytest.raises(PaymentError, match="o'chirilgan"):
            await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)


class TestReceiptFlow:
    async def test_receipt_moves_to_review(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        updated = await payment_service.attach_receipt(payment.id, file_id="PHOTO-1")
        assert updated.status == PaymentStatus.AWAITING_REVIEW
        assert updated.receipt_file_id == "PHOTO-1"

    async def test_receipt_on_paid_payment_is_rejected(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.approve(payment.id, admin_id=1)
        with pytest.raises(PaymentError):
            await payment_service.attach_receipt(payment.id, file_id="PHOTO-2")

    async def test_queue_lists_awaiting_payments(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        first = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.attach_receipt(first.id, file_id="PHOTO")

        pending = await payment_service.pending_review()
        assert [p.id for p in pending] == [first.id]


class TestApproval:
    async def test_approval_grants_pro(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.STARS)
        assert await user_service.is_pro(user.id) is False

        await payment_service.approve(payment.id, admin_id=42)
        assert await user_service.is_pro(user.id) is True

    async def test_approval_records_reviewer(
        self,
        payment_service: PaymentService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.approve(payment.id, admin_id=42)

        async with session_factory() as session:
            row = (await session.execute(select(Payment))).scalar_one()
        assert row.status == PaymentStatus.PAID
        assert row.reviewed_by == 42
        assert row.reviewed_at is not None

    async def test_double_approval_is_rejected(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        """Ikki marta tasdiqlash obunani ikki barobar uzaytirmasligi kerak."""
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.STARS)
        await payment_service.approve(payment.id, admin_id=1)
        subscription = await user_service.active_subscription(user.id)
        assert subscription is not None
        first_expiry = subscription.expires_at

        with pytest.raises(PaymentError, match="allaqachon"):
            await payment_service.approve(payment.id, admin_id=1)

        subscription = await user_service.active_subscription(user.id)
        assert subscription is not None and subscription.expires_at == first_expiry

    async def test_unknown_payment_raises(self, payment_service: PaymentService) -> None:
        with pytest.raises(PaymentError, match="topilmadi"):
            await payment_service.approve(999_999, admin_id=1)


class TestRejection:
    async def test_rejection_does_not_grant_pro(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.reject(payment.id, admin_id=7, note="soxta chek")
        assert await user_service.is_pro(user.id) is False

    async def test_paid_payment_cannot_be_rejected(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.STARS)
        await payment_service.approve(payment.id, admin_id=1)
        with pytest.raises(PaymentError):
            await payment_service.reject(payment.id, admin_id=1)

    async def test_rejected_payment_can_be_retried(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        """Rad etilgandan keyin foydalanuvchi yangi chek yubora olishi kerak."""
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.attach_receipt(payment.id, file_id="P1")
        await payment_service.reject(payment.id, admin_id=1)
        updated = await payment_service.attach_receipt(payment.id, file_id="P2")
        assert updated.status == PaymentStatus.AWAITING_REVIEW


class TestReceiptRetention:
    async def test_old_receipts_are_purged(
        self,
        payment_service: PaymentService,
        settings_service: SettingsService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Chek — shaxsiy ma'lumot, belgilangan muddatdan keyin saqlanmasligi kerak."""
        await settings_service.set("payments.p2p_receipt_retention_days", 30)
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.attach_receipt(payment.id, file_id="ESKI-CHEK")

        async with session_factory() as session:
            row = await session.get(Payment, payment.id)
            assert row is not None
            row.created_at = datetime.now(UTC) - timedelta(days=45)
            await session.commit()

        assert await payment_service.purge_old_receipts() == 1
        async with session_factory() as session:
            row = await session.get(Payment, payment.id)
        assert row is not None and row.receipt_file_id is None

    async def test_recent_receipts_are_kept(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)
        await payment_service.attach_receipt(payment.id, file_id="YANGI")
        assert await payment_service.purge_old_receipts() == 0


class TestP2PInstructions:
    async def test_card_details_come_from_settings(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.p2p_card_number", "8600 1234 5678 9012")
        await settings_service.set("payments.p2p_card_holder", "S. NARZULLAYEV")
        card, holder = await payment_service.p2p_instructions()
        assert card == "8600 1234 5678 9012"
        assert holder == "S. NARZULLAYEV"

    async def test_empty_when_unconfigured(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.p2p_card_number", "")
        card, holder = await payment_service.p2p_instructions()
        assert card == ""
        assert holder == ""


class TestUnconfiguredMethodsHidden:
    """Sozlanmagan usul ko'rsatilmaydi ham, qabul qilinmaydi ham.

    Reyestr sukuti to'rtala usulni yoqadi, ammo click/payme/p2p secretlari
    bo'sh. Filtrsiz foydalanuvchi "Click" ni tanlab, buzilgan oqimga tushardi.
    """

    async def test_unconfigured_leaves_only_stars(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        """Reyestr to'rtala usulni yoqadi, lekin secretlar bo'sh — faqat stars qoladi."""
        await settings_service.set("payments.p2p_card_number", "")
        quote = await payment_service.quote()
        assert quote.methods == ("stars",)

    async def test_click_appears_once_secret_is_set(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.click_secret", "SECRET-123")
        quote = await payment_service.quote()
        assert "click" in quote.methods

    async def test_p2p_appears_once_card_is_set(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.p2p_card_number", "8600 1234 5678 9012")
        quote = await payment_service.quote()
        assert "p2p_card" in quote.methods

    async def test_whitespace_only_secret_does_not_enable(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("payments.payme_secret", "   ")
        quote = await payment_service.quote()
        assert "payme" not in quote.methods

    async def test_disabled_method_stays_hidden_even_when_configured(
        self, payment_service: PaymentService, settings_service: SettingsService
    ) -> None:
        """Admin usulni ro'yxatdan olib tashlasa, secret bor bo'lsa ham chiqmaydi."""
        await settings_service.set("payments.click_secret", "SECRET-123")
        await settings_service.set("payments.methods_enabled", ["stars"])
        quote = await payment_service.quote()
        assert quote.methods == ("stars",)

    async def test_creating_unconfigured_payment_is_rejected(
        self, payment_service: PaymentService, user_service: UserService
    ) -> None:
        """Klaviaturani chetlab o'tib so'rov yuborilsa ham rad etiladi.

        `click_secret` bo'sh — demak to'lov yaratilsa ham yakunlanmasdi.
        """
        user = await user_service.get_or_create(TG_ID)
        with pytest.raises(PaymentError):
            await payment_service.create(user_id=user.id, provider="click")

    async def test_configured_payment_is_accepted(
        self,
        payment_service: PaymentService,
        settings_service: SettingsService,
        user_service: UserService,
    ) -> None:
        await settings_service.set("payments.click_secret", "SECRET-123")
        user = await user_service.get_or_create(TG_ID)
        payment = await payment_service.create(user_id=user.id, provider="click")
        assert payment.provider == "click"
