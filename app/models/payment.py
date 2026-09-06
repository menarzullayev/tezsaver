"""To'lovlar — Stars (bot ichida) va Click/Payme/P2P (tashqi sahifada)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, BigIntPk, TimestampMixin


class PaymentProvider(StrEnum):
    STARS = "stars"
    CLICK = "click"
    PAYME = "payme"
    P2P_CARD = "p2p_card"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    AWAITING_REVIEW = "awaiting_review"  # P2P: chek yuborildi, admin ko'rishi kerak
    PAID = "paid"
    REJECTED = "rejected"
    REFUNDED = "refunded"


class PaymentPurpose(StrEnum):
    PRO_SUBSCRIPTION = "pro_subscription"
    SPONSOR_PLACEMENT = "sponsor_placement"
    PAID_MEDIA = "paid_media"  # bitta fayl Stars evaziga ochildi


class Payment(Base, TimestampMixin):
    """Har qanday to'lov yozuvi.

    Telegram siyosati bo'yicha bot **ichida** faqat `stars` ishlatiladi;
    qolgan usullar tashqi sahifada bajariladi (ADR-003).
    """

    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_status_provider", "status", "provider"),
        Index("ix_payments_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sponsor_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sponsors.id", ondelete="SET NULL"), nullable=True
    )

    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default=PaymentStatus.PENDING, nullable=False)

    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)

    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    # `telegram_payment_charge_id` — `refundStarPayment` uchun yagona kalit.
    # `external_id` dan alohida: u pullik media payload'ini saqlaydi, ya'ni
    # ikkalasini bir ustunga qo'ysak `by_external_id` ikki nom maydonini
    # aralashtirgan bo'lardi. Bo'sh qiymat "qaytarib bo'lmaydi" degani —
    # pullik media xaridida Telegram charge id umuman bermaydi.
    charge_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    # Takrorlanuvchi obunami. Pulni qaytarish obunani ham to'xtatishi kerak,
    # aks holda foydalanuvchidan keyingi oy yana pul yechiladi. Buni
    # `charge_id` dan bilib bo'lmaydi — Telegram ikkalasiga bir xil ko'rinish
    # beradi, farqni faqat to'lov kelganda aytadi (`is_recurring`).
    is_subscription: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    receipt_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
