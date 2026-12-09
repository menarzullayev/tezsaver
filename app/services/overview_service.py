"""Admin uchun umumiy manzara.

Bitta ekranda javob berilishi kerak bo'lgan savollar: nechta odam ishlatadi,
kuniga nechta yuklash bo'ladi, pul qayerdan keladi. Uchalasi uch xil jadvalda
yotadi, shuning uchun yig'ish shu yerda — handler'da SQL bo'lmaydi.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from app.models.stats import StatsSnapshot
from app.modules.download.infrastructure.model import Download, DownloadStatus
from app.modules.payments.infrastructure.model import Payment, PaymentProvider, PaymentStatus
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.model import Placement, PlacementStatus
from app.modules.users.infrastructure.model import User

logger = structlog.get_logger(__name__)

__all__ = ["AdminOverview", "OverviewService"]

#: Jadvalda doim bitta qator: panel faqat oxirgi holatni ko'rsatadi.
_SNAPSHOT_ID = 1


@dataclass(frozen=True, slots=True)
class AdminOverview:
    """Admin paneli uchun yig'ilgan ko'rsatkichlar."""

    users_total: int
    users_active: int
    active_window_days: int
    downloads_today: int
    downloads_week: int
    downloads_total: int
    stars_earned: int
    sponsor_income: int
    #: Eng ko'p yuklangan platformalar: nomi -> soni.
    platforms: dict[str, int]
    #: Foydalanuvchilar tili: kodi -> soni. Homiyga "auditoriya kim" javobi.
    languages: dict[str, int]
    #: Eng faol soatlar (UTC): soat -> yuklashlar soni.
    peak_hours: dict[int, int]
    #: Muvaffaqiyatsiz yuklashlar soni (butun tarix).
    downloads_failed: int
    #: Yuklab olingan, lekin foydalanuvchiga yetib bormagan fayllar.
    downloads_undelivered: int
    #: Eng ko'p uchragan xato kalitlari: kalit -> soni.
    top_errors: dict[str, int]

    @property
    def downloads_per_day(self) -> float:
        """Haftalik o'rtacha — homiyga aytiladigan raqam shu."""
        return self.downloads_week / 7

    @property
    def success_rate(self) -> float:
        """Muvaffaqiyatli yuklashlar ulushi (0..1).

        Urinish bo'lmasa 1.0 qaytadi: nol bo'linish o'rniga "hammasi joyida"
        deyish panelda tushunarliroq.
        """
        attempts = self.downloads_total + self.downloads_failed + self.downloads_undelivered
        return self.downloads_total / attempts if attempts else 1.0


