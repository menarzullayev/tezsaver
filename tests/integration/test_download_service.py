"""Yuklash orkestratori: tekshiruvlar ketma-ketligi va kesh yo'li.

Tarmoqqa chiqmaydi — `prepare()` mantiqи va kesh hit yo'li to'liq lokal
komponentlar bilan sinaladi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.download_service import (
    DownloadService,
    Outcome,
    _error_detail,
)
from app.modules.download.infrastructure.extractor import Extractor
from app.modules.download.infrastructure.model import Download, DownloadStatus
from app.modules.download.infrastructure.url_parser import parse
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.domain.registry import REGISTRY
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import (
    DailyLimitReachedError,
    ExtractorError,
    RateLimitedError,
    UnsupportedUrlError,
)
from tests.support.factories import create_placement, create_user

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

TG_ID = 8_000_008
URL = "https://www.instagram.com/reel/DcyToM_IdCv/"
CHANNEL = -1002000000001


class TestPrepareValidation:
    async def test_rejects_unknown_url(self, download_service: DownloadService) -> None:
        with pytest.raises(UnsupportedUrlError):
            await download_service.prepare(tg_id=TG_ID, url="https://example.com/x", is_pro=False)

    async def test_ready_for_supported_url(self, download_service: DownloadService) -> None:
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        assert prepared.is_ready
        assert prepared.parsed is not None
        assert prepared.parsed.platform == "instagram"

    async def test_disabled_platform_is_reported(
        self, download_service: DownloadService, settings_service: SettingsService
    ) -> None:
        """Admin platformani o'chirsa, u darhol qabul qilinmasligi kerak."""
        await settings_service.set("platforms.enabled", ["youtube"])
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        assert prepared.outcome is Outcome.PLATFORM_DISABLED

    async def test_maintenance_blocks_regular_users(
        self, download_service: DownloadService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("service.maintenance_mode", True)
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        assert prepared.outcome is Outcome.MAINTENANCE

    async def test_maintenance_lets_admin_through(
        self, download_service: DownloadService, settings_service: SettingsService
    ) -> None:
        """Admin texnik ishlar paytida ham sinab ko'ra olishi kerak."""
        await settings_service.set("service.maintenance_mode", True)
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False, is_admin=True)
        assert prepared.is_ready


