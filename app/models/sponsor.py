"""Homiy kanallar — asosiy daromad manbai.

Hisob-kitob **slot ijarasi** modelida (ADR-002): homiy `N` kunlik slot uchun
bir marta to'laydi, nechta obunachi kelgani narxga ta'sir qilmaydi.
`SubEvent` faqat hisobot uchun yoziladi — homiy nima olganini ko'rmasa,
slotni uzaytirmaydi.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigIntPk, TimestampMixin


class PlacementStatus(StrEnum):
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class Sponsor(Base, TimestampMixin):
    """To'lovchi mijoz."""

    __tablename__ = "sponsors"

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    contact: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    channels: Mapped[list[SponsorChannel]] = relationship(
        back_populates="sponsor", cascade="all, delete-orphan", lazy="selectin"
    )


class SponsorChannel(Base, TimestampMixin):
    """Targ'ib qilinadigan Telegram kanali."""

    __tablename__ = "sponsor_channels"

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    sponsor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sponsors.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    invite_link: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Kanal "kirish so'rovi bilan" rejimida bo'lsa, foydalanuvchi havolani
    # bosgach a'zo bo'lmaydi — so'rov navbatga tushadi. Uni hech kim
    # tasdiqlamasa gate hech qachon o'tmaydi, ya'ni bunday kanalda homiy
    # slotini sotib bo'lmaydi. Bayroq yoqilganda so'rovni bot tasdiqlaydi.
    auto_approve: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )

    sponsor: Mapped[Sponsor] = relationship(back_populates="channels")
    placements: Mapped[list[Placement]] = relationship(
        back_populates="channel", cascade="all, delete-orphan", lazy="selectin"
    )


class Placement(Base, TimestampMixin):
    """Slot ijarasi: kanal gate'da `starts_at`..`ends_at` oralig'ida ko'rsatiladi."""

    __tablename__ = "placements"
    __table_args__ = (Index("ix_placements_window", "status", "starts_at", "ends_at"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    channel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sponsor_channels.id", ondelete="CASCADE"), nullable=False
    )
    slot_no: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fee: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="UZS", nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=PlacementStatus.SCHEDULED, nullable=False
    )

    channel: Mapped[SponsorChannel] = relationship(back_populates="placements")


class SubEvent(Base, TimestampMixin):
    """Obuna hodisasi — **faqat hisobot uchun**, hisob-kitobga ta'sir qilmaydi.

    Bir foydalanuvchi + bir `Placement` uchun bir marta yoziladi.
    """

    __tablename__ = "sub_events"
    __table_args__ = (UniqueConstraint("placement_id", "user_id", name="sub_event_identity"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    placement_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("placements.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Kanaldan chiqib ketgan vaqt. `None` — hozir ham obuna. Yozuv o'chirilmaydi:
    # homiyga "hozir nechta" va "jami nechta bo'lgan" ikkalasi ham kerak, va
    # ikkinchisisiz kampaniya samarasini o'lchab bo'lmaydi.
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
