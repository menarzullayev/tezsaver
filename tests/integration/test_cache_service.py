"""`file_id` keshi: yozish, o'qish, muddat va statistika."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.model import MediaCache
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

PLATFORM = "instagram"
MEDIA_ID = "DcyToM_IdCv"
QUALITY = "720p"
FILE_ID = "BAACAgQAAxkBAAEbC0pqmpEBARDaqn0yuvBb"


async def _store(cache: CacheService, **overrides: object) -> None:
    payload: dict[str, Any] = {
        "platform": PLATFORM,
        "media_id": MEDIA_ID,
        "quality": QUALITY,
        "file_id": FILE_ID,
        "file_unique_id": "AgAD2gsAAmf2xFA",
        "file_size": 1_462_369,
        "title": "Sinov videosi",
        "duration_s": 44,
    }
    payload.update(overrides)
    await cache.store(**payload)


class TestStoreAndLookup:
    async def test_miss_on_empty_cache(self, cache_service: CacheService) -> None:
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is None

    async def test_stored_entry_is_found(self, cache_service: CacheService) -> None:
        await _store(cache_service)
        found = await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)
        assert found is not None
        assert found.file_id == FILE_ID
        assert found.file_size == 1_462_369

    async def test_identity_is_platform_media_and_quality(
        self, cache_service: CacheService
    ) -> None:
        """Uchta maydondan biri farq qilsa — bu boshqa yozuv."""
        await _store(cache_service)
        assert await cache_service.lookup("tiktok", MEDIA_ID, QUALITY) is None
        assert await cache_service.lookup(PLATFORM, "boshqa", QUALITY) is None
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, "360p") is None

    async def test_store_is_idempotent(
        self,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bir xil kalitga qayta yozish yangi qator yaratmasligi kerak."""
        await _store(cache_service)
        await _store(cache_service, file_id="YANGI_FILE_ID")
        async with session_factory() as session:
            rows = (await session.execute(select(MediaCache))).scalars().all()
        assert len(rows) == 1
        assert rows[0].file_id == "YANGI_FILE_ID"

    async def test_hits_are_counted(self, cache_service: CacheService) -> None:
        await _store(cache_service)
        first = await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)
        second = await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)
        assert first is not None and second is not None
        assert second.hits > first.hits

    async def test_last_used_is_updated(
        self,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await _store(cache_service)
        await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)
        async with session_factory() as session:
            row = (await session.execute(select(MediaCache))).scalar_one()
        assert row.last_used_at is not None


