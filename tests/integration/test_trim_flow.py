"""Kesish yuklash oqimiga ulanganini tekshiradi.

Kesish uzoq vaqt yozilgan, sinalgan va foydalanuvchiga YETIB BORMAGAN edi:
`media_tools.trim()` ni hech bir handler chaqirmasdi. Bu testlar aynan shu
ulanishni qo'riqlaydi — funksiyaning o'zi `test_media_tools.py` da.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from app.infrastructure.container import Container
from app.modules.download.infrastructure.download_service import DownloadService
from app.modules.download.infrastructure.extractor import DownloadedFile
from app.modules.download.infrastructure.media_tools import probe_duration
from app.modules.download.infrastructure.time_range import TimeRange
from app.modules.download.infrastructure.url_parser import parse

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


def _file(path: Path, ext: str = "mp4") -> DownloadedFile:
    """Diskdagi fayl uchun `DownloadedFile` yasaydi."""
    return DownloadedFile(
        path=path, size=path.stat().st_size, ext=ext, title="sinov", duration_s=None
    )


class TestTrimIsApplied:
    async def test_video_is_cut_to_the_requested_span(
        self, download_service: DownloadService, sample_video: Path, tmp_path: Path
    ) -> None:
        source = tmp_path / "asl.mp4"
        shutil.copy(sample_video, source)
        before = await probe_duration(source)
        assert before is not None and before > 2

        [item] = await download_service._trim_all(
            [_file(source)],
            TimeRange(start_s=0.0, end_s=1.0),
            download_id=1,
        )

        after = await probe_duration(item.path)
        assert after is not None
        assert after == pytest.approx(1.0, abs=0.3), f"kesilmadi: {after}s"
        assert item.size == item.path.stat().st_size
        assert not source.exists(), "asl fayl o'chirilmadi"

    async def test_photos_are_left_alone(
        self, download_service: DownloadService, tmp_path: Path
    ) -> None:
        """Rasmni kesib bo'lmaydi — aralash karuselda u butun qolishi kerak."""
        photo = tmp_path / "rasm.jpg"
        photo.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 100)

        [item] = await download_service._trim_all(
            [_file(photo, ext="jpg")],
            TimeRange(start_s=0.0, end_s=1.0),
            download_id=1,
        )

        assert item.path == photo
        assert photo.exists()

    async def test_failed_trim_keeps_the_original(
        self, download_service: DownloadService, sample_video: Path, tmp_path: Path
    ) -> None:
        """Kesish qo'shimcha imkoniyat — u yiqilsa yuklash yo'qolmasligi kerak.

        Manba davomiyligidan tashqaridagi oraliq ffmpeg'ni bo'sh fayl
        chiqarishga majbur qiladi; foydalanuvchi baribir videoni olishi kerak.
        """
        source = tmp_path / "asl.mp4"
        shutil.copy(sample_video, source)

        [item] = await download_service._trim_all(
            [_file(source)],
            TimeRange(start_s=9_000.0, end_s=9_100.0),
            download_id=1,
        )

        assert item.path.exists()
        assert item.size > 0


class TestTrimDropsSubtitles:
    """Kesilgan bo'lakka asl subtitle to'g'ri kelmaydi.

    `.srt` vaqt belgilari asl videoning boshidan sanaladi. 1:30 dan
    boshlangan bo'lakka o'sha faylni ilova qilsak, foydalanuvchi bir yarim
    daqiqaga siljigan matnni ko'rardi — subtitlesizdan ham yomon.
    """

    async def test_subtitle_is_removed_from_disk_and_result(
        self, download_service: DownloadService, sample_video: Path, tmp_path: Path
    ) -> None:
        source = tmp_path / "asl.mp4"
        shutil.copy(sample_video, source)
        subtitle = tmp_path / "asl.uz.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")

        [item] = await download_service._trim_all(
            [replace(_file(source), subtitle_paths=[subtitle])],
            TimeRange(start_s=0.0, end_s=1.0),
            download_id=1,
        )

        assert item.subtitle_paths == []
        assert not subtitle.exists(), "subtitle fayli diskda qoldi"

    async def test_failed_trim_keeps_the_subtitle(
        self, download_service: DownloadService, tmp_path: Path
    ) -> None:
        """Kesilmagan video asl bo'yicha ketadi — subtitle hamon to'g'ri."""
        source = tmp_path / "buzuq.mp4"
        source.write_bytes(b"bu mp4 emas")
        subtitle = tmp_path / "buzuq.uz.srt"
        subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nsalom\n")

        [item] = await download_service._trim_all(
            [replace(_file(source), subtitle_paths=[subtitle])],
            TimeRange(start_s=9_000.0, end_s=9_100.0),
            download_id=1,
        )

        assert item.subtitle_paths == [subtitle]
        assert subtitle.exists()


class TestTrimNeverTouchesTheCache:
    """Kesilgan bo'lak umumiy keshni zaharlamasligi kerak.

    2026-09-10 jonli sinovda topildi: kesh kaliti `(platforma, media_id,
    sifat)` dan iborat va oraliqni BILMAYDI. Kesilgan nusxa o'sha kalitni
    egallab, oraliqsiz so'ragan keyingi odamga ham qaytarilardi — u 19
    soniyalik video o'rniga birovning 7 soniyalik bo'lagini oldi.
    """

    URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    async def test_untrimmed_result_stays_cacheable(
        self, download_service: DownloadService, container: Container
    ) -> None:
        parsed = parse(self.URL)
        await container.cache.store(
            platform="youtube", media_id=parsed.media_id, quality="360p", file_id="TOLIQ"
        )
        user = await container.users.get_or_create(5_302)

        batch = await download_service.execute(
            user_db_id=user.id, tg_id=5_302, parsed=parsed, quality="360p", is_pro=True
        )

        assert batch.items[0].cacheable
        assert batch.from_cache, "oraliqsiz so'rov keshdan kelishi kerak edi"

    async def test_trim_request_ignores_the_cache(
        self, download_service: DownloadService, container: Container
    ) -> None:
        """Kesish so'ralganda keshdagi TO'LIQ nusxa ishlatilmasligi kerak.

        Aks holda oraliq jimgina e'tiborsiz qolardi: odam bo'lak so'rab,
        butun videoni olardi.
        """
        parsed = parse(self.URL)
        await container.cache.store(
            platform="youtube", media_id=parsed.media_id, quality="360p", file_id="TOLIQ"
        )
        user = await container.users.get_or_create(5_303)

        with pytest.raises(Exception):  # noqa: B017 — tarmoqsiz yuklash yiqiladi
            await download_service.execute(
                user_db_id=user.id,
                tg_id=5_303,
                parsed=parsed,
                quality="360p",
                is_pro=True,
                trim=TimeRange(start_s=0.0, end_s=1.0),
            )
