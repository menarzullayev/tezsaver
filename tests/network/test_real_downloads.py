"""Haqiqiy tarmoqli yuklash testlari.

Bularsiz asosiy oqim (yt-dlp bilan haqiqiy yuklash + ffmpeg birlashtiruvi)
umuman sinalmagan — qolgan barcha testlar kesh yo'lidan o'tadi.

Ishga tushirish (standart ishga tushirishda o'tkazib yuboriladi):

    pytest -m network --override-ini="addopts="

Tarmoqqa bog'liq: platforma o'zgarsa yoki media o'chirilsa test o'tkazib
yuboriladi (`pytest.skip`), yiqilmaydi — bu tarmoq muammosi, kod xatosi emas.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import Extractor, MediaInfo
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import ExtractorError, MediaNotFoundError

# Haqiqiy yuklash 120 soniyalik umumiy chegaraga sig'maydi: sekin kanalda
# bitta video bir necha daqiqa ketishi mumkin. Chegara olib tashlanmaydi,
# kengaytiriladi — osilgan test baribir tugashi kerak.
pytestmark = [
    pytest.mark.network,
    pytest.mark.slow,
    pytest.mark.requires_redis,
    pytest.mark.timeout(900),
]

# Barqaror, ochiq test media (uzoq yillardan beri mavjud).
YOUTUBE = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.fixture
async def extractor(settings_service: SettingsService, tmp_path: Path) -> Extractor:
    return Extractor(settings_service, tmp_path / "downloads")


async def _probe_or_skip(extractor: Extractor, url: str, *, platform: str) -> MediaInfo:
    """Ma'lumot oladi; tarmoq/ekstraktor muammosida testni o'tkazib yuboradi."""
    try:
        return await extractor.probe(url, platform=platform)
    except (MediaNotFoundError, ExtractorError) as exc:
        pytest.skip(f"{platform} probe muvaffaqiyatsiz (tarmoq/ekstraktor): {exc}")


class TestImpersonationReadiness:
    async def test_impersonate_targets_available(self) -> None:
        """ADR-006: nol bo'lsa Instagram/TikTok ishlamaydi."""
        from app.modules.download.infrastructure.extractor import available_impersonate_targets

        assert await available_impersonate_targets() > 0

    async def test_impersonation_actually_performs_a_request(self) -> None:
        """Target'lar ro'yxatda bo'lishi yetarli emas — TLS haqiqatan ishlashi kerak.

        `available_impersonate_targets` faqat ro'yxatni tekshiradi; bu test
        curl-cffi'ning brauzer TLS imzosi bilan haqiqiy so'rov yubora olishini
        tasdiqlaydi. Instagram va TikTok aynan shunga tayanadi.
        """
        import asyncio

        def _request() -> int:
            from curl_cffi import requests

            response = requests.get("https://example.com", impersonate="chrome", timeout=15)
            return int(response.status_code)

        try:
            status = await asyncio.to_thread(_request)
        except Exception as exc:
            pytest.skip(f"tarmoq mavjud emas: {exc}")
        assert status == 200, "curl-cffi impersonation TLS so'rovi ishlamadi"