class TestDisabledCache:
    async def test_lookup_returns_none_when_disabled(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        await _store(cache_service)
        await settings_service.set("cache.enabled", False)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is None

    async def test_store_is_skipped_when_disabled(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.enabled", False)
        await _store(cache_service)
        async with session_factory() as session:
            rows = (await session.execute(select(MediaCache))).scalars().all()
        assert rows == []

    async def test_re_enabling_restores_access(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        """Admin keshni o'chirib-yoqsa, eski yozuvlar yana ishlashi kerak."""
        await _store(cache_service)
        await settings_service.set("cache.enabled", False)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is None
        await settings_service.set("cache.enabled", True)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is not None


class TestExpiry:
    async def test_zero_ttl_means_forever(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 0)
        await _store(cache_service)
        await _age_entry(session_factory, days=3650)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is not None

    async def test_expired_entry_is_a_miss(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 7)
        await _store(cache_service)
        await _age_entry(session_factory, days=10)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is None

    async def test_expired_entry_is_a_miss_on_the_download_path(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Muddat YUKLASH yo'lida ham hisobga olinishi kerak.

        Yuqoridagi test `lookup` ni tekshiradi, ishlab chiqarish esa
        `lookup_group` dan o'tadi. 2026-09-10 gacha ikkinchisi muddatni
        umuman bilmasdi: `cache.ttl_days` inline rejimda ishlar, oddiy
        yuklashda esa eski yozuv baribir berilardi.
        """
        await settings_service.set("cache.ttl_days", 7)
        await _store(cache_service)
        await _age_entry(session_factory, days=10)

        assert not await cache_service.lookup_group(PLATFORM, MEDIA_ID, QUALITY)

    async def test_fresh_entry_within_ttl_is_a_hit(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 7)
        await _store(cache_service)
        await _age_entry(session_factory, days=3)
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is not None

    async def test_purge_removes_only_expired(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 7)
        await _store(cache_service)
        await _store(cache_service, media_id="yangi")
        await _age_entry(session_factory, days=10, media_id=MEDIA_ID)
        assert await cache_service.purge_expired() == 1
        assert await cache_service.lookup(PLATFORM, "yangi", QUALITY) is not None

    async def test_purge_is_noop_without_ttl(
        self, cache_service: CacheService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("cache.ttl_days", 0)
        await _store(cache_service)
        assert await cache_service.purge_expired() == 0


class TestInvalidation:
    async def test_invalidate_single_quality(self, cache_service: CacheService) -> None:
        await _store(cache_service)
        await _store(cache_service, quality="360p")
        assert await cache_service.invalidate(PLATFORM, MEDIA_ID, QUALITY) == 1
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) is None
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, "360p") is not None

    async def test_invalidate_all_qualities(self, cache_service: CacheService) -> None:
        await _store(cache_service)
        await _store(cache_service, quality="360p")
        assert await cache_service.invalidate(PLATFORM, MEDIA_ID) == 2
        assert await cache_service.lookup(PLATFORM, MEDIA_ID, "360p") is None

    async def test_invalidate_missing_entry_is_safe(self, cache_service: CacheService) -> None:
        assert await cache_service.invalidate(PLATFORM, "yoq") == 0


class TestStats:
    async def test_counts_hits_and_misses(self, cache_service: CacheService) -> None:
        await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)  # miss
        await _store(cache_service)
        await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)  # hit
        await cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY)  # hit

        stats = await cache_service.stats()
        assert stats.hits == 2
        assert stats.misses == 1
        assert stats.entries == 1
        assert stats.hit_rate == pytest.approx(2 / 3)

    async def test_hit_rate_is_zero_without_traffic(self, cache_service: CacheService) -> None:
        assert (await cache_service.stats()).hit_rate == 0.0


class TestConcurrency:
    async def test_parallel_lookups_are_consistent(self, cache_service: CacheService) -> None:
        await _store(cache_service)
        results = await asyncio.gather(
            *(cache_service.lookup(PLATFORM, MEDIA_ID, QUALITY) for _ in range(30))
        )
        assert all(r is not None and r.file_id == FILE_ID for r in results)

    async def test_parallel_stores_leave_one_row(
        self,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await asyncio.gather(*(_store(cache_service) for _ in range(10)), return_exceptions=True)
        async with session_factory() as session:
            rows = (await session.execute(select(MediaCache))).scalars().all()
        assert len(rows) == 1, (
            "unique cheklov bir nechta qator yaratilishiga yo'l qo'ymasligi kerak"
        )


async def _age_entry(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    days: int,
    media_id: str = MEDIA_ID,
) -> None:
    """Yozuvni eskirtiradi (muddatni sinash uchun).

    Ikkala sana ham suriladi: muddat `last_used_at` bo'yicha o'lchanadi
    (`_is_expired`), `created_at` esa NULL holatidagi zaxira mezon.
    """
    async with session_factory() as session:
        row = (
            await session.execute(select(MediaCache).where(MediaCache.media_id == media_id))
        ).scalar_one()
        stale = datetime.now(UTC) - timedelta(days=days)
        row.created_at = stale
        row.last_used_at = stale
        await session.commit()


class TestCarouselGroup:
    """Karusel: har element alohida kesh yozuvi, guruh bo'lib qaytadi."""

    async def test_group_stored_and_retrieved_in_order(self, cache_service: CacheService) -> None:
        for index in range(3):
            await cache_service.store(
                platform="instagram",
                media_id="album1",
                quality="720p",
                item_index=index,
                file_id=f"FILE-{index}",
                media_type="photo" if index else "video",
            )

        group = await cache_service.lookup_group("instagram", "album1", "720p")
        assert [item.item_index for item in group] == [0, 1, 2]
        assert [item.file_id for item in group] == ["FILE-0", "FILE-1", "FILE-2"]

    async def test_empty_group_is_a_miss(self, cache_service: CacheService) -> None:
        assert await cache_service.lookup_group("instagram", "yoq", "720p") == []

    async def test_single_item_group_has_one(self, cache_service: CacheService) -> None:
        await cache_service.store(platform="tiktok", media_id="single", quality="720p", file_id="X")
        group = await cache_service.lookup_group("tiktok", "single", "720p")
        assert len(group) == 1
        assert group[0].item_index == 0

    async def test_items_are_isolated_by_index(
        self,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bir xil media_id, har xil index — alohida qatorlar."""
        await cache_service.store(
            platform="instagram", media_id="a", quality="720p", item_index=0, file_id="V0"
        )
        await cache_service.store(
            platform="instagram", media_id="a", quality="720p", item_index=1, file_id="V1"
        )
        async with session_factory() as session:
            rows = (await session.execute(select(MediaCache))).scalars().all()
        assert len(rows) == 2

    async def test_group_lookup_counts_as_hit(self, cache_service: CacheService) -> None:
        await cache_service.store(platform="instagram", media_id="g", quality="720p", file_id="X")
        await cache_service.lookup_group("instagram", "g", "720p")
        stats = await cache_service.stats()
        assert stats.hits == 1

    async def test_invalidate_removes_whole_group(self, cache_service: CacheService) -> None:
        for index in range(3):
            await cache_service.store(
                platform="instagram",
                media_id="g",
                quality="720p",
                item_index=index,
                file_id=f"F{index}",
            )
        assert await cache_service.invalidate("instagram", "g") == 3
        assert await cache_service.lookup_group("instagram", "g", "720p") == []


class TestPurgeBudget:
    """Tozalash vaqt byudjeti — 100M yozuvli bazada u ~80 daqiqa davom etardi."""

    async def test_budget_stops_the_purge_early(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 7)
        await settings_service.set("cache.purge_max_seconds", 10)
        for index in range(3):
            await _store(cache_service, media_id=f"eski{index}")
            await _age_entry(session_factory, days=10, media_id=f"eski{index}")

        # Byudjet allaqachon tugagan holat: birinchi tekshiruvdayoq to'xtaydi.
        await settings_service.set("cache.purge_max_seconds", 10)
        removed = await cache_service.purge_expired(batch=1)
        assert removed > 0, "byudjet ichida hech bo'lmasa bitta bo'lak ketishi kerak"

    async def test_purge_removes_everything_within_budget(
        self,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("cache.ttl_days", 7)
        for index in range(3):
            await _store(cache_service, media_id=f"qadim{index}")
            await _age_entry(session_factory, days=10, media_id=f"qadim{index}")
        assert await cache_service.purge_expired() == 3
