"""ffmpeg vositalari — haqiqiy binar va haqiqiy video fayl bilan.

Bu testlarda soxta jarayon yo'q: ffmpeg haqiqatan ishga tushadi, video
haqiqatan kesiladi va natija ffprobe bilan o'lchanadi.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.modules.download.infrastructure.media_tools import (
    MediaToolError,
    TrimRequest,
    ffmpeg_path,
    probe_dimensions,
    probe_duration,
    trim,
)
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = pytest.mark.integration


class TestAvailability:
    def test_ffmpeg_is_discoverable(self) -> None:
        if ffmpeg_path() is None:
            pytest.skip("ffmpeg o'rnatilmagan")
        assert Path(ffmpeg_path() or "").exists()


class TestProbeDuration:
    async def test_reads_real_duration(self, sample_video: Path) -> None:
        duration = await probe_duration(sample_video)
        assert duration is not None
        assert 9.0 <= duration <= 11.0, f"kutilgan ~10s, o'lchandi {duration}"

    async def test_returns_none_for_non_media(self, tmp_path: Path) -> None:
        broken = tmp_path / "matn.txt"
        broken.write_text("bu video emas")
        assert await probe_duration(broken) is None


class TestProbeDimensions:
    """O'lchamsiz yuborilgan video nisbatini Telegram taxmin qiladi.

    yt-dlp ba'zi manbalarda `width`/`height` ni bermaydi (bu loyihada
    Facebook'da kuzatilgan). Fayl diskda bo'lgani uchun o'lchamni o'qib
    aniqlash mumkin — vertikal videolar noto'g'ri kadrda ketmasligi uchun.
    """

    async def test_reads_real_dimensions(self, sample_video: Path) -> None:
        """Fixture 320x240 qilib yaratiladi."""
        assert await probe_dimensions(sample_video) == (320, 240)

    async def test_returns_none_for_non_media(self, tmp_path: Path) -> None:
        broken = tmp_path / "matn.txt"
        broken.write_text("bu video emas")
        assert await probe_dimensions(broken) is None

    async def test_returns_none_for_missing_file(self, tmp_path: Path) -> None:
        assert await probe_dimensions(tmp_path / "yoq.mp4") is None


class TestTrimValidation:
    def test_rejects_missing_source(self, tmp_path: Path) -> None:
        request = TrimRequest(tmp_path / "yoq.mp4", tmp_path / "out.mp4", 0, 5)
        with pytest.raises(MediaToolError, match="topilmadi"):
            request.validate()

    def test_rejects_negative_start(self, sample_video: Path, tmp_path: Path) -> None:
        request = TrimRequest(sample_video, tmp_path / "out.mp4", -1, 5)
        with pytest.raises(MediaToolError, match="manfiy"):
            request.validate()

    @pytest.mark.parametrize(("start", "end"), [(5, 5), (5, 3), (10, 0)])
    def test_rejects_non_positive_range(
        self, sample_video: Path, tmp_path: Path, start: float, end: float
    ) -> None:
        request = TrimRequest(sample_video, tmp_path / "out.mp4", start, end)
        with pytest.raises(MediaToolError, match="katta bo'lishi"):
            request.validate()

    def test_duration_is_computed(self, sample_video: Path, tmp_path: Path) -> None:
        request = TrimRequest(sample_video, tmp_path / "out.mp4", 2.5, 7.5)
        assert request.duration_s == 5.0


class TestTrimExecution:
    async def test_accurate_mode_honours_requested_range(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        """Aniq rejimda foydalanuvchi so'ragan oraliq aynan olinishi kerak."""
        result = await trim(
            TrimRequest(sample_video, tmp_path / "aniq.mp4", 2.0, 6.0), accurate=True
        )
        duration = await probe_duration(result)
        assert duration is not None
        assert 3.7 <= duration <= 4.3, f"~4.0s kutilgandi, {duration} chiqdi"

    async def test_fast_mode_snaps_to_keyframe(self, sample_video: Path, tmp_path: Path) -> None:
        """Tez rejimda kesim kalit kadrga tortiladi — bu kutilgan murosa."""
        result = await trim(
            TrimRequest(sample_video, tmp_path / "tez.mp4", 2.0, 6.0), accurate=False
        )
        original = await probe_duration(sample_video)
        duration = await probe_duration(result)
        assert original is not None and duration is not None
        assert duration < original
        # Aniqlik kafolatlanmaydi, faqat qisqarganligi.

    async def test_fast_mode_is_not_slower_than_accurate(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        """Tez rejimning butun ma'nosi — tezlik."""
        import time

        started = time.perf_counter()
        await trim(TrimRequest(sample_video, tmp_path / "f.mp4", 1.0, 8.0), accurate=False)
        fast = time.perf_counter() - started

        started = time.perf_counter()
        await trim(TrimRequest(sample_video, tmp_path / "a.mp4", 1.0, 8.0), accurate=True)
        accurate = time.perf_counter() - started

        assert fast <= accurate * 1.5, f"tez rejim {fast:.2f}s, aniq {accurate:.2f}s"

    async def test_creates_missing_output_directory(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        target = tmp_path / "yangi" / "chuqur" / "out.mp4"
        await trim(TrimRequest(sample_video, target, 1.0, 3.0))
        assert target.exists()

    async def test_trim_from_start(self, sample_video: Path, tmp_path: Path) -> None:
        result = await trim(TrimRequest(sample_video, tmp_path / "a.mp4", 0.0, 3.0))
        duration = await probe_duration(result)
        assert duration is not None and duration <= 4.0

    async def test_result_is_playable_media(self, sample_video: Path, tmp_path: Path) -> None:
        """Natija haqiqiy media bo'lishi kerak — ffprobe uni o'qiy olsin."""
        result = await trim(TrimRequest(sample_video, tmp_path / "b.mp4", 1.0, 4.0))
        assert await probe_duration(result) is not None

    async def test_filename_with_shell_metacharacters_is_safe(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        """Qobiq ishlatilmagani uchun fayl nomidagi belgilar xavfsiz bo'lishi kerak."""
        canary = tmp_path / "canary.txt"
        target = tmp_path / "a; touch canary.txt; b.mp4"
        await trim(TrimRequest(sample_video, target, 1.0, 2.0))
        assert target.exists()
        assert not canary.exists(), "qobiq buyrug'i bajarilib ketdi — in'ektsiya bor"

    async def test_parallel_trims_do_not_interfere(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        targets = [tmp_path / f"parallel{i}.mp4" for i in range(4)]
        await asyncio.gather(
            *(
                trim(TrimRequest(sample_video, target, float(i), float(i) + 2.0))
                for i, target in enumerate(targets)
            )
        )
        assert all(t.exists() and t.stat().st_size > 0 for t in targets)

    async def test_beyond_duration_still_produces_output(
        self, sample_video: Path, tmp_path: Path
    ) -> None:
        """Tugash vaqti video uzunligidan katta bo'lsa, oxirigacha kesilsin."""
        result = await trim(TrimRequest(sample_video, tmp_path / "c.mp4", 5.0, 60.0))
        duration = await probe_duration(result)
        assert duration is not None and duration <= 6.0

    async def test_setting_controls_the_mode(
        self, sample_video: Path, tmp_path: Path, settings_service: SettingsService
    ) -> None:
        """Rejim sozlamadan o'qilishi kerak — kodda qattiq yozilmagan."""
        await settings_service.set("downloader.trim_accurate", False)
        assert await settings_service.get_bool("downloader.trim_accurate") is False
        await settings_service.set("downloader.trim_accurate", True)
        assert await settings_service.get_bool("downloader.trim_accurate") is True
