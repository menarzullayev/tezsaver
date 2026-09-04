"""yt-dlp parametrlarini qurish — tarmoqqa chiqmasdan.

Asosiy savol: sozlamalar o'zgarganda yt-dlp parametrlari haqiqatan
o'zgaradimi? Hech bir qiymat kodga qattiq yozilmagan bo'lishi kerak.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.extractor import QUALITY_FORMATS, Extractor
from app.services.settings_service import SettingsService

pytestmark = [pytest.mark.unit, pytest.mark.integration]


@pytest.fixture
def extractor(settings_service: SettingsService, tmp_path: Path) -> Extractor:
    return Extractor(settings_service, tmp_path / "downloads")


class TestQualityMapping:
    @pytest.mark.parametrize("quality", sorted(QUALITY_FORMATS))
    async def test_every_offered_quality_has_a_format(
        self, extractor: Extractor, quality: str
    ) -> None:
        options = await extractor.build_options(platform="youtube", quality=quality)
        assert options["format"] == QUALITY_FORMATS[quality]

    async def test_unknown_quality_falls_back(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="8k")
        assert options["format"] == QUALITY_FORMATS["720p"]

    async def test_registry_qualities_are_all_supported(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        """Reyestrda taklif qilingan har bir sifat uchun format bo'lishi shart."""
        for quality in await settings_service.get_list("downloader.offered_qualities"):
            assert quality in QUALITY_FORMATS, f"{quality} uchun format ta'rifi yo'q"


class TestDynamicSettings:
    async def test_timeout_comes_from_settings(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        await settings_service.set("downloader.socket_timeout", 45)
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["socket_timeout"] == 45

    async def test_retries_come_from_settings(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        await settings_service.set("downloader.retries", 7)
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["retries"] == 7

    async def test_max_filesize_comes_from_settings(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 128)
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["max_filesize"] == 128 * 1_048_576

    async def test_changing_a_setting_changes_the_next_call(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        """Admin o'zgartirsa — keyingi yuklash yangi qiymat bilan ketishi kerak."""
        await settings_service.set("downloader.retries", 1)
        assert (await extractor.build_options(platform="vk", quality="720p"))["retries"] == 1
        await settings_service.set("downloader.retries", 9)
        assert (await extractor.build_options(platform="vk", quality="720p"))["retries"] == 9


class TestImpersonation:
    @pytest.mark.parametrize("platform", ["instagram", "tiktok"])
    async def test_enabled_for_platforms_that_need_it(
        self, extractor: Extractor, platform: str
    ) -> None:
        options = await extractor.build_options(platform=platform, quality="720p")
        assert options.get("impersonate") == "chrome"

    @pytest.mark.parametrize("platform", ["youtube", "vk", "twitter", "facebook", "pinterest"])
    async def test_not_used_where_unnecessary(self, extractor: Extractor, platform: str) -> None:
        options = await extractor.build_options(platform=platform, quality="720p")
        assert "impersonate" not in options

    async def test_can_be_disabled_by_admin(
        self, extractor: Extractor, settings_service: SettingsService
    ) -> None:
        await settings_service.set("downloader.impersonate_required", False)
        options = await extractor.build_options(platform="instagram", quality="720p")
        assert "impersonate" not in options


class TestPostprocessors:
    async def test_video_download_keeps_the_video(self, extractor: Extractor) -> None:
        """Regressiya: audio ajratuvchi standart postprocessor bo'lmasligi kerak."""
        options = await extractor.build_options(platform="youtube", quality="720p")
        keys = [p.get("key") for p in options.get("postprocessors", [])]
        assert "FFmpegExtractAudio" not in keys
        assert options.get("merge_output_format") == "mp4"

    async def test_audio_quality_extracts_audio(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="audio")
        keys = [p.get("key") for p in options["postprocessors"]]
        assert "FFmpegExtractAudio" in keys
        assert "merge_output_format" not in options


class TestOutputTemplate:
    async def test_outtmpl_is_a_real_path(self, extractor: Extractor, tmp_path: Path) -> None:
        """Regressiya: shablon `FieldInfo` repr'ini o'z ichiga olmasligi kerak."""
        options = await extractor.build_options(platform="youtube", quality="720p")
        outtmpl = options["outtmpl"]
        assert "FieldInfo" not in outtmpl
        assert "annotation=" not in outtmpl
        assert outtmpl.startswith(str(tmp_path))
        assert outtmpl.endswith("%(id)s.%(ext)s")

    async def test_custom_template_is_respected(self, extractor: Extractor, tmp_path: Path) -> None:
        custom = str(tmp_path / "maxsus" / "%(id)s.%(ext)s")
        options = await extractor.build_options(platform="youtube", quality="720p", outtmpl=custom)
        assert options["outtmpl"] == custom


class TestProbeMode:
    async def test_probe_skips_download(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="720p", for_probe=True)
        assert options["skip_download"] is True

    async def test_probe_does_not_set_size_limit(self, extractor: Extractor) -> None:
        """Ma'lumot olishda hajm cheklovi keraksiz — u faqat yuklashda."""
        options = await extractor.build_options(platform="youtube", quality="720p", for_probe=True)
        assert "max_filesize" not in options
