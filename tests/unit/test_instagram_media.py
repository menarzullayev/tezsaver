"""Instagram rasm va karusel elementlari.

2026-09-11 RAW sinovi: 11 ta haqiqiy havoladan rasm posti, rasm karuseli,
20 talik aralash karusel va collab rasm — to'rttasi ham yiqilgan edi.
yt-dlp rasm elementida `No video formats found!` bilan butun karuselni
to'xtatardi; eng katta rasm tanlovi esa asl o'lchamning 44% ini berardi.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from app.modules.download.infrastructure.extractor import Extractor, _image_url, _instagram_ies
from app.modules.download.infrastructure.media_tools import ffmpeg_path, probe_dimensions, to_jpeg
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import MediaTooLargeError

pytestmark = [pytest.mark.unit, pytest.mark.integration]


class TestLargestImage:
    def test_unsized_list_takes_the_first(self) -> None:
        """Instagram nomzodlarni kattasidan boshlab beradi (o'lchamsiz)."""
        entry = {"thumbnails": [{"url": "https://c/1080"}, {"url": "https://c/720"}]}
        assert _image_url(entry) == "https://c/1080"

    def test_sized_list_takes_the_largest_area(self) -> None:
        entry = {
            "thumbnails": [
                {"url": "https://c/s", "width": 320, "height": 400},
                {"url": "https://c/l", "width": 1080, "height": 1350},
                {"url": "https://c/m", "width": 720, "height": 900},
            ]
        }
        assert _image_url(entry) == "https://c/l"

    def test_no_thumbnails_means_no_image(self) -> None:
        assert _image_url({}) is None

    @staticmethod
    def _cdn(stp: str) -> dict[str, str]:
        return {
            "url": f"https://cdn.example/x.jpg?stp={stp}&_nc_ht=x"
            if stp
            else "https://cdn.example/x.jpg?_nc_ht=x"
        }

    def test_original_at_the_end_beats_a_square_crop_at_the_start(self) -> None:
        """Collab `Db3A9Woi3Vu` (2026-09-11 RAW): [0] 1080x1080 kesim, [13] 1440x1799 asl."""
        crop = self._cdn("c0.179.1440.1440a_dst-jpg_e35_s1080x1080_tt6")
        fitted = self._cdn("dst-jpg_e35_p1080x1080_tt6")
        original = self._cdn("dst-jpg_e35_tt6")
        assert _image_url({"thumbnails": [crop, fitted, original]}) == original["url"]

    def test_original_without_stp_is_taken(self) -> None:
        """`C55V-0Bt8WW`: asl rasmda `stp` umuman yo'q (1080x1350)."""
        original = self._cdn("")
        crop = self._cdn("c0.135.1080.1080a_dst-webp_s1080x1080")
        assert _image_url({"thumbnails": [crop, original]}) == original["url"]

    def test_largest_fit_wins_when_no_original(self) -> None:
        small = self._cdn("dst-jpg_e35_p640x640_sh2.08_tt6")
        big = self._cdn("dst-jpg_e35_p1080x1080_tt6")
        assert _image_url({"thumbnails": [small, big]}) == big["url"]


class TestToJpeg:
    async def test_webp_becomes_a_full_size_jpeg(self, tmp_path: Path) -> None:
        binary = ffmpeg_path()
        if binary is None:
            pytest.skip("ffmpeg o'rnatilmagan")
        webp = tmp_path / "rasm.webp"
        process = await asyncio.create_subprocess_exec(
            binary,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=1080x1350",
            "-frames:v",
            "1",
            str(webp),
        )
        await process.wait()

        out = await to_jpeg(webp, tmp_path / "rasm.jpg")

        assert await probe_dimensions(out) == (1080, 1350)
        assert out.read_bytes()[:2] == b"\xff\xd8", "JPEG sarlavhasi emas"


@pytest.fixture
async def image_server() -> AsyncIterator[TestServer]:
    """Haqiqiy HTTP server: 2 KB lik javob."""

    async def image(_: web.Request) -> web.Response:
        return web.Response(body=b"x" * 2048)

    app = web.Application()
    app.router.add_get("/img", image)
    server = TestServer(app)
    await server.start_server()
    try:
        yield server
    finally:
        await server.close()


class TestHttpGet:
    async def test_body_is_written(
        self, settings_service: SettingsService, image_server: TestServer, tmp_path: Path
    ) -> None:
        options = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality="720p", for_probe=True
        )
        target = tmp_path / "out.bin"
        await asyncio.to_thread(
            Extractor._http_get, str(image_server.make_url("/img")), options, target, 10_000
        )
        assert target.stat().st_size == 2048

    async def test_oversize_body_is_refused(
        self, settings_service: SettingsService, image_server: TestServer, tmp_path: Path
    ) -> None:
        options = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality="720p", for_probe=True
        )
        with pytest.raises(MediaTooLargeError):
            await asyncio.to_thread(
                Extractor._http_get,
                str(image_server.make_url("/img")),
                options,
                tmp_path / "o",
                1000,
            )


