"""Kesish yuklash oqimiga ulanganini tekshiradi.

Kesish uzoq vaqt yozilgan, sinalgan va foydalanuvchiga YETIB BORMAGAN edi:
`media_tools.trim()` ni hech bir handler chaqirmasdi. Bu testlar aynan shu
ulanishni qo'riqlaydi — funksiyaning o'zi `test_media_tools.py` da.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.services.download_service import DownloadService
from app.services.extractor import DownloadedFile
from app.services.media_tools import probe_duration
from app.services.time_range import TimeRange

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
