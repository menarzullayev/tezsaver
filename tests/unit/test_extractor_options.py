"""yt-dlp parametrlarini qurish — tarmoqqa chiqmasdan.

Asosiy savol: sozlamalar o'zgarganda yt-dlp parametrlari haqiqatan
o'zgaradimi? Hech bir qiymat kodga qattiq yozilmagan bo'lishi kerak.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, ClassVar

import pytest

from app.infrastructure.container import Container
from app.modules.download.infrastructure.extractor import (
    QUALITY_FORMATS,
    QUALITY_SORT,
    DownloadedFile,
    Extractor,
    MediaInfo,
)
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import NoDiskSpaceError

pytestmark = [pytest.mark.unit, pytest.mark.integration]


@pytest.fixture
def extractor(settings_service: SettingsService, tmp_path: Path) -> Extractor:
    return Extractor(settings_service, tmp_path / "downloads")


class TestLogHygiene:
    """yt-dlp jurnalga nima yozishi."""

    async def test_progress_bar_never_reaches_the_journal(self, extractor: Extractor) -> None:
        """`quiet` progress chizig'ini jimlatmaydi — u alohida bayroq.

        Usiz har bir yuklash systemd jurnaliga o'nlab "[download] 12.3% of"
        bo'lagini yozadi va jurnal nosozlikni qidirish uchun yaroqsiz bo'ladi.
        """
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["quiet"] is True
        assert options["noprogress"] is True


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
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Chegara sozlamadan olinadi (50 MB shifti bu yerda xalaqit bermasin)."""
        await settings_service.set("limits.max_file_size_mb", 128)
        extractor = Extractor(settings_service, tmp_path, local_api=True)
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
        # Satr bilan solishtirish yaroqsiz edi: yt-dlp `ImpersonateTarget`
        # kutadi va satr berilsa `AssertionError` bilan yiqiladi. Bu test
        # aynan o'sha nuqsonni qadab qo'ygan edi.
        assert options["impersonate"].client == "chrome"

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
        assert "FFmpegMetadata" in keys
        assert options.get("merge_output_format") == "mp4"

    async def test_audio_quality_extracts_audio(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="audio")
        keys = [p.get("key") for p in options["postprocessors"]]
        assert "FFmpegExtractAudio" in keys
        assert "FFmpegMetadata" in keys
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


class TestQualitySizeEstimation:
    """Hajm hisoblash — tarmoqsiz, sun'iy MediaInfo bilan."""

    @staticmethod
    def _info() -> MediaInfo:
        from app.modules.download.infrastructure.extractor import MediaFormat, MediaInfo

        return MediaInfo(
            media_id="x",
            title="Sinov",
            duration_s=213,
            thumbnail=None,
            uploader="A",
            view_count=100,
            is_live=False,
            formats=(
                MediaFormat("140", "audio", "m4a", 3_400_000, None, True),
                MediaFormat("134", "360p", "mp4", 8_800_000, 360, False),
                MediaFormat("136", "720p", "mp4", 19_800_000, 720, False),
                MediaFormat("137", "1080p", "mp4", 92_900_000, 1080, False),
            ),
        )

    def test_video_size_includes_audio(self) -> None:
        from app.modules.download.infrastructure.extractor import estimate_quality_sizes

        sizes = estimate_quality_sizes(self._info(), ["720p"])
        # 19.8 MB video + 3.4 MB audio ≈ 22.1 MB
        assert "720p" in sizes
        assert "MB" in sizes["720p"]

    def test_audio_size_is_reported(self) -> None:
        from app.modules.download.infrastructure.extractor import estimate_quality_sizes

        sizes = estimate_quality_sizes(self._info(), ["audio"])
        assert sizes["audio"] == "3.2 MB"

    def test_missing_size_is_omitted(self) -> None:
        """Hajmi noma'lum format tugmada hajmsiz qolishi kerak."""
        from app.modules.download.infrastructure.extractor import (
            MediaFormat,
            MediaInfo,
            estimate_quality_sizes,
        )

        info = MediaInfo(
            media_id="x",
            title="t",
            duration_s=None,
            thumbnail=None,
            uploader=None,
            view_count=None,
            is_live=False,
            formats=(MediaFormat("18", "720p", "mp4", None, 720, False),),
        )
        assert estimate_quality_sizes(info, ["720p", "1080p"]) == {}

    def test_large_size_uses_gigabytes(self) -> None:
        from app.modules.download.infrastructure.extractor import (
            MediaFormat,
            MediaInfo,
            estimate_quality_sizes,
        )

        info = MediaInfo(
            media_id="x",
            title="t",
            duration_s=None,
            thumbnail=None,
            uploader=None,
            view_count=None,
            is_live=False,
            formats=(MediaFormat("h", "2160p", "mp4", 3_000_000_000, 2160, False),),
        )
        result = estimate_quality_sizes(info, ["2160p"])
        assert "GB" in result["2160p"]

    def test_empty_formats_yield_empty(self) -> None:
        from app.modules.download.infrastructure.extractor import MediaInfo, estimate_quality_sizes

        info = MediaInfo(
            media_id="x",
            title="t",
            duration_s=None,
            thumbnail=None,
            uploader=None,
            view_count=None,
            is_live=False,
        )
        assert estimate_quality_sizes(info, ["360p", "720p", "audio"]) == {}