class TestImageItemSafety:
    async def test_non_https_image_url_is_refused(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Manzil Instagram javobidan keladi — `file://` mahalliy faylni o'qitardi."""
        extractor = Extractor(settings_service, tmp_path)
        entry = {"id": "x", "thumbnails": [{"url": "file:///etc/passwd"}]}
        assert await extractor._image_item(entry, 10_000_000) is None
        assert not await asyncio.to_thread(lambda: list(tmp_path.glob("*.jpg")))


class TestCollectOrder:
    """Elementlar tartib bilan yig'iladi — metama'lumot siljimaydi.

    Ilgari faqat fayli bor elementlar yig'ilib, metama'lumot indeks bo'yicha
    olinardi: birinchi element faylsiz bo'lsa ikkinchi videoga birinchisining
    sarlavhasi tushardi.
    """

    async def test_each_file_keeps_its_own_title(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        video = tmp_path / "b.mp4"
        video.write_bytes(b"video")
        raw = {
            "id": "post",
            "title": "post",
            "entries": [
                {"id": "a", "title": "A", "formats": [{"format_id": "1"}]},  # tashlangan video
                {
                    "id": "b",
                    "title": "B",
                    "formats": [{"format_id": "1"}],
                    "requested_downloads": [{"filepath": str(video)}],
                },
            ],
        }
        items, skipped = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="instagram", max_bytes=10_000_000
        )
        assert [i.title for i in items] == ["B"]
        assert skipped is False

    async def test_a_skipped_video_is_not_sent_as_its_thumbnail(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Formatli, lekin faylsiz element — tashlangan video, rasm emas."""
        raw = {
            "id": "p",
            "entries": [
                {"id": "v", "formats": [{"format_id": "1"}], "thumbnails": [{"url": "https://x/t"}]}
            ],
        }
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="instagram", max_bytes=10_000_000
        )
        assert items == []


def _product(**extra: object) -> dict[str, object]:
    """`Db3A9Woi3Vu` xom javobining (2026-09-11) caption uchun kerakli qismi."""
    return {
        "pk": "3610010000000000001",
        "user": {
            "username": "collabwithcreator.in",
            "pk": "14140909057",
            "full_name": "Collab With Creators",
        },
        "coauthor_producers": [{"username": "apeitnow.official", "pk": "79990789449"}],
        "caption": {"text": "A new collaboration. A bigger impact."},
        "like_count": 25,
        "comment_count": 7,
        "like_and_view_counts_disabled": False,
        "video_versions": [
            {"url": "https://cdn.example/v.mp4", "width": 720, "height": 1280, "type": 101}
        ],
        **extra,
    }


class TestPostMetadata:
    """yt-dlp `coauthor_producers` ni o'qimaydi — collab'da faqat asosiy muallif qolardi."""

    @staticmethod
    def _extract(product: dict[str, object]) -> dict[str, Any]:
        info: dict[str, Any] = _instagram_ies()[0]()._extract_product(
            product, video_id="Db3A9Woi3Vu", get_comments=False
        )
        return info

    def test_collab_names_every_author(self) -> None:
        info = self._extract(_product())
        assert info["post_authors"] == ["collabwithcreator.in", "apeitnow.official"]
        assert (info["like_count"], info["comment_count"]) == (25, 7)

    def test_the_main_author_is_not_repeated(self) -> None:
        info = self._extract(_product(coauthor_producers=[{"username": "collabwithcreator.in"}]))
        assert info["post_authors"] == ["collabwithcreator.in"]

    def test_hidden_likes_stay_hidden(self) -> None:
        """Muallif yashirgan hisoblagich bizda ham ko'rinmaydi."""
        info = self._extract(_product(like_and_view_counts_disabled=True))
        assert info["like_count"] is None

    def test_every_carousel_item_carries_the_authors(self) -> None:
        """`_collect` elementni post bilan birlashtiradi, lekin element ustun."""
        media = [
            {"pk": "1", "image_versions2": {"candidates": [{"url": "https://cdn.example/a.jpg"}]}},
            {"pk": "2", "video_versions": [{"url": "https://cdn.example/b.mp4", "type": 101}]},
        ]
        info = self._extract(_product(carousel_media=media, like_and_view_counts_disabled=True))
        assert info["_type"] == "playlist"
        for entry in info["entries"]:
            assert entry["post_authors"] == ["collabwithcreator.in", "apeitnow.official"]
            assert entry["like_count"] is None

    def test_yt_dlp_extractor_is_replaced_in_place(self) -> None:
        """Ro'yxat oxiriga qo'shilsa, yt-dlp havolaga baribir o'zinikini topardi."""
        from yt_dlp import YoutubeDL

        post, story = _instagram_ies()
        with YoutubeDL({"quiet": True}) as ydl:
            order = list(ydl._ies)
            for patched in (post, story):
                ydl.add_info_extractor(patched())
            assert list(ydl._ies) == order
            assert isinstance(ydl.get_info_extractor("Instagram"), post)
            assert isinstance(ydl.get_info_extractor("InstagramStory"), story)

    async def test_post_fields_reach_every_item(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        video = tmp_path / "v.mp4"
        video.write_bytes(b"video")
        raw = _raw_post(video)
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="instagram", max_bytes=10_000_000
        )
        item = items[0]
        assert (item.description, item.like_count, item.comment_count, item.authors) == (
            "A day in zoo park",
            71,
            4,
            ("ragsanajamalova",),
        )

    async def test_other_platforms_keep_the_title_caption(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """YouTube ham `description` va `like_count` beradi — u yerda tavsif reklama."""
        video = tmp_path / "v.mp4"
        video.write_bytes(b"video")
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            _raw_post(video), platform="youtube", max_bytes=10_000_000
        )
        item = items[0]
        assert (item.description, item.like_count, item.authors) == (None, None, ())


def _raw_post(video: Path) -> dict[str, Any]:
    """`DQWsJ55jTD-` ko'rinishidagi post: matn, hisoblagichlar va bitta video."""
    return {
        "id": "post",
        "description": "A day in zoo park",
        "like_count": 71,
        "comment_count": 4,
        "post_authors": ["ragsanajamalova"],
        "entries": [
            {
                "id": "v",
                "formats": [{"format_id": "1"}],
                "requested_downloads": [{"filepath": str(video)}],
            }
        ],
    }
