"""Sifat tanlash — vertikal video va kodek afzalligi.

2026-09-11 RAW o'lchovi ikki nuqsonni ko'rsatdi: vertikal 720x1280 video
"1280p" deb baholanardi (720p so'rovda 312x554 kelardi), YouTube esa
AV1+Opus berardi — iPhone'dagi Telegram ikkalasini ham o'ynamaydi.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import (
    QUALITY_FORMATS,
    QUALITY_SORT,
    Extractor,
    MediaFormat,
    MediaInfo,
    available_qualities,
    estimate_quality_sizes,
)
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = pytest.mark.unit


def _info(*formats: MediaFormat) -> MediaInfo:
    return MediaInfo(
        media_id="x",
        title="t",
        duration_s=10,
        thumbnail=None,
        uploader=None,
        view_count=None,
        is_live=False,
        formats=formats,
    )


class TestResolution:
    @pytest.mark.parametrize(
        ("width", "height", "expected"),
        [
            (720, 1280, 720),
            (1280, 720, 720),
            (None, 480, 480),
            (1080, None, 1080),
            (None, None, None),
        ],
    )
    def test_res_is_the_short_side(
        self, width: int | None, height: int | None, expected: int | None
    ) -> None:
        assert MediaFormat("f", "?", "mp4", 1, height, False, width=width).res == expected

    def test_vertical_labels_use_the_short_side(self) -> None:
        info = Extractor._to_media_info(
            {
                "id": "x",
                "formats": [{"format_id": "v", "width": 720, "height": 1280, "vcodec": "avc1"}],
            }
        )
        assert info.formats[0].quality == "720p"

    def test_vertical_source_does_not_offer_1080p(self) -> None:
        """720x1280 manba 1080p ni bera olmaydi — tugma soxta bo'lardi."""
        info = _info(
            MediaFormat("s", "360p", "mp4", 1, 640, False, width=360),
            MediaFormat("h", "720p", "mp4", 1, 1280, False, width=720),
        )
        assert available_qualities(info, ["360p", "720p", "1080p"]) == ["360p", "720p"]


class TestSizeEstimate:
    """Hajm tugmasi yt-dlp HAQIQATAN oladigan formatni aks ettirishi kerak."""

    def test_same_size_h264_is_counted_not_av1(self) -> None:
        info = _info(
            MediaFormat(
                "h264", "720p", "mp4", 30_000_000, 720, False, width=1280, vcodec="avc1.4d401f"
            ),
            MediaFormat(
                "av1", "720p", "mp4", 20_000_000, 720, False, width=1280, vcodec="av01.0.05M.08"
            ),
            MediaFormat("aac", "audio", "m4a", 2_000_000, None, True, acodec="mp4a.40.2"),
            MediaFormat("opus", "audio", "webm", 1_000_000, None, True, acodec="opus"),
        )
        # 30 MB H.264 + 2 MB AAC; eski mantiq 20 + 1 = 21 MB derdi.
        assert estimate_quality_sizes(info, ["720p"])["720p"] == "30.5 MB"

    def test_audio_quality_is_unaffected(self) -> None:
        """ "audio" mp3 ga o'giriladi — saralashsiz, ya'ni oxirgi format."""
        info = _info(
            MediaFormat("aac", "audio", "m4a", 2_000_000, None, True, acodec="mp4a.40.2"),
            MediaFormat("opus", "audio", "webm", 1_000_000, None, True, acodec="opus"),
        )
        assert estimate_quality_sizes(info, ["audio"])["audio"] == "977 KB"

    def test_vertical_720p_is_counted(self) -> None:
        info = _info(
            MediaFormat("s", "?", "mp4", 1_000_000, 554, False, width=312, vcodec="avc1"),
            MediaFormat("h", "?", "mp4", 4_000_000, 1280, False, width=720, vcodec="avc1"),
        )
        assert estimate_quality_sizes(info, ["720p"])["720p"] == "3.8 MB"


class TestOptions:
    @pytest.mark.parametrize("quality", ["144p", "360p", "720p", "1080p"])
    async def test_video_qualities_carry_the_sort(
        self, settings_service: SettingsService, tmp_path: Path, quality: str
    ) -> None:
        options = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality=quality
        )
        assert options["format"] == QUALITY_FORMATS[quality]
        assert options["format_sort"] == [f"res:{quality[:-1]}", "vcodec:h264", "acodec:aac"]

    async def test_audio_quality_has_no_sort(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        options = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality="audio"
        )
        assert "format_sort" not in options

    def test_every_video_quality_is_sorted(self) -> None:
        video = {q for q in QUALITY_FORMATS if q != "audio"}
        assert set(QUALITY_SORT) == video
