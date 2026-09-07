"""Auditoriya segmentatsiyasi."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.media import Download, DownloadStatus
from app.models.user import Subscription, SubscriptionStatus, User

#: `apply` kiruvchi tanlov turini o'zgartirmasdan qaytaradi.
_SelectT = TypeVar("_SelectT", bound=Select)


@dataclass(slots=True)
class Segment:
    """Filtr parametrlari — JSON sifatida kampaniyada saqlanadi."""

    language: str | None = None
    active_within_days: int | None = None
    platform: str | None = None
    has_referrals: bool | None = None
    utm_source: str | None = None

    @classmethod
    def from_json(cls, raw: str) -> Segment:
        if not raw or raw == "{}":
            return cls()
        data = json.loads(raw)
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def to_json(self) -> str:
        return json.dumps({k: v for k, v in asdict(self).items() if v is not None})

    def apply(self, stmt: _SelectT, *, now: datetime | None = None) -> _SelectT:
        """Tanlovga filtrlarni qo'shadi.

        Qator shakli ahamiyatsiz — faqat `where` bandlari qo'shiladi, shuning
        uchun kiruvchi tur o'zgarmasdan qaytariladi.
        """
        moment = now or datetime.now(UTC)
        stmt = stmt.where(User.is_blocked.is_(False), User.ads_opt_out.is_(False))

        if self.language:
            stmt = stmt.where(User.language == self.language)
        if self.utm_source:
            stmt = stmt.where(User.utm_source == self.utm_source)
        if self.has_referrals is True:
            inviter_ids = select(User.invited_by).where(User.invited_by.is_not(None)).distinct()
            stmt = stmt.where(User.id.in_(inviter_ids))
        elif self.has_referrals is False:
            inviter_ids = select(User.invited_by).where(User.invited_by.is_not(None)).distinct()
            stmt = stmt.where(User.id.not_in(inviter_ids))
        if self.active_within_days:
            cutoff = moment - timedelta(days=self.active_within_days)
            active = (
                select(Download.user_id)
                .where(Download.status == DownloadStatus.DONE, Download.created_at >= cutoff)
                .distinct()
            )
            stmt = stmt.where(User.id.in_(active))
        if self.platform:
            platform_users = (
                select(Download.user_id)
                .where(Download.platform == self.platform, Download.status == DownloadStatus.DONE)
                .distinct()
            )
            stmt = stmt.where(User.id.in_(platform_users))
        return stmt


async def audience_query(
    session: AsyncSession,
    segment: Segment,
    *,
    include_pro: bool = False,
    now: datetime | None = None,
) -> list[tuple[int, int, User]]:
    """Segment bo'yicha `(user_id, tg_id, user)` ro'yxati."""
    moment = now or datetime.now(UTC)
    stmt = select(User.id, User.tg_id, User).select_from(User)
    stmt = segment.apply(stmt, now=moment)

    if not include_pro:
        active_pro = select(Subscription.user_id).where(
            Subscription.status == SubscriptionStatus.ACTIVE,
            Subscription.expires_at > moment,
        )
        stmt = stmt.where(User.id.not_in(active_pro))

    rows = (await session.execute(stmt)).all()
    return [(int(uid), int(tgid), user) for uid, tgid, user in rows]


async def audience_count(
    session: AsyncSession, segment: Segment, *, include_pro: bool = False
) -> int:
    rows = await audience_query(session, segment, include_pro=include_pro)
    return len(rows)