class TestUploadLimitGuard:
    """Lokal Bot API bo'lmasa chegara 50 MB da kesiladi.

    Reyestrdagi sukut 2000 MB — u lokal Bot API serverini nazarda tutadi.
    Server ulanmagan bo'lsa Telegram yuborishda rad etadi, ya'ni foydalanuvchi
    faylni kutib, keyin xato oladi. Chegara yuklashdan oldin kesilishi kerak.
    """

    async def test_without_local_api_caps_at_fifty(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 2000)
        extractor = Extractor(settings_service, tmp_path, local_api=False)

        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["max_filesize"] == 50 * 1_048_576

    async def test_with_local_api_uses_full_setting(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 2000)
        extractor = Extractor(settings_service, tmp_path, local_api=True)

        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["max_filesize"] == 2000 * 1_048_576

    async def test_smaller_setting_wins_over_cap(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Admin 20 MB qo'ysa, 50 MB shifti uni ko'tarmasligi kerak."""
        await settings_service.set("limits.max_file_size_mb", 20)
        extractor = Extractor(settings_service, tmp_path, local_api=False)

        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["max_filesize"] == 20 * 1_048_576

    async def test_default_container_wiring_has_no_local_api(self, container: Container) -> None:
        """Testlarda BOT_API_URL bo'sh — demak konteyner 50 MB rejimida."""
        await container.settings.set("limits.max_file_size_mb", 2000)
        options = await container.extractor.build_options(platform="youtube", quality="720p")
        assert options["max_filesize"] == 50 * 1_048_576


class TestSizeMatchesWhatYtDlpPicks:
    """Ko'rsatilgan hajm haqiqatan yuklanadigan fayl hajmi bo'lishi kerak.

    Topilgan sana: 2026-09-04, birinchi jonli yuklashda. Picker 1080p uchun
    80.5 MB deb ko'rsatgan, haqiqatda 32.3 MB tushgan. Sabab: bu yerda
    `max(filesize)` olinardi (H.264 nusxasi), yt-dlp esa `bestvideo` bilan
    ro'yxatdagi **oxirgi** — samaraliroq VP9/AV1 — formatni yuklaydi.

    yt-dlp formatlarni yomondan yaxshiga qarab tartiblaydi, shuning uchun
    to'g'ri javob "eng katta" emas, "oxirgi mos".
    """

    @staticmethod
    def _info() -> MediaInfo:
        """Bir balandlikda ikki kodek: katta H.264, keyin kichik VP9."""
        from app.modules.download.infrastructure.extractor import MediaFormat, MediaInfo

        return MediaInfo(
            media_id="x",
            title="Sinov",
            duration_s=213,
            thumbnail=None,
            uploader="A",
            view_count=100,
            is_live=False,
            formats=(
                MediaFormat("140", "audio-katta", "m4a", 5_000_000, None, True),
                MediaFormat("251", "audio-yaxshi", "webm", 3_000_000, None, True),
                MediaFormat("137", "1080p h264", "mp4", 90_000_000, 1080, False),
                MediaFormat("248", "1080p vp9", "webm", 30_000_000, 1080, False),
            ),
        )

    def test_picks_last_format_not_largest(self) -> None:
        from app.modules.download.infrastructure.extractor import estimate_quality_sizes

        sizes = estimate_quality_sizes(self._info(), ["1080p"])
        # 30 MB video + 3 MB audio = 33 MB; "max" mantiqi 95 MB berardi.
        assert sizes["1080p"] == "31.5 MB"

    def test_audio_also_uses_last_not_largest(self) -> None:
        from app.modules.download.infrastructure.extractor import estimate_quality_sizes

        sizes = estimate_quality_sizes(self._info(), ["audio"])
        assert sizes["audio"] == "2.9 MB"

    def test_single_format_per_height_is_unchanged(self) -> None:
        """Bitta format bo'lsa eski va yangi mantiq bir xil natija beradi."""
        from app.modules.download.infrastructure.extractor import (
            MediaFormat,
            MediaInfo,
            estimate_quality_sizes,
        )

        info = MediaInfo(
            media_id="x",
            title="T",
            duration_s=10,
            thumbnail=None,
            uploader=None,
            view_count=None,
            is_live=False,
            formats=(
                MediaFormat("140", "audio", "m4a", 1_048_576, None, True),
                MediaFormat("136", "720p", "mp4", 10_485_760, 720, False),
            ),
        )
        assert estimate_quality_sizes(info, ["720p"])["720p"] == "11.0 MB"


class TestImpersonationOptions:
    """Instagram/TikTok uchun brauzer taqlidi to'g'ri berilishi kerak.

    Ikkala nuqson ham 2026-09-04 da, birinchi jonli Instagram yuklashida
    topildi — 796 test ularni ko'rmagan edi, chunki testlar `impersonate`
    qiymatining faqat borligini tekshirardi, tipini va qayerda qo'yilishini
    emas.
    """

    async def test_target_is_an_object_not_a_string(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """yt-dlp `assert isinstance(target, ImpersonateTarget)` qiladi.

        Satr berilsa butun yuklash `AssertionError` bilan yiqilardi.
        """
        from yt_dlp.networking.impersonate import ImpersonateTarget

        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="instagram", quality="720p")
        assert isinstance(options["impersonate"], ImpersonateTarget)

    async def test_probe_also_impersonates(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Probe har havola uchun birinchi tarmoq so'rovi.

        Ilgari `for_probe` bloki `impersonate` dan oldin qaytardi, ya'ni probe
        taqlidsiz ketardi va TikTok uni TLS darajasida uzardi.
        """
        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="tiktok", quality="720p", for_probe=True)
        assert "impersonate" in options, "probe taqlidsiz ketyapti"

    async def test_target_comes_from_settings(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Taqlid qilinadigan brauzer reyestrdan olinadi, kodda emas."""
        await settings_service.set("downloader.impersonate_target", "safari")
        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="instagram", quality="720p")
        assert options["impersonate"].client == "safari"

    async def test_youtube_does_not_impersonate(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """YouTube taqlid talab qilmaydi — bekorga qo'shilmasin."""
        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert "impersonate" not in options

    async def test_can_be_disabled_from_settings(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("downloader.impersonate_required", False)
        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="instagram", quality="720p")
        assert "impersonate" not in options


class TestFormatFallback:
    """Balandligi noma'lum formatlar ham yuklanishi kerak.

    Topilgan sana: 2026-09-05, Facebook'ni sinaganda. Facebook bitta format
    qaytaradi va uning `height` maydoni `None`. Zanjir `height<=720` bilan
    tugagani uchun hech narsa mos kelmasdi va yt-dlp "Requested format is not
    available" berardi — foydalanuvchi mavjud videoni ololmasdi.

    Bu yerda haqiqiy yt-dlp format selektori ishlatiladi, tarmoqqa chiqmasdan.
    """

    @staticmethod
    def _resolve(quality: str, formats: list[dict[str, Any]]) -> list[str]:
        """Sifatning selektori VA saralashini sun'iy format ro'yxatiga qo'llaydi.

        Saralashsiz sinash yolg'on natija beradi: 2026-09-11 dan tanlovni
        `QUALITY_SORT` hal qiladi, selektorning o'zi `bestvideo*+bestaudio`.
        """
        from yt_dlp import YoutubeDL

        params: dict[str, Any] = {"quiet": True, "no_warnings": True}
        if sort := QUALITY_SORT.get(quality):
            params["format_sort"] = list(sort)
        with YoutubeDL(params) as ydl:
            info: dict[str, Any] = {"formats": formats, "incomplete_formats": True}
            ydl.sort_formats(info)
            chosen = ydl.build_format_selector(QUALITY_FORMATS[quality])(info)
            return [f["format_id"] for f in chosen]

    def test_height_less_format_still_resolves(self) -> None:
        """Facebook naqshi: bitta format, `height` yo'q."""
        formats: list[dict[str, Any]] = [{"format_id": "sd", "url": "http://x/1", "ext": "mp4"}]
        for quality in ("240p", "360p", "480p", "720p", "1080p"):
            picked = self._resolve(quality, formats)
            assert picked == ["sd"], f"{quality} zaxiraga tushmadi: {picked}"

    def test_height_aware_choice_is_unchanged(self) -> None:
        """Balandlik ma'lum bo'lsa, avvalgidek eng mos format tanlanadi."""
        formats: list[dict[str, Any]] = [
            {"format_id": "low", "url": "http://x/1", "ext": "mp4", "height": 360},
            {"format_id": "mid", "url": "http://x/2", "ext": "mp4", "height": 720},
            {"format_id": "high", "url": "http://x/3", "ext": "mp4", "height": 1080},
        ]
        assert self._resolve("720p", formats) == ["mid"]
        assert self._resolve("360p", formats) == ["low"]

    def test_vertical_video_is_judged_by_its_short_side(self) -> None:
        """720x1280 reel — 720p. Ilgari `height<=720` uni chiqarib tashlardi.

        2026-09-11 RAW: Instagram reel `CVOKMVNARZX` 720p so'rovda 312x554
        berardi, holbuki 720x1280 avc1 mavjud edi.
        """
        formats: list[dict[str, Any]] = [
            {
                "format_id": "small",
                "url": "http://x/1",
                "ext": "mp4",
                "width": 312,
                "height": 554,
                "vcodec": "avc1.4d401e",
                "acodec": "mp4a.40.2",
            },
            {
                "format_id": "hd",
                "url": "http://x/2",
                "ext": "mp4",
                "width": 720,
                "height": 1280,
                "vcodec": "avc1.4d401f",
                "acodec": "mp4a.40.2",
            },
            {
                "format_id": "fhd",
                "url": "http://x/3",
                "ext": "mp4",
                "width": 1080,
                "height": 1920,
                "vcodec": "avc1.640028",
                "acodec": "mp4a.40.2",
            },
        ]
        assert self._resolve("720p", formats) == ["hd"]

    def test_same_size_prefers_h264_over_av1(self) -> None:
        """iPhone'dagi Telegram AV1 ni o'ynamaydi (Telegram-iOS #2127).

        YouTube standart saralashda AV1 ni oladi — 2026-09-11 da jonli
        `dQw4w9WgXcQ` 720p so'rovda aynan AV1+Opus berdi.
        """
        formats: list[dict[str, Any]] = [
            {
                "format_id": "h264",
                "url": "http://x/1",
                "ext": "mp4",
                "width": 1280,
                "height": 720,
                "vcodec": "avc1.4d401f",
                "acodec": "none",
                "tbr": 900,
            },
            {
                "format_id": "av1",
                "url": "http://x/2",
                "ext": "mp4",
                "width": 1280,
                "height": 720,
                "vcodec": "av01.0.05M.08",
                "acodec": "none",
                "tbr": 600,
            },
            {
                "format_id": "opus",
                "url": "http://x/3",
                "ext": "webm",
                "vcodec": "none",
                "acodec": "opus",
                "abr": 130,
            },
            {
                "format_id": "aac",
                "url": "http://x/4",
                "ext": "m4a",
                "vcodec": "none",
                "acodec": "mp4a.40.2",
                "abr": 128,
            },
        ]
        # yt-dlp birlashgan tanlovni bitta `video+audio` ID bilan qaytaradi.
        assert self._resolve("720p", formats) == ["h264+aac"]

    def test_every_video_quality_has_a_total_fallback(self) -> None:
        """Hech bir sifat zanjiri shartsiz zaxirasiz qolmasin."""
        for quality, selector in QUALITY_FORMATS.items():
            if quality == "audio":
                continue
            last = selector.split("/")[-1]
            assert last in ("best", "worst"), f"{quality} zanjiri zaxirasiz: {selector}"


class TestAvailableQualities:
    """Manbada mavjud bo'lmagan sifat taklif qilinmasin.

    Bugun ikki marta ko'rildi: "Me at the zoo" (240p) uchun 360p/480p/720p/
    1080p tugmalari bir xil "0.5 MB" ko'rsatdi, Facebook esa balandliksiz
    bitta format qaytardi.
    """

    OFFERED: ClassVar[list[str]] = ["360p", "480p", "720p", "1080p", "audio"]

    @staticmethod
    def _info(heights: list[int], *, with_audio: bool = True) -> MediaInfo:
        from app.modules.download.infrastructure.extractor import MediaFormat, MediaInfo

        formats = [MediaFormat(f"v{h}", f"{h}p", "mp4", 1_000_000, h, False) for h in heights]
        if with_audio:
            formats.append(MediaFormat("a", "audio", "m4a", 100_000, None, True))
        return MediaInfo(
            media_id="x",
            title="T",
            duration_s=10,
            thumbnail=None,
            uploader=None,
            view_count=None,
            is_live=False,
            formats=tuple(formats),
        )

    def test_taller_qualities_are_dropped(self) -> None:
        from app.modules.download.infrastructure.extractor import available_qualities

        got = available_qualities(self._info([360, 480]), self.OFFERED)
        assert got == ["360p", "480p", "audio"]

    def test_all_kept_when_source_is_tall(self) -> None:
        from app.modules.download.infrastructure.extractor import available_qualities

        got = available_qualities(self._info([360, 720, 1080]), self.OFFERED)
        assert got == self.OFFERED

    def test_source_below_every_offer_keeps_the_smallest(self) -> None:
        """240p manba: 360p ham baland, lekin bitta video varianti qolishi kerak."""
        from app.modules.download.infrastructure.extractor import available_qualities

        got = available_qualities(self._info([240]), self.OFFERED)
        assert got[0] == "360p"
        assert "1080p" not in got

    def test_no_format_metadata_means_no_choice(self) -> None:
        """Facebook/karusel naqshi: balandlik yo'q → tanlov ham yo'q."""
        from app.modules.download.infrastructure.extractor import available_qualities

        assert available_qualities(self._info([]), self.OFFERED) == []

    def test_audio_survives_when_video_exists(self) -> None:
        from app.modules.download.infrastructure.extractor import available_qualities

        assert "audio" in available_qualities(self._info([720]), self.OFFERED)


class TestDiskSpaceGuard:
    """Disk to'lishidan oldin yuklash rad etilishi kerak.

    yt-dlp video va audioni alohida yuklab birlashtiradi — tugagan faylning
    ikki barobariga yaqin joy vaqtincha band bo'ladi. Sakkizta parallel ish
    2000 MB chegarasi bilan 32 GB gacha yeyishi mumkin. Disk to'lsa MySQL ham
    yozolmay qoladi, ya'ni butun bot yiqiladi — shuning uchun to'xtatish
    yuklash boshlanishidan oldin bo'lishi kerak.
    """

    @staticmethod
    def _free_mb(path: Path) -> int:
        return shutil.disk_usage(path).free // 1_048_576

    async def test_refuses_when_free_space_is_below_the_threshold(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.min_free_disk_mb", self._free_mb(tmp_path) + 1024)
        extractor = Extractor(settings_service, tmp_path)

        with pytest.raises(NoDiskSpaceError):
            await extractor._ensure_disk_space()

    async def test_allows_when_space_is_available(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.min_free_disk_mb", 1)
        extractor = Extractor(settings_service, tmp_path)

        await extractor._ensure_disk_space()

    async def test_zero_disables_the_check(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Chegara 0 bo'lsa disk umuman o'qilmasligi kerak."""
        await settings_service.set("limits.min_free_disk_mb", 0)
        extractor = Extractor(settings_service, tmp_path / "yo'q")

        await extractor._ensure_disk_space()

    async def test_missing_download_dir_does_not_crash(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Papka hali yaratilmagan bo'lsa ham tekshiruv ishlashi kerak."""
        await settings_service.set("limits.min_free_disk_mb", 1)
        extractor = Extractor(settings_service, tmp_path / "hali" / "yaratilmagan")

        await extractor._ensure_disk_space()


class TestDimensionBackfill:
    """Metadata o'lchamsiz kelganda fayldan o'qiladi.

    Telegram `width`/`height` siz yuborilgan videoning nisbatini o'zi taxmin
    qiladi — vertikal manbalar (Reels, Shorts) noto'g'ri kadrda chiqadi.
    Odatiy holatda yt-dlp o'lchamni beradi va qo'shimcha jarayon ishga
    tushmasligi kerak.
    """

    @staticmethod
    def _file(path: Path, **kw: Any) -> DownloadedFile:
        defaults: dict[str, Any] = {
            "path": path,
            "size": path.stat().st_size if path.exists() else 1,
            "ext": path.suffix.lstrip("."),
            "title": "sinov",
            "duration_s": 10,
        }
        return DownloadedFile(**{**defaults, **kw})

    async def test_reads_dimensions_when_metadata_is_empty(
        self, extractor: Extractor, sample_video: Path
    ) -> None:
        filled = await extractor._with_dimensions(self._file(sample_video))
        assert (filled.width, filled.height) == (320, 240)

    async def test_keeps_metadata_when_present(
        self, extractor: Extractor, sample_video: Path
    ) -> None:
        """Metadata bor bo'lsa fayl umuman o'qilmaydi."""
        item = self._file(sample_video, width=1920, height=1080)
        assert await extractor._with_dimensions(item) is item

    async def test_skips_audio(self, extractor: Extractor, tmp_path: Path) -> None:
        item = self._file(tmp_path / "qoshiq.mp3")
        assert await extractor._with_dimensions(item) is item

    async def test_survives_unreadable_file(self, extractor: Extractor, tmp_path: Path) -> None:
        """ffprobe o'qiy olmasa yuklash yiqilmasligi kerak."""
        broken = tmp_path / "buzuq.mp4"
        broken.write_text("video emas")
        filled = await extractor._with_dimensions(self._file(broken))
        assert filled.width is None and filled.height is None


class TestVideoCover:
    """Muqova manba thumbnail'idan olinadi.

    Telegram muqovasiz videoga tasodifiy kadr qo'yadi. Thumbnail'ni yt-dlp
    yuklaydi — ya'ni taqlid va sarlavhalar video bilan bir xil yo'ldan
    o'tadi; o'zimiz so'rasak Instagram va Facebook CDN'lari rad etardi.
    """

    async def test_requests_thumbnail_for_video(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["writethumbnail"] is True
        assert options["postprocessors"][0]["key"] == "FFmpegThumbnailsConvertor"
        assert options["postprocessors"][0]["format"] == "jpg"
        assert options["postprocessors"][1]["key"] == "FFmpegMetadata"

    async def test_setting_turns_it_off(
        self, settings_service: SettingsService, extractor: Extractor
    ) -> None:
        await settings_service.set("downloader.video_cover", False)
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert "writethumbnail" not in options
        keys = [p.get("key") for p in options.get("postprocessors", [])]
        assert keys == ["FFmpegMetadata"]

    async def test_audio_keeps_its_own_postprocessor(self, extractor: Extractor) -> None:
        """Ovoz ajratuvchi buzilmasligi kerak, muqova esa audioda ham bo'ladi.

        Ilgari bu yerda "audio rejimda muqova ma'nosiz" deb yozilgan edi va
        `writethumbnail` audio uchun o'chirilgan edi. 2026-09-09 da qaror
        qaytarildi: MP3 muqovasi Telegram pleerida va telefonning musiqa
        ro'yxatida ko'rinadi, ya'ni ma'nosiz emas — jonli sinovda audio
        muqovasiz kelgani sezildi.
        """
        options = await extractor.build_options(platform="youtube", quality="audio")
        assert options["writethumbnail"] is True

        keys = [step["key"] for step in options["postprocessors"]]
        assert "FFmpegExtractAudio" in keys
        assert keys.index("FFmpegThumbnailsConvertor") < keys.index("FFmpegExtractAudio")
        assert keys.index("FFmpegExtractAudio") < keys.index("FFmpegMetadata")

    async def test_attaches_thumbnail_lying_next_to_the_video(
        self, extractor: Extractor, sample_video: Path
    ) -> None:
        cover = sample_video.with_suffix(".jpg")
        cover.write_bytes(b"\xff\xd8\xff")
        item = TestDimensionBackfill._file(sample_video, width=320, height=240)
        assert extractor._with_cover(item).cover_path == cover

    async def test_no_thumbnail_is_not_an_error(
        self, extractor: Extractor, sample_video: Path
    ) -> None:
        item = TestDimensionBackfill._file(sample_video, width=320, height=240)
        assert extractor._with_cover(item).cover_path is None

    async def test_audio_gets_a_cover_too(self, extractor: Extractor, tmp_path: Path) -> None:
        """MP3 yonidagi jpg muqova bo'lib biriktiriladi.

        Ilgari audio bu yerda ataylab chetlab o'tilardi. Qaror 2026-09-09
        da qaytarildi: muqova Telegram pleerida va telefonning musiqa
        ro'yxatida ko'rinadi.
        """
        song = tmp_path / "qoshiq.mp3"
        song.write_bytes(b"id3")
        cover = tmp_path / "qoshiq.jpg"
        cover.write_bytes(b"\xff\xd8\xff")
        assert extractor._with_cover(TestDimensionBackfill._file(song)).cover_path == cover

    async def test_audio_without_a_cover_is_fine(
        self, extractor: Extractor, tmp_path: Path
    ) -> None:
        song = tmp_path / "muqovasiz.mp3"
        song.write_bytes(b"id3")
        assert extractor._with_cover(TestDimensionBackfill._file(song)).cover_path is None


class TestPhotoDetection:
    """Videosiz post rasm sifatida yuborilishi kerak.

    Pinterest pinlarining ko'pi va Instagram postlarining bir qismi
    videosiz keladi. Ilgari ular "video format topilmadi" xatosini berardi
    va foydalanuvchi hech narsa olmasdi, holbuki `platform.pinterest`
    "video va rasm" deb va'da qilardi.
    """

    @pytest.mark.parametrize("ext", ["jpg", "jpeg", "png", "webp"])
    def test_image_extensions_are_photos(self, ext: str, tmp_path: Path) -> None:
        item = TestDimensionBackfill._file(tmp_path / f"rasm.{ext}")
        assert item.is_photo is True
        assert item.is_audio is False

    @pytest.mark.parametrize("ext", ["mp4", "mkv", "mp3"])
    def test_other_extensions_are_not_photos(self, ext: str, tmp_path: Path) -> None:
        assert TestDimensionBackfill._file(tmp_path / f"fayl.{ext}").is_photo is False


class TestSubtitles:
    """`downloader.subtitles` — yozuvni alohida `.srt` qilib olish.

    Standart holatda o'chiq: subtitle har yuklashga qo'shimcha so'rov va
    fayl qo'shadi, foydalanuvchilarning ko'pchiligiga esa kerak emas.
    """

    async def test_disabled_by_default_adds_nothing(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert "writesubtitles" not in options

    async def test_enabled_requests_the_configured_languages(
        self, settings_service: SettingsService, extractor: Extractor
    ) -> None:
        await settings_service.set("downloader.subtitles", True)
        await settings_service.set("downloader.subtitle_langs", ["uz", "ru"])
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert options["writesubtitles"] is True
        assert options["writeautomaticsub"] is True, "avtomatik yozuv ham kerak"
        assert options["subtitleslangs"] == ["uz", "ru"]
        assert options["subtitlesformat"] == "srt"

    async def test_probe_never_downloads_subtitles(
        self, settings_service: SettingsService, extractor: Extractor
    ) -> None:
        """Sifat tanlash uchun qilingan so'rov faylga tegmasligi kerak."""
        await settings_service.set("downloader.subtitles", True)
        options = await extractor.build_options(platform="youtube", quality="720p", for_probe=True)
        assert "writesubtitles" not in options

    def test_only_files_that_exist_are_reported(self, tmp_path: Path) -> None:
        """Manbada til bo'lmasa yt-dlp jimgina o'tkazib yuboradi.

        `requested_subtitles` da yozuv qoladi, fayl esa yozilmaydi — uni
        yuborishga urinsak `FSInputFile` yiqilardi.
        """
        real = tmp_path / "video.uz.srt"
        real.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")
        raw: dict[str, Any] = {
            "requested_subtitles": {
                "uz": {"filepath": str(real)},
                "ru": {"filepath": str(tmp_path / "video.ru.srt")},
            }
        }
        assert Extractor._resolve_subtitles(raw) == [real]

    def test_missing_key_is_not_an_error(self) -> None:
        assert Extractor._resolve_subtitles({}) == []


class TestCookies:
    """`downloader.cookies_file` — "Sign in to confirm" ning yagona yechimi.

    2026-09-10 jonli bazada 20 ta nosozlikning 14 tasi `extract_failed`
    edi. `extractor.py` "sign in to confirm" ni tanib `AuthRequiredError`
    beradi, lekin uni HAL QILADIGAN vosita yo'q edi.
    """

    async def test_nothing_is_passed_when_unset(self, extractor: Extractor) -> None:
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert "cookiefile" not in options

    async def test_an_existing_file_is_passed(
        self, settings_service: SettingsService, extractor: Extractor, tmp_path: Path
    ) -> None:
        jar = tmp_path / "cookies.txt"
        jar.write_text("# Netscape HTTP Cookie File\n")
        await settings_service.set("downloader.cookies_file", str(jar))

        options = await extractor.build_options(platform="youtube", quality="720p")

        assert options["cookiefile"] == str(jar)

    async def test_the_probe_carries_cookies_too(
        self, settings_service: SettingsService, extractor: Extractor, tmp_path: Path
    ) -> None:
        """Sifat tanlash ekraniga yetish uchun ham cookie kerak.

        YouTube "Sign in to confirm" ni metama'lumot so'ralganda ham
        qaytaradi — cookiesiz probe yiqilsa, foydalanuvchi tugmalarni
        umuman ko'rmasdi.
        """
        jar = tmp_path / "cookies.txt"
        jar.write_text("# Netscape HTTP Cookie File\n")
        await settings_service.set("downloader.cookies_file", str(jar))

        options = await extractor.build_options(platform="youtube", quality="720p", for_probe=True)

        assert options["cookiefile"] == str(jar)

    async def test_instagram_goes_anonymous_first(
        self, settings_service: SettingsService, extractor: Extractor, tmp_path: Path
    ) -> None:
        """Burner bitta — u faqat anonim so'rov rad etilganda ishlatiladi.

        2026-09-11 qarori (17): kesh hit'da Instagram'ga so'rov umuman ketmaydi,
        kesh miss'da avval anonim. Cookie `_anonymous_first` da qo'shiladi.
        """
        jar = tmp_path / "cookies.txt"
        jar.write_text("# Netscape HTTP Cookie File\n")
        await settings_service.set("downloader.cookies_file", str(jar))

        for probe in (False, True):
            options = await extractor.build_options(
                platform="instagram", quality="720p", for_probe=probe
            )
            assert "cookiefile" not in options

    async def test_a_missing_file_never_breaks_downloads(
        self, settings_service: SettingsService, extractor: Extractor, tmp_path: Path
    ) -> None:
        """Noto'g'ri yozilgan yo'l BARCHA yuklashni o'ldirardi.

        yt-dlp mavjud bo'lmagan `cookiefile` da `[Errno 2]` bilan uziladi
        — ya'ni admin panelda bitta harfni xato yozsa bot butunlay
        ishlamay qolardi.
        """
        await settings_service.set("downloader.cookies_file", str(tmp_path / "yo-q.txt"))

        options = await extractor.build_options(platform="youtube", quality="720p")

        assert "cookiefile" not in options

    async def test_a_directory_is_not_taken_for_a_file(
        self, settings_service: SettingsService, extractor: Extractor, tmp_path: Path
    ) -> None:
        await settings_service.set("downloader.cookies_file", str(tmp_path))
        options = await extractor.build_options(platform="youtube", quality="720p")
        assert "cookiefile" not in options
