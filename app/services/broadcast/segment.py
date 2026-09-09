"""Auditoriya segmentatsiyasi."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

from sqlalchemy import Select, func, select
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


def audience_stmt(
    segment: Segment, *, include_pro: bool = False, now: datetime | None = None
) -> Select[Any]:
    """Segment bo'yicha tanlov — sanash uchun ham, o'qish uchun ham bir manba."""
    moment = now or datetime.now(UTC)
    stmt = select(User.id, User.tg_id, User).select_from(User)
    stmt = segment.apply(stmt, now=moment)
    if not include_pro:
        active_pro = select(Subscription.user_id).where(
            Subscription.status == SubscriptionStatus.ACTIVE,
            Subscription.expires_at > moment,
        )
        stmt = stmt.where(User.id.not_in(active_pro))
    return stmt


async def audience_query(
    session: AsyncSession,
    segment: Segment,
    *,
    include_pro: bool = False,
    now: datetime | None = None,
) -> list[tuple[int, int, User]]:
    """Segment bo'yicha `(user_id, tg_id, user)` ro'yxati.

    HAMMASINI xotiraga yuklaydi. Bir million foydalanuvchida bu 3 GB
    (o'lchangan), shuning uchun tarqatish sikli `audience_batches` dan
    foydalanadi; bu funksiya ko'rib chiqish va testlar uchun qoladi.
    """
    rows = (await session.execute(audience_stmt(segment, include_pro=include_pro, now=now))).all()
    return [(int(uid), int(tgid), user) for uid, tgid, user in rows]


async def audience_batches(
    session: AsyncSession,
    segment: Segment,
    *,
    include_pro: bool = False,
    now: datetime | None = None,
    size: int = 1000,
) -> AsyncIterator[list[tuple[int, int, User]]]:
    """Auditoriyani bo'lak-bo'lak beradi — xotira auditoriyaga bog'liq emas.

    Kalit bo'yicha sahifalash (`id > oxirgi`) ishlatiladi: `OFFSET` million
    qatorda har sahifada sekinlashib boradi.
    """
    last = 0
    while True:
        page = await audience_page(
            session, segment, include_pro=include_pro, now=now, after=last, size=size
        )
        if not page:
            return
        yield page
        last = page[-1][0]


async def audience_page(
    session: AsyncSession,
    segment: Segment,
    *,
    include_pro: bool = False,
    now: datetime | None = None,
    after: int = 0,
    size: int = 1000,
) -> list[tuple[int, int, User]]:
    """Bitta sahifani qaytaradi (`id > after`).

    Generator emas, oddiy korutina — chaqiruvchi sessiyani sahifalar
    ORASIDA ushlab turmasligi uchun. `audience_chunks` aynan shundan
    foydalanadi: tarqatish soatlab davom etishi mumkin va butun shu vaqt
    davomida havzadan bitta ulanishni band qilib turish ortiqcha.
    """
    stmt = (
        audience_stmt(segment, include_pro=include_pro, now=now)
        .where(User.id > after)
        .order_by(User.id)
        .limit(size)
    )
    rows = (await session.execute(stmt)).all()
    return [(int(uid), int(tgid), user) for uid, tgid, user in rows]


async def audience_count(
    session: AsyncSession,
    segment: Segment,
    *,
    include_pro: bool = False,
    now: datetime | None = None,
) -> int:
    """Auditoriya hajmi — bazada sanaladi.

    Ilgari butun ro'yxatni yuklab `len()` olardi: reklama menyusini ochish
    uchun 33 soniya va 3 GB (bir million foydalanuvchida o'lchangan).
    Telegram callback javobini ~10 soniya kutadi, ya'ni menyu umuman
    ochilmasdi.
    """
    inner = audience_stmt(segment, include_pro=include_pro, now=now).subquery()
    return int(await session.scalar(select(func.count()).select_from(inner)) or 0)
