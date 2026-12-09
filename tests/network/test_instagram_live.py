"""Jonli Instagram — 2026-09-11 dagi haqiqiy havolalar, botning o'z yo'li bilan.

FAQAT QO'LDA (2026-09-11 qarori, 19):

    pytest -m instagram tests/network/test_instagram_live.py

CI runner shu mashinada — har yugurish botning Instagram kvotasidan ~15 so'rov
yeydi, shuning uchun `instagram` belgisi standart yugurishdan chiqarilgan.
Havolalar vaqt o'tishi bilan o'chadi: yiqilish avval havolani tekshirishni
anglatadi.

Burner cookie fayli `IG_BURNER_COOKIES` da berilsa, cookie talab qiladigan
holatlar ham sinaladi; berilmasa ularning anonim rad etilishi tekshiriladi.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import DownloadedFile, Extractor
from app.modules.download.infrastructure.media_tools import probe_codecs
from app.modules.download.infrastructure.url_parser import parse
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import AuthRequiredError, MediaNotFoundError, PlatformRateLimitError

# 20 elementli karusel H.264 ga o'girilishi bilan standart 120 s dan uzoq.
pytestmark = [pytest.mark.instagram, pytest.mark.requires_redis, pytest.mark.timeout(600)]

BURNER = os.environ.get("IG_BURNER_COOKIES", "")


@pytest.fixture
async def extractor(settings_service: SettingsService, tmp_path: Path) -> Extractor:
    await settings_service.set("limits.min_free_disk_mb", 0)
    if BURNER:
        await settings_service.set("downloader.cookies_file", BURNER)
    return Extractor(settings_service, tmp_path)


async def _download(extractor: Extractor, url: str) -> list[DownloadedFile]:
    parsed = parse(url)
    return await extractor.download_all(
        parsed.original_url, platform=parsed.platform, quality="720p"
    )


def _kinds(items: list[DownloadedFile]) -> str:
    """R — rasm, V — video, post tartibida."""
    return "".join("R" if item.is_photo else "V" for item in items)


class TestPosts:
    async def test_a_photo_comes_in_its_original_size(self, extractor: Extractor) -> None:
        [item] = await _download(extractor, "https://www.instagram.com/p/C55V-0Bt8WW/")
        assert item.is_photo
        assert (item.width, item.height) == (1080, 1350)

    async def test_a_photo_carousel_comes_whole(self, extractor: Extractor) -> None:
        items = await _download(extractor, "https://www.instagram.com/p/DJ1Cd3voHl0/")
        assert _kinds(items) == "RRR"
        assert items[0].authors == ("narzullayevme",)

    async def test_a_mixed_carousel_keeps_its_order(self, extractor: Extractor) -> None:
        items = await _download(extractor, "https://www.instagram.com/p/DQWsJ55jTD-/")
        assert _kinds(items) == "RVRRVRVRVVVVVRRVVVVV"
        assert items[0].description
        assert items[0].like_count

    async def test_a_collab_names_both_authors(self, extractor: Extractor) -> None:
        [item] = await _download(extractor, "https://www.instagram.com/p/Db3A9Woi3Vu/")
        assert item.authors == ("collabwithcreator.in", "apeitnow.official")

    async def test_a_reel_plays_on_iphone(self, extractor: Extractor) -> None:
        """Telegram-iOS VP9 ni xira ko'rsatadi (#811) — H.264 bo'lishi shart."""
        [item] = await _download(extractor, "https://www.instagram.com/reel/DamkG_nscBO/")
        video, _ = await probe_codecs(item.path)
        assert video == "h264"

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.instagram.com/uniep_rasmiy/reel/Dc--loCslZ0/",
            "https://m.instagram.com/reel/Dc--loCslZ0/",
        ],
    )
    async def test_other_link_shapes_work(self, extractor: Extractor, url: str) -> None:
        assert await _download(extractor, url)


class TestRefusals:
    async def test_a_missing_post_is_not_found(self, extractor: Extractor) -> None:
        with pytest.raises(MediaNotFoundError):
            await _download(extractor, "https://www.instagram.com/p/AAAAAAAAAAA/")

    async def test_the_age_gate_needs_the_burner(self, extractor: Extractor) -> None:
        url = "https://www.instagram.com/reel/Dc8q2AIAE9Q/"
        if not BURNER:
            with pytest.raises(AuthRequiredError):
                await _download(extractor, url)
            return
        assert await _download(extractor, url)


class TestAvatar:
    async def test_the_profile_picture_is_hd(self, extractor: Extractor) -> None:
        """Anonim `web_profile_info` IP bo'yicha qattiq cheklanadi.

        2026-09-11 da u soatlab 401 "Please wait a few minutes" qaytardi —
        burner'siz bu to'g'ri natija, yiqilish emas.
        """
        url = "https://www.instagram.com/narzullayevme/"
        try:
            items = await _download(extractor, url)
        except PlatformRateLimitError:
            if BURNER:
                raise
            pytest.skip("anonim limit — IG_BURNER_COOKIES bilan qayta yuriting")
        [item] = items
        assert item.is_photo
        assert item.authors == ("narzullayevme",)
        assert (item.width or 0) >= 320
