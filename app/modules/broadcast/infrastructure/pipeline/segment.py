"""Auditoriya segmentatsiyasi."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.download.infrastructure.model import Download, DownloadStatus
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User

#: `apply` kiruvchi tanlov turini o'zgartirmasdan qaytaradi.
_SelectT = TypeVar("_SelectT", bound=Select[Any, Any, Any])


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

        Qator shakli ahamiyatsiz — faqat filtr qo'shiladi, shuning uchun
        kiruvchi tur o'zgarmasdan qaytariladi.

        `downloads` ga tayanadigan ikki filtr (`platform`, `active_within_days`)
        `IN (SELECT DISTINCT …)` emas, **aniq `JOIN`** orqali yoziladi.
        2026-09-10 da 30M yuklashda o'lchandi:

        | filtr | `IN (DISTINCT)` | `EXISTS` | `JOIN` |
        | --- | --- | --- | --- |
        | `platform` | 61.4 s | 57.6 s | **25.6 s** |
        | `active_within_days` | 23.9 s | 23.7 s | **4.4 s** |

        `EXISTS` yordam bermadi: MySQL 8 uni ham, `IN` ni ham bir xil
        semi-join'ga (`FirstMatch`) aylantiradi. `JOIN` esa optimizatorni
        guruhlangan hosila jadval yo'liga majburlaydi.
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
                .group_by(Download.user_id)
                .subquery()
            )
            stmt = stmt.join(active, User.id == active.c.user_id)
        if self.platform:
            platform_users = (
                select(Download.user_id)
                .where(Download.platform == self.platform, Download.status == DownloadStatus.DONE)
                .group_by(Download.user_id)
                .subquery()
            )
            stmt = stmt.join(platform_users, User.id == platform_users.c.user_id)
        return stmt


def audience_stmt(
    segment: Segment, *, include_pro: bool = False, now: datetime | None = None
) -> Select[int, int, User]:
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
    (o'lchangan), shuning uchun tarqatish sikli `audience_page` dan
    sahifa-sahifa o'qiydi; bu funksiya ko'rib chiqish va testlar uchun
    qoladi.
    """
    rows = (await session.execute(audience_stmt(segment, include_pro=include_pro, now=now))).all()
    return [(int(uid), int(tgid), user) for uid, tgid, user in rows]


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
