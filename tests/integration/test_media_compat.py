"""Telegram o'ynamaydigan kodeklarni moslash — haqiqiy ffmpeg bilan.

2026-09-11 RAW o'lchovi: Instagram DASH'ni faqat VP9 da beradi, YouTube
standart saralashda AV1+Opus ni tanlaydi. iPhone'dagi Telegram VP9 ni
"ovoz bor, video xira" qilib ko'rsatadi (Telegram-iOS #811), AV1 va Opus
esa umuman qo'llab-quvvatlanmaydi (Telegram-iOS #2127).
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import DownloadedFile, Extractor
from app.modules.download.infrastructure.media_tools import (
    ffmpeg_path,
    make_compatible,
    probe_codecs,
)
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


async def _make(target: Path, *codec_args: str, audio: bool = True) -> Path:
    """lavfi manbasidan 2 soniyalik haqiqiy fayl yaratadi."""
    binary = ffmpeg_path()
    if binary is None:
        pytest.skip("ffmpeg o'rnatilmagan")
    inputs = ["-f", "lavfi", "-i", "testsrc=duration=2:size=320x568:rate=15"]
    if audio:
        inputs += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
    process = await asyncio.create_subprocess_exec(
        binary,
        "-y",
        "-loglevel",
        "error",
        *inputs,
        *codec_args,
        "-t",
        "2",
        str(target),
    )
    await process.wait()
    if process.returncode != 0 or not await asyncio.to_thread(target.exists):
        pytest.skip(f"ffmpeg bu kodekni yarata olmadi: {codec_args}")
    return target


@pytest.fixture
async def vp9_opus(tmp_path: Path) -> Path:
    return await _make(
        tmp_path / "vp9.mp4", "-c:v", "libvpx-vp9", "-b:v", "200k", "-c:a", "libopus"
    )


@pytest.fixture
async def h264_aac(tmp_path: Path) -> Path:
    return await _make(tmp_path / "ok.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")


class TestProbe:
    async def test_reports_video_and_audio_codecs(self, vp9_opus: Path) -> None:
        assert await probe_codecs(vp9_opus) == ("vp9", "opus")

    async def test_attached_cover_is_not_a_video(self, tmp_path: Path) -> None:
        """MP3 ichidagi muqova rasm — video emas. Aks holda qo'shiq "video" deb kodlanardi."""
        song = await _make(tmp_path / "song.mp3", "-c:a", "libmp3lame", audio=True)
        cover = await _make(tmp_path / "cover.jpg", "-frames:v", "1", audio=False)
        tagged = tmp_path / "tagged.mp3"
        process = await asyncio.create_subprocess_exec(
            ffmpeg_path() or "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(song),
            "-i",
            str(cover),
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c",
            "copy",
            "-disposition:v",
            "attached_pic",
            str(tagged),
        )
        await process.wait()
        assert await probe_codecs(tagged) == (None, "mp3")


class TestMakeCompatible:
    async def test_vp9_and_opus_become_h264_and_aac(self, vp9_opus: Path, tmp_path: Path) -> None:
        out = await make_compatible(vp9_opus, tmp_path / "out.mp4", preset="ultrafast", crf=30)
        assert out is not None
        assert await probe_codecs(out) == ("h264", "aac")

    async def test_av1_becomes_h264(self, tmp_path: Path) -> None:
        """YouTube'ning standart tanlovi — AV1."""
        av1 = await _make(tmp_path / "av1.mp4", "-c:v", "libsvtav1", "-preset", "12", "-c:a", "aac")
        out = await make_compatible(av1, tmp_path / "out.mp4", preset="ultrafast", crf=30)
        assert out is not None
        assert (await probe_codecs(out))[0] == "h264"

    async def test_compatible_file_is_left_alone(self, h264_aac: Path, tmp_path: Path) -> None:
        """Keraksiz qayta kodlash — vaqt va sifat yo'qotish."""
        assert (
            await make_compatible(h264_aac, tmp_path / "out.mp4", preset="ultrafast", crf=30)
            is None
        )
        assert not (tmp_path / "out.mp4").exists()

    async def test_only_the_bad_stream_is_touched(self, tmp_path: Path) -> None:
        """H.264 + Opus: video NUSXALANADI, faqat audio AAC ga o'giriladi."""
        mixed = await _make(
            tmp_path / "mixed.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "libopus"
        )
        out = await make_compatible(mixed, tmp_path / "out.mp4", preset="ultrafast", crf=30)
        assert out is not None
        assert await probe_codecs(out) == ("h264", "aac")

    async def test_audio_only_file_is_left_alone(self, tmp_path: Path) -> None:
        song = await _make(tmp_path / "song.mp3", "-c:a", "libmp3lame", audio=True)
        assert await make_compatible(song, tmp_path / "out.mp4", preset="ultrafast", crf=30) is None


class TestExtractorWiring:
    """`download_all` oxirida kodek moslanadi — sozlama bilan boshqariladi."""

    @staticmethod
    def _file(path: Path) -> DownloadedFile:
        return DownloadedFile(
            path=path, size=path.stat().st_size, ext="mp4", title="t", duration_s=2
        )

    async def test_vp9_is_replaced_by_h264(
        self, settings_service: SettingsService, vp9_opus: Path, tmp_path: Path
    ) -> None:
        extractor = Extractor(settings_service, tmp_path, local_api=True)
        result = await extractor._compatible(self._file(vp9_opus))

        assert result.path.name == "vp9-h264.mp4"
        assert await probe_codecs(result.path) == ("h264", "aac")
        assert result.size == result.path.stat().st_size
        assert not await asyncio.to_thread(vp9_opus.exists), "asl VP9 fayl diskda qoldi"

    async def test_setting_off_keeps_the_source(
        self, settings_service: SettingsService, vp9_opus: Path, tmp_path: Path
    ) -> None:
        await settings_service.set("downloader.h264_compat", False)
        extractor = Extractor(settings_service, tmp_path, local_api=True)

        result = await extractor._compatible(self._file(vp9_opus))

        assert result.path == vp9_opus
        assert await probe_codecs(result.path) == ("vp9", "opus")