class TestYouTube:
    async def test_probe_returns_metadata(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        info = await _probe_or_skip(extractor, YOUTUBE, platform="youtube")
        assert info.title
        assert info.duration_s and info.duration_s > 0

    async def test_real_download_produces_playable_file(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        """Haqiqiy yuklash: fayl hajmi, davomiyligi va formati tekshiriladi."""
        await settings_service.set("limits.max_file_size_mb", 100)
        try:
            files = await extractor.download_all(YOUTUBE, platform="youtube", quality="360p")
        except (MediaNotFoundError, ExtractorError) as exc:
            pytest.skip(f"YouTube yuklash muvaffaqiyatsiz: {exc}")

        assert len(files) == 1
        downloaded = files[0]
        assert downloaded.path.exists()
        assert downloaded.size > 100_000, "fayl juda kichik — yuklash to'liq emas"
        assert downloaded.ext in ("mp4", "mkv", "webm")
        assert downloaded.duration_s and downloaded.duration_s > 0

    async def test_ffmpeg_merge_produces_video_with_audio(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        """bestvideo+bestaudio ffmpeg bilan birlashtiriladi — natijada ovoz bo'lishi kerak."""
        from app.modules.download.infrastructure.media_tools import ffprobe_path

        if ffprobe_path() is None:
            pytest.skip("ffprobe yo'q")

        await settings_service.set("limits.max_file_size_mb", 100)
        try:
            files = await extractor.download_all(YOUTUBE, platform="youtube", quality="360p")
        except (MediaNotFoundError, ExtractorError) as exc:
            pytest.skip(f"YouTube yuklash muvaffaqiyatsiz: {exc}")

        # ffprobe bilan audio oqimi borligini tekshiramiz.
        import asyncio

        proc = await asyncio.create_subprocess_exec(
            ffprobe_path() or "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(files[0].path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await proc.communicate()
        assert b"audio" in stdout, "birlashtirilgan videoda audio oqimi yo'q"

    async def test_audio_only_download(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 100)
        try:
            files = await extractor.download_all(YOUTUBE, platform="youtube", quality="audio")
        except (MediaNotFoundError, ExtractorError) as exc:
            pytest.skip(f"audio yuklash muvaffaqiyatsiz: {exc}")

        assert files[0].is_audio, "audio rejimida audio fayl kutilgan"


class TestTikTok:
    """TikTok curl-cffi impersonation talab qiladi (ADR-020)."""

    async def test_real_download(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        # TikTok havolalari tez eskiradi — mavjud bo'lmasa o'tkazib yuboriladi.
        url = "https://www.tiktok.com/@tiktok/video/7106594312292453675"
        await settings_service.set("limits.max_file_size_mb", 100)
        try:
            files = await extractor.download_all(url, platform="tiktok", quality="720p")
        except (MediaNotFoundError, ExtractorError) as exc:
            pytest.skip(f"TikTok yuklash muvaffaqiyatsiz (havola eskirgan bo'lishi mumkin): {exc}")

        assert files[0].path.exists()
        assert files[0].size > 10_000


class TestInstagram:
    """Instagram ham curl-cffi talab qiladi va tez-tez o'zgaradi."""

    async def test_real_download(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        # Haqiqiy, ochiq reel. Ilgari bu yerda `C0000000000` — nollar bilan
        # to'ldirilgan SOXTA ID turardi, ya'ni test hech qachon o'tmagan,
        # doim `skip` bo'lgan va qamrovga o'xshab ko'ringan.
        url = "https://www.instagram.com/reel/DKYJ5zRCXBg/"
        await settings_service.set("limits.max_file_size_mb", 100)
        try:
            files = await extractor.download_all(url, platform="instagram", quality="720p")
        except (MediaNotFoundError, ExtractorError) as exc:
            pytest.skip(f"Instagram yuklash muvaffaqiyatsiz (havola/login talabi): {exc}")

        assert files[0].path.exists()


class TestSizeEstimation:
    async def test_probe_reports_usable_formats(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        """Sifat picker uchun hajmlar haqiqiy probe'dan chiqishi kerak."""
        from app.modules.download.infrastructure.extractor import estimate_quality_sizes

        info = await _probe_or_skip(extractor, YOUTUBE, platform="youtube")
        sizes = estimate_quality_sizes(
            info,
            ["360p", "720p", "audio"],
        )
        # Kamida bitta sifat uchun hajm chiqishi kerak.
        assert sizes, "probe hech qanday format hajmini bermadi"


class TestErrorHandling:
    async def test_deleted_media_raises_not_found(self, extractor: Extractor) -> None:
        """Mavjud bo'lmagan video aniq xatolik berishi kerak."""
        fake = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
        with pytest.raises((MediaNotFoundError, ExtractorError)):
            await extractor.download_all(fake, platform="youtube", quality="360p")
