"""Hajm chegarasidan oshgan fayl — haqiqiy hajm bilan aniq xato.

yt-dlp `max_filesize` dan oshgan faylni XATOSIZ tashlaydi: fayl yozilmaydi,
xato ham ko'tarilmaydi. DASH'da hajm oldindan noma'lum, ya'ni `_known_size`
ham yordam bermaydi. 2026-09-11 da 70.9 MB lik reel shunday tushdi: video
tashlanib faqat audio yozilgan, foydalanuvchi esa "havolani tekshiring"
olgan edi. Haqiqiy hajm faqat yt-dlp jurnalida bor.

Haqiqiy HTTP server va haqiqiy yt-dlp (generic ekstraktor) — tarmoqqa
chiqilmaydi.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from app.modules.download.infrastructure.extractor import Extractor
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import MediaTooLargeError

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

BODY = 1_572_864  # 1.5 MB — 1 MB chegaradan katta


@pytest.fixture(autouse=True)
async def _disk_check_off(settings_service: SettingsService) -> None:
    """Bu testlar hajm chegarasi haqida, diskdagi bo'sh joy haqida emas.

    `download_all` avval mashinaning HAQIQIY bo'sh joyini tekshiradi
    (`limits.min_free_disk_mb`, 5 GB). 2026-09-11 da root 99% to'lganda
    ikkala test ham `NoDiskSpaceError` bilan yiqilib, push'ni to'xtatdi.
    """
    await settings_service.set("limits.min_free_disk_mb", 0)


@pytest.fixture
async def media_server() -> AsyncIterator[TestServer]:
    async def video(_: web.Request) -> web.Response:
        return web.Response(body=b"\0" * BODY, content_type="video/mp4")

    app = web.Application()
    app.router.add_get("/clip.mp4", video)
    server = TestServer(app)
    await server.start_server()
    try:
        yield server
    finally:
        await server.close()


class TestOversize:
    async def test_the_real_size_reaches_the_user(
        self, settings_service: SettingsService, media_server: TestServer, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 1)
        extractor = Extractor(settings_service, tmp_path, local_api=True)

        with pytest.raises(MediaTooLargeError) as caught:
            await extractor.download_all(
                str(media_server.make_url("/clip.mp4")), platform="twitter", quality="720p"
            )

        assert caught.value.context["size"] == BODY
        assert caught.value.context["limit"] == 1_048_576

    async def test_nothing_is_left_on_disk(
        self, settings_service: SettingsService, media_server: TestServer, tmp_path: Path
    ) -> None:
        await settings_service.set("limits.max_file_size_mb", 1)
        extractor = Extractor(settings_service, tmp_path, local_api=True)

        with pytest.raises(MediaTooLargeError):
            await extractor.download_all(
                str(media_server.make_url("/clip.mp4")), platform="twitter", quality="720p"
            )

        left = await asyncio.to_thread(
            lambda: [p for p in tmp_path.iterdir() if p.suffix == ".mp4"]
        )
        assert not left
