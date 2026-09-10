"""Broadcast kampaniyalari, yetkazish jurnali va triggerlar."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, BigIntPk, TimestampMixin


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ContentType(StrEnum):
    TEXT = "text"
    COPY = "copy"


class DeliveryStatus(StrEnum):
    SENT = "sent"
    SKIPPED_LIMIT = "skipped_limit"
    SKIPPED_WEEKLY = "skipped_weekly"
    SKIPPED_QUIET = "skipped_quiet"
    SKIPPED_OPTOUT = "skipped_optout"
    BLOCKED = "blocked"
    FAILED = "failed"
    AB_VARIANT = "ab_variant"


class RecurringKind(StrEnum):
    NONE = "none"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class TriggerKind(StrEnum):
    INACTIVE_DAYS = "inactive_days"
    NO_DOWNLOAD_HOURS = "no_download_hours"
    LIMIT_REACHED = "limit_reached"
    PRO_EXPIRING_DAYS = "pro_expiring_days"


class BroadcastCampaign(Base, TimestampMixin):
    """Bitta tarqatish kampaniyasi yoki reja."""

    __tablename__ = "broadcast_campaigns"
    __table_args__ = (Index("ix_broadcast_campaigns_status", "status"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(16), default=CampaignStatus.DRAFT, nullable=False)
    created_by_tg_id: Mapped[int] = mapped_column(BigInteger, nullable=False)

    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    segment_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    content_type: Mapped[str] = mapped_column(String(8), default=ContentType.TEXT, nullable=False)
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    copy_from_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    copy_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reply_markup_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    variant_a_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    variant_b_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ab_sample_pct: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    ab_winner: Mapped[str | None] = mapped_column(String(1), nullable=True)

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recurring: Mapped[str] = mapped_column(String(16), default=RecurringKind.NONE, nullable=False)
    recurring_next_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    is_test: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    include_pro: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    skip_frequency_cap: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_limit: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_weekly: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_quiet: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_optout: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BroadcastDelivery(Base, TimestampMixin):
    """Har bir qabul qiluvchi bo'yicha yetkazish natijasi."""

    __tablename__ = "broadcast_deliveries"
    __table_args__ = (
        Index("ix_broadcast_deliveries_campaign", "campaign_id"),
        # Kunlik tozalash (`purge_old_deliveries`) shu ustun bo'yicha
        # tanlaydi; indekssiz u butun jadvalni skan qilardi.
        Index("ix_broadcast_deliveries_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("broadcast_campaigns.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    tg_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    ab_variant: Mapped[str | None] = mapped_column(String(1), nullable=True)
    error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class BroadcastDraft(Base, TimestampMixin):
    """Saqlangan draft yoki shablon."""

    __tablename__ = "broadcast_drafts"

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_template: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    segment_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    reply_markup_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_tg_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


class BroadcastClick(Base, TimestampMixin):
    """Kampaniya tugmasi bosilishi."""

    __tablename__ = "broadcast_clicks"
    __table_args__ = (Index("ix_broadcast_clicks_campaign", "campaign_id"),)

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("broadcast_campaigns.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)


class BroadcastTrigger(Base, TimestampMixin):
    """Avtomatik drip/trigger qoidasi."""

    __tablename__ = "broadcast_triggers"

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    campaign_template_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("broadcast_drafts.id", ondelete="SET NULL"), nullable=True
    )
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