class TestPrepareOrdering:
    """Tekshiruvlar to'g'ri tartibda bajarilishi kerak."""

    async def test_rate_limit_applies_before_gate(
        self, download_service: DownloadService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 10.0)
        await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        with pytest.raises(RateLimitedError):
            await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)

    async def test_gate_blocks_before_daily_limit(
        self,
        download_service: DownloadService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Limit tugagan bo'lsa ham, avval gate ko'rsatilishi kerak."""
        await settings_service.set("limits.rate_limit_seconds", 0.0)
        await settings_service.set("limits.free_daily_downloads", 0)
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)

        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        assert prepared.outcome is Outcome.GATE_REQUIRED
        assert [c.chat_id for c in prepared.gate_channels] == [CHANNEL]

    async def test_pro_user_skips_gate(
        self,
        download_service: DownloadService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 0.0)
        await create_placement(session_factory, chat_id=CHANNEL, slot_no=1)
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=True)
        assert prepared.is_ready

    async def test_daily_limit_blocks_after_gate(
        self,
        download_service: DownloadService,
        settings_service: SettingsService,
        limit_service: LimitService,
    ) -> None:
        await settings_service.set("limits.rate_limit_seconds", 0.0)
        await settings_service.set("limits.free_daily_downloads", 1)
        await limit_service.consume_daily(TG_ID, is_pro=False)
        with pytest.raises(DailyLimitReachedError):
            await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)


class TestQualitySelection:
    async def test_uses_default_quality_when_unspecified(
        self, download_service: DownloadService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("downloader.default_quality", "480p")
        prepared = await download_service.prepare(tg_id=TG_ID, url=URL, is_pro=False)
        assert prepared.quality == "480p"

    async def test_explicit_quality_wins(self, download_service: DownloadService) -> None:
        prepared = await download_service.prepare(
            tg_id=TG_ID, url=URL, is_pro=False, quality="1080p"
        )
        assert prepared.quality == "1080p"


class TestCacheHitPath:
    """Kesh topilganda yt-dlp umuman ishga tushmasligi kerak."""

    async def test_returns_cached_file_id(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        parsed = parse(URL)
        await cache_service.store(
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality="720p",
            file_id="CACHED-FILE-ID",
            file_size=1_462_369,
            title="Keshlangan",
            duration_s=44,
        )
        user = await create_user(session_factory, tg_id=TG_ID)

        batch = await download_service.execute(
            user_db_id=user.id, tg_id=TG_ID, parsed=parsed, quality="720p", is_pro=False
        )
        assert batch.from_cache is True
        assert not batch.is_group
        item = batch.items[0]
        assert item.file_id == "CACHED-FILE-ID"
        assert item.file_path is None
        assert item.title == "Keshlangan"

    async def test_cache_hit_keeps_the_caption_fields(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Ikkinchi so'rovchi ham post matni, hisoblagichlar va handle'ni oladi.

        `uploader_id` kesh qatlamida saqlanardi, lekin kesh hit natijasiga
        `None` bo'lib tushardi — keshdan kelgan video `@handle` o'rniga
        ko'rinadigan ismni ko'rsatardi.
        """
        parsed = parse(URL)
        await cache_service.store(
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality="720p",
            file_id="CACHED-FILE-ID",
            title="Video by uniep_rasmiy",
            uploader="UNIEP",
            uploader_id="uniep_rasmiy",
            description="Guruhdoshlaringizni topdingizmi?",
            like_count=584,
            comment_count=64,
            authors=("uniep_rasmiy", "hamkor.uz"),
        )
        user = await create_user(session_factory, tg_id=TG_ID)

        batch = await download_service.execute(
            user_db_id=user.id, tg_id=TG_ID, parsed=parsed, quality="720p", is_pro=False
        )
        item = batch.items[0]
        assert item.uploader_id == "uniep_rasmiy"
        assert (item.description, item.like_count, item.comment_count) == (
            "Guruhdoshlaringizni topdingizmi?",
            584,
            64,
        )
        assert item.authors == ("uniep_rasmiy", "hamkor.uz")

    async def test_cache_hit_still_consumes_daily_quota(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        limit_service: LimitService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Kesh arzon bo'lsa ham, limit hisoblanishi kerak."""
        parsed = parse(URL)
        await cache_service.store(
            platform=parsed.platform, media_id=parsed.media_id, quality="720p", file_id="X"
        )
        user = await create_user(session_factory, tg_id=TG_ID)
        await download_service.execute(
            user_db_id=user.id, tg_id=TG_ID, parsed=parsed, quality="720p", is_pro=False
        )
        status = await limit_service.status(TG_ID, is_pro=False)
        assert status.daily_used == 1

    async def test_download_row_records_cache_hit(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        parsed = parse(URL)
        await cache_service.store(
            platform=parsed.platform, media_id=parsed.media_id, quality="720p", file_id="X"
        )
        user = await create_user(session_factory, tg_id=TG_ID)
        await download_service.execute(
            user_db_id=user.id, tg_id=TG_ID, parsed=parsed, quality="720p", is_pro=False
        )
        async with session_factory() as session:
            row = (await session.execute(select(Download))).scalar_one()
        assert row.status == DownloadStatus.DONE
        assert row.from_cache is True
        assert row.duration_ms is not None


class TestHistory:
    async def test_lists_completed_downloads_newest_first(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await create_user(session_factory, tg_id=TG_ID)
        for media_id in ("aaa", "bbb", "ccc"):
            await cache_service.store(
                platform="instagram", media_id=media_id, quality="720p", file_id=f"F-{media_id}"
            )
            await download_service.execute(
                user_db_id=user.id,
                tg_id=TG_ID,
                parsed=parse(f"https://www.instagram.com/reel/{media_id}/"),
                quality="720p",
                is_pro=True,
            )

        history = (await download_service.history(user.id)).rows
        assert [row.media_id for row in history] == ["ccc", "bbb", "aaa"]

    async def test_page_size_comes_from_settings(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("ui.history_page_size", 2)
        user = await create_user(session_factory, tg_id=TG_ID)
        for media_id in ("aaa", "bbb", "ccc"):
            await cache_service.store(
                platform="instagram", media_id=media_id, quality="720p", file_id="F"
            )
            await download_service.execute(
                user_db_id=user.id,
                tg_id=TG_ID,
                parsed=parse(f"https://www.instagram.com/reel/{media_id}/"),
                quality="720p",
                is_pro=True,
            )
        assert len((await download_service.history(user.id)).rows) == 2

    async def test_heavy_duplication_does_not_read_the_whole_history(
        self,
        download_service: DownloadService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bitta video minglab marta yuklansa oyna cheksiz o'smasin.

        Takrorlar yig'ilib ketgani uchun sahifa hech qachon to'lmaydi;
        chegarasiz ikkilantirish butun tarixni xotiraga tortardi.
        """
        from app.modules.download.infrastructure.download_service import _HISTORY_MAX_FETCH
        from app.modules.download.infrastructure.model import Download, DownloadStatus

        user = await create_user(session_factory, tg_id=TG_ID + 700)
        async with session_factory() as session:
            for _ in range(_HISTORY_MAX_FETCH + 500):
                session.add(
                    Download(
                        user_id=user.id,
                        platform="instagram",
                        media_id="bitta",  # HAMMASI bir xil — dedup bittaga tushiradi
                        source_url="https://www.instagram.com/reel/bitta/",
                        quality="720p",
                        status=DownloadStatus.DONE,
                    )
                )
            await session.commit()

        page = await download_service.history(user.id)
        assert len(page.rows) == 1, "takrorlar bitta yozuvga yig'ilishi kerak"
        assert page.has_more is False

    async def test_empty_for_new_user(
        self,
        download_service: DownloadService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        user = await create_user(session_factory, tg_id=TG_ID)
        assert (await download_service.history(user.id)).rows == []


class TestFileIdMemory:
    async def test_remembers_file_id_after_send(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Yuborilgandan keyin `file_id` keshga tushishi kerak."""
        parsed = parse(URL)
        user = await create_user(session_factory, tg_id=TG_ID)
        async with session_factory() as session:
            row = Download(
                user_id=user.id,
                platform=parsed.platform,
                media_id=parsed.media_id,
                source_url=URL,
                quality="720p",
                status=DownloadStatus.DONE,
            )
            session.add(row)
            await session.commit()
            download_id = row.id

        await download_service.remember_file_id(
            download_id=download_id,
            parsed=parsed,
            quality="720p",
            file_id="NEW-FILE-ID",
            file_unique_id="uniq",
            file_size=123,
            media_type="video",
            title="Sarlavha",
            duration_s=44,
        )

        cached = await cache_service.lookup(parsed.platform, parsed.media_id, "720p")
        assert cached is not None and cached.file_id == "NEW-FILE-ID"

    async def test_post_fields_are_remembered(
        self,
        download_service: DownloadService,
        cache_service: CacheService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        parsed = parse(URL)
        user = await create_user(session_factory, tg_id=TG_ID)
        async with session_factory() as session:
            row = Download(
                user_id=user.id,
                platform=parsed.platform,
                media_id=parsed.media_id,
                source_url=URL,
                quality="720p",
                status=DownloadStatus.DONE,
            )
            session.add(row)
            await session.commit()
            download_id = row.id

        await download_service.remember_file_id(
            download_id=download_id,
            parsed=parsed,
            quality="720p",
            file_id="NEW-FILE-ID",
            file_unique_id="uniq",
            file_size=123,
            media_type="video",
            title="Video by collabwithcreator.in",
            duration_s=44,
            description="A new collaboration.",
            like_count=25,
            comment_count=7,
            authors=("collabwithcreator.in", "apeitnow.official"),
        )

        cached = await cache_service.lookup(parsed.platform, parsed.media_id, "720p")
        assert cached is not None
        assert (cached.description, cached.like_count, cached.comment_count) == (
            "A new collaboration.",
            25,
            7,
        )
        assert cached.authors == ("collabwithcreator.in", "apeitnow.official")


class TestPlaylistCap:
    """Playlist yt-dlp darajasida cheklanadi.

    `noplaylist: False` bo'lgani uchun yt-dlp butun ro'yxatni yuklardi,
    yuborish esa `MAX_MEDIA_GROUP` (10) da kesilardi — 100 videolik
    playlistda 90 fayl diskka yozilib hech qayerga ketmasdi.
    """

    async def test_yt_dlp_options_carry_the_cap(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("downloader.playlist_max_items", 4)
        opts = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality="720p"
        )
        assert opts["playlistend"] == 4, "chegara yt-dlp sozlamasiga yetmadi"

    async def test_default_covers_a_full_instagram_carousel(self) -> None:
        """Instagram karuseli 2024 dan 20 tagacha — standart uni to'liq olsin.

        10 edi (bitta media_group) va 2026-09-11 dagi 20 talik karuselning
        yarmi yo'qolardi. Endi elementlar guruhlarga bo'linadi.
        """
        spec = REGISTRY["downloader.playlist_max_items"]
        assert spec.default == 20
        assert spec.maximum is not None and spec.maximum >= spec.default


class TestFailureDetail:
    """Nosozlikning XOM sababi saqlanadi.

    `error_key` faqat toifa: 2026-09-10 jonli bazada 20 ta nosozlikning
    14 tasi `error.extract_failed` edi va nega ekanini hech kim bila
    olmasdi. Endi yt-dlp aytgan gap ham yoziladi.
    """

    def test_the_exception_class_is_kept(self) -> None:
        """Matn platformadan platformaga o'zgaradi, sinf esa barqaror."""
        detail = _error_detail(ExtractorError("No video formats found", url="x"))
        assert detail.startswith("ExtractorError:")
        assert "No video formats found" in detail

    def test_newlines_are_flattened(self) -> None:
        """Ko'p qatorli xato panelda ekranni buzardi."""
        assert "\n" not in _error_detail(ValueError("birinchi\nikkinchi"))

    @pytest.mark.parametrize(
        "raw",
        [
            "cookie=SESSION_abcdef123456",
            "Authorization: Bearer eyJhbGciOi",
            "api_key=sk-live-9f8e7d6c",
            "password=juda-maxfiy",
        ],
    )
    def test_secrets_never_reach_the_column(self, raw: str) -> None:
        """Xato matni yt-dlp'dan keladi va ichida token bo'lishi mumkin."""
        detail = _error_detail(ValueError(raw))
        assert "[maxfiy]" in detail
        for leaked in ("SESSION_abcdef123456", "eyJhbGciOi", "sk-live-9f8e7d6c", "juda-maxfiy"):
            assert leaked not in detail

    def test_the_value_fits_the_column(self) -> None:
        """Ustun 500 belgi — undan uzuni yozuvni yiqitardi."""
        assert len(_error_detail(ValueError("x" * 5_000))) <= 500

    async def test_a_failed_download_stores_the_detail(
        self, download_service: DownloadService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Yozuv oxirigacha boradi: xizmatdan bazagacha."""
        user = await create_user(session_factory, tg_id=TG_ID + 800)
        async with session_factory() as session:
            row = Download(
                user_id=user.id,
                platform="youtube",
                media_id="ERRDETAIL",
                source_url="https://youtu.be/ERRDETAIL",
                quality="720p",
                status=DownloadStatus.RUNNING,
            )
            session.add(row)
            await session.commit()
            download_id = row.id

        await download_service._record_finish(
            download_id=download_id,
            status=DownloadStatus.FAILED,
            error_key="error.extract_failed",
            error_detail=_error_detail(ExtractorError("Sign in to confirm", url="x")),
            started=datetime.now(UTC),
        )

        async with session_factory() as session:
            stored = await session.get(Download, download_id)
            assert stored is not None
            assert stored.error_key == "error.extract_failed"
            assert stored.error_detail is not None
            assert "Sign in to confirm" in stored.error_detail

    async def test_recent_failures_returns_the_newest_first(
        self, download_service: DownloadService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        user = await create_user(session_factory, tg_id=TG_ID + 801)
        async with session_factory() as session:
            for index, platform in enumerate(("youtube", "instagram")):
                session.add(
                    Download(
                        user_id=user.id,
                        platform=platform,
                        media_id=f"F{index}",
                        source_url=f"https://x/{index}",
                        quality="720p",
                        status=DownloadStatus.FAILED,
                        error_key="error.extract_failed",
                        error_detail=f"ExtractorError: {platform} yiqildi",
                        created_at=datetime.now(UTC) + timedelta(seconds=index),
                    )
                )
            await session.commit()

        rows = await download_service.recent_failures(limit=5)

        assert rows[0][0] == "instagram", rows
        assert "yiqildi" in rows[0][1]

    async def test_successful_downloads_are_not_listed(
        self, download_service: DownloadService, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        user = await create_user(session_factory, tg_id=TG_ID + 802)
        async with session_factory() as session:
            session.add(
                Download(
                    user_id=user.id,
                    platform="youtube",
                    media_id="OK",
                    source_url="https://x/ok",
                    quality="720p",
                    status=DownloadStatus.DONE,
                    error_detail="bo'lmasligi kerak",
                )
            )
            await session.commit()

        assert await download_service.recent_failures(limit=5) == []
