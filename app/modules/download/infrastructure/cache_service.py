"""`file_id` keshi.

Raqobatchilar tahlili ko'rsatdiki, bozor yetakchilari ikki kun oldin
yuklangan faylni qayta yuklamasdan, `file_id` orqali ~1 soniyada qaytaradi
(`docs/research/bot-testlari.md`). Kesh hit'da yt-dlp umuman ishga tushmaydi:
disk band bo'lmaydi, protsessor yuklanmaydi va fayl hajmi chegarasi ham
muammo bo'lmaydi.

Keshning yoqilgani va yozuv muddati sozlamalardan dinamik o'qiladi.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from redis.asyncio import Redis
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.model import MediaCache
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.db import session_scope

logger = structlog.get_logger(__name__)

#: Bitta tranzaksiyada o'chiriladigan qator soni. Biznes qiymati emas —
#: undo log va qulf muddatini cheklaydigan texnik parametr.
_PURGE_BATCH = 10_000

_HIT_KEY = "cache:stats:hits"
_MISS_KEY = "cache:stats:misses"


@dataclass(frozen=True, slots=True)
class CachedMedia:
    """Keshdan topilgan media (ORM obyektidan ajratilgan, sessiyaga bog'liq emas)."""

    file_id: str
    file_unique_id: str | None
    file_size: int | None
    media_type: str
    title: str | None
    duration_s: int | None
    hits: int
    item_index: int = 0
    uploader: str | None = None
    uploader_id: str | None = None
    thumbnail_url: str | None = None
    view_count: int | None = None
    description: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    authors: tuple[str, ...] = ()


def _split_authors(value: str | None) -> tuple[str, ...]:
    """`media_cache.authors` ustunidagi (vergul bilan) mualliflar."""
    return tuple(value.split(",")) if value else ()


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Kesh samaradorligi."""

    hits: int
    misses: int
    entries: int

    @property
    def hit_rate(self) -> float:
        """0.0..1.0 oralig'idagi kesh hit nisbati."""
        total = self.hits + self.misses
        return self.hits / total if total else 0.0


class CacheService:
    """`(platforma, media_id, sifat) -> file_id` keshini boshqaradi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        redis: Redis | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._redis = redis

    async def lookup(
        self,
        platform: str,
        media_id: str,
        quality: str,
        *,
        item_index: int = 0,
        is_paid: bool = False,
    ) -> CachedMedia | None:
        """Keshdan qidiradi. Topilmasa yoki kesh o'chirilgan bo'lsa `None`.

        Topilganda `hits` oshiriladi va `last_used_at` yangilanadi — bu
        ma'lumot keyinchalik eskirgan yozuvlarni tozalash uchun kerak.

        `is_paid` bepul va pullik nusxalarni ajratadi: bepul so'rov sotilgan
        faylni hech qachon ko'rmaydi, aks holda birinchi xaridordan keyin
        fayl hammaga bepul tarqalardi.
        """
        if not await self._settings.get_bool("cache.enabled"):
            return None

        async with self._session_factory() as session:
            row = await self._select(session, platform, media_id, quality, item_index, is_paid)
            if row is None:
                await self._count_miss()
                return None

            if await self._is_expired(row):
                await self._count_miss()
                return None

            await session.execute(
                update(MediaCache)
                .where(MediaCache.id == row.id)
                .values(hits=MediaCache.hits + 1, last_used_at=datetime.now(UTC))
            )
            await session.commit()

        await self._count_hit()
        return CachedMedia(
            file_id=row.file_id,
            file_unique_id=row.file_unique_id,
            file_size=row.file_size,
            media_type=row.media_type,
            title=row.title,
            duration_s=row.duration_s,
            uploader=row.uploader,
            uploader_id=row.uploader_id,
            thumbnail_url=row.thumbnail_url,
            view_count=row.view_count,
            description=row.description,
            like_count=row.like_count,
            comment_count=row.comment_count,
            authors=_split_authors(row.authors),
            hits=row.hits + 1,
            item_index=row.item_index,
        )

    async def lookup_any(self, platform: str, media_id: str) -> CachedMedia | None:
        """Sifatdan qat'i nazar keshdagi birinchi nusxani qaytaradi.

        Inline rejim uchun: u yerda javob 15 soniyada berilishi kerak, ya'ni
        yuklash mumkin emas va qaysi sifat borligi muhim emas — qaysi biri
        bo'lsa ham darhol yuborish kifoya.

        Sotilgan nusxalar chiqarib tashlanadi: ular pulga olingan va inline
        orqali bepul tarqalmasligi kerak.
        """
        if not await self._settings.get_bool("cache.enabled"):
            return None
        async with self._session_factory() as session:
            row = (
                await session.execute(
                    select(MediaCache)
                    .where(
                        MediaCache.platform == platform,
                        MediaCache.media_id == media_id,
                        MediaCache.is_paid.is_(False),
                        MediaCache.item_index == 0,
                    )
                    .order_by(MediaCache.last_used_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        if row is None or await self._is_expired(row):
            return None
        return CachedMedia(
            file_id=row.file_id,
            file_unique_id=row.file_unique_id,
            file_size=row.file_size,
            media_type=row.media_type,
            title=row.title,
            duration_s=row.duration_s,
            uploader=row.uploader,
            uploader_id=row.uploader_id,
            thumbnail_url=row.thumbnail_url,
            view_count=row.view_count,
            description=row.description,
            like_count=row.like_count,
            comment_count=row.comment_count,
            authors=_split_authors(row.authors),
            hits=row.hits,
            item_index=row.item_index,
        )

    async def lookup_group(
        self, platform: str, media_id: str, quality: str, *, is_paid: bool = False
    ) -> list[CachedMedia]:
        """Guruh (karusel) elementlarini tartib bo'yicha qaytaradi.

        Bo'sh ro'yxat = kesh miss (guruh hali yuklanmagan). Bir yoki undan
        ko'p element bo'lsa — hammasi keshda, qayta yuklash shart emas.
        """
        if not await self._settings.get_bool("cache.enabled"):
            return []

        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(MediaCache)
                        .where(
                            MediaCache.platform == platform,
                            MediaCache.media_id == media_id,
                            MediaCache.quality == quality,
                            MediaCache.is_paid == is_paid,
                        )
                        .order_by(MediaCache.item_index)
                    )
                )
                .scalars()
                .all()
            )
            # Muddat SHU YERDA ham tekshiriladi. 2026-09-10 gacha uni
            # faqat `lookup` va `lookup_any` bilardi, ya'ni `cache.ttl_days`
            # inline rejimda ishlar, oddiy yuklashda esa e'tiborsiz
            # qolardi: admin muddatni belgilasa ham eski yozuv baribir
            # berilardi va hech narsa uni o'chirmasdi.
            if rows and await self._is_expired(rows[0]):
                rows = []

            if not rows:
                await self._count_miss()
                return []

            for row in rows:
                row.hits += 1
                row.last_used_at = datetime.now(UTC)
            await session.commit()

        await self._count_hit()
        return [
            CachedMedia(
                file_id=row.file_id,
                file_unique_id=row.file_unique_id,
                file_size=row.file_size,
                media_type=row.media_type,
                title=row.title,
                duration_s=row.duration_s,
                uploader=row.uploader,
                uploader_id=row.uploader_id,
                thumbnail_url=row.thumbnail_url,
                view_count=row.view_count,
                description=row.description,
                like_count=row.like_count,
                comment_count=row.comment_count,
                authors=_split_authors(row.authors),
                hits=row.hits,
                item_index=row.item_index,
            )
            for row in rows
        ]

    async def store(
        self,
        *,
        platform: str,
        media_id: str,
        quality: str,
        item_index: int = 0,
        is_paid: bool = False,
        file_id: str,
        file_unique_id: str | None = None,
        file_size: int | None = None,
        media_type: str = "video",
        title: str | None = None,
        duration_s: int | None = None,
        uploader: str | None = None,
        uploader_id: str | None = None,
        thumbnail_url: str | None = None,
        view_count: int | None = None,
        description: str | None = None,
        like_count: int | None = None,
        comment_count: int | None = None,
        authors: tuple[str, ...] = (),
    ) -> None:
        """Keshga yozadi. Mavjud yozuv ustiga yoziladi (upsert)."""
        if not await self._settings.get_bool("cache.enabled"):
            return

        joined_authors = ",".join(authors) or None
        async with session_scope(self._session_factory) as session:
            existing = await self._select(session, platform, media_id, quality, item_index, is_paid)
            if existing is None:
                session.add(
                    MediaCache(
                        platform=platform,
                        media_id=media_id,
                        quality=quality,
                        item_index=item_index,
                        is_paid=is_paid,
                        file_id=file_id,
                        file_unique_id=file_unique_id,
                        file_size=file_size,
                        media_type=media_type,
                        title=title,
                        duration_s=duration_s,
                        uploader=uploader,
                        uploader_id=uploader_id,
                        thumbnail_url=thumbnail_url,
                        view_count=view_count,
                        description=description,
                        like_count=like_count,
                        comment_count=comment_count,
                        authors=joined_authors,
                        last_used_at=datetime.now(UTC),
                    )
                )
            else:
                existing.file_id = file_id
                existing.file_unique_id = file_unique_id
                existing.file_size = file_size
                existing.media_type = media_type
                existing.title = title
                existing.duration_s = duration_s
                existing.uploader = uploader
                existing.uploader_id = uploader_id
                existing.thumbnail_url = thumbnail_url
                existing.view_count = view_count
                existing.description = description
                existing.like_count = like_count
                existing.comment_count = comment_count
                existing.authors = joined_authors
                existing.last_used_at = datetime.now(UTC)

    async def invalidate(self, platform: str, media_id: str, quality: str | None = None) -> int:
        """Yozuvni o'chiradi (Telegram `file_id` ni rad etganda chaqiriladi).

        Args:
            quality: berilmasa, shu media uchun barcha sifatlar o'chiriladi.

        Returns:
            O'chirilgan yozuvlar soni.
        """
        async with session_scope(self._session_factory) as session:
            stmt = select(MediaCache).where(
                MediaCache.platform == platform, MediaCache.media_id == media_id
            )
            if quality is not None:
                stmt = stmt.where(MediaCache.quality == quality)
            rows = (await session.execute(stmt)).scalars().all()
            for row in rows:
                await session.delete(row)
        if rows:
            logger.info(
                "cache_entry_invalidated",
                platform=platform,
                media_id=media_id,
                rows_count=len(rows),
            )
        return len(rows)

    async def stats(self) -> CacheStats:
        """Kesh samaradorligi ko'rsatkichlari (admin paneli uchun)."""
        async with self._session_factory() as session:
            entries = await session.scalar(select(func.count()).select_from(MediaCache)) or 0
        hits = misses = 0
        if self._redis is not None:
            hits = int(await self._redis.get(_HIT_KEY) or 0)
            misses = int(await self._redis.get(_MISS_KEY) or 0)
        return CacheStats(hits=hits, misses=misses, entries=int(entries))

    async def purge_expired(self, *, batch: int = _PURGE_BATCH) -> int:
        """Muddati o'tgan yozuvlarni o'chiradi. `cache.ttl_days = 0` bo'lsa hech narsa qilmaydi.

        Bo'laklab o'chiriladi. Ilgari mos keluvchi yozuvlar ORM obyekti
        sifatida bir vaqtda o'qilardi: 2026-09-10 miqyos o'lchovida 30M
        yozuvning 24% i muddatini o'tkazgan edi, ya'ni 100M li bazada bu
        bir necha GB xotira degani — jarayon o'lardi.

        Mezon `last_used_at` — `_is_expired()` bilan bir xil. Ikkita sabab:

        * **Semantika.** Kesh uchun "shuncha kun ishlatilmagan" to'g'ri
          o'lchov, "shuncha kun oldin yaratilgan" emas: har kuni
          so'raladigan mashhur video muddat tugadi deb o'chirilmasligi
          kerak.
        * **Indeks.** `ix_media_cache_last_used` bor, `created_at` da esa
          yo'q. 2026-09-10 da o'lchandi (7.2M qatorni o'chirish):
          `created_at` bo'yicha `EXPLAIN` `type=ALL` berardi va 28 daqiqa
          olardi (4 289 qator/s); `last_used_at` bo'yicha `type=range`,
          19 daqiqa (6 388 qator/s).

        Ya'ni indeks atigi **1.5 barobar** beradi: u qatorni topishni
        tezlashtiradi, o'chirishning o'zini emas — har qator uchun
        clustered indeksdan va ikkita ikkilamchi indeksdan olib tashlash
        kerak. Shu sababli yugurish `cache.purge_max_seconds` bilan
        cheklangan: 100M yozuvda birinchi tozalash ~80 daqiqa olardi,
        endi u kunlarga bo'linadi. Keyingi kunlarda faqat kunlik o'sish
        miqdori o'chiriladi.
        """
        ttl_days = await self._settings.get_int("cache.ttl_days")
        if ttl_days <= 0:
            return 0
        cutoff = datetime.now(UTC) - timedelta(days=ttl_days)
        deadline = time.monotonic() + await self._settings.get_int("cache.purge_max_seconds")
        removed = 0
        while True:
            if time.monotonic() >= deadline:
                logger.info("cache_purge_time_budget_reached", removed_count=removed)
                return removed
            async with session_scope(self._session_factory) as session:
                ids = (
                    (
                        await session.execute(
                            select(MediaCache.id).where(MediaCache.created_at < cutoff).limit(batch)
                        )
                    )
                    .scalars()
                    .all()
                )
                if not ids:
                    return removed
                await session.execute(delete(MediaCache).where(MediaCache.id.in_(ids)))
                removed += len(ids)

    # ------------------------------------------------------------------ ichki

    @staticmethod
    async def _select(
        session: AsyncSession,
        platform: str,
        media_id: str,
        quality: str,
        item_index: int = 0,
        is_paid: bool = False,
    ) -> MediaCache | None:
        return (
            await session.execute(
                select(MediaCache).where(
                    MediaCache.platform == platform,
                    MediaCache.media_id == media_id,
                    MediaCache.quality == quality,
                    MediaCache.item_index == item_index,
                    MediaCache.is_paid == is_paid,
                )
            )
        ).scalar_one_or_none()

    async def _is_expired(self, row: MediaCache) -> bool:
        ttl_days = await self._settings.get_int("cache.ttl_days")
        if ttl_days <= 0:
            return False
        # `last_used_at`, `created_at` emas — `purge_expired()` bilan bir xil
        # mezon bo'lishi shart, aks holda biri rad etgan yozuvni ikkinchisi
        # o'chirmaydi. `lookup()` har urilishda bu ustunni yangilaydi, ya'ni
        # faol yozuv hech qachon eskirmaydi.
        # Ustun nullable: `store()` uni har doim to'ldiradi, lekin qo'lda
        # kiritilgan eski yozuvda bo'sh bo'lishi mumkin — u holda yaratilgan
        # sana olinadi.
        used = row.last_used_at or row.created_at
        if used.tzinfo is None:
            used = used.replace(tzinfo=UTC)
        return used < datetime.now(UTC) - timedelta(days=ttl_days)

    async def _count_hit(self) -> None:
        if self._redis is not None:
            await self._redis.incr(_HIT_KEY)

    async def _count_miss(self) -> None:
        if self._redis is not None:
            await self._redis.incr(_MISS_KEY)