class OverviewService:
    """Admin panelidagi raqamlarni yig'adi (faqat o'qish)."""

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], settings: SettingsService
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    @staticmethod
    async def _counted(
        session: AsyncSession, column: Any, *where: Any, limit: int
    ) -> list[tuple[Any, int]]:
        """`column` bo'yicha guruhlab, eng ko'plarini qaytaradi."""
        query = select(column, func.count().label("n"))
        for clause in where:
            query = query.where(clause)
        query = query.group_by(column).order_by(func.count().desc()).limit(limit)
        return [(value, int(count)) for value, count in (await session.execute(query)).all()]

    async def _top(
        self, session: AsyncSession, column: Any, *where: Any, limit: int = 5
    ) -> dict[str, int]:
        """Nom -> soni ko'rinishidagi taqsimot (bo'sh qiymatlar tashlanadi)."""
        rows = await self._counted(session, column, *where, limit=limit)
        return {str(value): count for value, count in rows if value}

    async def compute(self) -> AdminOverview:
        """Barcha ko'rsatkichlarni bazadan JONLI hisoblaydi.

        Bu og'ir yo'l: 2026-09-10 o'lchovida 30M yuklashda 133 soniya
        (`docs/10-operations/miqyos.md`). Panel uni to'g'ridan-to'g'ri
        chaqirmaydi — `collect()` orqali `stats_snapshot` dan o'qiydi,
        jadvalni esa kunlik tozalash taymeri `refresh()` bilan yangilaydi.
        """
        window_days = await self._settings.get_int("ui.active_window_days")
        now = datetime.now(UTC)
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)
        active_since = now - timedelta(days=window_days)

        async with self._session_factory() as session:

            async def count(model: type, *where: ColumnElement[bool]) -> int:
                query = select(func.count()).select_from(model)
                for clause in where:
                    query = query.where(clause)
                return int(await session.scalar(query) or 0)

            done = Download.status == DownloadStatus.DONE
            return AdminOverview(
                # Bloklaganlar ikkala raqamdan ham chiqariladi: ularga na
                # reklama yetadi, na ular homiyga sotiladigan auditoriya.
                users_total=await count(User, User.is_blocked.is_(False)),
                users_active=await count(
                    User, User.is_blocked.is_(False), User.last_seen_at >= active_since
                ),
                active_window_days=window_days,
                downloads_today=await count(Download, done, Download.created_at >= day_ago),
                downloads_week=await count(Download, done, Download.created_at >= week_ago),
                downloads_total=await count(Download, done),
                stars_earned=int(
                    await session.scalar(
                        select(func.coalesce(func.sum(Payment.amount), 0)).where(
                            Payment.status == PaymentStatus.PAID,
                            Payment.provider == PaymentProvider.STARS,
                        )
                    )
                    or 0
                ),
                # Bekor qilinganlar hisobga olinmaydi: to'langan va ishlayotgan
                # slotlar homiy bilan tuzilgan haqiqiy shartnomalar.
                platforms=await self._top(session, Download.platform, done, limit=5),
                languages=await self._top(session, User.language, User.is_blocked.is_(False)),
                peak_hours={
                    int(hour): int(count)
                    for hour, count in await self._counted(
                        session, extract("hour", Download.created_at), done, limit=3
                    )
                },
                # Xatolar `done` filtridan tashqarida: ilgari panel faqat
                # muvaffaqiyatlilarni sanardi, ya'ni butunlay buzilgan
                # platforma ham ko'rsatkichlarda ko'rinmasdi.
                downloads_failed=await count(Download, Download.status == DownloadStatus.FAILED),
                downloads_undelivered=await count(
                    Download, Download.status == DownloadStatus.UNDELIVERED
                ),
                top_errors={
                    str(key): int(number)
                    for key, number in await self._counted(
                        session,
                        Download.error_key,
                        Download.status.in_([DownloadStatus.FAILED, DownloadStatus.UNDELIVERED]),
                        Download.error_key.is_not(None),
                        limit=3,
                    )
                },
                sponsor_income=int(
                    await session.scalar(
                        select(func.coalesce(func.sum(Placement.fee), 0)).where(
                            Placement.status != PlacementStatus.CANCELLED
                        )
                    )
                    or 0
                ),
            )

    async def refresh(self) -> AdminOverview:
        """Raqamlarni qayta hisoblab `stats_snapshot` ga yozadi.

        Kunlik tozalash taymeri (`python -m app.maintenance`) chaqiradi.
        Hisoblash necha soniya olgani ham saqlanadi — `collect()` shunga
        qarab jonli hisoblash yoki nusxa o'qish orasida tanlaydi.
        """
        started = time.perf_counter()
        overview = await self.compute()
        elapsed = time.perf_counter() - started
        payload = asdict(overview)
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            row = await session.get(StatsSnapshot, _SNAPSHOT_ID)
            if row is None:
                session.add(
                    StatsSnapshot(
                        id=_SNAPSHOT_ID,
                        payload=payload,
                        computed_at=now,
                        compute_seconds=elapsed,
                    )
                )
            else:
                row.payload = payload
                row.computed_at = now
                row.compute_seconds = elapsed
            await session.commit()
        return overview

    async def collect(self) -> tuple[AdminOverview, datetime | None]:
        """Panel uchun raqamlar va ular qachon hisoblangani.

        Ikki holat orasida **o'lchangan vaqt** bo'yicha tanlanadi:

        * oxirgi hisoblash `ui.stats_live_max_seconds` dan tez bo'lgan —
          jonli hisoblanadi, ya'ni kichik o'rnatishda panel har doim
          yangi (4 foydalanuvchili bazada bu millisekundlar);
        * sekin bo'lgan — taymer yozgan nusxa qaytariladi, chunki jonli
          hisoblash Telegram javob kutish muddatiga sig'maydi (30M
          yuklashda 133 soniya).

        `None` qaytgan sana "hozir hisoblandi" degani.

        Saqlangan nusxa `AdminOverview` ning **eski** shakli bo'lishi
        mumkin: relizda yangi ko'rsatkich qo'shilsa, taymer nusxani
        yangilaguncha (kuniga bir marta) panel `TypeError` bilan
        yiqilardi. Shu sababli nomuvofiq nusxa jimgina tashlanadi va
        raqamlar qaytadan hisoblanadi.
        """
        limit = await self._settings.get_float("ui.stats_live_max_seconds")
        async with self._session_factory() as session:
            row = await session.get(StatsSnapshot, _SNAPSHOT_ID)
            if row is not None and row.compute_seconds > limit:
                stamp = row.computed_at
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=UTC)
                try:
                    return AdminOverview(**row.payload), stamp
                except TypeError:
                    logger.info("panel_snapshot_outdated_recomputing")
        return await self.refresh(), None
