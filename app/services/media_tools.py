"""ffmpeg orqali media ustida amallar.

Hozircha bitta amal: video kesish (trim). Bu chuqurlik feature'laridan biri
va raqobatchilardan faqat bittasida bor (`docs/research/bot-testlari.md`).

ffmpeg alohida jarayonda ishga tushiriladi va argumentlar **ro'yxat** sifatida
uzatiladi — qobiq ishtirok etmaydi, shuning uchun fayl nomidagi maxsus belgilar
buyruqqa aylanib ketolmaydi.
"""

from __future__ import annotations

import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from app.core.errors import TezSaverError


class MediaToolError(TezSaverError):
    """ffmpeg amali bajarilmadi."""

    message_key = "error.media_tool_failed"


class FfmpegNotAvailableError(MediaToolError):
    """Tizimda ffmpeg topilmadi."""

    message_key = "error.ffmpeg_missing"


@dataclass(frozen=True, slots=True)
class TrimRequest:
    """Kesish so'rovi."""

    source: Path
    destination: Path
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        """Kesilgan bo'lakning davomiyligi."""
        return self.end_s - self.start_s

    def validate(self) -> None:
        """So'rovning mantiqiy to'g'riligini tekshiradi.

        Raises:
            MediaToolError: vaqt oralig'i noto'g'ri yoki manba yo'q.
        """
        if not self.source.exists():
            raise MediaToolError("manba fayl topilmadi", path=str(self.source))
        if self.start_s < 0:
            raise MediaToolError("boshlanish vaqti manfiy bo'lolmaydi", start=self.start_s)
        if self.end_s <= self.start_s:
            raise MediaToolError(
                "tugash vaqti boshlanishdan katta bo'lishi kerak",
                start=self.start_s,
                end=self.end_s,
            )


def ffmpeg_path() -> str | None:
    """Tizimdagi ffmpeg yo'li; topilmasa `None`."""
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    """Tizimdagi ffprobe yo'li; topilmasa `None`."""
    return shutil.which("ffprobe")


async def probe_duration(path: Path) -> float | None:
    """Fayl davomiyligini soniyalarda qaytaradi.

    Ishlab chiqarish oqimi buni chaqirmaydi: davomiylik yt-dlp
    metadatasidan keladi va qo'shimcha `ffprobe` chaqiruvi ortiqcha
    bo'lardi. Kesish testlari natijani shu funksiya bilan o'lchaydi.
    """
    binary = ffprobe_path()
    if binary is None:
        return None

    code, stdout, _ = await _run(
        [
            binary,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if code != 0:
        return None
    try:
        return float(stdout.strip())
    except ValueError:
        return None


async def probe_dimensions(path: Path) -> tuple[int, int] | None:
    """Videoning piksel o'lchamlarini qaytaradi; aniqlanmasa `None`.

    yt-dlp ba'zi manbalarda (kuzatilgani: Facebook) `width`/`height` ni
    bermaydi. O'lchamsiz yuborilgan video nisbatini Telegram o'zi taxmin
    qiladi va vertikal videolarni noto'g'ri kadrda ko'rsatadi. Fayl allaqachon
    diskda bo'lgani uchun uni o'qib aniqlash arzon.
    """
    binary = ffprobe_path()
    if binary is None:
        return None

    code, stdout, _ = await _run(
        [
            binary,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=s=x:p=0",
            str(path),
        ]
    )
    if code != 0:
        return None
    try:
        width, height = (int(part) for part in stdout.strip().split("x", 1))
    except ValueError:
        return None
    return (width, height) if width > 0 and height > 0 else None


async def trim(request: TrimRequest, *, accurate: bool = True, preset: str = "veryfast") -> Path:
    """Videoni kesadi va yangi fayl yo'lini qaytaradi.

    Ikki rejim bor va tanlov `downloader.trim_accurate` sozlamasi bilan
    boshqariladi:

    * **Aniq** (standart) — video qayta kodlanadi, shuning uchun kesim
      so'ralgan vaqtda aynan bajariladi. Foydalanuvchi `00:30 - 01:15`
      so'raganda aynan shuni olishi kerak.
    * **Tez** — `-c copy`, qayta kodlash yo'q. Bir necha barobar tez va
      sifat yo'qolmaydi, lekin kesim eng yaqin kalit kadrga tushadi. Kalit
      kadrlar siyrak videoda farq bir necha soniyagacha bo'lishi mumkin.

    Args:
        request: kesish parametrlari.
        accurate: aniq rejim yoqilganmi.
        preset: aniq rejimda x264 preseti.

    Raises:
        FfmpegNotAvailableError: ffmpeg o'rnatilmagan.
        MediaToolError: kesish bajarilmadi.
    """
    request.validate()

    binary = ffmpeg_path()
    if binary is None:
        raise FfmpegNotAvailableError("ffmpeg tizimda topilmadi")

    request.destination.parent.mkdir(parents=True, exist_ok=True)

    if accurate:
        # `-ss` va `-to` kirishdan KEYIN — chiqish bo'yicha izlash, kadrga aniq.
        command = [
            binary,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(request.source),
            "-ss",
            f"{request.start_s:.3f}",
            "-to",
            f"{request.end_s:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-c:a",
            "aac",
            "-avoid_negative_ts",
            "make_zero",
            str(request.destination),
        ]
    else:
        # `-ss` kirishdan OLDIN — tez izlash, lekin kalit kadrga tortiladi.
        command = [
            binary,
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{request.start_s:.3f}",
            "-to",
            f"{request.end_s:.3f}",
            "-i",
            str(request.source),
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(request.destination),
        ]

    code, _, stderr = await _run(command)

    if code != 0 or not request.destination.exists():
        raise MediaToolError(
            f"ffmpeg kesishni bajarmadi: {stderr.strip()[:300]}",
            source=str(request.source),
            code=code,
        )

    logger.debug(
        "Video kesildi: {} -> {} ({:.1f}s)",
        request.source.name,
        request.destination.name,
        request.duration_s,
    )
    return request.destination


async def _run(command: list[str]) -> tuple[int, str, str]:
    """Buyruqni qobiqsiz ishga tushiradi va natijani qaytaradi."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    return process.returncode or 0, stdout.decode(errors="replace"), stderr.decode(errors="replace")
