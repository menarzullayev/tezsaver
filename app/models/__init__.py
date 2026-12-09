"""Barcha ORM modellari.

Alembic va `Base.metadata` to'liq bo'lishi uchun modellar shu yerda
import qilinadi.
"""

from app.models.stats import StatsSnapshot
from app.modules.broadcast.infrastructure.model import (
    BroadcastCampaign,
    BroadcastClick,
    BroadcastDelivery,
    BroadcastDraft,
    BroadcastTrigger,
    CampaignStatus,
    ContentType,
    DeliveryStatus,
    RecurringKind,
    TriggerKind,
)
from app.modules.download.infrastructure.model import Download, DownloadStatus, MediaCache
from app.modules.payments.infrastructure.model import (
    Payment,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
)
from app.modules.settings.infrastructure.model import Setting
from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    Sponsor,
    SponsorChannel,
    SubEvent,
)
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User
from app.shared.core.orm import Base, TimestampMixin, utcnow

__all__ = [
    "Base",
    "BroadcastCampaign",
    "BroadcastClick",
    "BroadcastDelivery",
    "BroadcastDraft",
    "BroadcastTrigger",
    "CampaignStatus",
    "ContentType",
    "DeliveryStatus",
    "Download",
    "DownloadStatus",
    "MediaCache",
    "Payment",
    "PaymentProvider",
    "PaymentPurpose",
    "PaymentStatus",
    "Placement",
    "PlacementStatus",
    "RecurringKind",
    "Setting",
    "Sponsor",
    "SponsorChannel",
    "StatsSnapshot",
    "SubEvent",
    "Subscription",
    "SubscriptionStatus",
    "TimestampMixin",
    "TriggerKind",
    "User",
    "utcnow",
]
