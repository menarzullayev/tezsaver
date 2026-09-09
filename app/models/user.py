"""Foydalanuvchi va uning PRO obunasi."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigIntPk, TimestampMixin


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class User(Base, TimestampMixin):
    """Telegram foydalanuvchisi."""

    __tablename__ = "users"
    #: Reklama segmentlari va til statistikasi shu ustunlar bo'yicha
    #: guruhlanadi. Indekssiz bu bir million qatorli to'liq skanerlash
    #: edi (o'lchangan: 326 ms, `Using temporary`).
    __table_args__ = (Index("ix_users_language_blocked", "language", "is_blocked"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(256), nullable=True)

    #: Foydalanuvchi O'ZI tanlagan til.
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    #: Telegram ilovasining tili (`ru-RU` kabi bo'lsa ham xom holida).
    #:
    #: Tanlov emas — kuzatuv. Ikkisi ajratilgani uchun "klienti tojikcha,
    #: lekin o'zbekchani tanlagan" degan savolga javob berish mumkin: yangi
    #: til kimga kerakligini taxmin bilan emas, raqam bilan hal qilamiz.
    client_language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    preferred_quality: Mapped[str | None] = mapped_column(String(16), nullable=True)

    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ads_opt_out: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    utm_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Kim taklif qilgan (`users.id`). Faqat birinchi `/start` da yoziladi va
    # keyin o'zgarmaydi — aks holda bir odam bir necha marta "yangi taklif"
    # bo'lib hisoblanardi.
    invited_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    subscriptions: Mapped[list[Subscription]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User tg_id={self.tg_id}>"


class Subscription(Base, TimestampMixin):
    """PRO obuna. Gate va reklamani o'chiradi, limitlarni ko'taradi (ADR-013)."""

    __tablename__ = "subscriptions"
    __table_args__ = (Index("ix_subscriptions_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default=SubscriptionStatus.ACTIVE, nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("payments.id", ondelete="SET NULL"), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="subscriptions")
